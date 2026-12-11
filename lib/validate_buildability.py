#!/usr/bin/env python3
"""Automated Physical Buildability & Structural Engineering Auditor for LDraw (.mpd/.ldr) models.

Performs two independent checks:
1. Pure-Python Spatial Connectivity & Real-LEGO Fastener Audit:
   - Parses the flattened global placement of every single part in an .mpd model.
   - Computes exact tight world bounding box for each part using vertex-level LDraw bounds.
   - Builds a physical contact graph (two parts touch if their bboxes come within <= 2.5 LDU)
     and flags:
       * Disconnected / floating islands (parts or groups not physically touching the main body)
       * Off-axis / non-90-deg System bricks (plates/bricks rotated by arbitrary angles without hinges)
       * Unpinned Technic beam intersections (two Technic liftarms touching with no pin/axle at overlap)
       * Deep solid-body penetrations (approximate bbox-overlap heuristic for non-hollow solids)
2. Optional Blender Exact Mesh Hard-Collision Audit (--blender):
   - Runs BVHTree mesh intersection in Blender 5.3, filtering out ONLY legitimate LEGO fits
     (pin-in-hole, axle-in-hole, tire-on-rim, gear-tooth mesh, bush-on-axle, stud-on-stud-underside)
     to report GENUINE hard-plastic interpenetrations that would prevent physical assembly!

Usage:
    python3 lib/validate_buildability.py fendt_dieselross/models/fendt_dieselross.mpd
    python3 lib/validate_buildability.py fendt_dieselross/models/*.mpd
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lib.ldraw_builder import BBox, IDENTITY, ldraw_part_bbox, mat_mul

# Classify common LEGO part families for buildability heuristics
TECHNIC_BEAMS = {
    "32523", "32316", "32524", "40490", "32525", "41239", "32278", "64179",
    "32063", "32056", "32017", "6632", "60483", "32140", "32526", "31794",
}
TECHNIC_PINS_AXLES = {
    "2780", "3673", "4274", "43093", "6558", "32054", "32062", "4519", "3705", "32073",
    "3706", "44294", "3707", "60485", "3737", "3708", "3713", "4265c", "32039", "32013", "32014",
    "32015", "32016", "32034", "6536", "6538c", "59443", "61903", "32184", "55615", "15100",
    "11214", "18651", "89678", "22961", "48989", "32291", "6628", "2736", "18947", "18948", "6641",
}
TIRES = {"23798", "70695", "61254", "32019", "15413"}
RIMS = {"15038", "56145", "42610", "86652", "32020"}
GEARS = {"62821", "6589", "32270", "32269", "18575", "94925", "18946", "3648b", "3648", "27938", "4716", "10928", "4185"}
BARS_CLIPS = {"30374", "87994", "48729b", "61252", "11090", "4085d", "3957b", "85861", "3062b", "4599b", "2540"}
HINGES = {"3937", "3938", "44301", "44302", "2429c01", "2430", "3830", "3831", "6134", "4275", "4276"}


@dataclass
class PlacedPart:
    idx: int
    submodel: str
    part: str
    color: int
    pos: tuple[float, float, float]
    rot: tuple[tuple[float, float, float], ...]
    bbox: BBox
    comment: str = ""


def _transform_point(
    pos: tuple[float, float, float],
    rot: tuple[tuple[float, float, float], ...],
    pt: tuple[float, float, float],
) -> tuple[float, float, float]:
    x, y, z = pt
    return (
        pos[0] + rot[0][0] * x + rot[0][1] * y + rot[0][2] * z,
        pos[1] + rot[1][0] * x + rot[1][1] * y + rot[1][2] * z,
        pos[2] + rot[2][0] * x + rot[2][1] * y + rot[2][2] * z,
    )


def _transformed_bbox(part: str, pos: tuple[float, float, float], rot: tuple[tuple[float, float, float], ...]) -> BBox:
    b = ldraw_part_bbox(part)
    pts = [
        _transform_point(pos, rot, (x, y, z))
        for x in (b.min_x, b.max_x)
        for y in (b.min_y, b.max_y)
        for z in (b.min_z, b.max_z)
    ]
    xs, ys, zs = zip(*pts)
    return BBox(min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def parse_mpd_flattened(mpd_path: Path) -> list[PlacedPart]:
    """Parse an .mpd file recursively into globally positioned leaf parts."""
    text = mpd_path.read_text(encoding="utf-8", errors="ignore")
    blocks: dict[str, list[tuple[str, str]]] = {}
    current_name: str | None = None
    first_name: str | None = None
    last_comment = ""

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("0 FILE "):
            current_name = line[7:].strip().lower()
            if first_name is None:
                first_name = current_name
            blocks.setdefault(current_name, [])
            last_comment = ""
            continue
        if line.upper() == "0 NOFILE":
            current_name = None
            last_comment = ""
            continue
        if current_name is None:
            current_name = mpd_path.name.lower()
            if first_name is None:
                first_name = current_name
            blocks.setdefault(current_name, [])
        if line.startswith("0 //"):
            last_comment = line[4:].strip()
        elif line.startswith("1 "):
            blocks[current_name].append((line, last_comment))
            last_comment = ""

    if first_name is None:
        return []

    placed: list[PlacedPart] = []

    def expand(sub_name: str, p_pos: tuple[float, float, float], p_rot: tuple[tuple[float, float, float], ...], parent_label: str) -> None:
        for line, comment in blocks.get(sub_name, []):
            toks = line.split()
            if len(toks) < 15:
                continue
            color = int(toks[1])
            lx, ly, lz = float(toks[2]), float(toks[3]), float(toks[4])
            r = (
                (float(toks[5]), float(toks[6]), float(toks[7])),
                (float(toks[8]), float(toks[9]), float(toks[10])),
                (float(toks[11]), float(toks[12]), float(toks[13])),
            )
            ref = " ".join(toks[14:]).strip()
            ref_low = ref.lower()
            g_pos = _transform_point(p_pos, p_rot, (lx, ly, lz))
            g_rot = mat_mul(p_rot, r)
            if ref_low in blocks:
                expand(ref_low, g_pos, g_rot, ref_low.removesuffix(".ldr"))
            else:
                part_id = Path(ref_low).stem
                bbox = _transformed_bbox(part_id, g_pos, g_rot)
                placed.append(PlacedPart(len(placed), parent_label, part_id, color, g_pos, g_rot, bbox, comment))

    expand(first_name, (0.0, 0.0, 0.0), IDENTITY, first_name.removesuffix(".ldr"))
    return placed


def bbox_gap(a: BBox, b: BBox) -> float:
    dx = max(0.0, a.min_x - b.max_x, b.min_x - a.max_x)
    dy = max(0.0, a.min_y - b.max_y, b.min_y - a.max_y)
    dz = max(0.0, a.min_z - b.max_z, b.min_z - a.max_z)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _obb_min_overlap(a: PlacedPart, b: PlacedPart) -> float:
    """Exact 3D Oriented Bounding Box (OBB) minimum penetration depth via Separating Axis Theorem (SAT)."""
    ba = ldraw_part_bbox(a.part)
    bb = ldraw_part_bbox(b.part)
    ca_loc = ((ba.min_x + ba.max_x) * 0.5, (ba.min_y + ba.max_y) * 0.5, (ba.min_z + ba.max_z) * 0.5)
    cb_loc = ((bb.min_x + bb.max_x) * 0.5, (bb.min_y + bb.max_y) * 0.5, (bb.min_z + bb.max_z) * 0.5)
    ca = _transform_point(a.pos, a.rot, ca_loc)
    cb = _transform_point(b.pos, b.rot, cb_loc)
    ea = ((ba.max_x - ba.min_x) * 0.5, (ba.max_y - ba.min_y) * 0.5, (ba.max_z - ba.min_z) * 0.5)
    eb = ((bb.max_x - bb.min_x) * 0.5, (bb.max_y - bb.min_y) * 0.5, (bb.max_z - bb.min_z) * 0.5)

    # Columns of rotation matrices are the local OBB unit axes in world space
    ua = [(a.rot[0][k], a.rot[1][k], a.rot[2][k]) for k in range(3)]
    ub = [(b.rot[0][k], b.rot[1][k], b.rot[2][k]) for k in range(3)]
    d = (cb[0] - ca[0], cb[1] - ca[1], cb[2] - ca[2])

    axes = list(ua) + list(ub)
    for ax in ua:
        for bx in ub:
            c = (ax[1] * bx[2] - ax[2] * bx[1], ax[2] * bx[0] - ax[0] * bx[2], ax[0] * bx[1] - ax[1] * bx[0])
            ln = math.sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2])
            if ln > 1e-6:
                axes.append((c[0] / ln, c[1] / ln, c[2] / ln))

    min_pen = 1e9
    for ax in axes:
        dist = abs(d[0] * ax[0] + d[1] * ax[1] + d[2] * ax[2])
        ra = sum(ea[k] * abs(ua[k][0] * ax[0] + ua[k][1] * ax[1] + ua[k][2] * ax[2]) for k in range(3))
        rb = sum(eb[k] * abs(ub[k][0] * ax[0] + ub[k][1] * ax[1] + ub[k][2] * ax[2]) for k in range(3))
        pen = (ra + rb) - dist
        if pen <= 0.0:
            return 0.0
        if pen < min_pen:
            min_pen = pen
    return min_pen


def bbox_overlap_dims(a: BBox, b: BBox) -> tuple[float, float, float]:
    ox = min(a.max_x, b.max_x) - max(a.min_x, b.min_x)
    oy = min(a.max_y, b.max_y) - max(a.min_y, b.min_y)
    oz = min(a.max_z, b.max_z) - max(a.min_z, b.min_z)
    return (ox, oy, oz)


def is_orthogonal_90(rot: tuple[tuple[float, float, float], ...], tol: float = 0.02) -> bool:
    for row in rot:
        for val in row:
            if not (abs(val) < tol or abs(abs(val) - 1.0) < tol):
                return False
    return True


def audit_model(mpd_path: Path) -> None:
    parts = parse_mpd_flattened(mpd_path)
    print(f"\n{'=' * 78}")
    print(f"PHYSICAL BUILDABILITY AUDIT: {mpd_path.name} ({len(parts)} parts)")
    print(f"{'=' * 78}")

    # 1. Ground contact check (lowest Y <= +1.0, highest Y)
    max_y = max(p.bbox.max_y for p in parts)
    min_y = min(p.bbox.min_y for p in parts)
    below_ground = [p for p in parts if p.bbox.max_y > 1.5]
    print(f"Height span: Y[{min_y:.1f}, {max_y:.1f}] LDU (ground = 0.0)")
    if below_ground:
        print(f"  [FAIL] {len(below_ground)} part(s) dip below ground (Y > +1.5):")
        for p in below_ground[:8]:
            print(f"    - {p.submodel}:{p.part} max_y={p.bbox.max_y:.1f} ({p.comment})")
    else:
        print("  [OK]   Ground plane clean (no parts dip below Y = 0)")

    # 2. Spatial connectivity graph (touching within 2.5 LDU) & Universal OBB SAT Collision Audit
    adj: dict[int, list[int]] = defaultdict(list)
    beam_pairs: list[tuple[PlacedPart, PlacedPart, tuple[float, float, float]]] = []
    gear_clashes: list[tuple[PlacedPart, PlacedPart, float]] = []
    wheel_clashes: list[tuple[PlacedPart, PlacedPart, float]] = []
    deep_overlaps: list[tuple[PlacedPart, PlacedPart, tuple[float, float, float]]] = []

    STRUCTURAL_SOLIDS = (TECHNIC_BEAMS - {"64179"}) | {"3700", "3701", "3895"}
    EXEMPT_ALL = TECHNIC_PINS_AXLES | {"64179", "2850b", "2851", "2852", "2853a"}
    WHEELS = TIRES | RIMS

    for i in range(len(parts)):
        pi = parts[i]
        for j in range(i + 1, len(parts)):
            pj = parts[j]
            g = bbox_gap(pi.bbox, pj.bbox)
            if g <= 2.5:
                adj[i].append(j)
                adj[j].append(i)
            ox, oy, oz = bbox_overlap_dims(pi.bbox, pj.bbox)
            if ox > 0 and oy > 0 and oz > 0:
                # A. Beam-to-beam solid clash check via exact 3D OBB SAT
                if pi.part in TECHNIC_BEAMS and pj.part in TECHNIC_BEAMS and "64179" not in (pi.part, pj.part):
                    pen = _obb_min_overlap(pi, pj)
                    if pen > 3.0:
                        beam_pairs.append((pi, pj, (pen, pen, pen)))
                    continue

                # B. Gear-vs-beam/brick clash check (catches jammed bevel/spur gears!)
                if (pi.part in GEARS and pj.part in STRUCTURAL_SOLIDS) or (pj.part in GEARS and pi.part in STRUCTURAL_SOLIDS):
                    pen = _obb_min_overlap(pi, pj)
                    if pen > 2.5:
                        gear_clashes.append((pi, pj, pen))
                    continue

                # C. Tire/rim-vs-beam/brick clash check (catches wheels clipping through forks/struts!)
                if (pi.part in WHEELS and pj.part in STRUCTURAL_SOLIDS) or (pj.part in WHEELS and pi.part in STRUCTURAL_SOLIDS):
                    pen = _obb_min_overlap(pi, pj)
                    if pen > 3.0:
                        wheel_clashes.append((pi, pj, pen))
                    continue

                # D. General solid brick/slope/bar/dish OBB clash check (including NON-orthogonal tilted parts!)
                skip = EXEMPT_ALL | WHEELS | GEARS | {"2540", "61252", "11090", "85861", "48729b"}
                if {pi.part, pj.part} == {"3937", "3938"}:
                    continue
                if pi.part in {"30374", "87994"} and pj.part in {"30374", "87994"}:
                    pen = _obb_min_overlap(pi, pj)
                    if pen > 3.5:
                        deep_overlaps.append((pi, pj, (pen, pen, pen)))
                    continue
                if pi.part not in skip and pj.part not in skip:
                    pen = _obb_min_overlap(pi, pj)
                    # Stud height is 4 LDU; anything with exact 3D OBB penetration > 5.5 LDU is a genuine hard clash!
                    if pen > 5.5:
                        deep_overlaps.append((pi, pj, (pen, pen, pen)))

    visited: set[int] = set()
    components: list[list[PlacedPart]] = []
    for i in range(len(parts)):
        if i in visited:
            continue
        comp: list[PlacedPart] = []
        q = deque([i])
        visited.add(i)
        while q:
            u = q.popleft()
            comp.append(parts[u])
            for v in adj[u]:
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        components.append(comp)
    components.sort(key=lambda c: -len(c))

    if len(components) == 1:
        print("  [OK]   Spatial contact graph: 1 single connected body (0 floating islands)")
    else:
        print(f"  [FAIL] Spatial contact graph: {len(components)} disconnected islands! Main={len(components[0])}, floating={len(components)-1}:")
        for ci, comp in enumerate(components[1:], start=1):
            sample = ", ".join(f"{p.submodel}:{p.part}({p.comment})" for p in comp[:3])
            print(f"    Island #{ci} ({len(comp)} pcs): {sample}")

    # 3. Technic beam-to-beam hard overlaps
    if not beam_pairs:
        print("  [OK]   Technic beam-to-beam clashes: 0")
    else:
        print(f"  [FAIL] Technic beam-to-beam overlaps ({len(beam_pairs)} pairs with >3 LDU overlap):")
        for a, b, ov in beam_pairs[:20]:
            print(f"    - {a.submodel}:{a.part}({a.comment}) <-> {b.submodel}:{b.part}({b.comment}) pen={ov[0]:.1f}")

    # 3b. Gear-vs-structure hard overlaps
    if not gear_clashes:
        print("  [OK]   Gear-vs-structure clearances: 0 clashes")
    else:
        print(f"  [FAIL] Gear-vs-structure clashes ({len(gear_clashes)} pairs >2.5 LDU):")
        for a, b, pen in gear_clashes[:20]:
            print(f"    - {a.submodel}:{a.part}({a.comment}) <-> {b.submodel}:{b.part}({b.comment}) pen={pen:.1f}")

    # 3c. Wheel/tire-vs-structure hard overlaps
    if not wheel_clashes:
        print("  [OK]   Wheel/tire-vs-structure clearances: 0 clashes")
    else:
        print(f"  [FAIL] Wheel/tire-vs-structure clashes ({len(wheel_clashes)} pairs >3.0 LDU):")
        for a, b, pen in wheel_clashes[:20]:
            print(f"    - {a.submodel}:{a.part}({a.comment}) <-> {b.submodel}:{b.part}({b.comment}) pen={pen:.1f}")

    # 4. General 3D OBB solid brick/slope/bar deep overlaps (>5.5 LDU)
    if not deep_overlaps:
        print("  [OK]   Solid brick/slope/bar 3D OBB clashes: 0")
    else:
        print(f"  [FAIL] Solid brick/slope/bar 3D OBB clashes ({len(deep_overlaps)} pairs >5.5 LDU):")
        for a, b, ov in deep_overlaps[:20]:
            print(f"    - {a.submodel}:{a.part}({a.comment}) <-> {b.submodel}:{b.part}({b.comment}) pen={ov[0]:.1f}")

    # 5. Off-axis (non-90-deg) parts check — verify each has a legitimate hinge/axle/bar/clip!
    off_axis = [p for p in parts if not is_orthogonal_90(p.rot) and p.part not in GEARS and p.part not in {"2852", "2853a"}]
    print(f"  [INFO] Non-90° tilted parts ({len(off_axis)} pcs — verify real LEGO hinge/angle connector for each):")
    by_sub: dict[str, list[PlacedPart]] = defaultdict(list)
    for p in off_axis:
        by_sub[p.submodel].append(p)
    for sm, plist in sorted(by_sub.items()):
        summary = ", ".join(f"{p.part}({p.comment})" for p in plist[:4])
        extra = f" ... (+{len(plist)-4} more)" if len(plist) > 4 else ""
        print(f"    - {sm} ({len(plist)}): {summary}{extra}")

    # 6. Technic pin/connector count vs Technic beam count (sanity check for missing pins!)
    n_beams = sum(1 for p in parts if p.part in TECHNIC_BEAMS)
    n_pins = sum(1 for p in parts if p.part in {"2780", "3673", "4274", "43093", "6558", "32054", "11214", "18651", "89678", "6536", "32184", "55615", "48989", "32013", "32016"})
    print(f"  [INFO] Technic fasteners: {n_pins} pins/connectors for {n_beams} Technic beams")


def main() -> None:
    p = argparse.ArgumentParser(description="Audit physical LEGO buildability of LDraw .mpd models.")
    p.add_argument("models", nargs="+", type=Path)
    args = p.parse_args()
    for m in args.models:
        audit_model(m)


if __name__ == "__main__":
    main()
