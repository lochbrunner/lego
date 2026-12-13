#!/usr/bin/env python3
"""Model-agnostic GitHub Pages, Printable A4 Manual & WebGPU Viewer Asset Auditor.

Works on ANY published `docs/<model_slug>/` directory with zero third-party Python dependencies
(pure Python 3 stdlib + auto-detected headless Chrome/Chromium via CDP when available).

Performs:
  1. Static HTML & Asset Audit (always runs):
     - Verifies every local <img>, <script>, <link>, and <a href> across all HTML pages resolves on disk.
     - Verifies EN & DE PDF manuals declared in `model_meta.json` exist and are valid `%PDF-` files.
     - Checks strict EN/DE language purity (correct `<html lang="...">`, zero leaked EN/DE chrome).
     - Verifies 100% WebGPU viewer `.bin` mesh + `parts_catalog.json` coverage for all published `.mpd` files.
  2. Live Headless Chrome CDP DOM & Print-Layout Overflow Audit (when Chrome/Chromium is available):
     - Waits for all `document.images` to load and asserts 0 broken images (`naturalWidth === 0`).
     - Asserts 0 A4 page (`section.page`) and inner-cell (`.step-cell`, `.c-substeps`, `.c-ss-card`,
       `.c-dual-pane`) vertical or horizontal overflows in EN & DE print manuals.
     - Optionally captures PNG screenshots (`--screenshots <dir>`) for visual self-review.

Usage:
    python3 lib/audit_docs.py docs/fendt_dieselross
    python3 lib/audit_docs.py docs/fendt_dieselross --screenshots /tmp/manual_qa --pages 1,10,25,93
    python3 lib/audit_docs.py docs/fendt_dieselross --skip-chrome
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class DocsFinding:
    severity: str  # "ERROR", "WARN", "INFO"
    code: str
    target: str
    message: str


@dataclass
class DocsAuditReport:
    docs_dir: Path
    html_pages_checked: int = 0
    local_refs_checked: int = 0
    chrome_pages_checked: int = 0
    chrome_skipped: bool = False
    print_page_counts: dict[str, int] = field(default_factory=dict)
    screenshots: list[Path] = field(default_factory=list)
    findings: list[DocsFinding] = field(default_factory=list)

    @property
    def errors(self) -> list[DocsFinding]:
        return [f for f in self.findings if f.severity == "ERROR"]

    @property
    def warnings(self) -> list[DocsFinding]:
        return [f for f in self.findings if f.severity == "WARN"]


class _RefExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[tuple[str, str]] = []
        self.html_lang: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = dict(attrs)
        if tag == "html" and amap.get("lang"):
            self.html_lang = str(amap["lang"]).strip().lower()
        for attr in ("src", "href"):
            val = amap.get(attr)
            if val:
                self.refs.append((tag, val.strip()))


def _is_external_or_anchor(ref: str) -> bool:
    lo = ref.lower()
    return (
        not ref
        or ref.startswith("#")
        or lo.startswith(("http://", "https://", "mailto:", "javascript:", "data:", "tel:"))
    )


def _find_chrome_binary() -> str | None:
    for cand in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(cand)
        if found:
            return found
    return None


class _CDPClient:
    """Minimal pure-stdlib Chrome DevTools Protocol WebSocket client (zero pip dependencies)."""

    def __init__(self, ws_url: str) -> None:
        hp, path = ws_url.replace("ws://", "").split("/", 1)
        host, port = hp.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=60)
        self.sock.sendall(
            f"GET /{path} HTTP/1.1\r\nHost: {hp}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n".encode("ascii")
        )
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("WebSocket handshake closed")
            buf += chunk
        self.buf = buf.split(b"\r\n\r\n", 1)[1]
        self.cid = 0

    def _readn(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("WebSocket stream closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _recv_json(self) -> dict:
        while True:
            b0, b1 = self._readn(2)
            opcode = b0 & 0x0F
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._readn(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._readn(8))[0]
            data = self._readn(ln)
            if opcode == 0x8:  # close
                raise EOFError("CDP closed connection")
            if opcode != 0x1:  # ignore ping/pong/binary frames
                continue
            return json.loads(data.decode("utf-8"))

    def call(self, method: str, params: dict | None = None) -> dict:
        self.cid += 1
        cid = self.cid
        payload = json.dumps({"id": cid, "method": method, "params": params or {}}).encode("utf-8")
        mask = b"\x12\x34\x56\x78"
        hdr = bytearray([0x81])
        if len(payload) < 126:
            hdr.append(0x80 | len(payload))
        elif len(payload) < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack("!H", len(payload))
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack("!Q", len(payload))
        hdr += mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(hdr)
        while True:
            msg = self._recv_json()
            if msg.get("id") == cid:
                return msg.get("result", {})

    def wait_event(self, event_method: str, timeout_s: float = 45.0) -> dict:
        deadline = time.monotonic() + timeout_s
        old_to = self.sock.gettimeout()
        try:
            while True:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError(f"Timed out waiting for CDP event {event_method}")
                self.sock.settimeout(min(rem, 5.0))
                try:
                    msg = self._recv_json()
                except socket.timeout:
                    continue
                if msg.get("method") == event_method:
                    return msg.get("params", {})
        finally:
            self.sock.settimeout(old_to)

    def eval(self, expr: str):
        res = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True})
        return res.get("result", {}).get("value")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def _audit_html_static(
    html_path: Path,
    report: DocsAuditReport,
    *,
    has_de_sibling: bool,
) -> None:
    report.html_pages_checked += 1
    text = html_path.read_text(encoding="utf-8", errors="ignore")
    parser = _RefExtractor()
    parser.feed(text)

    # Check every local relative reference resolves to an existing non-empty file
    for tag, raw_ref in parser.refs:
        if _is_external_or_anchor(raw_ref):
            continue
        clean = urllib.parse.unquote(raw_ref.split("#", 1)[0].split("?", 1)[0])
        if not clean:
            continue
        target = (html_path.parent / clean).resolve()
        report.local_refs_checked += 1
        if not target.exists():
            report.findings.append(
                DocsFinding(
                    "ERROR", "BROKEN_LOCAL_REF", html_path.name,
                    f"<{tag}> references missing local file: '{raw_ref}' (resolved: {target})",
                )
            )
        elif target.is_file() and target.stat().st_size == 0:
            report.findings.append(
                DocsFinding(
                    "ERROR", "EMPTY_ASSET", html_path.name,
                    f"<{tag}> references empty file: '{raw_ref}'",
                )
            )

    # Check EN/DE HTML lang attribute & chrome purity
    is_de = html_path.stem.endswith("_de")
    if is_de:
        if not parser.html_lang.startswith("de"):
            report.findings.append(
                DocsFinding("ERROR", "WRONG_HTML_LANG", html_path.name, f"German page has lang='{parser.html_lang}' (expected 'de')")
            )
        for bad_en in ("PARTS GLOSSARY", "Back to Collection", "Download PDF Manual", "Printable Manual"):
            if bad_en in text:
                report.findings.append(
                    DocsFinding("ERROR", "EN_LEAK_IN_DE", html_path.name, f"Untranslated English UI text found in German page: '{bad_en}'")
                )
    elif has_de_sibling:
        if not parser.html_lang.startswith("en"):
            report.findings.append(
                DocsFinding("ERROR", "WRONG_HTML_LANG", html_path.name, f"English page has lang='{parser.html_lang}' (expected 'en')")
            )
        for bad_de in ("TEILEGLOSSAR", "Zur Kollektion", "PDF-Bauanleitung herunterladen"):
            if bad_de in text:
                report.findings.append(
                    DocsFinding("ERROR", "DE_LEAK_IN_EN", html_path.name, f"German UI text leaked into English page: '{bad_de}'")
                )


def _audit_viewer_assets(model_docs_dir: Path, report: DocsAuditReport) -> None:
    """Verify every part/color in published model .mpd files has a .bin mesh and parts_catalog.json entry."""
    docs_root = model_docs_dir.parent
    viewer_dir = docs_root / "viewer"
    parts_dir = viewer_dir / "parts"
    cat_path = viewer_dir / "parts_catalog.json"
    models_dir = model_docs_dir / "models"

    if not models_dir.is_dir():
        return
    if not cat_path.exists():
        report.findings.append(
            DocsFinding("ERROR", "MISSING_VIEWER_CATALOG", "viewer", f"Missing {cat_path}")
        )
        return

    cat = json.loads(cat_path.read_text(encoding="utf-8"))
    by_part = cat.get("byPart", {})
    by_key = cat.get("byKey", {})
    used: set[tuple[str, int]] = set()
    for mpd in sorted(models_dir.glob("*.mpd")):
        for line in mpd.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("1 "):
                toks = line.split()
                if len(toks) >= 15:
                    fn = toks[14].lower()
                    if fn.endswith(".dat"):
                        used.add((fn[:-4], int(toks[1])))

    missing_bin = sorted({p for p, _ in used if not (parts_dir / f"{p}.bin").exists()})
    missing_part = sorted({p for p, _ in used if p not in by_part})
    missing_key = sorted({f"{p}:{c}" for p, c in used if f"{p}:{c}" not in by_key})
    if missing_bin:
        report.findings.append(
            DocsFinding("ERROR", "MISSING_VIEWER_BIN", "viewer", f"Viewer missing .bin meshes: {missing_bin}")
        )
    if missing_part:
        report.findings.append(
            DocsFinding("ERROR", "MISSING_CATALOG_PART", "viewer", f"parts_catalog.json missing byPart entries: {missing_part}")
        )
    if missing_key:
        report.findings.append(
            DocsFinding("ERROR", "MISSING_CATALOG_KEY", "viewer", f"parts_catalog.json missing byKey entries: {missing_key}")
        )


def _audit_pages_chrome(
    chrome_bin: str,
    html_paths: list[Path],
    report: DocsAuditReport,
    *,
    screenshots_dir: Path | None = None,
    sample_pages: list[int] | None = None,
) -> None:
    """Launch ONE shared headless Chrome instance, navigate via Page.navigate + Page.loadEventFired,
    and verify 0 broken DOM images and 0 A4 print-manual overflows with zero timing races."""
    if not html_paths:
        return

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        cdp_port = s.getsockname()[1]

    no_proxy_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryDirectory(prefix="lego_audit_chrome_", ignore_cleanup_errors=True) as tmp_profile:
        err_log_path = Path(tmp_profile) / "chrome_stderr.log"
        err_f = err_log_path.open("w+", encoding="utf-8")
        proc = subprocess.Popen(
            [
                chrome_bin,
                "--headless=new",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--no-first-run",
                "--no-default-browser-check",
                f"--user-data-dir={tmp_profile}",
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={cdp_port}",
                "--remote-allow-origins=*",
                "--window-size=1280,900",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=err_f,
        )
        try:
            ws_url = None
            last_err = ""
            for _ in range(125):  # up to 25s for cold-start Chrome on CI runners
                if proc.poll() is not None:
                    last_err = f"chrome exited early rc={proc.returncode}"
                    break
                try:
                    with no_proxy_opener.open(f"http://127.0.0.1:{cdp_port}/json/list", timeout=2) as resp:
                        tabs = json.loads(resp.read().decode("utf-8"))
                    matches = [t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                    if matches:
                        ws_url = matches[0]
                        break
                    last_err = f"no page targets yet ({len(tabs)} targets)"
                except Exception as exc:
                    last_err = f"{type(exc).__name__}: {exc}"
                time.sleep(0.2)
            if not ws_url:
                err_f.flush()
                err_tail = err_log_path.read_text(encoding="utf-8", errors="ignore").strip()[-400:]
                report.findings.append(
                    DocsFinding(
                        "ERROR", "CHROME_CDP_FAILED", "chrome",
                        f"Could not attach CDP to headless Chrome ({last_err}; stderr={err_tail!r})",
                    )
                )
                return

            cdp = _CDPClient(ws_url)
            try:
                cdp.call("Page.enable")
                for html_path in html_paths:
                    # 1) Navigate cleanly and wait for Chrome's authoritative Page.loadEventFired event!
                    cdp.call("Page.navigate", {"url": html_path.resolve().as_uri()})
                    cdp.wait_event("Page.loadEventFired", timeout_s=45.0)

                    # 2) Force-load any visible lazy images deterministically by detaching loading="lazy" + cycling src
                    cdp.eval("""
                        (() => {
                            const isVisible = el => {
                                let cur = el;
                                while (cur && cur.nodeType === 1) {
                                    if (getComputedStyle(cur).display === 'none') return false;
                                    cur = cur.parentElement;
                                }
                                return true;
                            };
                            const promises = [];
                            for (const img of document.images) {
                                const raw = img.getAttribute('src') || '';
                                if (!raw || raw.startsWith('data:')) continue;
                                if (!isVisible(img)) continue;
                                if (img.complete && img.naturalWidth > 0) continue;
                                img.removeAttribute('loading');
                                img.loading = 'eager';
                                promises.push(new Promise(resolve => {
                                    let done = false;
                                    const fin = () => { if (!done) { done = true; resolve(); } };
                                    img.addEventListener('load', fin, {once: true});
                                    img.addEventListener('error', fin, {once: true});
                                    img.setAttribute('src', '');
                                    img.setAttribute('src', raw);
                                    setTimeout(fin, 20000);
                                }));
                            }
                            return Promise.all(promises).then(() => true);
                        })()
                    """)

                    res = cdp.eval("""(() => {
                        const isVisible = el => {
                            let cur = el;
                            while (cur && cur.nodeType === 1) {
                                if (getComputedStyle(cur).display === 'none') return false;
                                cur = cur.parentElement;
                            }
                            return true;
                        };
                        const broken = [];
                        for (const img of document.images) {
                            const raw = img.getAttribute('src') || '';
                            if (!raw || raw.startsWith('data:')) continue;
                            if (!isVisible(img)) continue;
                            if (!img.complete || img.naturalWidth === 0) broken.push(raw);
                        }
                        const pages = Array.from(document.querySelectorAll('section.page'));
                        const overflows = [];
                        pages.forEach((pg, idx) => {
                            const ph = pg.scrollHeight - pg.clientHeight;
                            const pw = pg.scrollWidth - pg.clientWidth;
                            if (ph > 3 || pw > 3) overflows.push({page: idx + 1, cls: 'section.page', dy: ph, dx: pw});
                            for (const el of pg.querySelectorAll('.step-cell, .c-substeps, .c-ss-card, .c-dual-pane')) {
                                const dy = el.scrollHeight - el.clientHeight;
                                const dx = el.scrollWidth - el.clientWidth;
                                if (dy > 3 || dx > 3) {
                                    const num = el.closest('.step-cell')?.querySelector('.c-num')?.textContent || '';
                                    overflows.push({page: idx + 1, step: num, cls: el.className, dy, dx});
                                }
                            }
                        });
                        return {
                            totalImages: document.images.length,
                            broken,
                            pageCount: pages.length,
                            overflows,
                        };
                    })()""")

                    report.chrome_pages_checked += 1
                    if not isinstance(res, dict):
                        report.findings.append(
                            DocsFinding("ERROR", "CHROME_EVAL_FAILED", html_path.name, "Runtime.evaluate returned empty payload")
                        )
                        continue

                    expected_pages = len(
                        re.findall(r'<section\b[^>]*class="[^"]*\bpage\b', html_path.read_text(encoding="utf-8", errors="ignore"))
                    )
                    loaded_pages = int(res.get("pageCount", 0))
                    if expected_pages > 0 and loaded_pages != expected_pages:
                        report.findings.append(
                            DocsFinding(
                                "ERROR", "INCOMPLETE_DOM_LOAD", html_path.name,
                                f"Chrome loaded only {loaded_pages}/{expected_pages} <section class='page'> elements!",
                            )
                        )
                    if loaded_pages > 0:
                        report.print_page_counts[html_path.name] = loaded_pages

                    for src in res.get("broken") or []:
                        report.findings.append(
                            DocsFinding("ERROR", "BROKEN_DOM_IMAGE", html_path.name, f"Broken <img> in rendered DOM: '{src}'")
                        )
                    for ov in res.get("overflows") or []:
                        report.findings.append(
                            DocsFinding(
                                "ERROR", "PRINT_LAYOUT_OVERFLOW", html_path.name,
                                f"Page {ov.get('page')} ({ov.get('cls')}, step={ov.get('step', '-')}) overflows by dy={ov.get('dy')}px, dx={ov.get('dx')}px",
                            )
                        )

                    if screenshots_dir is not None and loaded_pages > 0:
                        screenshots_dir.mkdir(parents=True, exist_ok=True)
                        chosen = sample_pages or sorted({1, max(1, loaded_pages // 4), max(1, loaded_pages // 2), max(1, (3 * loaded_pages) // 4), loaded_pages})
                        for pnum in chosen:
                            if pnum < 1 or pnum > loaded_pages:
                                continue
                            rect = cdp.eval(f"""(() => {{
                                const pg = document.querySelectorAll('section.page')[{pnum - 1}];
                                if (!pg) return null;
                                pg.scrollIntoView();
                                const r = pg.getBoundingClientRect();
                                return {{x: r.left + window.scrollX, y: r.top + window.scrollY, width: r.width, height: r.height}};
                            }})()""")
                            if rect:
                                shot = cdp.call(
                                    "Page.captureScreenshot",
                                    {
                                        "format": "png",
                                        "clip": {
                                            "x": rect["x"], "y": rect["y"],
                                            "width": rect["width"], "height": rect["height"],
                                            "scale": 1.2,
                                        },
                                        "captureBeyondViewport": True,
                                    },
                                )
                                out_png = screenshots_dir / f"{html_path.stem}_p{pnum:03d}.png"
                                out_png.write_bytes(base64.b64decode(shot["data"]))
                                report.screenshots.append(out_png)
            finally:
                cdp.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except Exception:
                proc.kill()
            err_f.close()


def audit_docs_dir(
    model_docs_dir: Path,
    *,
    run_chrome: bool = True,
    screenshots_dir: Path | None = None,
    sample_pages: list[int] | None = None,
) -> DocsAuditReport:
    """Run static + live headless Chrome audit on a published `docs/<model_slug>/` directory."""
    mdir = model_docs_dir.resolve()
    report = DocsAuditReport(docs_dir=mdir)

    if not mdir.is_dir():
        report.findings.append(DocsFinding("ERROR", "MISSING_DOCS_DIR", str(mdir), f"Directory not found: {mdir}"))
        return report

    # 1. Verify model_meta.json & declared PDFs
    meta_path = mdir / "model_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        for k in ("pdf_filename", "pdf_filename_de"):
            pdf_name = meta.get(k)
            if pdf_name:
                pdf_p = mdir / pdf_name
                if not pdf_p.exists() or pdf_p.stat().st_size < 1000:
                    report.findings.append(
                        DocsFinding("ERROR", "MISSING_PDF", pdf_name, f"Declared PDF '{pdf_name}' is missing or too small!")
                    )
                elif pdf_p.read_bytes()[:5] != b"%PDF-":
                    report.findings.append(
                        DocsFinding("ERROR", "CORRUPT_PDF", pdf_name, f"File '{pdf_name}' does not start with %PDF- header!")
                    )

    # 2. Static HTML asset + bilingual purity checks (model pages + root hub pages if present)
    html_files = sorted(mdir.glob("*.html"))
    stems = {p.stem for p in html_files}
    for hp in html_files:
        _audit_html_static(hp, report, has_de_sibling=(f"{hp.stem}_de" in stems))

    for hub_name in ("index.html", "index_de.html"):
        hub = mdir.parent / hub_name
        if hub.exists():
            _audit_html_static(hub, report, has_de_sibling=(mdir.parent / "index_de.html").exists())

    # 3. WebGPU viewer .bin & parts_catalog.json coverage
    _audit_viewer_assets(mdir, report)

    # 4. Live Headless Chrome DOM + A4 print-manual overflow audit
    if run_chrome:
        chrome_bin = _find_chrome_binary()
        if chrome_bin is None:
            report.chrome_skipped = True
            report.findings.append(
                DocsFinding("INFO", "CHROME_NOT_FOUND", "chrome", "Headless Chrome/Chromium not on PATH; skipped live DOM/overflow check")
            )
        else:
            chrome_targets = [
                mdir / fn
                for fn in (
                    "print_manual.html", "print_manual_de.html",
                    "instructions.html", "instructions_de.html",
                    "index.html", "index_de.html",
                    "parts.html", "parts_de.html",
                )
                if (mdir / fn).exists()
            ]
            _audit_pages_chrome(
                chrome_bin, chrome_targets, report,
                screenshots_dir=screenshots_dir,
                sample_pages=sample_pages,
            )
    else:
        report.chrome_skipped = True

    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit published LEGO docs/, print manuals (EN/DE), and WebGPU viewer assets.")
    ap.add_argument("docs_dir", type=Path, help="Published model docs directory (e.g. docs/fendt_dieselross)")
    ap.add_argument("--skip-chrome", action="store_true", help="Run static HTML/PDF/viewer checks only without launching Chrome")
    ap.add_argument("--screenshots", type=Path, default=None, help="Save sample A4 print-manual PNG screenshots into this directory")
    ap.add_argument("--pages", type=str, default=None, help="Comma-separated 1-indexed print manual page numbers to screenshot (e.g. 1,5,12)")
    args = ap.parse_args()

    pages = [int(x.strip()) for x in args.pages.split(",") if x.strip()] if args.pages else None
    rep = audit_docs_dir(
        args.docs_dir,
        run_chrome=not args.skip_chrome,
        screenshots_dir=args.screenshots,
        sample_pages=pages,
    )

    print("=" * 80)
    print(f"DOCS & PRINT-MANUAL AUDIT: {args.docs_dir}")
    print("=" * 80)
    print(
        f"  Static HTML checked: {rep.html_pages_checked} pages ({rep.local_refs_checked} local links/assets verified)"
    )
    if rep.chrome_skipped:
        print("  Live Chrome DOM/overflow check: SKIPPED")
    else:
        pc_str = ", ".join(f"{k}={v}p" for k, v in sorted(rep.print_page_counts.items()))
        print(f"  Live Chrome DOM/overflow check: {rep.chrome_pages_checked} pages ({pc_str or 'no print pages'})")
    if rep.screenshots:
        print(f"  Saved {len(rep.screenshots)} visual QA screenshot(s) -> {args.screenshots}")
    print(f"  Findings: {len(rep.errors)} ERROR(s), {len(rep.warnings)} WARN(s)")
    for f in rep.errors:
        print(f"  [ERROR] {f.code:22s} [{f.target}]: {f.message}")
    for f in rep.warnings:
        print(f"  [WARN]  {f.code:22s} [{f.target}]: {f.message}")
    print("=" * 80)
    if rep.errors:
        print(f"FAILED: {len(rep.errors)} docs/layout ERROR(s) found!")
        return 1
    print("PASSED: 0 broken assets, 0 language leaks, 0 print-manual overflows!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
