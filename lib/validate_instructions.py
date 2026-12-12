#!/usr/bin/env python3
"""Model-agnostic LEGO Building Instruction Plausibility, Coverage & Render Verifier.

Audits any model's instruction book definition module (exposing `BOOKS` or `build_books()`
returning `BookSpec` objects from `lib/instruction_renderer.py`) across 6 independent checks:

  1. Exact 100% Part Partition Coverage (zero missing, zero duplicate, zero dangling subassemblies)
  2. Step-by-Step & Inline-Substep Physical Connectivity (1 connected component via real LEGO joints;
     zero floating parts at any step or cumulative Baugruppe substep)
  3. 2-Stage Axis-Constrained Trapped Pre-Assembly Insertion Audit (--check-insertion / --strict-insertion)
     using fast AABB screening + triangle-exact 3D mesh verification via tools/lego_inspector
  4. Step Granularity & Hygiene (forbids trivial 1-piece steps without combines; flags overly dense flat steps)
  5. Bilingual Localization, Size-Badge (L / studs / teeth) & Glossary Completeness
  6. Rendered Step PNG, Thumbnail & Pure-White Framing / Clipping Verification (--docs-dir --check-renders)

Usage:
    python3 lib/validate_instructions.py fendt_dieselross/render_instructions.py --docs-dir docs/fendt_dieselross --check-renders
    python3 lib/validate_instructions.py fendt_dieselross/render_instructions.py --check-insertion
    python3 lib/validate_instructions.py --self-test
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import validate_connections as vc
from lib.ldraw_builder import ldraw_part_bbox
from lib.part_names_de import PART_NAME_DE, PART_SIZE_BADGE

# Part families that MUST carry a human-readable length/stud/tooth size badge in per-step parts boxes
DIMENSIONED_PARTS_REQUIRING_BADGE = (
    set(vc.AXLE_SEGMENTS.keys()) - {"2736", "3749", "43093"}
) | {
    "87994", "30374", "3957a", "3957b", "48729b",
    "6558", "32556", "18654", "59443", "62462", "18947", "61903",
    "60483", "32523", "6632", "32316", "32017", "32524", "40490",
    "32525", "41239", "32278", "32140", "32526", "64179", "31794",
    "6589", "32270", "94925", "18946", "18575", "32269", "3648b", "62821b",
    "3700", "3701", "3895", "3010", "3009", "3008",
    "3623", "3710", "3666", "3460", "4477", "60479",
    "3021", "3020", "3709", "3795", "3034", "3032",
    "63864", "2431", "6636", "4162", "41747", "41748",
}

FLEXIBLE_UJOINT_PARTS = {"61903", "62519", "62520"}
LOOSE_CARGO_TAGS = ("firewood log", "loose cargo", "gravity cargo")


@dataclass
class InstructionFinding:
    severity: str  # "ERROR", "WARN", "INFO"
    code: str
    book_id: str
    step_id: str
    message: str


@dataclass
class InstructionAuditReport:
    books_checked: int = 0
    steps_checked: int = 0
    substeps_checked: int = 0
    renders_checked: int = 0
    findings: list[InstructionFinding] = field(default_factory=list)

    @property
    def errors(self) -> list[InstructionFinding]:
        return [f for f in self.findings if f.severity == "ERROR"]

    @property
    def warnings(self) -> list[InstructionFinding]:
        return [f for f in self.findings if f.severity == "WARN"]

    @property
    def infos(self) -> list[InstructionFinding]:
        return [f for f in self.findings if f.severity == "INFO"]


def _count_components(
    node_ids: set[int],
    adj: dict[int, set[int]],
    ignore_ids: set[int],
) -> list[list[int]]:
    active = node_ids - ignore_ids
    seen: set[int] = set()
    comps: list[list[int]] = []
    for start in sorted(active):
        if start in seen:
            continue
        stack = [start]
        comp: list[int] = []
        seen.add(start)
        while stack:
            u = stack.pop()
            comp.append(u)
            for v in adj.get(u, ()):
                if v in active and v not in seen:
                    seen.add(v)
                    stack.append(v)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


def _gen_so3_24() -> list[tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]]:
    """All 24 proper 3D cube rotations (det = +1) for exact chirality / congruence checking."""
    mats = []
    axes = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    for r0 in axes:
        for r1 in axes:
            if r0[0] * r1[0] + r0[1] * r1[1] + r0[2] * r1[2] != 0:
                continue
            r2 = (
                r0[1] * r1[2] - r0[2] * r1[1],
                r0[2] * r1[0] - r0[0] * r1[2],
                r0[0] * r1[1] - r0[1] * r1[0],
            )
            mats.append((r0, r1, r2))
    return mats


_SO3_24 = _gen_so3_24()


def _cam_angle_deg(cam1: tuple[float, float], cam2: tuple[float, float]) -> float:
    """Exact 3D angular separation (degrees) between two (az, el) camera directions."""
    az1, el1 = math.radians(cam1[0]), math.radians(cam1[1])
    az2, el2 = math.radians(cam2[0]), math.radians(cam2[1])
    v1 = (math.cos(el1) * math.sin(az1), math.sin(el1), math.cos(el1) * math.cos(az1))
    v2 = (math.cos(el2) * math.sin(az2), math.sin(el2), math.cos(el2) * math.cos(az2))
    dot = max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]))
    return math.degrees(math.acos(dot))


def _part_feature_offset_world(p: vc.PlacedPart) -> vc.Vec3:
    """Intrinsic orientation-breaking feature vector (in world LDU) for asymmetric parts (pins/studs/holes/clips)."""
    pts: list[vc.Vec3] = []
    studs, holes = vc.get_part_ports(p.part)
    for st in studs:
        pts.append((st.pos[0] + 6.0 * st.up[0], st.pos[1] + 6.0 * st.up[1], st.pos[2] + 6.0 * st.up[2]))
    for h in holes:
        pts.append(((h.p0[0] + h.p1[0]) * 0.5, (h.p0[1] + h.p1[1]) * 0.5, (h.p0[2] + h.p1[2]) * 0.5))
    for seg in vc.PIN_SEGMENTS.get(p.part, ()):
        pts.append(seg[0])
    if p.part in vc.AXLE_SEGMENTS:
        a0, a1 = vc.AXLE_SEGMENTS[p.part]
        pts.append(((a0[0] + a1[0]) * 0.5, (a0[1] + a1[1]) * 0.5, (a0[2] + a1[2]) * 0.5))
    for cj in vc.CLIP_JAWS.get(p.part, ()):
        pts.append(cj[0])
    if not pts:
        return (0.0, 0.0, 0.0)
    n = float(len(pts))
    lx = sum(v[0] for v in pts) / n
    ly = sum(v[1] for v in pts) / n
    lz = sum(v[2] for v in pts) / n
    return vc.m_vec(p.rot, (lx, ly, lz))


def _count_congruent_copies(
    parts: list[vc.PlacedPart],
    template_ids: set[int],
    pool_ids: set[int],
    *,
    tol: float = 2.8,
) -> tuple[int, bool]:
    """Count how many disjoint rigid SO(3) (det=+1) congruent copies of `template_ids` exist inside `pool_ids`.

    Also returns `has_mirror_match` (True if an improper reflection det=-1 matches when SO(3) fails),
    distinguishing genuine identical `2×` Baugruppen from chirally mirrored Left/Right pairs!
    """
    if not template_ids or not pool_ids:
        return 0, False
    tpl = [parts[i] for i in sorted(template_ids)]
    # Prefer an anchor with non-zero feature offset (breaks axial symmetry for exact q0.rot * anchor.rot^T candidate!)
    feat_cache = {i: _part_feature_offset_world(parts[i]) for i in (template_ids | pool_ids)}
    tpl_sorted = sorted(tpl, key=lambda tp: -(feat_cache[tp.idx][0]**2 + feat_cache[tp.idx][1]**2 + feat_cache[tp.idx][2]**2))
    anchor = tpl_sorted[0]

    def _try_match(
        rots: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
        avail: set[int],
        include_exact_rel: bool = True,
    ) -> set[int] | None:
        cand_rots: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = list(rots)
        if include_exact_rel:
            seen_keys: set[tuple[int, ...]] = {
                tuple(int(round(v * 100)) for row in R for v in row) for R in cand_rots
            }
            for tp in tpl_sorted:
                t_rot_t = vc.m_T(tp.rot)
                for qi in avail:
                    qp = parts[qi]
                    if qp.part != tp.part or qp.color != tp.color:
                        continue
                    r_exact = vc.m_mul(qp.rot, t_rot_t)
                    key = tuple(int(round(v * 100)) for row in r_exact for v in row)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        cand_rots.insert(0, r_exact)
        cands = [i for i in avail if parts[i].part == anchor.part and parts[i].color == anchor.color]
        for q0_idx in cands:
            q0 = parts[q0_idx]
            for R in cand_rots:
                matched: set[int] = set()
                ok = True
                for tp in tpl:
                    dp = (tp.pos[0] - anchor.pos[0], tp.pos[1] - anchor.pos[1], tp.pos[2] - anchor.pos[2])
                    rdp = (
                        R[0][0] * dp[0] + R[0][1] * dp[1] + R[0][2] * dp[2],
                        R[1][0] * dp[0] + R[1][1] * dp[1] + R[1][2] * dp[2],
                        R[2][0] * dp[0] + R[2][1] * dp[1] + R[2][2] * dp[2],
                    )
                    tgt = (q0.pos[0] + rdp[0], q0.pos[1] + rdp[1], q0.pos[2] + rdp[2])
                    tf = feat_cache[tp.idx]
                    rtf = (
                        R[0][0] * tf[0] + R[0][1] * tf[1] + R[0][2] * tf[2],
                        R[1][0] * tf[0] + R[1][1] * tf[1] + R[1][2] * tf[2],
                        R[2][0] * tf[0] + R[2][1] * tf[1] + R[2][2] * tf[2],
                    )
                    best_q: int | None = None
                    best_d = tol
                    for qi in avail:
                        if qi in matched:
                            continue
                        qp = parts[qi]
                        if qp.part != tp.part or qp.color != tp.color:
                            continue
                        d = math.dist(tgt, qp.pos)
                        if d > best_d:
                            continue
                        qf = feat_cache[qi]
                        if math.dist(rtf, qf) > tol + 1.5:
                            continue
                        best_d = d
                        best_q = qi
                    if best_q is None:
                        ok = False
                        break
                    matched.add(best_q)
                if ok and len(matched) == len(tpl):
                    return matched
        return None

    avail = set(pool_ids)
    copies = 0
    while True:
        m = _try_match(_SO3_24, avail, include_exact_rel=True)
        if m is None:
            break
        copies += 1
        avail -= m

    has_mirror = False
    if copies == 0 and avail:
        # Test improper O(3) reflections (negate X of all 24 SO(3) rotations -> det = -1)
        mirrors = [((-r0[0], -r0[1], -r0[2]), r1, r2) for r0, r1, r2 in _SO3_24]
        has_mirror = _try_match(mirrors, avail, include_exact_rel=False) is not None
    return copies, has_mirror


def _part_world_aabb(p: vc.PlacedPart) -> tuple[float, float, float, float, float, float]:
    bb = ldraw_part_bbox(p.part)
    if bb is None:
        return (
            p.pos[0] - 10.0, p.pos[1] - 10.0, p.pos[2] - 10.0,
            p.pos[0] + 10.0, p.pos[1] + 10.0, p.pos[2] + 10.0,
        )
    corners = [
        (x, y, z)
        for x in (bb.min_x, bb.max_x)
        for y in (bb.min_y, bb.max_y)
        for z in (bb.min_z, bb.max_z)
    ]
    wpts = [vc.to_world(p.pos, p.rot, c) for c in corners]
    return (
        min(q[0] for q in wpts), min(q[1] for q in wpts), min(q[2] for q in wpts),
        max(q[0] for q in wpts), max(q[1] for q in wpts), max(q[2] for q in wpts),
    )


def _aabb_overlap(
    a: tuple[float, float, float, float, float, float],
    b: tuple[float, float, float, float, float, float],
    dx: float = 0.0,
    dy: float = 0.0,
    dz: float = 0.0,
    tol: float = 3.0,
) -> bool:
    return (
        a[0] + dx < b[3] - tol
        and a[3] + dx > b[0] + tol
        and a[1] + dy < b[4] - tol
        and a[4] + dy > b[1] + tol
        and a[2] + dz < b[5] - tol
        and a[5] + dz > b[2] + tol
    )


def _check_mesh_offset_clear(
    parts: list[vc.PlacedPart],
    unit_ids: set[int],
    prior_ids: set[int],
    offset: tuple[float, float, float],
    skip_pairs: set[tuple[int, int]],
    inspector_bin: Path,
    parts_dir: Path,
) -> tuple[bool, str | None]:
    """Exact 3D triangle-mesh check between translated unit_ids and static prior_ids via lego_inspector."""
    dx, dy, dz = offset
    lines = ["COLLIDE 6"]
    for idx in sorted(unit_ids | prior_ids):
        p = parts[idx]
        r = p.rot
        px, py, pz = p.pos
        if idx in unit_ids:
            px += dx
            py += dy
            pz += dz
        m = [
            r[0][0], r[1][0], r[2][0], 0.0,
            r[0][1], r[1][1], r[2][1], 0.0,
            r[0][2], r[1][2], r[2][2], 0.0,
            px, py, pz, 1.0,
        ]
        m_str = " ".join(f"{x:.5f}" for x in m)
        tag = "U" if idx in unit_ids else "P"
        lines.append(f"PART {idx} {p.part} {tag} 180 180 180 {m_str} #{idx}|")

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write("\n".join(lines))
        scene_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [str(inspector_bin), str(parts_dir), str(scene_path), "--inset", "1.6"],
            text=True,
            capture_output=True,
            check=True,
        )
    finally:
        scene_path.unlink(missing_ok=True)

    for ln in proc.stdout.splitlines():
        if not ln.startswith("CLASH\t"):
            continue
        _, _, a_desc, b_desc, _ = ln.split("\t")
        if a_desc[0] == b_desc[0]:
            continue  # Ignore intra-unit or intra-prior pairs; only U <-> P blocks insertion
        ia = int(a_desc.split("(#", 1)[1].split("|", 1)[0])
        ib = int(b_desc.split("(#", 1)[1].split("|", 1)[0])
        if (min(ia, ib), max(ia, ib)) in skip_pairs:
            continue
        return False, f"{parts[ia].part}({parts[ia].comment}) <-> {parts[ib].part}({parts[ib].comment})"
    return True, None


def can_rigidly_insert_2stage(
    parts: list[vc.PlacedPart],
    edges: list[vc.JointEdge],
    unit_ids: set[int],
    prior_ids: set[int],
    *,
    inspector_bin: Path | None = None,
    parts_dir: Path | None = None,
) -> tuple[bool, str]:
    """Check whether pre-assembled `unit_ids` has a collision-free 2-stage rigid extraction/insertion
    path relative to `prior_ids`:
      - Stage 1: disengage coaxially along constrained PIN/AXLE/STUD axis ±u by required length
      - Stage 2: exit freely to infinity along ±u or any cardinal axis (±X, ±Y, ±Z)
    Uses fast AABB screening first, then falls back to exact 3D mesh checks via `lego_inspector`
    (if available) to avoid false positives on curved tires, L-beams, and hollow Technic frames.
    """
    if not unit_ids or not prior_ids:
        return True, "empty"

    cross = [
        e for e in edges
        if (e.a in unit_ids and e.b in prior_ids) or (e.b in unit_ids and e.a in prior_ids)
    ]
    if not cross:
        return True, "no cross joints"

    pin_axle_axes: list[tuple[vc.Vec3, float, float]] = []
    stud_axes: list[vc.Vec3] = []
    mating_pairs: set[tuple[int, int]] = set()

    for e in cross:
        pa, pb = parts[e.a], parts[e.b]
        mating_pairs.add((min(e.a, e.b), max(e.a, e.b)))
        if pa.part in FLEXIBLE_UJOINT_PARTS or pb.part in FLEXIBLE_UJOINT_PARTS:
            continue  # Flexible universal joint can articulate during insertion
        if e.kind == "AXLE":
            ap = pa if pa.part in vc.AXLE_SEGMENTS else (pb if pb.part in vc.AXLE_SEGMENTS else None)
            if ap is not None:
                p0, p1 = vc.AXLE_SEGMENTS[ap.part]
                w0, w1 = vc.to_world(ap.pos, ap.rot, p0), vc.to_world(ap.pos, ap.rot, p1)
                ax = vc.v_norm(vc.v_sub(w1, w0))
                other = pb if ap is pa else pa
                obb = _part_world_aabb(other)
                t0, t1 = vc.v_dot(w0, ax), vc.v_dot(w1, ax)
                if t0 > t1:
                    t0, t1 = t1, t0
                corners = [
                    (x, y, z)
                    for x in (obb[0], obb[3])
                    for y in (obb[1], obb[4])
                    for z in (obb[2], obb[5])
                ]
                os_vals = [vc.v_dot(c, ax) for c in corners]
                o0, o1 = min(os_vals), max(os_vals)
                req_pos = max(0.0, o1 - t0) if ap.idx in unit_ids else max(0.0, t1 - o0)
                req_neg = max(0.0, t1 - o0) if ap.idx in unit_ids else max(0.0, o1 - t0)
                pin_axle_axes.append((ax, req_pos, req_neg))
        elif e.kind == "PIN":
            pp = pa if pa.part in vc.PIN_SEGMENTS else (pb if pb.part in vc.PIN_SEGMENTS else None)
            if pp is not None:
                segs = vc.PIN_SEGMENTS[pp.part]
                ax = vc.v_norm(vc.m_vec(pp.rot, segs[0][1]))
                pin_axle_axes.append((ax, 18.0, 18.0))
        elif e.kind == "STUD":
            stud_axes.append((0.0, -1.0, 0.0))

    def _canonical_axis(ax: vc.Vec3) -> vc.Vec3:
        ax = vc.v_norm(ax)
        for v in ax:
            if abs(v) > 1e-4:
                if v < 0:
                    ax = (-ax[0], -ax[1], -ax[2])
                break
        return (round(ax[0], 2), round(ax[1], 2), round(ax[2], 2))

    if pin_axle_axes:
        unique_axes: dict[vc.Vec3, list[float]] = {}
        for ax, rp, rn in pin_axle_axes:
            ca = _canonical_axis(ax)
            if vc.v_dot(ax, ca) < 0:
                rp, rn = rn, rp
            if ca not in unique_axes:
                unique_axes[ca] = [rp, rn]
            else:
                unique_axes[ca][0] = max(unique_axes[ca][0], rp)
                unique_axes[ca][1] = max(unique_axes[ca][1], rn)
        ax_list = list(unique_axes.keys())
        for i in range(len(ax_list)):
            for j in range(i + 1, len(ax_list)):
                if abs(vc.v_dot(ax_list[i], ax_list[j])) < 0.94:
                    return False, f"orthogonal pin/axle axes {ax_list[i]} vs {ax_list[j]}"
        ca, (req_pos, req_neg) = next(iter(unique_axes.items()))
        stage1_dirs: list[tuple[vc.Vec3, float]] = [
            (ca, max(16.0, req_pos)),
            ((-ca[0], -ca[1], -ca[2]), max(16.0, req_neg)),
        ]
    elif stud_axes:
        stage1_dirs = [((0.0, -1.0, 0.0), 10.0), ((0.0, 1.0, 0.0), 10.0)]
    else:
        stage1_dirs = [
            ((0.0, -1.0, 0.0), 10.0), ((0.0, 1.0, 0.0), 10.0),
            ((1.0, 0.0, 0.0), 10.0), ((-1.0, 0.0, 0.0), 10.0),
            ((0.0, 0.0, 1.0), 10.0), ((0.0, 0.0, -1.0), 10.0),
        ]

    ubbs = {i: _part_world_aabb(parts[i]) for i in unit_ids}
    pbbs = {i: _part_world_aabb(parts[i]) for i in prior_ids}
    init_ov = {
        (ui, pi)
        for ui, ubb in ubbs.items()
        for pi, pbb in pbbs.items()
        if _aabb_overlap(ubb, pbb, 0.0, 0.0, 0.0, tol=2.0)
    }

    p_min = tuple(min(b[k] for b in pbbs.values()) for k in range(3))
    p_max = tuple(max(b[k + 3] for b in pbbs.values()) for k in range(3))
    u_min = tuple(min(b[k] for b in ubbs.values()) for k in range(3))
    u_max = tuple(max(b[k + 3] for b in ubbs.values()) for k in range(3))
    max_span = max(p_max[k] - p_min[k] + u_max[k] - u_min[k] for k in range(3)) + 40.0

    def _aabb_path_clear(base: vc.Vec3, dvec: vc.Vec3, dist: float, skip_init: bool) -> bool:
        steps = max(1, int(math.ceil(dist / 8.0)))
        for s in range(1, steps + 1):
            t = dist * s / steps
            dx, dy, dz = base[0] + dvec[0] * t, base[1] + dvec[1] * t, base[2] + dvec[2] * t
            for ui, ubb in ubbs.items():
                for pi, pbb in pbbs.items():
                    if skip_init and (ui, pi) in init_ov:
                        continue
                    if _aabb_overlap(ubb, pbb, dx, dy, dz, tol=3.0):
                        return False
        return True

    cardinals: list[vc.Vec3] = [
        (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (-1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0),
    ]

    # 1) Fast pure-Python AABB screening
    for d1, req1 in stage1_dirs:
        if not _aabb_path_clear((0.0, 0.0, 0.0), d1, req1, skip_init=True):
            continue
        end1 = (d1[0] * req1, d1[1] * req1, d1[2] * req1)
        for d2 in [d1] + cardinals:
            if _aabb_path_clear(end1, d2, max_span, skip_init=False):
                return True, f"free via {d1} ({req1:.0f} LDU) -> {d2}"

    # 2) Exact 3D triangle-mesh confirmation when lego_inspector + .bin meshes are available
    use_mesh = (
        inspector_bin is not None
        and inspector_bin.exists()
        and parts_dir is not None
        and parts_dir.is_dir()
        and all((parts_dir / f"{parts[i].part}.bin").exists() for i in (unit_ids | prior_ids))
    )
    if not use_mesh:
        return False, f"no collision-free 2-stage AABB extraction path (axes={[d for d, _ in stage1_dirs]})"

    assert inspector_bin is not None and parts_dir is not None
    last_hit = "trapped in all directions"
    for d1, req1 in stage1_dirs:
        ok1 = True
        n1 = max(1, int(math.ceil(req1 / 12.0)))
        for s in range(1, n1 + 1):
            t = req1 * s / n1
            ok_s, hit = _check_mesh_offset_clear(
                parts, unit_ids, prior_ids, (d1[0] * t, d1[1] * t, d1[2] * t),
                mating_pairs, inspector_bin, parts_dir,
            )
            if not ok_s:
                ok1 = False
                last_hit = f"blocked along {d1} @ {t:.0f}/{req1:.0f} LDU: {hit}"
                break
        if not ok1:
            continue
        end1 = (d1[0] * req1, d1[1] * req1, d1[2] * req1)
        for d2 in [d1] + cardinals:
            ok2 = True
            for t in (25.0, 65.0, 130.0, 220.0):
                if t > max_span:
                    break
                ok_s, _ = _check_mesh_offset_clear(
                    parts, unit_ids, prior_ids,
                    (end1[0] + d2[0] * t, end1[1] + d2[1] * t, end1[2] + d2[2] * t),
                    set(), inspector_bin, parts_dir,
                )
                if not ok_s:
                    ok2 = False
                    break
            if ok2:
                return True, f"mesh-free via {d1} ({req1:.0f} LDU) -> {d2}"
        last_hit = f"disengaged {req1:.0f} LDU along {d1} but Stage-2 exit blocked"

    return False, last_hit


def _audit_rendered_assets(
    docs_dir: Path,
    report: InstructionAuditReport,
    *,
    require_de: bool,
) -> None:
    """Verify every step/substep/inset/alt/detail PNG and part thumbnail in docs_dir/data/instructions.json."""
    ij_path = docs_dir / "data" / "instructions.json"
    if not ij_path.exists():
        report.findings.append(
            InstructionFinding("ERROR", "MISSING_INSTRUCTIONS_JSON", "-", "-", f"Missing {ij_path}")
        )
        return

    ij = json.loads(ij_path.read_text(encoding="utf-8"))
    try:
        from PIL import Image, ImageChops  # type: ignore
        has_pil = True
    except ImportError:
        has_pil = False

    checked_thumbs: set[str] = set()
    checked_part_ids: set[str] = set()
    step_pngs: list[tuple[str, str, Path, bool]] = []  # (book_id, step_id, path, is_detail)

    def _check_part_lot(bid: str, sid: str, lot: dict) -> None:
        pid = str(lot.get("part", ""))
        if pid and pid not in checked_part_ids:
            checked_part_ids.add(pid)
            if require_de and pid not in PART_NAME_DE:
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "MISSING_PART_NAME_DE", bid, sid,
                        f"Part '{pid}' is missing from lib/part_names_de.py PART_NAME_DE!",
                    )
                )
            if pid in DIMENSIONED_PARTS_REQUIRING_BADGE and pid not in PART_SIZE_BADGE:
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "MISSING_SIZE_BADGE", bid, sid,
                        f"Dimensioned part '{pid}' is missing from lib/part_names_de.py PART_SIZE_BADGE!",
                    )
                )
        thumb = lot.get("img") or lot.get("thumb")
        if thumb and thumb not in checked_thumbs:
            checked_thumbs.add(thumb)
            tp = docs_dir / thumb
            if not tp.exists() or tp.stat().st_size < 100:
                report.findings.append(
                    InstructionFinding("ERROR", "MISSING_THUMBNAIL", bid, sid, f"Missing or empty part thumbnail: {tp}")
                )
            elif tp.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                report.findings.append(
                    InstructionFinding("ERROR", "CORRUPT_PNG", bid, sid, f"Part thumbnail is not a valid PNG: {tp}")
                )

    for b in ij.get("books", []):
        bid = str(b.get("book_id") or b.get("id") or "?")
        for st in b.get("steps", []):
            sid = str(st.get("step_id", "?"))
            for key in ("image", "inset_image", "alt_image", "detail_image", "img", "inset_img", "alt_img", "detail_img"):
                rel = st.get(key)
                if rel:
                    step_pngs.append((bid, sid, docs_dir / rel, "detail" in key))
            for ss in st.get("substeps") or []:
                rel = ss.get("image") or ss.get("img")
                if rel:
                    step_pngs.append((bid, sid, docs_dir / rel, False))
                for lot in ss.get("parts") or []:
                    _check_part_lot(bid, sid, lot)
            for lot in st.get("parts") or []:
                _check_part_lot(bid, sid, lot)

    if not step_pngs:
        report.findings.append(
            InstructionFinding("ERROR", "NO_STEP_RENDERS", "-", "-", f"No step images found in {ij_path}")
        )

    for bid, sid, p, is_detail in step_pngs:
        report.renders_checked += 1
        if not p.exists() or p.stat().st_size < 200:
            report.findings.append(
                InstructionFinding("ERROR", "MISSING_STEP_PNG", bid, sid, f"Missing or empty rendered step image: {p}")
            )
            continue
        hdr = p.read_bytes()[:8]
        if hdr != b"\x89PNG\r\n\x1a\n":
            report.findings.append(
                InstructionFinding("ERROR", "CORRUPT_PNG", bid, sid, f"Rendered step image is not a valid PNG: {p}")
            )
            continue
        if not has_pil:
            continue

        im = Image.open(p).convert("RGB")
        w, h = im.size
        corners = [im.getpixel((0, 0)), im.getpixel((w - 1, 0)), im.getpixel((0, h - 1)), im.getpixel((w - 1, h - 1))]
        if any(min(c) < 250 for c in corners):
            report.findings.append(
                InstructionFinding(
                    "ERROR", "NON_WHITE_BACKGROUND", bid, sid,
                    f"Step image {p.name} does not have pure-white corners (corners={corners})",
                )
            )
        bg = Image.new("RGB", (w, h), (255, 255, 255))
        diff = ImageChops.difference(im, bg).convert("L")
        mask = diff.point(lambda v: 255 if v > 8 else 0)
        bbox = mask.getbbox()
        if bbox is None:
            report.findings.append(
                InstructionFinding("ERROR", "BLANK_RENDER", bid, sid, f"Step image {p.name} is completely blank!")
            )
            continue
        bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        frac = (bw * bh) / float(w * h)
        if frac < 0.015:
            report.findings.append(
                InstructionFinding(
                    "WARN", "TINY_RENDER_FRAMING", bid, sid,
                    f"Step image {p.name} subject covers only {frac * 100:.2f}% of frame (zoom closer!)",
                )
            )
        if not is_detail:
            top = sum(1 for x in range(w) if mask.getpixel((x, 0)) > 0) / w
            bot = sum(1 for x in range(w) if mask.getpixel((x, h - 1)) > 0) / w
            lft = sum(1 for y in range(h) if mask.getpixel((0, y)) > 0) / h
            rgt = sum(1 for y in range(h) if mask.getpixel((w - 1, y)) > 0) / h
            if max(top, bot, lft, rgt) > 0.02:
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "CLIPPED_RENDER", bid, sid,
                        f"Step image {p.name} clips against image border (T={top:.2f} B={bot:.2f} L={lft:.2f} R={rgt:.2f})",
                    )
                )


def validate_instruction_books(
    books: Iterable[object],
    *,
    docs_dir: Path | None = None,
    check_renders: bool = False,
    check_insertion: bool = False,
    strict_insertion: bool = False,
    require_de: bool = False,
    parts_dir: Path | None = None,
) -> InstructionAuditReport:
    """Validate a collection of `BookSpec` objects for completeness, connectivity, insertion plausibility & renders."""
    books_list = list(books)
    report = InstructionAuditReport()
    inspector_bin = vc.ensure_inspector_bin() if (check_insertion or strict_insertion) else None
    pdir = parts_dir or (ROOT / "docs" / "viewer" / "parts")

    # Auto-enable German parity verification if any book already defines German titles
    auto_de = require_de or any(
        bool(getattr(b, "title_de", "")) or any(bool(getattr(st, "title_de", "")) for st in getattr(b, "steps", ()))
        for b in books_list
    )

    for b in books_list:
        report.books_checked += 1
        bid = str(getattr(b, "book_id"))
        mpd = Path(getattr(b, "mpd_path"))
        if not mpd.exists():
            report.findings.append(
                InstructionFinding("ERROR", "MISSING_MPD", bid, "-", f"Book MPD file does not exist: {mpd}")
            )
            continue

        if auto_de and not getattr(b, "title_de", ""):
            report.findings.append(
                InstructionFinding("ERROR", "MISSING_DE_TEXT", bid, "-", f"Book '{bid}' is missing title_de!")
            )

        parts = vc.parse_mpd(mpd)
        rep = vc.verify_parts_connections(
            parts, model_name=mpd.name, is_standalone_impl=mpd.name.startswith("impl_")
        )
        adj: dict[int, set[int]] = {p.idx: set() for p in parts}
        for e in rep.edges:
            adj[e.a].add(e.b)
            adj[e.b].add(e.a)

        loose_cargo_ids = {
            p.idx
            for p in parts
            if p.submodel.endswith("_cargo")
            or any(tag in (p.comment or "").lower() for tag in LOOSE_CARGO_TAGS)
        }

        by_sub: dict[str, list[vc.PlacedPart]] = {}
        for p in parts:
            by_sub.setdefault(p.submodel, []).append(p)
        counts = {sn: len(lst) for sn, lst in by_sub.items()}

        cov_by_sub: dict[str, set[int]] = {sn: set() for sn in counts}
        main_vis: set[int] = set()
        sub_vis: dict[str, set[int]] = {}

        def _collect_ids(slice_list: tuple | list, sid: str, ctx_label: str) -> set[int]:
            ids: set[int] = set()
            for sn, lo, hi in slice_list:
                if sn not in by_sub:
                    report.findings.append(
                        InstructionFinding("ERROR", "UNKNOWN_SUBMODEL", bid, sid, f"{ctx_label}: unknown submodel '{sn}'")
                    )
                    continue
                n = counts[sn]
                a = 0 if lo is None else lo
                e_idx = n if hi is None else hi
                if a < 0 or e_idx > n or a >= e_idx:
                    report.findings.append(
                        InstructionFinding(
                            "ERROR", "INVALID_SLICE", bid, sid,
                            f"{ctx_label}: invalid slice '{sn}[{lo}:{hi}]' (len={n})",
                        )
                    )
                    continue
                for k in range(a, e_idx):
                    if k in cov_by_sub[sn]:
                        report.findings.append(
                            InstructionFinding(
                                "ERROR", "DUPLICATE_SLICE_PART", bid, sid,
                                f"{ctx_label}: duplicate part '{sn}[{k}]'",
                            )
                        )
                    cov_by_sub[sn].add(k)
                    ids.add(by_sub[sn][k].idx)
            return ids

        for s_idx, st in enumerate(getattr(b, "steps", ()), start=1):
            report.steps_checked += 1
            sid = str(getattr(st, "step_id"))

            if auto_de and (not getattr(st, "title_de", "") or not getattr(st, "note_de", "")):
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "MISSING_DE_TEXT", bid, sid,
                        f"Step {s_idx} ({sid}) is missing title_de or note_de!",
                    )
                )

            subspecs = tuple(getattr(st, "substeps", ()) or ())
            ss_all_ids: set[int] = set()
            ss_groups: list[tuple[set[int], int]] = []
            ss_cum_ids: set[int] = set()
            cur_grp_qty = 1
            for ss_i, ss in enumerate(subspecs, start=1):
                report.substeps_checked += 1
                is_reset = bool(ss_i > 1 and getattr(ss, "reset_substeps", False))
                if is_reset:
                    ss_groups.append((set(ss_cum_ids), cur_grp_qty))
                    ss_cum_ids = set()
                    cur_grp_qty = 1
                cur_grp_qty = max(cur_grp_qty, int(getattr(ss, "qty", 1) or 1))
                if auto_de and getattr(ss, "label", "") and not getattr(ss, "label_de", ""):
                    report.findings.append(
                        InstructionFinding(
                            "ERROR", "MISSING_DE_TEXT", bid, sid,
                            f"Step {s_idx} ({sid}) sub{ss_i} has label '{ss.label}' without label_de!",
                        )
                    )
                new_ss = _collect_ids(ss.slices, sid, f"step {s_idx} ({sid}) sub{ss_i}")
                ss_cum_ids |= new_ss
                ss_all_ids |= new_ss
                comps = _count_components(ss_cum_ids, adj, loose_cargo_ids)
                if len(comps) > 1:
                    sample = [f"{parts[i].submodel}:{parts[i].part}" for i in comps[1][:3]]
                    report.findings.append(
                        InstructionFinding(
                            "ERROR", "DISCONNECTED_SUBSTEP", bid, sid,
                            f"Step {s_idx} ({sid}) sub{ss_i}: {len(comps)} disconnected islands (floating: {sample})",
                        )
                    )
            if subspecs:
                ss_groups.append((set(ss_cum_ids), cur_grp_qty))

            main_new_ids = _collect_ids(st.slices, sid, f"step {s_idx} ({sid})")
            all_new = ss_all_ids | main_new_ids
            combines = tuple(getattr(st, "combines", ()) or ())
            subassembly = str(getattr(st, "subassembly", "") or "")

            # Chirality & congruence audit for callout_qty > 1 and per-group qty > 1 (catches false "2×" on mirrored L/R pairs!)
            callout_qty = int(getattr(st, "callout_qty", 1) or 1)
            has_grp_qty = any(gq > 1 for _, gq in ss_groups)
            if subspecs and has_grp_qty:
                rem_pool = set(main_new_ids)
                for g_i, (g_ids, gq) in enumerate(ss_groups, start=1):
                    if gq > 1 and g_ids:
                        found, is_mirror = _count_congruent_copies(parts, g_ids, rem_pool)
                        if found < gq - 1:
                            hint = " — pair is chirally MIRRORED (use separate Left/Right Baugruppen with reset_substeps=True!)" if is_mirror else ""
                            report.findings.append(
                                InstructionFinding(
                                    "ERROR", "MIRRORED_CALLOUT_QTY2", bid, sid,
                                    f"Step {s_idx} ({sid}) Baugruppe #{g_i} claims qty={gq}× but found only {found} rigid SO(3) congruent extra copy(ies) (need {gq - 1}){hint}",
                                )
                            )
            elif subspecs and callout_qty > 1 and ss_all_ids:
                found, is_mirror = _count_congruent_copies(parts, ss_all_ids, main_new_ids)
                if found < callout_qty - 1:
                    hint = " — Left & Right modules are chirally MIRRORED (remove callout_qty=2 and show both L & R Baugruppen with reset_substeps=True!)" if is_mirror else ""
                    report.findings.append(
                        InstructionFinding(
                            "ERROR", "MIRRORED_CALLOUT_QTY2", bid, sid,
                            f"Step {s_idx} ({sid}) claims callout_qty={callout_qty}× but found only {found} rigid SO(3) congruent extra copy(ies) (need {callout_qty - 1}){hint}",
                        )
                    )

            # Secondary viewpoint diversity audit: catch detail_cam / alt_cam angles that duplicate the main camera without real zoom or X-Ray ghosting
            main_cam = (float(st.cam_az), float(st.cam_el))
            alt_cam = getattr(st, "alt_cam", None)
            if alt_cam is not None:
                ang = _cam_angle_deg(main_cam, (float(alt_cam[0]), float(alt_cam[1])))
                alt_z = float(getattr(st, "alt_zoom", 1.0) or 1.0)
                if ang < 24.0 and not getattr(st, "alt_focus_new", False) and not getattr(st, "alt_ghost_existing", False) and alt_z < 1.25:
                    report.findings.append(
                        InstructionFinding(
                            "WARN", "REDUNDANT_SECONDARY_VIEW", bid, sid,
                            f"Step {s_idx} ({sid}) alt_cam {alt_cam} is only {ang:.1f}° from main cam {main_cam} — rotate meaningfully or drop alt_cam!",
                        )
                    )
            detail_cam = getattr(st, "detail_cam", None)
            if detail_cam is not None:
                ang = _cam_angle_deg(main_cam, (float(detail_cam[0]), float(detail_cam[1])))
                det_z = float(getattr(st, "detail_zoom", 1.0) or 1.0)
                if ang < 18.0 and not getattr(st, "detail_ghost_existing", False) and det_z < 1.25:
                    report.findings.append(
                        InstructionFinding(
                            "WARN", "REDUNDANT_SECONDARY_VIEW", bid, sid,
                            f"Step {s_idx} ({sid}) detail_cam {detail_cam} is only {ang:.1f}° from main cam {main_cam} (zoom={det_z:.2f}, no ghosting) — rotate meaningfully, enable detail_ghost_existing=True, or drop!",
                        )
                    )

            # Step granularity checks
            if len(all_new) == 1 and not combines:
                only_p = parts[next(iter(all_new))]
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "TRIVIAL_SINGLE_PIECE_STEP", bid, sid,
                        f"Step {s_idx} ({sid}) adds only 1 piece ({only_p.part} '{only_p.comment}') without combining a subassembly — merge with adjacent step!",
                    )
                )
            elif not subspecs and len(all_new) > 36:
                report.findings.append(
                    InstructionFinding(
                        "INFO", "DENSE_FLAT_STEP", bid, sid,
                        f"Step {s_idx} ({sid}) adds {len(all_new)} pieces without inline substeps — consider splitting or adding Baugruppe substeps",
                    )
                )

            # Optional 2-stage trapped pre-assembly insertion check (on combines & each inline Baugruppe group)
            if (check_insertion or strict_insertion) and not subassembly and main_vis:
                sev = "ERROR" if strict_insertion else "WARN"
                for cid in combines:
                    if cid in sub_vis:
                        ok_ins, msg_ins = can_rigidly_insert_2stage(
                            parts, rep.edges, sub_vis[cid], main_vis,
                            inspector_bin=inspector_bin, parts_dir=pdir,
                        )
                        if not ok_ins:
                            report.findings.append(
                                InstructionFinding(
                                    sev, "TRAPPED_PREASSEMBLY", bid, sid,
                                    f"Step {s_idx} ({sid}) combines '{cid}' which cannot rigidly insert into prior build: {msg_ins}",
                                )
                            )
                for g_i, (g_ids, _) in enumerate(ss_groups, start=1):
                    if g_ids:
                        ok_ins, msg_ins = can_rigidly_insert_2stage(
                            parts, rep.edges, g_ids, main_vis,
                            inspector_bin=inspector_bin, parts_dir=pdir,
                        )
                        if not ok_ins:
                            report.findings.append(
                                InstructionFinding(
                                    sev, "TRAPPED_PREASSEMBLY", bid, sid,
                                    f"Step {s_idx} ({sid}) inline Baugruppe #{g_i} cannot rigidly insert into prior build: {msg_ins}",
                                )
                            )

            # Advance visibility & verify 1 connected component
            if subassembly:
                vis = sub_vis.setdefault(subassembly, set())
                vis |= all_new
                for cid in combines:
                    if cid not in sub_vis:
                        report.findings.append(
                            InstructionFinding(
                                "ERROR", "UNKNOWN_SUBASSEMBLY", bid, sid,
                                f"Step {s_idx} ({sid}) combines unknown subassembly '{cid}'",
                            )
                        )
                    else:
                        vis |= sub_vis.pop(cid)
                check_set = vis
            else:
                main_vis |= all_new
                for cid in combines:
                    if cid not in sub_vis:
                        report.findings.append(
                            InstructionFinding(
                                "ERROR", "UNKNOWN_SUBASSEMBLY", bid, sid,
                                f"Step {s_idx} ({sid}) combines unknown subassembly '{cid}'",
                            )
                        )
                    else:
                        main_vis |= sub_vis.pop(cid)
                check_set = main_vis

            comps = _count_components(check_set, adj, loose_cargo_ids)
            if len(comps) > 1:
                sample = [
                    f"{parts[i].submodel}:{parts[i].part}@{tuple(round(v) for v in parts[i].pos)}"
                    for i in comps[1][:3]
                ]
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "DISCONNECTED_STEP", bid, sid,
                        f"Step {s_idx} ({sid}): {len(comps)} disconnected islands (floating: {sample})",
                    )
                )

        if sub_vis:
            report.findings.append(
                InstructionFinding(
                    "ERROR", "DANGLING_SUBASSEMBLY", bid, "-",
                    f"Book '{bid}' has uncombined subassemblies left over: {sorted(sub_vis)}",
                )
            )
        for sn, n in counts.items():
            if len(cov_by_sub[sn]) != n:
                missing_idx = sorted(set(range(n)) - cov_by_sub[sn])
                report.findings.append(
                    InstructionFinding(
                        "ERROR", "UNCOVERED_PARTS", bid, "-",
                        f"Book '{bid}' submodel '{sn}': covered {len(cov_by_sub[sn])}/{n} parts (missing {missing_idx[:8]})",
                    )
                )

    if docs_dir is not None and check_renders:
        _audit_rendered_assets(docs_dir, report, require_de=auto_de)

    return report


def load_books_from_module(module_path: Path) -> list[object]:
    """Dynamically load `BOOKS` or `build_books()` from any model's `render_instructions.py`."""
    mp = module_path.resolve()
    parent_str = str(mp.parent)
    if parent_str not in sys.path:
        sys.path.insert(0, parent_str)
    spec = importlib.util.spec_from_file_location(f"_instr_mod_{mp.parent.name}", mp)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load instruction module from {mp}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    books = getattr(mod, "BOOKS", None)
    if books is None and hasattr(mod, "build_books"):
        books = mod.build_books()
    if books is None:
        raise RuntimeError(f"{mp} does not define BOOKS or build_books()")
    return list(books)


def run_self_test() -> int:
    """Regression-test the 2-stage trapped pre-assembly detector against synthetic closed-frame traps."""
    print("=" * 80)
    print("VALIDATE_INSTRUCTIONS — SYNTHETIC TRAPPED-INSERTION SELF-TEST")
    print("=" * 80)
    inspector_bin = vc.ensure_inspector_bin()
    parts_dir = ROOT / "docs" / "viewer" / "parts"

    # Pure synthetic trap: 6L axle (3706) carrying a 24T gear (3648b) INSIDE two closed 3L walls (32523)
    # plus outer bush (3713) on one side -> trapped in BOTH +X and -X!
    rot_x_axle: vc.Mat3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    rot_wall_x: vc.Mat3 = ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))  # beam holes along X
    rot_gear_x: vc.Mat3 = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))  # gear axis along X

    def _make_closed_box_scene(include_outer_bush: bool) -> tuple[list[vc.PlacedPart], set[int], set[int]]:
        parts = [
            vc.PlacedPart(0, "frame", "32523", 71, (-30.0, 0.0, 0.0), rot_wall_x, "Left wall"),
            vc.PlacedPart(1, "frame", "32523", 71, (30.0, 0.0, 0.0), rot_wall_x, "Right wall"),
            vc.PlacedPart(2, "shaft", "3706", 0, (0.0, 0.0, 0.0), rot_x_axle, "6L cross-shaft"),
            vc.PlacedPart(3, "shaft", "3648b", 72, (0.0, 0.0, 0.0), rot_gear_x, "24T inner gear"),
        ]
        if include_outer_bush:
            parts.append(vc.PlacedPart(4, "shaft", "3713", 71, (50.0, 0.0, 0.0), rot_gear_x, "Outer bush"))
        unit = {p.idx for p in parts if p.submodel == "shaft"}
        prior = {p.idx for p in parts if p.submodel == "frame"}
        return parts, unit, prior

    cases: list[tuple[str, bool, bool, str]] = []

    # Synthetic Case 1: Gear inside closed walls + outer bush -> MUST BE TRAPPED (False)
    p_s1, u_s1, pr_s1 = _make_closed_box_scene(include_outer_bush=True)
    r_s1 = vc.verify_parts_connections(p_s1, "synth_trapped")
    ok, msg = can_rigidly_insert_2stage(p_s1, r_s1.edges, u_s1, pr_s1, inspector_bin=inspector_bin, parts_dir=parts_dir)
    cases.append(("Synthetic: shaft + inner 24T gear + outer bush in closed walls", False, ok, msg))

    # Synthetic Case 2: Single wall + axle + gear on ONE side only (no opposing wall!) -> MUST BE FREE (True)
    p_s2 = [
        vc.PlacedPart(0, "frame", "32523", 71, (-30.0, 0.0, 0.0), rot_wall_x, "Left wall only"),
        vc.PlacedPart(1, "shaft", "3706", 0, (0.0, 0.0, 0.0), rot_x_axle, "6L shaft"),
        vc.PlacedPart(2, "shaft", "3648b", 72, (0.0, 0.0, 0.0), rot_gear_x, "24T gear right of wall"),
    ]
    r_s2 = vc.verify_parts_connections(p_s2, "synth_open")
    ok, msg = can_rigidly_insert_2stage(p_s2, r_s2.edges, {1, 2}, {0}, inspector_bin=inspector_bin, parts_dir=parts_dir)
    cases.append(("Synthetic: shaft + 24T gear into single open wall (VALID)", True, ok, msg))

    # Real-model regression cases if Fendt models exist locally
    pl_path = ROOT / "fendt_dieselross" / "models" / "impl_drehpflug.mpd"
    td_path = ROOT / "fendt_dieselross" / "models" / "impl_kreiselheuer.mpd"
    if pl_path.exists() and td_path.exists():
        td = vc.parse_mpd(td_path)
        td_rep = vc.verify_parts_connections(td, "tedder", is_standalone_impl=True)
        u_td = {p.idx for p in td if p.submodel == "impl_tedder_pto"}
        pr_td = {p.idx for p in td if p.submodel == "impl_tedder_frame"}
        ok, msg = can_rigidly_insert_2stage(td, td_rep.edges, u_td, pr_td, inspector_bin=inspector_bin, parts_dir=parts_dir)
        cases.append(("Model trap: pre-assembled PTO bevel shaft into closed gearbox", False, ok, msg))

        pl = vc.parse_mpd(pl_path)
        pl_rep = vc.verify_parts_connections(pl, "plow", is_standalone_impl=True)
        u_pl = {p.idx for p in pl if p.submodel == "impl_plow_body"}
        pr_pl = {p.idx for p in pl if p.submodel == "impl_plow_headstock"}
        ok, msg = can_rigidly_insert_2stage(pl, pl_rep.edges, u_pl, pr_pl, inspector_bin=inspector_bin, parts_dir=parts_dir)
        cases.append(("Model trap: pre-assembled beam WITH front bush into closed headstock", False, ok, msg))

        front_bush = {p.idx for p in pl if p.submodel == "impl_plow_body" and p.part in ("32123b", "3713") and p.pos[2] < 245}
        ok, msg = can_rigidly_insert_2stage(pl, pl_rep.edges, u_pl - front_bush, pr_pl, inspector_bin=inspector_bin, parts_dir=parts_dir)
        cases.append(("Model valid: beam WITHOUT front bush into headstock (VALID)", True, ok, msg))

    failures = 0
    for name, expected, got, msg in cases:
        passed = (got == expected)
        if not passed:
            failures += 1
        tag = "PASS" if passed else "FAIL"
        print(f"  [{tag}] {name:66s} -> insertable={got} ({msg})")

    print("=" * 80)
    if failures == 0:
        print(f"SELF-TEST PASSED ({len(cases)}/{len(cases)} cases matched expected physics)!")
        return 0
    print(f"SELF-TEST FAILED ({failures}/{len(cases)} mismatches)!")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate LEGO building instructions for coverage, connectivity, insertion & renders.")
    ap.add_argument("module", nargs="?", type=Path, help="Path to a model's render_instructions.py exporting BOOKS or build_books()")
    ap.add_argument("--docs-dir", type=Path, default=None, help="Published docs/<slug> directory for render/thumbnail/glossary audit")
    ap.add_argument("--check-renders", action="store_true", help="Verify rendered step PNGs, pure-white backgrounds, framing & thumbnails")
    ap.add_argument("--check-insertion", action="store_true", help="Audit pre-assembled combines & Baugruppe substeps for closed-frame trapping (WARN)")
    ap.add_argument("--strict-insertion", action="store_true", help="Treat trapped pre-assemblies as hard ERRORs (exit 1)")
    ap.add_argument("--require-de", action="store_true", help="Require German titles/notes & PART_NAME_DE entries even if none exist yet")
    ap.add_argument("--verbose", "-v", action="store_true", help="Show INFO findings too")
    ap.add_argument("--self-test", action="store_true", help="Run built-in synthetic trapped-insertion regression self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if args.module is None:
        ap.error("Provide path to render_instructions.py or pass --self-test")

    books = load_books_from_module(args.module)
    rep = validate_instruction_books(
        books,
        docs_dir=args.docs_dir,
        check_renders=args.check_renders,
        check_insertion=args.check_insertion,
        strict_insertion=args.strict_insertion,
        require_de=args.require_de,
    )

    print("=" * 80)
    print(
        f"INSTRUCTION AUDIT: {args.module} "
        f"({rep.books_checked} books, {rep.steps_checked} steps, {rep.substeps_checked} substeps"
        + (f", {rep.renders_checked} renders" if rep.renders_checked else "")
        + ")"
    )
    print("=" * 80)
    print(f"  Findings: {len(rep.errors)} ERROR(s), {len(rep.warnings)} WARN(s), {len(rep.infos)} INFO(s)")
    for f in rep.errors:
        print(f"  [ERROR] {f.code:24s} [{f.book_id}/{f.step_id}]: {f.message}")
    for f in rep.warnings:
        print(f"  [WARN]  {f.code:24s} [{f.book_id}/{f.step_id}]: {f.message}")
    if args.verbose:
        for f in rep.infos:
            print(f"  [INFO]  {f.code:24s} [{f.book_id}/{f.step_id}]: {f.message}")
    print("=" * 80)

    if rep.errors:
        print(f"FAILED: {len(rep.errors)} ERROR(s) found!")
        return 1
    print("PASSED: 0 instruction ERROR(s)!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
