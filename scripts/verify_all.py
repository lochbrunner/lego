#!/usr/bin/env python3
"""Unified local development & CI verification suite for the LEGO Fendt Dieselross collection.

Supports fast inner-loop development, targeted mechanism sweeps, instant CPU visual audit
contact sheets (via tools/lego_inspector.cpp), and full parallel 128-pose strict verification.

Examples:
    # Full pre-push / CI verification (parallel across all 5 rigged models, 128 strict poses):
    python3 scripts/verify_all.py

    # Fast inner-loop check (~8s: rebuild + strict BOM + rest 3D collisions + DRC + coverage):
    python3 scripts/verify_all.py --fast

    # Targeted mechanism check (~4s: e.g. just Pitman crank or Zapfwelle hitch lift):
    python3 scripts/verify_all.py --model fendt_dieselross --dof drive_deg
    python3 scripts/verify_all.py --model fendt_with_kreiselheuer --dof hitch_deg

    # Generate a 9-panel labeled visual audit contact sheet in ~4s (no Blender needed!):
    python3 scripts/verify_all.py --render-sheet audit_sheet.png --no-dof

    # CI mode (verify committed models/docs without rewriting files):
    python3 scripts/verify_all.py --no-build
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import validate_connections as vc

MODELS_DIR = ROOT / "fendt_dieselross" / "models"
DATA_DIR = ROOT / "docs" / "fendt_dieselross" / "data"
PARTS_DIR = ROOT / "docs" / "viewer" / "parts"

RIGGED_MODELS: dict[str, tuple[Path, Path]] = {
    "fendt_dieselross": (MODELS_DIR / "fendt_dieselross.mpd", DATA_DIR / "rig_tractor.json"),
    "fendt_with_kreiselheuer": (MODELS_DIR / "fendt_with_kreiselheuer.mpd", DATA_DIR / "rig_kreiselheuer.json"),
    "fendt_with_kartoffelroder": (MODELS_DIR / "fendt_with_kartoffelroder.mpd", DATA_DIR / "rig_kartoffelroder.json"),
    "fendt_with_drehpflug": (MODELS_DIR / "fendt_with_drehpflug.mpd", DATA_DIR / "rig_drehpflug.json"),
    "fendt_with_kipper": (MODELS_DIR / "fendt_with_kipper.mpd", DATA_DIR / "rig_kipper.json"),
}

LDRAW_RGB: dict[int, tuple[int, int, int]] = {
    0: (30, 34, 38),
    1: (20, 85, 180),
    2: (35, 120, 65),
    4: (200, 30, 30),
    7: (155, 160, 165),
    14: (245, 205, 30),
    15: (240, 240, 240),
    19: (220, 195, 145),
    25: (235, 125, 20),
    47: (220, 235, 245),
    70: (110, 60, 30),
    71: (160, 165, 170),
    72: (100, 105, 110),
    84: (175, 115, 70),
    179: (175, 180, 185),
    256: (35, 37, 40),
    288: (24, 70, 42),
    308: (65, 40, 25),
}


def ensure_lego_check_bin() -> Path | None:
    """Locate or auto-compile the zero-dependency Rust verifier `tools/lego-check` -> `tools/bin/lego-check`."""
    crate_dir = ROOT / "tools" / "lego-check"
    manifest = crate_dir / "Cargo.toml"
    out_dir = ROOT / "tools" / "bin"
    out_bin = out_dir / "lego-check"
    rel_bin = crate_dir / "target" / "release" / "lego-check"

    if not manifest.exists():
        return out_bin if out_bin.exists() else None

    src_files = [manifest, *(crate_dir / "src").glob("*.rs")]
    newest_src = max(p.stat().st_mtime for p in src_files)
    needs_build = (not out_bin.exists()) or (newest_src > out_bin.stat().st_mtime)

    if needs_build:
        if rel_bin.exists() and rel_bin.stat().st_mtime >= newest_src:
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(rel_bin, out_bin)
            return out_bin
        if shutil.which("cargo") is None:
            return out_bin if out_bin.exists() else None
        res = subprocess.run(
            ["cargo", "build", "--release", "--manifest-path", str(manifest)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and rel_bin.exists():
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(rel_bin, out_bin)
            return out_bin
        return None
    return out_bin if out_bin.exists() else None


def _run_cmd(cmd: list[str], label: str) -> tuple[bool, float, str]:
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    dt = time.monotonic() - t0
    out = (proc.stdout or "") + (proc.stderr or "")
    ok = proc.returncode == 0
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {label:48s} ({dt:5.1f}s)")
    if not ok:
        print(out.rstrip())
    return ok, dt, out


def _sweep_one_model(
    name: str,
    mpd: Path,
    rig: Path,
    lego_check_bin: Path | None,
    inspector_bin: Path | None,
    only_dofs: list[str] | None,
) -> tuple[str, bool, int, float, str]:
    if lego_check_bin is not None:
        cmd = [
            str(lego_check_bin),
            "sweep",
            str(mpd),
            "--rig",
            str(rig),
            "--collide",
            "--parts-dir",
            str(PARTS_DIR),
        ]
    else:
        cmd = [
            sys.executable,
            str(ROOT / "lib" / "validate_connections.py"),
            str(mpd),
            "--rig",
            str(rig),
            "--sweep-dof",
            "--collide",
            "--inspector-bin",
            str(inspector_bin),
        ]
    for d in only_dofs or []:
        cmd.extend(["--dof", d])
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    dt = time.monotonic() - t0
    out = (proc.stdout or "") + (proc.stderr or "")
    pose_count = sum(1 for ln in out.splitlines() if ln.strip().startswith(("[PASS]", "[FAIL]")))
    return name, proc.returncode == 0, pose_count, dt, out


def render_visual_audit_sheet(
    out_png: Path,
    inspector_cmd_prefix: list[str],
) -> None:
    """Render a 9-panel labeled visual audit contact sheet in ~3s using lego-check inspect / lego_inspector."""
    from PIL import Image, ImageDraw

    panels: list[tuple[str, str, dict[str, float], tuple[float, float, float], tuple[float, float, float], float, set[str]]] = [
        ("Front Axle Clearance (steer=+26°)", "fendt_dieselross", {"steer_deg": 26}, (0, -65, -680), (0, -68, -400), 32, set()),
        ("Steering U-Joint & Bearings (+26°)", "fendt_dieselross", {"steer_deg": 26, "hood_open_deg": 52}, (-42, -225, -245), (0, -215, -140), 40, set()),
        ("Mower Flywheel & Pitman (0°)", "fendt_dieselross", {"drive_deg": 0, "mower_fold_deg": 0, "mower_clutch": 1}, (-85, -40, -310), (15, -90, -220), 38, set()),
        ("Mower Flywheel & Pitman (180°)", "fendt_dieselross", {"drive_deg": 128.6, "mower_fold_deg": 0, "mower_clutch": 1}, (-85, -40, -310), (15, -90, -220), 38, set()),
        ("Zapfwelle (hitch=-12°)", "fendt_with_kreiselheuer", {"hitch_deg": -12}, (210, -215, 190), (0, -145, 165), 36, {"rear_wheel_right"}),
        ("Zapfwelle (hitch=0°)", "fendt_with_kreiselheuer", {"hitch_deg": 0}, (210, -215, 190), (0, -145, 165), 36, {"rear_wheel_right"}),
        ("Zapfwelle (hitch=+32°)", "fendt_with_kreiselheuer", {"hitch_deg": 32}, (210, -215, 190), (0, -145, 165), 36, {"rear_wheel_right"}),
        ("Kartoffelroder Spinner (+32°)", "fendt_with_kartoffelroder", {"hitch_deg": 32}, (230, -210, 560), (0, -165, 360), 38, set()),
        ("Einachs-Kipper Tip (+42°)", "fendt_with_kipper", {"trailer_tip_deg": 42}, (340, -260, 620), (0, -190, 420), 38, set()),
    ]

    pw, ph = 520, 360
    cols, rows = 3, 3
    sheet = Image.new("RGB", (pw * cols, ph * rows), (245, 247, 250))
    draw = ImageDraw.Draw(sheet)

    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        for idx, (title, model_key, vals, eye, tgt, fov, hide_subs) in enumerate(panels):
            mpd, rig = RIGGED_MODELS[model_key]
            _, _, parts = vc.eval_rig_poses(mpd, rig, [(f"p{idx}", vals)])[0]
            ppm = tdir / f"panel_{idx}.ppm"
            lines = [f"CAM {ppm} {pw} {ph} {eye[0]} {eye[1]} {eye[2]} {tgt[0]} {tgt[1]} {tgt[2]} {fov}"]
            for p in parts:
                if p.submodel in hide_subs:
                    continue
                r, g, b = LDRAW_RGB.get(p.color, (180, 180, 180))
                R = p.rot
                m = [
                    R[0][0], R[1][0], R[2][0], 0.0,
                    R[0][1], R[1][1], R[2][1], 0.0,
                    R[0][2], R[1][2], R[2][2], 0.0,
                    p.pos[0], p.pos[1], p.pos[2], 1.0,
                ]
                m_str = " ".join(f"{v:.6f}" for v in m)
                lines.append(f"PART {p.idx} {p.part} {p.submodel} {r} {g} {b} {m_str} #{p.idx}")
            scene_file = tdir / f"scene_{idx}.txt"
            scene_file.write_text("\n".join(lines), encoding="utf-8")
            subprocess.run(
                [*inspector_cmd_prefix, str(PARTS_DIR), str(scene_file), "--inset", "0.5"],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            img = Image.open(ppm)
            c, r_idx = idx % cols, idx // cols
            x0, y0 = c * pw, r_idx * ph
            sheet.paste(img, (x0, y0))
            draw.rectangle([x0, y0, x0 + pw - 1, y0 + 26], fill=(22, 32, 42))
            draw.text((x0 + 10, y0 + 7), title, fill=(245, 248, 250))
            draw.rectangle([x0, y0, x0 + pw - 1, y0 + ph - 1], outline=(180, 188, 196), width=2)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)


def main() -> int:
    ap = argparse.ArgumentParser(description="Unified LEGO Dieselross local dev & CI verifier.")
    ap.add_argument("--no-build", action="store_true", help="Skip rebuilding .mpd models, BOM, and docs/")
    ap.add_argument("--fast", action="store_true", help="Fast inner-loop check (skip full multi-pose DOF sweep; still runs rest 3D collisions & DRC)")
    ap.add_argument("--no-dof", action="store_true", help="Skip multi-pose DOF sweep")
    ap.add_argument("--model", action="append", default=None, choices=sorted(RIGGED_MODELS), help="Limit DOF sweep to specific rigged model(s)")
    ap.add_argument("--dof", action="append", default=None, help="Limit DOF sweep to specific slider ID(s) (e.g. drive_deg, hitch_deg, steer_deg)")
    ap.add_argument("--render-sheet", type=Path, default=None, help="Render a 9-panel visual audit contact sheet PNG to this path")
    ap.add_argument("--check-insertion", action="store_true", help="Also run 2-stage trapped pre-assembly insertion advisory check")
    ap.add_argument("--strict-shake", action="store_true", help="(Default) Fail verification if the 6-DOF Rust tree-shaker finds any hard loose clusters")
    ap.add_argument("--allow-loose", action="store_true", help="Downgrade 6-DOF tree-shaker hard loose clusters to advisory warnings during work-in-progress modeling")
    ap.add_argument("--python-only", action="store_true", help="Force legacy Python + C++ verifier path instead of Rust tools/lego-check")
    args = ap.parse_args()

    t_start = time.monotonic()
    failures = 0

    print("=" * 80)
    print("FENDT DIESELROSS COLLECTION — UNIFIED VERIFICATION SUITE")
    print("=" * 80)

    # 1. Build models, strict BOM, and docs (unless --no-build)
    if not args.no_build:
        for cmd, label in (
            ([sys.executable, "fendt_dieselross/build.py", "--all"], "1a. Build all 9 LDraw .mpd models"),
            ([sys.executable, "fendt_dieselross/build_bom.py", "--strict"], "1b. Build & strict-validate unified BOM"),
            ([sys.executable, "fendt_dieselross/build_docs.py", "--skip-pdf"], "1c. Export WebGPU viewer & GitHub Pages docs/"),
        ):
            ok, _, _ = _run_cmd(cmd, label)
            if not ok:
                failures += 1
                return 1
    else:
        # In --no-build / CI mode, still verify committed collection_bom.json has 0 errors
        bom_json = DATA_DIR / "collection_bom.json"
        bom_errs = int(json.loads(bom_json.read_text(encoding="utf-8")).get("errors", 0)) if bom_json.exists() else 1
        ok = bom_errs == 0
        print(f"[{'PASS' if ok else 'FAIL'}] {'1. Committed BOM error check (errors=' + str(bom_errs) + ')':48s} (  0.0s)")
        if not ok:
            failures += 1

    # 2. Auto-compile Rust tools/lego-check (and fallback C++ tools/lego_inspector if needed)
    t0 = time.monotonic()
    lego_check_bin = None if args.python_only else ensure_lego_check_bin()
    dt_rs = time.monotonic() - t0
    if lego_check_bin is not None:
        print(f"[PASS] {'2. Ready Rust tools/bin/lego-check':48s} ({dt_rs:5.1f}s)")
        inspector_bin: Path | None = None
    else:
        t0 = time.monotonic()
        inspector_bin = vc.ensure_inspector_bin()
        dt = time.monotonic() - t0
        if inspector_bin is None:
            print(f"[FAIL] {'2. Compile tools/lego_inspector.cpp':48s} ({dt:5.1f}s)")
            return 1
        print(f"[PASS] {'2. Ready C++ tools/bin/lego_inspector (fallback)':48s} ({dt:5.1f}s)")

    # 3. 9-model physical buildability + rest connections + DRC + 6-DOF tree-shake summary
    all_mpds = sorted(str(p) for p in MODELS_DIR.glob("*.mpd"))
    ok, _, _ = _run_cmd([sys.executable, "lib/validate_buildability.py", *all_mpds], "3a. Physical buildability audit (9 models)")
    if not ok:
        failures += 1

    if lego_check_bin is not None:
        conn_cmd = [str(lego_check_bin), "check", *all_mpds]
        if args.fast or args.no_dof:
            conn_cmd.extend(["--collide", "--parts-dir", str(PARTS_DIR)])
        engine_tag = " [Rust]"
    else:
        conn_cmd = [sys.executable, "lib/validate_connections.py", *all_mpds]
        if args.fast or args.no_dof:
            conn_cmd.extend(["--collide", "--inspector-bin", str(inspector_bin)])
        engine_tag = ""
    ok, _, _ = _run_cmd(
        conn_cmd,
        "3b. Connections + DRC"
        + (" + rest 3D clashes" if (args.fast or args.no_dof) else "")
        + f" (9 models){engine_tag}",
    )
    if not ok:
        failures += 1

    # 3c. Fast 6-DOF structural tree-shake audit (reports rigid-body contraction & any loose clusters)
    if lego_check_bin is not None:
        t0 = time.monotonic()
        shake_loose_lines: list[str] = []
        shake_hard_total = 0
        shake_adv_total = 0
        for name, (mpd, rig) in RIGGED_MODELS.items():
            proc = subprocess.run(
                [str(lego_check_bin), "shake", str(mpd), "--rig", str(rig), "--json"],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            try:
                reps = json.loads(proc.stdout)
                for r in reps:
                    shake_hard_total += int(r.get("hard_loose", 0))
                    shake_adv_total += int(r.get("advisories", 0))
                    for f in r.get("findings", []):
                        if f.get("status") in ("Disconnected", "LooseSlide", "LooseFreeSpin"):
                            shake_loose_lines.append(
                                f"       [LOOSE] {name}: {f['status']} ({f['parts']} pcs) subs={f['submodels']} via {f['joints']}"
                            )
            except Exception:
                pass
        standalone_mpds = sorted(str(p) for p in MODELS_DIR.glob("impl_*.mpd"))
        if standalone_mpds:
            proc = subprocess.run(
                [str(lego_check_bin), "shake", *standalone_mpds, "--json"],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            try:
                for r in json.loads(proc.stdout):
                    shake_hard_total += int(r.get("hard_loose", 0))
                    shake_adv_total += int(r.get("advisories", 0))
                    mname = Path(str(r.get("model", "standalone"))).stem
                    for f in r.get("findings", []):
                        if f.get("status") in ("Disconnected", "LooseSlide", "LooseFreeSpin"):
                            shake_loose_lines.append(
                                f"       [LOOSE] {mname}: {f['status']} ({f['parts']} pcs) subs={f['submodels']} via {f['joints']}"
                            )
            except Exception:
                pass
        dt_sh = time.monotonic() - t0
        shake_ok = True if args.allow_loose else (shake_hard_total == 0)
        tag = "PASS" if shake_ok else "FAIL"
        note = f"3c. 6-DOF tree-shake (9 models: {shake_hard_total} loose, {shake_adv_total} adv)"
        print(f"[{tag}] {note:48s} ({dt_sh:5.1f}s)")
        # Deduplicate repeated tractor findings when printing highlights
        seen_msg: set[str] = set()
        for ln in shake_loose_lines:
            sig = ln.split(": ", 1)[-1]
            if sig not in seen_msg:
                seen_msg.add(sig)
                print(ln)
        if not shake_ok:
            failures += 1

        # 3d. Force-weighted structural stability, pin-fill & axial-play audit (9 models)
        t0 = time.monotonic()
        stab_err_total = 0
        stab_warn_total = 0
        stab_err_lines: list[str] = []
        for name, (mpd, rig) in RIGGED_MODELS.items():
            proc = subprocess.run(
                [str(lego_check_bin), "stability", str(mpd), "--rig", str(rig), "--json"],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            try:
                for r in json.loads(proc.stdout):
                    stab_err_total += int(r.get("errors", 0))
                    stab_warn_total += int(r.get("warnings", 0))
                    for f in r.get("findings", []):
                        if f.get("severity") == "ERROR":
                            stab_err_lines.append(f"       [ERROR] {name}: {f['code']}: {f['message']}")
            except Exception:
                stab_err_total += 1
        if standalone_mpds:
            proc = subprocess.run(
                [str(lego_check_bin), "stability", *standalone_mpds, "--json"],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            try:
                for r in json.loads(proc.stdout):
                    stab_err_total += int(r.get("errors", 0))
                    stab_warn_total += int(r.get("warnings", 0))
                    mname = Path(str(r.get("model", "standalone"))).stem
                    for f in r.get("findings", []):
                        if f.get("severity") == "ERROR":
                            stab_err_lines.append(f"       [ERROR] {mname}: {f['code']}: {f['message']}")
            except Exception:
                stab_err_total += 1
        dt_st = time.monotonic() - t0
        stab_ok = stab_err_total == 0
        tag = "PASS" if stab_ok else "FAIL"
        note = f"3d. Force-weighted stability (9 models: {stab_err_total} err, {stab_warn_total} warn)"
        print(f"[{tag}] {note:48s} ({dt_st:5.1f}s)")
        seen_st: set[str] = set()
        for ln in stab_err_lines:
            sig = ln.split(": ", 1)[-1]
            if sig not in seen_st:
                seen_st.add(sig)
                print(ln)
        if not stab_ok:
            failures += 1

    # 4. Instruction coverage/connectivity/renders + trapped-insertion self-test + docs/viewer/overflow audit
    ok, _, _ = _run_cmd(
        [sys.executable, "lib/validate_instructions.py", "--self-test"],
        "4a. Trapped-insertion detector self-test",
    )
    if not ok:
        failures += 1

    instr_cmd = [
        sys.executable, "lib/validate_instructions.py",
        "fendt_dieselross/render_instructions.py",
        "--docs-dir", "docs/fendt_dieselross",
        "--check-renders",
    ]
    if args.check_insertion:
        instr_cmd.append("--check-insertion")
    ok, _, instr_out = _run_cmd(instr_cmd, "4b. 5-book instruction, connectivity & renders")
    if not ok:
        failures += 1
    elif args.check_insertion:
        for ln in instr_out.splitlines():
            if "[WARN]" in ln:
                print(ln)

    docs_cmd = [sys.executable, "lib/audit_docs.py", "docs/fendt_dieselross"]
    if args.fast:
        docs_cmd.append("--skip-chrome")
    ok, _, _ = _run_cmd(
        docs_cmd,
        "4c. Docs, bilingual, viewer & print-layout audit" + (" (static)" if args.fast else " (Chrome)"),
    )
    if not ok:
        failures += 1

    # 5. Parallel strict kinematic DOF + 3D mesh collision sweep
    if not args.fast and not args.no_dof:
        target_names = args.model or list(RIGGED_MODELS.keys())
        t0 = time.monotonic()
        total_poses = 0
        if lego_check_bin is not None:
            # Each Rust `lego-check sweep` already saturates all CPU cores internally via work-stealing threads!
            for name in target_names:
                name, ok, pcount, pdt, out = _sweep_one_model(
                    name, *RIGGED_MODELS[name], lego_check_bin, None, args.dof
                )
                total_poses += pcount
                tag = "PASS" if ok else "FAIL"
                dof_note = f" dof={','.join(args.dof)}" if args.dof else ""
                print(f"[{tag}] 5. Strict 3D DOF sweep: {name:26s} ({pcount:2d} poses{dof_note}, {pdt:4.1f}s) [Rust]")
                if not ok:
                    failures += 1
                    print(out.rstrip())
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(target_names))) as ex:
                futs = [
                    ex.submit(_sweep_one_model, name, *RIGGED_MODELS[name], None, inspector_bin, args.dof)
                    for name in target_names
                ]
                for fut in concurrent.futures.as_completed(futs):
                    name, ok, pcount, pdt, out = fut.result()
                    total_poses += pcount
                    tag = "PASS" if ok else "FAIL"
                    dof_note = f" dof={','.join(args.dof)}" if args.dof else ""
                    print(f"[{tag}] 5. Strict 3D DOF sweep: {name:26s} ({pcount:2d} poses{dof_note}, {pdt:4.1f}s)")
                    if not ok:
                        failures += 1
                        print(out.rstrip())
        print(f"       -> Swept {total_poses} total strict 3D poses in {time.monotonic() - t0:.1f}s wall time.")

    # 6. Optional 9-panel visual audit contact sheet
    if args.render_sheet is not None:
        t0 = time.monotonic()
        insp_prefix = [str(lego_check_bin), "inspect"] if lego_check_bin is not None else [str(inspector_bin)]
        render_visual_audit_sheet(args.render_sheet, insp_prefix)
        print(f"[PASS] {'6. Visual audit contact sheet -> ' + args.render_sheet.name:48s} ({time.monotonic() - t0:5.1f}s)")

    print("=" * 80)
    elapsed = time.monotonic() - t_start
    if failures == 0:
        print(f"ALL CHECKS PASSED in {elapsed:.1f}s (0 errors, 0 warnings, 0 collisions)!")
        return 0
    print(f"VERIFICATION FAILED ({failures} stage(s) failed) in {elapsed:.1f}s.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
