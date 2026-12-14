#!/usr/bin/env python3
"""Reusable LDraw-to-WebGPU part mesh compiler, color table exporter, and model catalog publisher.

Shared across every LEGO model folder in this repository:
  - Copies model `.mpd`/`.ldr` files into `docs/<slug>/models/` so the WebGPU viewer reads real LDraw files.
  - Compiles every referenced LDraw `.dat` part from ~/ldraw into compact binary meshes (`docs/viewer/parts/<part>.bin`,
    LMSH v1 format with crease-angle smooth normals, quantized Int16 positions, and Type-2 studio edge lines).
  - Exports the full LDraw PBR material & color table (`docs/viewer/colors.json`) from LDConfig.ldr + lib/colors.py.
  - Updates `docs/<slug>/data/webgpu_models.json` and merges all models into `docs/viewer/models_catalog.json`.

Usage (standalone CLI for any model folder):
    python3 lib/webgpu_exporter.py --slug fendt_dieselross fendt_dieselross/models/*.mpd
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import struct
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.colors import BY_LDRAW
from lib.ldraw_builder import LDRAW_DIR, resolve_ldraw_file
from lib.validate_buildability import parse_mpd_flattened

MAGIC_LMSH = 0x48534D4C  # "LMSH" little-endian
CREASE_COS = math.cos(math.radians(42.0))


@dataclass(frozen=True)
class WebGPUModelEntry:
    id: str
    title: str
    subtitle: str
    mpd_path: Path
    rig_rel: str = ""
    default_cam: tuple[float, float] = (-38.0, 22.0)


def _mat4_mul(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, ...]:
    """Multiply two row-major 4x4 affine matrices stored as 16-tuples."""
    return (
        a[0]*b[0] + a[1]*b[4] + a[2]*b[8]  + a[3]*b[12],
        a[0]*b[1] + a[1]*b[5] + a[2]*b[9]  + a[3]*b[13],
        a[0]*b[2] + a[1]*b[6] + a[2]*b[10] + a[3]*b[14],
        a[0]*b[3] + a[1]*b[7] + a[2]*b[11] + a[3]*b[15],

        a[4]*b[0] + a[5]*b[4] + a[6]*b[8]  + a[7]*b[12],
        a[4]*b[1] + a[5]*b[5] + a[6]*b[9]  + a[7]*b[13],
        a[4]*b[2] + a[5]*b[6] + a[6]*b[10] + a[7]*b[14],
        a[4]*b[3] + a[5]*b[7] + a[6]*b[11] + a[7]*b[15],

        a[8]*b[0] + a[9]*b[4] + a[10]*b[8]  + a[11]*b[12],
        a[8]*b[1] + a[9]*b[5] + a[10]*b[9]  + a[11]*b[13],
        a[8]*b[2] + a[9]*b[6] + a[10]*b[10] + a[11]*b[14],
        a[8]*b[3] + a[9]*b[7] + a[10]*b[11] + a[11]*b[15],

        0.0, 0.0, 0.0, 1.0,
    )


def _mat3_det(m: tuple[float, ...]) -> float:
    return (
        m[0] * (m[5] * m[10] - m[6] * m[9])
        - m[1] * (m[4] * m[10] - m[6] * m[8])
        + m[2] * (m[4] * m[9] - m[5] * m[8])
    )


def _xf(m: tuple[float, ...], x: float, y: float, z: float) -> tuple[float, float, float]:
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


IDENTITY_M4: tuple[float, ...] = (
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
)


def _collect_part_geometry(
    fname: str,
    mat: tuple[float, ...],
    inherited_color: int,
    invert_winding: bool,
    tris_out: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], int]],
    edges_out: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    depth: int = 0,
) -> None:
    if depth > 14:
        return
    path = resolve_ldraw_file(fname)
    if path is None:
        return

    local_ccw = True
    invert_next = False
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = raw.strip()
        if not s:
            continue
        toks = s.split()
        code = toks[0]
        if code == "0":
            if len(toks) >= 2 and toks[1].upper() == "BFC":
                upper = [t.upper() for t in toks[2:]]
                if "INVERTNEXT" in upper:
                    invert_next = True
                if "CW" in upper:
                    local_ccw = False
                elif "CCW" in upper:
                    local_ccw = True
            continue

        if code == "1" and len(toks) >= 15:
            c = int(toks[1]) if toks[1].lstrip("-").isdigit() else 16
            eff_color = inherited_color if c == 16 else c
            x, y, z = float(toks[2]), float(toks[3]), float(toks[4])
            a, b, cc, d, e, f, g, h, ii = (float(toks[k]) for k in range(5, 14))
            sub_m = (a, b, cc, x, d, e, f, y, g, h, ii, z, 0.0, 0.0, 0.0, 1.0)
            det_neg = _mat3_det(sub_m) < 0.0
            child_inv = invert_winding ^ invert_next ^ det_neg
            invert_next = False
            sub_name = " ".join(toks[14:])
            _collect_part_geometry(
                sub_name,
                _mat4_mul(mat, sub_m),
                eff_color,
                child_inv,
                tris_out,
                edges_out,
                depth + 1,
            )
            continue

        invert_next = False
        if code == "2" and len(toks) >= 8:
            p0 = _xf(mat, float(toks[2]), float(toks[3]), float(toks[4]))
            p1 = _xf(mat, float(toks[5]), float(toks[6]), float(toks[7]))
            edges_out.append((p0, p1))
        elif code == "3" and len(toks) >= 11:
            c = int(toks[1]) if toks[1].lstrip("-").isdigit() else 16
            eff_color = inherited_color if c == 16 else c
            p0 = _xf(mat, float(toks[2]), float(toks[3]), float(toks[4]))
            p1 = _xf(mat, float(toks[5]), float(toks[6]), float(toks[7]))
            p2 = _xf(mat, float(toks[8]), float(toks[9]), float(toks[10]))
            flip = invert_winding ^ (not local_ccw)
            tris_out.append((p0, p2, p1, eff_color) if flip else (p0, p1, p2, eff_color))
        elif code == "4" and len(toks) >= 14:
            c = int(toks[1]) if toks[1].lstrip("-").isdigit() else 16
            eff_color = inherited_color if c == 16 else c
            p0 = _xf(mat, float(toks[2]), float(toks[3]), float(toks[4]))
            p1 = _xf(mat, float(toks[5]), float(toks[6]), float(toks[7]))
            p2 = _xf(mat, float(toks[8]), float(toks[9]), float(toks[10]))
            p3 = _xf(mat, float(toks[11]), float(toks[12]), float(toks[13]))
            flip = invert_winding ^ (not local_ccw)
            if flip:
                tris_out.append((p0, p2, p1, eff_color))
                tris_out.append((p0, p3, p2, eff_color))
            else:
                tris_out.append((p0, p1, p2, eff_color))
                tris_out.append((p0, p2, p3, eff_color))


def _face_normal(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
) -> tuple[float, float, float] | None:
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    if mag < 1e-6:
        return None
    inv = 1.0 / mag
    return (nx * inv, ny * inv, nz * inv)


def compile_part_to_lmsh(part_id: str, out_path: Path) -> tuple[int, int, int]:
    """Compile a single LDraw part `.dat` into compact quantized LMSH v1 binary format."""
    raw_tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], int]] = []
    raw_edges: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    _collect_part_geometry(f"{part_id}.dat", IDENTITY_M4, 16, False, raw_tris, raw_edges)

    # Filter degenerate triangles and compute face normals
    valid_tris: list[
        tuple[
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[float, float, float],
            int,
        ]
    ] = []
    min_x = min_y = min_z = 1e9
    max_x = max_y = max_z = -1e9
    palette: list[int] = []
    palette_map: dict[int, int] = {16: 0}

    for p0, p1, p2, col in raw_tris:
        fn = _face_normal(p0, p1, p2)
        if fn is None:
            continue
        if col not in palette_map:
            palette.append(col)
            palette_map[col] = len(palette)
        cidx = palette_map[col]
        valid_tris.append((p0, p1, p2, fn, cidx))
        for p in (p0, p1, p2):
            if p[0] < min_x: min_x = p[0]
            if p[1] < min_y: min_y = p[1]
            if p[2] < min_z: min_z = p[2]
            if p[0] > max_x: max_x = p[0]
            if p[1] > max_y: max_y = p[1]
            if p[2] > max_z: max_z = p[2]

    for e0, e1 in raw_edges:
        for p in (e0, e1):
            if p[0] < min_x: min_x = p[0]
            if p[1] < min_y: min_y = p[1]
            if p[2] < min_z: min_z = p[2]
            if p[0] > max_x: max_x = p[0]
            if p[1] > max_y: max_y = p[1]
            if p[2] > max_z: max_z = p[2]

    if not valid_tris:
        min_x = min_y = min_z = -10.0
        max_x = max_y = max_z = 10.0

    # Crease-angle smooth vertex normals & deduplication
    # Key: welded spatial position (0.02 LDU grid) -> list of face normals incident at that position
    pos_faces: dict[tuple[int, int, int], list[tuple[float, float, float]]] = defaultdict(list)

    def weld_key(p: tuple[float, float, float]) -> tuple[int, int, int]:
        return (int(round(p[0] * 50.0)), int(round(p[1] * 50.0)), int(round(p[2] * 50.0)))

    for p0, p1, p2, fn, _ in valid_tris:
        pos_faces[weld_key(p0)].append(fn)
        pos_faces[weld_key(p1)].append(fn)
        pos_faces[weld_key(p2)].append(fn)

    sx = max(max_x - min_x, 1e-4)
    sy = max(max_y - min_y, 1e-4)
    sz = max(max_z - min_z, 1e-4)
    inv_sx, inv_sy, inv_sz = 65535.0 / sx, 65535.0 / sy, 65535.0 / sz

    def qpos(p: tuple[float, float, float]) -> tuple[int, int, int]:
        qx = max(0, min(65535, int(round((p[0] - min_x) * inv_sx))))
        qy = max(0, min(65535, int(round((p[1] - min_y) * inv_sy))))
        qz = max(0, min(65535, int(round((p[2] - min_z) * inv_sz))))
        return (qx, qy, qz)

    def smooth_qnorm(p: tuple[float, float, float], fn: tuple[float, float, float]) -> tuple[int, int, int]:
        ax, ay, az = fn
        fx, fy, fz = fn
        for on in pos_faces[weld_key(p)]:
            dot = fx * on[0] + fy * on[1] + fz * on[2]
            if dot >= CREASE_COS:
                ax += on[0]
                ay += on[1]
                az += on[2]
        mag = math.sqrt(ax * ax + ay * ay + az * az)
        if mag > 1e-6:
            inv = 127.0 / mag
            return (
                max(-127, min(127, int(round(ax * inv)))),
                max(-127, min(127, int(round(ay * inv)))),
                max(-127, min(127, int(round(az * inv)))),
            )
        return (
            max(-127, min(127, int(round(fx * 127.0)))),
            max(-127, min(127, int(round(fy * 127.0)))),
            max(-127, min(127, int(round(fz * 127.0)))),
        )

    vert_map: dict[tuple[int, int, int, int, int, int, int], int] = {}
    vertices: list[tuple[int, int, int, int, int, int, int]] = []
    indices: list[int] = []

    for p0, p1, p2, fn, cidx in valid_tris:
        for p in (p0, p1, p2):
            qp = qpos(p)
            qn = smooth_qnorm(p, fn)
            vkey = (qp[0], qp[1], qp[2], qn[0], qn[1], qn[2], cidx)
            vid = vert_map.get(vkey)
            if vid is None:
                vid = len(vertices)
                vert_map[vkey] = vid
                vertices.append(vkey)
            indices.append(vid)

    # Deduplicate quantized edge segments
    seen_edges: set[tuple[int, int, int, int, int, int]] = set()
    qedges: list[tuple[int, int, int, int, int, int]] = []
    for e0, e1 in raw_edges:
        a = qpos(e0)
        b = qpos(e1)
        if a == b:
            continue
        ek = (a[0], a[1], a[2], b[0], b[1], b[2]) if a < b else (b[0], b[1], b[2], a[0], a[1], a[2])
        if ek not in seen_edges:
            seen_edges.add(ek)
            qedges.append(ek)

    use_u32 = len(vertices) > 65535
    flags = 1 if use_u32 else 0

    buf = bytearray()
    buf += struct.pack(
        "<6I6f",
        MAGIC_LMSH,
        flags,
        len(vertices),
        len(indices),
        len(qedges),
        len(palette),
        min_x,
        min_y,
        min_z,
        max_x,
        max_y,
        max_z,
    )
    for col in palette:
        buf += struct.pack("<i", col)
    for qx, qy, qz, nx, ny, nz, cidx in vertices:
        buf += struct.pack("<3H3bB2x", qx, qy, qz, nx, ny, nz, cidx)
    if use_u32:
        buf += struct.pack(f"<{len(indices)}I", *indices)
    else:
        buf += struct.pack(f"<{len(indices)}H", *indices)
        if len(indices) % 2 == 1:
            buf += b"\x00\x00"
    for ax, ay, az, bx, by, bz in qedges:
        buf += struct.pack("<6H", ax, ay, az, bx, by, bz)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(buf)
    return len(valid_tris), len(qedges), len(buf)


def export_ldraw_colors(out_json: Path) -> None:
    """Export full LDraw color & PBR material table from LDConfig.ldr + lib/colors.py."""
    colors: dict[str, dict[str, object]] = {}
    ldconfig = LDRAW_DIR / "LDConfig.ldr"
    pat = re.compile(
        r"^0\s+!COLOUR\s+(\S+)\s+CODE\s+(\d+)\s+VALUE\s+#([0-9A-Fa-f]{6})\s+EDGE\s+#([0-9A-Fa-f]{6})(.*)$"
    )
    if ldconfig.exists():
        for line in ldconfig.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = pat.match(line.strip())
            if not m:
                continue
            name, code_s, val_hex, edge_hex, rest = m.groups()
            code = int(code_s)
            rest_u = rest.upper()
            alpha = 1.0
            am = re.search(r"ALPHA\s+(\d+)", rest_u)
            if am:
                alpha = round(int(am.group(1)) / 255.0, 3)

            if "RUBBER" in rest_u or code in (256, 273, 324, 375, 406, 449, 490, 496, 504, 511):
                roughness, metallic, mat_type = 0.84, 0.0, "rubber"
            elif "CHROME" in rest_u:
                roughness, metallic, mat_type = 0.08, 0.96, "metal"
            elif "METAL" in rest_u or "PEARL" in rest_u or code in (179, 80, 148, 297, 383):
                roughness, metallic, mat_type = 0.28, 0.82, "metal"
            elif alpha < 0.99:
                roughness, metallic, mat_type = 0.08, 0.02, "trans"
                alpha = min(alpha, 0.52)
            else:
                roughness, metallic, mat_type = 0.18, 0.02, "plastic"

            colors[str(code)] = {
                "name": name.replace("_", " "),
                "hex": f"#{val_hex.upper()}",
                "edge": f"#{edge_hex.upper()}",
                "alpha": alpha,
                "roughness": roughness,
                "metallic": metallic,
                "material": mat_type,
            }

    # Ensure every curated color in lib/colors.py (especially RUBBER_BLACK=256!) is guaranteed present
    for code, info in BY_LDRAW.items():
        key = str(code)
        if key not in colors:
            is_rubber = code == 256
            colors[key] = {
                "name": info.name,
                "hex": f"#{info.hex_rgb.upper()}",
                "edge": "#333333" if info.hex_rgb.upper() != "1B2A34" else "#595959",
                "alpha": 0.48 if info.name.startswith("Trans-") else 1.0,
                "roughness": 0.84 if is_rubber else (0.08 if info.name.startswith("Trans-") else 0.18),
                "metallic": 0.82 if "Silver" in info.name else 0.02,
                "material": "rubber" if is_rubber else ("trans" if info.name.startswith("Trans-") else "plastic"),
            }
        elif code == 256:
            colors[key]["roughness"] = 0.86
            colors[key]["metallic"] = 0.0
            colors[key]["material"] = "rubber"
            colors[key]["hex"] = "#1E2226"
            colors[key]["edge"] = "#3A3F45"

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(colors, indent=None, separators=(",", ":")), encoding="utf-8")


def rebuild_models_catalog(docs_root: Path) -> None:
    """Merge every `docs/<slug>/data/webgpu_models.json` into `docs/viewer/models_catalog.json`."""
    viewer_dir = docs_root / "viewer"
    viewer_dir.mkdir(parents=True, exist_ok=True)
    groups = []
    for p in sorted(docs_root.glob("*/data/webgpu_models.json")):
        groups.append(json.loads(p.read_text(encoding="utf-8")))
    (viewer_dir / "models_catalog.json").write_text(
        json.dumps({"collections": groups}, indent=2),
        encoding="utf-8",
    )


def export_parts_catalog(docs_root: Path) -> None:
    """Export official Rebrickable/BrickLink catalog metadata (name, element ID, color IDs, availability)
    for every (ldraw_part, ldraw_color) pair across all published WebGPU models into docs/viewer/parts_catalog.json."""
    import sqlite3
    from collections import Counter
    from lib.bom_validator import parse_ldraw_bom, rebrickable_to_bricklink_part, validate_bom

    db_path = ROOT / "data" / "rebrickable" / "catalog.sqlite"
    viewer_dir = docs_root / "viewer"
    viewer_dir.mkdir(parents=True, exist_ok=True)
    out_json = viewer_dir / "parts_catalog.json"

    counts: Counter[tuple[str, int]] = Counter()
    for mpd in sorted(docs_root.glob("*/models/*.mpd")):
        counts.update(parse_ldraw_bom(mpd))

    by_key: dict[str, dict[str, object]] = {}
    by_part: dict[str, dict[str, object]] = {}

    if db_path.exists() and counts:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            lots = validate_bom(counts, conn)
        finally:
            conn.close()
        for lot in lots:
            key = f"{lot.ldraw_part}:{lot.ldraw_color}"
            bl_part = rebrickable_to_bricklink_part(lot.rebrickable_part)
            entry: dict[str, object] = {
                "part": lot.rebrickable_part,
                "bl_part": bl_part,
                "ldraw": lot.ldraw_part,
                "name": lot.part_name,
                "color": lot.color_label,
                "rb_color": lot.rb_color,
                "bl_color": lot.bl_color,
                "element_id": lot.element_id or "",
                "set_count": lot.set_count,
                "max_year": lot.max_year,
            }
            by_key[key] = entry
            if lot.ldraw_part not in by_part:
                by_part[lot.ldraw_part] = {
                    "part": lot.rebrickable_part,
                    "bl_part": bl_part,
                    "name": lot.part_name,
                }
        # Mirror complete 61903 U-joint catalog metadata onto articulated subparts (62520 yokes & 62519 spider)
        for sub_part in ("62520", "62519"):
            if "61903" in by_part and sub_part not in by_part:
                by_part[sub_part] = dict(by_part["61903"])
            for k, v in list(by_key.items()):
                if k.startswith("61903:"):
                    sub_key = f"{sub_part}:{k.split(':', 1)[1]}"
                    by_key.setdefault(sub_key, dict(v))

    out_json.write_text(
        json.dumps({"byKey": by_key, "byPart": by_part}, indent=None, separators=(",", ":")),
        encoding="utf-8",
    )


def export_webgpu_collection(
    *,
    slug: str,
    collection_title: str,
    models: tuple[WebGPUModelEntry, ...] | list[WebGPUModelEntry],
    docs_root: Path,
    force_recompile_parts: bool = False,
) -> dict[str, object]:
    """Copy .mpd files to docs/<slug>/models/, compile needed LDraw .dat parts to docs/viewer/parts/,
    and update docs/viewer/colors.json, parts_catalog.json, + docs/viewer/models_catalog.json."""
    viewer_dir = docs_root / "viewer"
    parts_dir = viewer_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    model_docs = docs_root / slug
    mpd_dest_dir = model_docs / "models"
    mpd_dest_dir.mkdir(parents=True, exist_ok=True)

    unique_parts: set[str] = set()
    catalog_entries = []
    for entry in models:
        dest_mpd = mpd_dest_dir / entry.mpd_path.name
        shutil.copy2(entry.mpd_path, dest_mpd)
        placed = parse_mpd_flattened(entry.mpd_path)
        n_yokes = 0
        n_spiders = 0
        for p in placed:
            pid = p.part.lower()
            unique_parts.add(pid)
            if pid == "62520":
                n_yokes += 1
            elif pid == "62519":
                n_spiders += 1
        real_pieces = len(placed) - 2 * min(n_spiders, n_yokes // 2)
        catalog_entries.append(
            {
                "id": entry.id,
                "slug": slug,
                "title": entry.title,
                "subtitle": entry.subtitle,
                "pieces": real_pieces,
                "mpd": f"../{slug}/models/{entry.mpd_path.name}",
                "rig": f"../{slug}/{entry.rig_rel}" if entry.rig_rel else "",
                "default_cam": list(entry.default_cam),
            }
        )

    compiled = 0
    reused = 0
    total_bytes = 0
    total_tris = 0
    for part_id in sorted(unique_parts):
        out_bin = parts_dir / f"{part_id}.bin"
        if out_bin.exists() and not force_recompile_parts:
            reused += 1
            total_bytes += out_bin.stat().st_size
            continue
        tris, _edges, nbytes = compile_part_to_lmsh(part_id, out_bin)
        compiled += 1
        total_tris += tris
        total_bytes += nbytes

    export_ldraw_colors(viewer_dir / "colors.json")

    data_dir = model_docs / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    col_payload = {
        "slug": slug,
        "title": collection_title,
        "models": catalog_entries,
    }
    (data_dir / "webgpu_models.json").write_text(json.dumps(col_payload, indent=2), encoding="utf-8")
    rebuild_models_catalog(docs_root)
    export_parts_catalog(docs_root)

    print(
        f"WebGPU Export [{slug}]: {len(models)} .mpd files copied | "
        f"{len(unique_parts)} unique LDraw parts ({compiled} compiled, {reused} reused, "
        f"{total_bytes / (1024 * 1024):.2f} MB total in docs/viewer/parts/)"
    )
    return col_payload


def main() -> None:
    ap = argparse.ArgumentParser(description="Export LDraw .mpd models & binary part meshes for the WebGPU viewer.")
    ap.add_argument("--slug", required=True, help="Model collection folder slug (e.g. fendt_dieselross)")
    ap.add_argument("--title", default="", help="Display title for collection")
    ap.add_argument("--force", action="store_true", help="Recompile existing .bin part meshes")
    ap.add_argument("mpds", nargs="+", type=Path, help="One or more .mpd/.ldr files to publish")
    args = ap.parse_args()

    entries = [
        WebGPUModelEntry(
            id=p.stem,
            title=p.stem.replace("_", " ").title(),
            subtitle="",
            mpd_path=p,
        )
        for p in args.mpds
    ]
    export_webgpu_collection(
        slug=args.slug,
        collection_title=args.title or args.slug.replace("_", " ").title(),
        models=entries,
        docs_root=ROOT / "docs",
        force_recompile_parts=args.force,
    )


if __name__ == "__main__":
    main()
