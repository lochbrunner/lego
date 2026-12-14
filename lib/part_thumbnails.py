#!/usr/bin/env python3
"""Fetch and normalize official LEGO / Rebrickable catalog part thumbnails on pure white.

For every unique (part, rb_color) lot in `collection_bom.json` (cross-referenced with
`parts_catalog.json`), fetches the official catalog photo from:
  1. Rebrickable official LEGO element photo:  .../media/parts/elements/<element_id>.jpg
  2. Rebrickable official LDraw color render:  .../media/parts/ldraw/<rb_color>/<part>.png
  3. BrickLink catalog photo:                  https://img.bricklink.com/ItemImage/PN/<bl_color>/<part>.png

Saves crisp, square, pure-white-background 160x160 PNG thumbnails into
`<docs_dir>/img/parts/<part>_<rb_color>.png` and returns a manifest mapping
`"<part>:<rb_color>" -> "img/parts/<part>_<rb_color>.png"`.
"""

from __future__ import annotations

import concurrent.futures
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) FunctionalLegoManualBuilder/1.0"


def _fetch_bytes(url: str, timeout: float = 4.0) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = resp.read()
            return data if len(data) > 200 else None
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def _normalize_to_white_square(raw: bytes, size: int = 160) -> Image.Image:
    """Composite transparent/off-white background onto pure #FFFFFF, auto-trim, and pad to square."""
    im = Image.open(io.BytesIO(raw))
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        rgb = bg.convert("RGB")
    else:
        rgb = im.convert("RGB")

    # Auto-trim near-white borders so every part fills the thumbnail consistently
    white_bg = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, white_bg).convert("L")
    mask = diff.point(lambda v: 255 if v > 8 else 0)
    bbox = mask.getbbox()
    if bbox:
        rgb = rgb.crop(bbox)

    # Fit inside (size - 2*pad) square preserving aspect ratio
    pad = max(8, size // 14)
    inner = size - 2 * pad
    rgb.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (size, size), (255, 255, 255))
    ox = (size - rgb.width) // 2
    oy = (size - rgb.height) // 2
    out.paste(rgb, (ox, oy))
    return out


def _download_one(
    lot: dict[str, Any],
    cat_by_key: dict[str, Any],
    out_dir: Path,
    size: int = 160,
    force: bool = False,
) -> tuple[str, str | None, str]:
    part = str(lot["part"])
    rb_col = int(lot["rb_color"])
    ldraw_col = lot.get("ldraw_color")
    elem_id = str(lot.get("element_id") or "").strip()
    key = f"{part}:{rb_col}"
    fname = f"{part}_{rb_col}.png"
    out_path = out_dir / fname

    if out_path.exists() and not force and out_path.stat().st_size > 200:
        return key, f"img/parts/{fname}", "cached"

    # Look up BrickLink color ID from parts_catalog.json if available
    bl_col = None
    if ldraw_col is not None:
        meta = cat_by_key.get(f"{part}:{ldraw_col}")
        if meta:
            bl_col = meta.get("bl_color")
            if not elem_id and meta.get("element_id"):
                elem_id = str(meta["element_id"])
    if bl_col is None:
        for meta in cat_by_key.values():
            if meta.get("part") == part and meta.get("rb_color") == rb_col:
                bl_col = meta.get("bl_color")
                if not elem_id and meta.get("element_id"):
                    elem_id = str(meta["element_id"])
                break

    candidates: list[tuple[str, str]] = []
    if elem_id:
        candidates.append((f"https://cdn.rebrickable.com/media/parts/elements/{urllib.parse.quote(elem_id)}.jpg", "rb-element"))
    candidates.append((f"https://cdn.rebrickable.com/media/parts/ldraw/{rb_col}/{urllib.parse.quote(part)}.png", "rb-ldraw"))
    alt_ids = {"59443": "6538c", "6141": "4073", "3941": "92947", "4032a": "4032", "62821b": "62821"}
    if part in alt_ids:
        candidates.append((f"https://cdn.rebrickable.com/media/parts/ldraw/{rb_col}/{alt_ids[part]}.png", "rb-ldraw-alt"))
    # Strip trailing variant letter (e.g. 62821b -> 62821, 4032a -> 4032) as secondary Rebrickable fallback
    if len(part) > 3 and part[-1].isalpha() and part[:-1].isdigit():
        base_p = part[:-1]
        candidates.append((f"https://cdn.rebrickable.com/media/parts/ldraw/{rb_col}/{base_p}.png", "rb-ldraw-base"))
    if bl_col is not None:
        from lib.bom_validator import rebrickable_to_bricklink_part
        bl_part = rebrickable_to_bricklink_part(part)
        candidates.append((f"https://img.bricklink.com/ItemImage/PN/{bl_col}/{urllib.parse.quote(bl_part)}.png", "bricklink"))

    for url, src in candidates:
        raw = _fetch_bytes(url)
        if raw:
            try:
                img = _normalize_to_white_square(raw, size=size)
                img.save(out_path, format="PNG", optimize=True)
                return key, f"img/parts/{fname}", src
            except Exception:
                continue

    return key, None, "missing"


def ensure_part_thumbnails(
    docs_dir: Path,
    viewer_catalog_path: Path | None = None,
    *,
    size: int = 160,
    force: bool = False,
) -> dict[str, str]:
    """Download all official part thumbnails for a model's BOM and return `{part:rb_color -> rel_path}`."""
    bom_path = docs_dir / "data" / "collection_bom.json"
    bom = json.loads(bom_path.read_text(encoding="utf-8"))
    lots: list[dict[str, Any]] = bom["lots"]

    cat_by_key: dict[str, Any] = {}
    if viewer_catalog_path and viewer_catalog_path.exists():
        cat = json.loads(viewer_catalog_path.read_text(encoding="utf-8"))
        cat_by_key = cat.get("byKey", {})

    out_dir = docs_dir / "img" / "parts"
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, str] = {}
    stats: dict[str, int] = {}
    missing: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(_download_one, lot, cat_by_key, out_dir, size, force) for lot in lots]
        for fut in concurrent.futures.as_completed(futs):
            key, rel, src = fut.result()
            stats[src] = stats.get(src, 0) + 1
            if rel:
                manifest[key] = rel
            else:
                missing.append(key)

    print(f"Part thumbnails ({len(lots)} lots): {stats} | missing={len(missing)}")
    if missing:
        print("  Missing part thumbnails:", missing)
    return manifest


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    ensure_part_thumbnails(
        root / "docs" / "fendt_dieselross",
        root / "docs" / "viewer" / "parts_catalog.json",
    )
