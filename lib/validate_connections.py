#!/usr/bin/env python3
"""Physical LEGO Connection Realism Verifier for LDraw (.mpd / .ldr) models.

Unlike proximity/bounding-box checkers, this tool extracts REAL mechanical ports
from LDraw part geometry (.dat primitives + exact port tables) and verifies that
EVERY part in a model is connected through physically buildable LEGO joints:

  1. Stud <-> Anti-Stud   (exact stud coordinates, tile rejection, wall/dish stud clashes)
  2. Pin  <-> Pin-Hole    (every 1L segment of 2780/3673/6558/4274/15100 coaxial in a real pin hole)
  3. Axle <-> Axle/PinHole(every axle engaging coaxial holes; every gear/rim/bush/hub has an axle)
  4. Bar  <-> Clip/Socket (exact bar centerlines vs 61252/11090/48729b clip jaws & open-stud sockets)
  5. Hinge 3937 <-> 3938  (coaxial pivot pin alignment)
  6. Towball 2736 <-> 31794 (ball-in-socket concentricity)
  7. Tire <-> Rim         (coaxial & concentric mounting)
  8. Engine Internals     (2850b cylinder mount/bore, 2851 piston, 2852 conrod, 2853a crankshaft)
  9. Clutch / Gears       (18946/18947/18948/6641 engagement + spur/bevel/worm gear mesh)
 10. Real Joint Graph     (BFS over ONLY verified legal joints — catches every floating or
                           tile-resting part/subassembly!)

Usage:
    python3 lib/validate_connections.py fendt_dieselross/models/fendt_dieselross.mpd
    python3 lib/validate_connections.py fendt_dieselross/models/*.mpd
    python3 lib/validate_connections.py --verbose fendt_dieselross/models/fendt_dieselross.mpd
"""

from __future__ import annotations

import argparse
import json
import math
import re
import os
import subprocess
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LDRAW_DIR = Path(os.environ.get("LDRAW_DIR", str(Path.home() / "ldraw")))

# =============================================================================
# 3D Vector / Matrix Math
# =============================================================================
Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]
IDENTITY: Mat3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_len(a: Vec3) -> float:
    return math.sqrt(v_dot(a, a))


def v_dist(a: Vec3, b: Vec3) -> float:
    return v_len(v_sub(a, b))


def v_norm(a: Vec3) -> Vec3:
    l = v_len(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-9 else (0.0, 0.0, 0.0)


def m_vec(m: Mat3, v: Vec3) -> Vec3:
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def m_mul(a: Mat3, b: Mat3) -> Mat3:
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
        for i in range(3)
    )  # type: ignore[return-value]


def m_T(m: Mat3) -> Mat3:
    return (
        (m[0][0], m[1][0], m[2][0]),
        (m[0][1], m[1][1], m[2][1]),
        (m[0][2], m[1][2], m[2][2]),
    )


def to_world(pos: Vec3, rot: Mat3, local_pt: Vec3) -> Vec3:
    return v_add(pos, m_vec(rot, local_pt))


def to_local(pos: Vec3, rot: Mat3, world_pt: Vec3) -> Vec3:
    return m_vec(m_T(rot), v_sub(world_pt, pos))


def point_to_segment_radial_and_t(pt: Vec3, p0: Vec3, p1: Vec3) -> tuple[float, float, float]:
    """Return (radial_dist, t_along_segment_in_ldu, seg_len)."""
    d = v_sub(p1, p0)
    L = v_len(d)
    if L < 1e-9:
        return (v_dist(pt, p0), 0.0, 0.0)
    u = (d[0] / L, d[1] / L, d[2] / L)
    rel = v_sub(pt, p0)
    t = v_dot(rel, u)
    proj = v_add(p0, v_scale(u, t))
    return (v_dist(pt, proj), t, L)


def segments_coaxial_overlap(
    a0: Vec3, a1: Vec3, b0: Vec3, b1: Vec3, max_radial: float = 2.0, min_cos: float = 0.985
) -> tuple[bool, float, float]:
    """Check if two 3D line segments are coaxial and overlap axially.
    Returns (is_match, radial_err, overlap_len).
    """
    da = v_sub(a1, a0)
    db = v_sub(b1, b0)
    la, lb = v_len(da), v_len(db)
    if la < 1e-6 or lb < 1e-6:
        return (False, 999.0, 0.0)
    ua = (da[0] / la, da[1] / la, da[2] / la)
    ub = (db[0] / lb, db[1] / lb, db[2] / lb)
    if abs(v_dot(ua, ub)) < min_cos:
        return (False, 999.0, 0.0)
    # Radial distance of b0 and b1 from line through a0 along ua
    r0, t0, _ = point_to_segment_radial_and_t(b0, a0, a1)
    r1, t1, _ = point_to_segment_radial_and_t(b1, a0, a1)
    rad = max(r0, r1)
    if rad > max_radial:
        return (False, rad, 0.0)
    lo = max(0.0, min(t0, t1))
    hi = min(la, max(t0, t1))
    ov = hi - lo
    return (ov > 0.5, rad, ov)


def is_90deg_rotation(rot: Mat3, tol: float = 0.02) -> bool:
    for r in rot:
        for v in r:
            if abs(v) > tol and abs(abs(v) - 1.0) > tol:
                return False
    return True


# =============================================================================
# Data Structures
# =============================================================================
@dataclass
class PlacedPart:
    idx: int
    submodel: str
    part: str
    color: int
    pos: Vec3
    rot: Mat3
    comment: str = ""


@dataclass
class StudPort:
    pos: Vec3       # Base of stud in local coords
    up: Vec3        # Outward stud normal (local -Y for normal stud)
    is_open: bool = False  # Hollow/open stud capable of accepting a 3.18mm bar


@dataclass
class HolePort:
    p0: Vec3        # Entry face center in local coords
    p1: Vec3        # Exit face center in local coords
    axis: Vec3      # Unit axis
    kind: str       # "pin" or "axle"
    length: float


@dataclass
class AntiStudSpec:
    y_bot: float
    valid_xz: list[tuple[float, float]]
    hx: float
    hz: float
    is_round_1x1: bool = False
    x_bounds: tuple[float, float] | None = None
    z_bounds: tuple[float, float] | None = None
    stepped_xyz: list[tuple[float, float, float]] = field(default_factory=list)


@dataclass
class JointEdge:
    a: int
    b: int
    kind: str       # STUD, PIN, AXLE, BAR_CLIP, BAR_SOCKET, HINGE, TOWBALL, TIRE_RIM, ENGINE, CLUTCH, GEAR_MESH
    detail: str
    error_ldu: float = 0.0


@dataclass
class Finding:
    severity: str   # "ERROR", "WARN", "INFO"
    code: str
    part_idx: int | None
    message: str


# =============================================================================
# LDraw Primitive Extractor (Studs, Pin Holes, Axle Holes)
# =============================================================================
_FILE_CACHE: dict[str, Path | None] = {}
_RAW_FEAT_CACHE: dict[str, tuple[list[StudPort], list[tuple[Vec3, Vec3, str]]]] = {}

PIN_HOLE_PRIMS = {
    "peghole.dat", "connhole.dat", "connhol2.dat", "connhol3.dat", "connhol4.dat",
    "connhol5.dat", "connhol6.dat", "connhol7.dat", "connhol8.dat", "connhol9.dat",
    "connhol10.dat", "connhol11.dat", "connhol12.dat", "connhol13.dat", "connhol14.dat",
    "connhol15.dat", "connhol16.dat", "connhol17.dat",
    "npeghole.dat", "npeghol2.dat", "npeghol3.dat", "npeghol4.dat", "npeghol5.dat",
    "npeghol6.dat", "npeghol7.dat", "npeghol8.dat", "npeghol9.dat", "npeghol10.dat",
    "npeghol11.dat", "npeghol12.dat", "npeghol13.dat", "npeghol14.dat", "npeghol15.dat",
    "npeghol16.dat", "npeghol17.dat", "npeghol18.dat", "npeghol19.dat",
}
AXLE_HOLE_PRIMS = {
    "axlehole.dat", "axlehol2.dat", "axlehol3.dat", "axlehol4.dat", "axlehol5.dat",
    "axlehol6.dat", "axlehol7.dat", "axlehol8.dat", "axlehol9.dat",
    "axl2hole.dat", "axl2hol2.dat", "axl2hol3.dat", "axl2hol8.dat", "axl2hol9.dat",
    "axl3hole.dat", "axl3hol2.dat", "axl3hol3.dat", "axl3hol6.dat", "axl3hol8.dat", "axl3hol9.dat",
    "axl4hol2.dat",
}
SOLID_STUD_PRIMS = {"stud.dat", "stud10.dat", "stud15.dat"}
OPEN_STUD_PRIMS = {"stud2.dat", "stud2a.dat", "stud3.dat"}


def _find_ldraw_file(name: str) -> Path | None:
    key = name.lower().replace("\\", "/")
    if key in _FILE_CACHE:
        return _FILE_CACHE[key]
    for sub in ("parts", "p", "parts/s", "p/48", "p/8"):
        p = LDRAW_DIR / sub / key
        if p.exists():
            _FILE_CACHE[key] = p
            return p
    _FILE_CACHE[key] = None
    return None


def _extract_raw_features(name: str, depth: int = 0) -> tuple[list[StudPort], list[tuple[Vec3, Vec3, str]]]:
    key = name.lower().replace("\\", "/")
    if key in _RAW_FEAT_CACHE:
        return _RAW_FEAT_CACHE[key]
    if depth > 14:
        return ([], [])

    base = key.split("/")[-1]
    studs: list[StudPort] = []
    holes: list[tuple[Vec3, Vec3, str]] = []

    if base == "stug10-2x2.dat":
        for sx in (-10.0, 10.0):
            for sz in (-10.0, 10.0):
                studs.append(StudPort((sx, 0.0, sz), (0.0, -1.0, 0.0), False))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)
    if base == "stug-2x1.dat":
        for sz in (-10.0, 10.0):
            studs.append(StudPort((0.0, 0.0, sz), (0.0, -1.0, 0.0), False))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)
    if base in SOLID_STUD_PRIMS:
        studs.append(StudPort((0.0, 0.0, 0.0), (0.0, -1.0, 0.0), False))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)
    if base in OPEN_STUD_PRIMS:
        studs.append(StudPort((0.0, 0.0, 0.0), (0.0, -1.0, 0.0), True))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)
    if base in PIN_HOLE_PRIMS:
        holes.append(((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), "pin"))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)
    if base in AXLE_HOLE_PRIMS:
        holes.append(((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), "axle"))
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)

    fp = _find_ldraw_file(key)
    if fp is None:
        _RAW_FEAT_CACHE[key] = (studs, holes)
        return (studs, holes)

    for line in fp.read_text(errors="ignore").splitlines():
        toks = line.split()
        if len(toks) >= 15 and toks[0] == "1":
            x, y, z = float(toks[2]), float(toks[3]), float(toks[4])
            m: Mat3 = (
                (float(toks[5]), float(toks[6]), float(toks[7])),
                (float(toks[8]), float(toks[9]), float(toks[10])),
                (float(toks[11]), float(toks[12]), float(toks[13])),
            )
            sub_ref = " ".join(toks[14:])
            sub_s, sub_h = _extract_raw_features(sub_ref, depth + 1)
            for sp in sub_s:
                rp = m_vec(m, sp.pos)
                rd = v_norm(m_vec(m, sp.up))
                # Ignore upside-down underside anti-stud primitives (stud3/stud4 tubes)
                if base.startswith("stud3") or base.startswith("stud4"):
                    continue
                studs.append(StudPort((x + rp[0], y + rp[1], z + rp[2]), rd, sp.is_open))
            for hp, hd, hkind in sub_h:
                rp = m_vec(m, hp)
                rd = v_norm(m_vec(m, hd))
                holes.append(((x + rp[0], y + rp[1], z + rp[2]), rd, hkind))

    _RAW_FEAT_CACHE[key] = (studs, holes)
    return (studs, holes)


_PART_PORTS_CACHE: dict[str, tuple[list[StudPort], list[HolePort]]] = {}

# Parts whose LDraw primitives omit or scale axle/pin hole segments differently — add explicit exact holes!
EXPLICIT_HOLES: dict[str, list[tuple[Vec3, Vec3, str]]] = {
    # Axle sockets & through-holes
    "32013": [((0, 0, -30), (0, 0, -10), "axle"), ((-10, 0, 0), (10, 0, 0), "pin")],
    "32016": [
        ((0, 0, -30), (0, 0, -10), "axle"),
        ((0, -3.827, 9.239), (0, -11.481, 27.716), "axle"),
        ((-10, 0, 0), (10, 0, 0), "pin"),
    ],
    "32039": [((0, 0, -10), (0, 0, 10), "axle"), ((-10, 0, -20), (10, 0, -20), "axle")],
    "6536":  [((-10, 0, 0), (10, 0, 0), "axle"), ((0, 20, -10), (0, 20, 10), "pin")],
    "59443": [((0, 0, -20), (0, 0, 20), "axle")],
    "61903": [((0, 0, -30), (0, 0, -10), "axle"), ((0, 0, 10), (0, 0, 30), "axle")],
    "62520": [((0, 0, 10), (0, 0, 30), "axle")],
    "62462": [((-20, 0, 0), (20, 0, 0), "pin")],
    "6641":  [((-10, 0, -20), (10, 0, -20), "axle"), ((0, 0, -11), (0, 0, 6), "axle")],
    "15100": [((0, -10, 0), (0, 10, 0), "pin")],
    "22961": [((0, -10, 0), (0, 10, 0), "pin")],
    "87082": [((0, -10, 0), (0, 10, 0), "pin")],
    "3709":  [((-20, 0, 0), (-20, 8, 0), "pin"), ((0, 0, 0), (0, 8, 0), "pin"), ((20, 0, 0), (20, 8, 0), "pin")],
    "3709b": [((-20, 0, 0), (-20, 8, 0), "pin"), ((0, 0, 0), (0, 8, 0), "pin"), ((20, 0, 0), (20, 8, 0), "pin")],
    "18948": [((0, 0, -30), (0, 0, 30), "axle")],
    "18946": [((0, 0, -10), (0, 0, 10), "pin")],   # Free-spinning clutch gear rides on 18948 / pin
    "3713":  [((0, 0, -10), (0, 0, 10), "axle")],
    "32123b":[((0, 0, -5), (0, 0, 5), "axle")],
    "2819":  [((0, 0, 0), (0, 20, 0), "axle")],
    "15038": [((0, 0, -20), (0, 0, 20), "axle")],
    "56145": [((0, 0, -20), (0, 0, 20), "axle")],
    "42610": [((0, 0, -10), (0, 0, 10), "axle")],
    "86652": [((0, 0, -15), (0, 0, 13), "axle")],
    "62821": [((0, 0, -30), (0, 0, 30), "pin")],   # Differential carrier rides on axle/pin through outer hubs
    "6589":  [((0, 0, -10), (0, 0, 10), "axle")],
    "32270": [((0, 0, -10), (0, 0, 10), "axle")],
    "32269": [((0, 0, -10), (0, 0, 10), "axle")],
    "94925": [((0, 0, -10), (0, 0, 10), "axle")],
    "3648b": [((0, 0, -10), (0, 0, 10), "axle")],
    "10928": [((0, 0, -10), (0, 0, 10), "axle")],
    "27938": [((0, 0, -10), (0, 0, 10), "axle")],
    "32072": [((0, 0, -10), (0, 0, 10), "axle")],
    "4185":  [
        ((0, 0, -10), (0, 0, 10), "axle"),
        ((0, 20, -10), (0, 20, 10), "pin"), ((0, -20, -10), (0, -20, 10), "pin"),
        ((17.3205, 10, -10), (17.3205, 10, 10), "pin"), ((-17.3205, 10, -10), (-17.3205, 10, 10), "pin"),
        ((17.3205, -10, -10), (17.3205, -10, 10), "pin"), ((-17.3205, -10, -10), (-17.3205, -10, 10), "pin"),
    ],
    "3941":  [((0, 0, 0), (0, 24, 0), "axle")],
    "4032":  [((0, 0, 0), (0, 8, 0), "axle")],
    "3062b": [((0, 0, 0), (0, 24, 0), "pin")],    # Hollow 1x1 round brick fits axle/bar through center!
    "2853a": [((0, 0, -20), (0, 0, -10), "axle")],
    "2854":  [((-10, 0, -10), (-10, 0, 0), "axle"), ((10, 0, 0), (10, 0, 10), "axle")],
    "60483": [((0, -10, 0), (0, 10, 0), "axle"), ((0, -10, 20), (0, 10, 20), "pin")],
    "6632":  [((0, -5, 0), (0, 5, 0), "axle"), ((0, -5, 20), (0, 5, 20), "pin"), ((0, -5, 40), (0, 5, 40), "axle")],
    "32017": [((0, -5, z), (0, 5, z), "pin") for z in (-40, -20, 0, 20, 40)],
    "32140": [
        ((0, -10, 0), (0, 10, 0), "axle"),
        ((0, -10, 20), (0, 10, 20), "pin"),
        ((0, -10, 40), (0, 10, 40), "pin"),
        ((0, -10, 60), (0, 10, 60), "pin"),
        ((20, -10, 60), (20, 10, 60), "pin"),
    ],
    "31794": [((-10, 0, z), (10, 0, z), "pin") for z in (0, -20, -40, -60)],
    "64179": (
        # Vertical holes along Y at X=±40, Z=-60..+60 and X=±20,0, Z=±60
        [((x, -10, z), (x, 10, z), "pin") for x in (-40, 40) for z in (-60, -40, -20, 0, 20, 40, 60)]
        + [((x, -10, z), (x, 10, z), "pin") for x in (-20, 0, 20) for z in (-60, 60)]
        # Horizontal holes along X at X=±40, Z=-40,0,+40 (note: 64179 ONLY has horizontal X-holes at Z=-40, 0, +40!)
        + [((x - 10, 0, z), (x + 10, 0, z), "pin") for x in (-40, 40) for z in (-40, 0, 40)]
        # Horizontal holes along Z at X=-20,0,+20, Z=±60
        + [((x, 0, z - 10), (x, 0, z + 10), "pin") for x in (-20, 0, 20) for z in (-60, 60)]
    ),
    "3700":  [((0, 10, -10), (0, 10, 10), "pin")],
    "32000": [((x, 10, -10), (x, 10, 10), "pin") for x in (-10, 10)],
    "6541":  [((0, 10, -10), (0, 10, 10), "pin")],
    "3701":  [((x, 10, -10), (x, 10, 10), "pin") for x in (-20, 0, 20)],
    "3894":  [((x, 10, -10), (x, 10, 10), "pin") for x in (-40, -20, 0, 20, 40)],
    "3702":  [((x, 10, -10), (x, 10, 10), "pin") for x in (-60, -40, -20, 0, 20, 40, 60)],
    "3895":  [((x, 10, -10), (x, 10, 10), "pin") for x in range(-100, 101, 20)],
    # 2850b engine cylinder: solid side cheeks span Z=[-20,+20] (40 LDU) around the recessed X=±20, Y=26 lug pin holes
    "2850b": [((-20, 26, -20), (-20, 26, 20), "pin"), ((20, 26, -20), (20, 26, 20), "pin")],
    "32526": (
        [((0, -10, z), (0, 10, z), "pin") for z in (0, 20, 40, 60, 80)]
        + [((x, -10, 80), (x, 10, 80), "pin") for x in (20, 40)]
    ),
    "57585": [((0, -10, 0), (0, 10, 0), "axle")],
    "3749":  [],
    "43093": [],
    # Straight Technic beams (LDraw local Y is hole axis, Z is beam length!)
    "32523": [((0, -10, z), (0, 10, z), "pin") for z in (-20, 0, 20)],
    "32316": [((0, -10, z), (0, 10, z), "pin") for z in (-40, -20, 0, 20, 40)],
    "32524": [((0, -10, z), (0, 10, z), "pin") for z in (-60, -40, -20, 0, 20, 40, 60)],
    "40490": [((0, -10, z), (0, 10, z), "pin") for z in (-80, -60, -40, -20, 0, 20, 40, 60, 80)],
    "32525": [((0, -10, z), (0, 10, z), "pin") for z in (-100, -80, -60, -40, -20, 0, 20, 40, 60, 80, 100)],
    "41239": [((0, -10, z), (0, 10, z), "pin") for z in (-120, -100, -80, -60, -40, -20, 0, 20, 40, 60, 80, 100, 120)],
    "32278": [((0, -10, z), (0, 10, z), "pin") for z in (-140, -120, -100, -80, -60, -40, -20, 0, 20, 40, 60, 80, 100, 120, 140)],
}

# Explicit studs for parts whose LDraw subparts use custom cylinders instead of stud.dat (e.g. 2850b top studs)
EXPLICIT_STUDS: dict[str, list[StudPort]] = {
    "2850b": [
        StudPort((x, 0.0, z), (0.0, -1.0, 0.0), True)
        for x in (-10.0, 10.0)
        for z in (-10.0, 10.0)
    ],
    "4274": [StudPort((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), True)],
    "89678": [StudPort((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), True)],
}

# Parts that are pure pins (do NOT treat their own internal cavities as receiving pin holes!)
PIN_ONLY_PARTS = {"2780", "3673", "6558", "32556", "4274", "89678", "3749", "43093"}

# Pin segments: list of (seg_center, seg_axis, seg_half_len, label)
PIN_SEGMENTS: dict[str, list[tuple[Vec3, Vec3, float, str]]] = {
    "2780":  [((-10, 0, 0), (1, 0, 0), 9.0, "left-1L"), ((10, 0, 0), (1, 0, 0), 9.0, "right-1L")],
    "3673":  [((-10, 0, 0), (1, 0, 0), 9.0, "left-1L"), ((10, 0, 0), (1, 0, 0), 9.0, "right-1L")],
    "3749":  [((-10, 0, 0), (1, 0, 0), 9.0, "pin-1L")],
    "43093": [((-10, 0, 0), (1, 0, 0), 9.0, "pin-1L")],
    "6558":  [
        ((-20, 0, 0), (1, 0, 0), 9.0, "short-1L"),
        ((0, 0, 0),   (1, 0, 0), 9.0, "mid-1L"),
        ((20, 0, 0),  (1, 0, 0), 9.0, "long-1L"),
    ],
    "32556": [
        ((-20, 0, 0), (1, 0, 0), 9.0, "short-1L"),
        ((0, 0, 0),   (1, 0, 0), 9.0, "mid-1L"),
        ((20, 0, 0),  (1, 0, 0), 9.0, "long-1L"),
    ],
    "4274":  [((-10, 0, 0), (1, 0, 0), 9.0, "pin-1L")],
    "89678": [((-10, 0, 0), (1, 0, 0), 9.0, "pin-1L")],
    "15100": [((20, 0, 0), (1, 0, 0), 9.0, "pin-1L")],
    "87082": [((-20, 0, 0), (1, 0, 0), 9.0, "left-1L"), ((20, 0, 0), (1, 0, 0), 9.0, "right-1L")],
}

# Axle segments: (p0, p1) in local coords
AXLE_SEGMENTS: dict[str, tuple[Vec3, Vec3]] = {
    "32062": ((-19.5, 0, 0), (19.5, 0, 0)),
    "4519":  ((-29.5, 0, 0), (29.5, 0, 0)),
    "3705":  ((-39.5, 0, 0), (39.5, 0, 0)),
    "32073": ((-49.5, 0, 0), (49.5, 0, 0)),
    "3706":  ((-59.5, 0, 0), (59.5, 0, 0)),
    "44294": ((-69.5, 0, 0), (69.5, 0, 0)),
    "3707":  ((-79.5, 0, 0), (79.5, 0, 0)),
    "60485": ((-89.5, 0, 0), (89.5, 0, 0)),
    "3737":  ((-99.5, 0, 0), (99.5, 0, 0)),
    "3708":  ((-119.5, 0, 0), (119.5, 0, 0)),
    "2736":  ((0.0, 0, 0), (17.5, 0, 0)),
    "3749":  ((0.0, 0, 0), (19.5, 0, 0)),
    "43093": ((0.0, 0, 0), (19.5, 0, 0)),
    "22961": ((10.5, 0, 0), (29.5, 0, 0)),
}

# Multi-axle hubs (e.g. 57585 with 3 radial 120-deg male axles)
MULTI_AXLE_SEGMENTS: dict[str, list[tuple[Vec3, Vec3]]] = {
    "57585": [
        ((0.0, 0.0, 10.0), (0.0, 0.0, 29.5)),
        ((8.66025, 0.0, -5.0), (25.5477, 0.0, -14.75)),
        ((-8.66025, 0.0, -5.0), (-25.5477, 0.0, -14.75)),
    ],
}

# Axle-driven parts that MUST have a coaxial axle passing through their axle hole
AXLE_REQUIRED_PARTS = {
    "94925", "3648b", "32270", "32269", "6589", "10928", "27938", "32072",
    "3713", "32123b", "2819", "15038", "56145", "42610", "86652",
    "18948", "59443", "2853a", "57585",
}

# Bars: list of (p0, p1, is_structural_bar)
BAR_SEGMENTS: dict[str, list[tuple[Vec3, Vec3, bool]]] = {
    "87994":  [((0, 0, 0), (0, 60, 0), True)],
    "30374":  [((0, 0, 0), (0, 80, 0), True)],
    "2540":   [((-20, 2, -20), (20, 2, -20), False)],   # Handle bar on plate
    "60478":  [((30, 2, -4), (30, 2, 4), False)],       # End handle bar on 1x2 plate
    "48729b": [((0, 6, 0), (0, 31, 0), False)],         # Bar shaft of clip-with-bar
}

# Clip jaws: list of (p0, p1) along gripped bar centerline in local coords
CLIP_JAWS: dict[str, list[tuple[Vec3, Vec3]]] = {
    "61252":  [((-5, 2, -20), (5, 2, -20))],
    "11090":  [((0, 0, -5), (0, 0, 5))],
    "48729b": [((0, 0, -5), (0, 0, 5))],
    "15712":  [((0, -6, -4), (0, -6, 4))],
}

# Bar sockets (open studs / tubes that accept a 3.18mm bar coaxially)
BAR_SOCKETS: dict[str, list[tuple[Vec3, Vec3]]] = {
    "85861": [((0, -4, 0), (0, 8, 0))],
    "11090": [((0, 10, 0), (0, 30, 0))],
    "4274":  [((-10, 0, 0), (4, 0, 0))],
    "89678": [((-10, 0, 0), (4, 0, 0))],
    "3062b": [((0, -4, 0), (0, 24, 0))],
    "4599b": [((0, -4, 0), (0, 24, 0))],
}

# Tire <-> Rim pairing & local center/axis
TIRE_PARTS = {"23798", "70695", "61254", "32019"}
RIM_PARTS = {"15038", "56145", "42610", "86652"}
VALID_TIRE_RIM = {
    ("23798", "15038"),
    ("70695", "56145"),
    ("61254", "42610"),
    ("32019", "86652"),
}

# Gear pitch radii in LDU (1 stud = 20 LDU; pitch_radius = teeth * 1.25 LDU for standard LEGO spur/bevel gears)
# Kind: "spur", "bevel", "worm", "diff", "knob"
GEAR_SPECS: dict[str, tuple[str, float, Vec3]] = {
    "10928": ("spur",  10.0, (0, 0, 1)),   # 8T
    "32270": ("bevel", 15.0, (0, 0, 1)),   # 12T double bevel
    "6589":  ("bevel", 15.0, (0, 0, 1)),   # 12T bevel
    "94925": ("spur",  20.0, (0, 0, 1)),   # 16T
    "18946": ("spur",  20.0, (0, 0, 1)),   # 16T clutch
    "32269": ("bevel", 25.0, (0, 0, 1)),   # 20T double bevel
    "3648b": ("spur",  30.0, (0, 0, 1)),   # 24T
    "62821": ("diff",  35.0, (0, 0, 1)),   # 28T bevel differential
    "27938": ("worm",  10.0, (0, 0, 1)),   # 1L worm
    "32072": ("knob",  20.0, (0, 0, 1)),   # 4-tooth knob wheel
}

# Exact System anti-stud specifications
def get_antistud_spec(pid: str) -> AntiStudSpec | None:
    p = pid.lower().replace(".dat", "")
    specs: dict[str, AntiStudSpec] = {
        # Plates (y_bot = 8)
        "3024":  AntiStudSpec(8, [(0, 0)], 10, 10),
        "3023":  AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        "3623":  AntiStudSpec(8, [(-20, 0), (0, 0), (20, 0)], 30, 10),
        "3710":  AntiStudSpec(8, [(-30, 0), (-10, 0), (10, 0), (30, 0)], 40, 10),
        "3666":  AntiStudSpec(8, [(-50, 0), (-30, 0), (-10, 0), (10, 0), (30, 0), (50, 0)], 60, 10),
        "3460":  AntiStudSpec(8, [(-70 + 20 * i, 0) for i in range(8)], 80, 10),
        "4477":  AntiStudSpec(8, [(-90 + 20 * i, 0) for i in range(10)], 100, 10),
        "60479": AntiStudSpec(8, [(-110 + 20 * i, 0) for i in range(12)], 120, 10),
        "3022":  AntiStudSpec(8, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "3021":  AntiStudSpec(8, [(x, z) for x in (-20, 0, 20) for z in (-10, 10)] + [(-10, 0), (10, 0)], 30, 20),
        "3020":  AntiStudSpec(8, [(x, z) for x in (-30, -10, 10, 30) for z in (-10, 10)] + [(-20, 0), (0, 0), (20, 0)], 40, 20),
        "3709":  AntiStudSpec(8, [(x, z) for x in (-30, -10, 10, 30) for z in (-10, 10)] + [(-20, 0), (0, 0), (20, 0)], 40, 20),
        "3709b": AntiStudSpec(8, [(x, z) for x in (-30, -10, 10, 30) for z in (-10, 10)] + [(-20, 0), (0, 0), (20, 0)], 40, 20),
        "3795":  AntiStudSpec(8, [(x, z) for x in (-50, -30, -10, 10, 30, 50) for z in (-10, 10)] + [(-40 + 20 * i, 0) for i in range(5)], 60, 20),
        "3034":  AntiStudSpec(8, [(x, z) for x in range(-70, 71, 20) for z in (-10, 10)] + [(x, 0) for x in range(-60, 61, 20)], 80, 20),
        "3032":  AntiStudSpec(8, [(x, z) for x in (-50, -30, -10, 10, 30, 50) for z in (-30, -10, 10, 30)] + [(x, z) for x in (-40, -20, 0, 20, 40) for z in (-20, 0, 20)], 60, 40),
        "15573": AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        "18674": AntiStudSpec(8, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "6141":  AntiStudSpec(8, [(0, 0)], 10, 10, True),
        "85861": AntiStudSpec(8, [(0, 0)], 10, 10, True),
        "4032":  AntiStudSpec(8, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "4740":  AntiStudSpec(8, [(0, 0)], 20, 20),  # ONLY center stud!
        "2540":  AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        "60478": AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        "61252": AntiStudSpec(8, [(0, 0)], 10, 10),
        "49668": AntiStudSpec(8, [(0, 0)], 10, 10),
        "3957b": AntiStudSpec(8, [(0, 0)], 10, 10, True),
        # Tiles (y_bot = 8)
        "3070b": AntiStudSpec(8, [(0, 0)], 10, 10),
        "15712": AntiStudSpec(8, [(0, 0)], 10, 10),
        "3069b": AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        "63864": AntiStudSpec(8, [(-20, 0), (0, 0), (20, 0)], 30, 10),
        "2431":  AntiStudSpec(8, [(-30, 0), (-10, 0), (10, 0), (30, 0)], 40, 10),
        "6636":  AntiStudSpec(8, [(-50, 0), (-30, 0), (-10, 0), (10, 0), (30, 0), (50, 0)], 60, 10),
        "4162":  AntiStudSpec(8, [(-70 + 20 * i, 0) for i in range(8)], 80, 10),
        "3068b": AntiStudSpec(8, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "2412b": AntiStudSpec(8, [(-10, 0), (10, 0)], 20, 10),
        # Bricks (y_bot = 24)
        "3005":  AntiStudSpec(24, [(0, 0)], 10, 10),
        "3004":  AntiStudSpec(24, [(-10, 0), (10, 0)], 20, 10),
        "3622":  AntiStudSpec(24, [(-20, 0), (0, 0), (20, 0)], 30, 10),
        "3010":  AntiStudSpec(24, [(-30, 0), (-10, 0), (10, 0), (30, 0)], 40, 10),
        "3009":  AntiStudSpec(24, [(-50, 0), (-30, 0), (-10, 0), (10, 0), (30, 0), (50, 0)], 60, 10),
        "3008":  AntiStudSpec(24, [(-70 + 20 * i, 0) for i in range(8)], 80, 10),
        "3003":  AntiStudSpec(24, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "87087": AntiStudSpec(24, [(0, 0)], 10, 10),
        "3941":  AntiStudSpec(24, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20),
        "3062b": AntiStudSpec(24, [(0, 0)], 10, 10, True),
        "3937":  AntiStudSpec(24, [(-10, 0), (10, 0)], 20, 10),
        "4599b": AntiStudSpec(24, [(0, 0)], 10, 10, True),
        "3700":  AntiStudSpec(24, [(-10, 0), (10, 0)], 20, 10),
        "32000": AntiStudSpec(24, [(-10, 0), (10, 0)], 20, 10),
        "6541":  AntiStudSpec(24, [(0, 0)], 10, 10),
        "3701":  AntiStudSpec(24, [(-30, 0), (-10, 0), (10, 0), (30, 0)], 40, 10),
        "3894":  AntiStudSpec(24, [(-50 + 20 * i, 0) for i in range(6)], 60, 10),
        "3702":  AntiStudSpec(24, [(-70 + 20 * i, 0) for i in range(8)], 80, 10),
        "3895":  AntiStudSpec(24, [(-110 + 20 * i, 0) for i in range(12)], 120, 10),
        # Curved & Cheese Slopes (y_bot = 0; 11477 & 15068 have 1-plate stepped y=-8 tall-end anti-stud wells!)
        "11477": AntiStudSpec(0, [(0, -10), (0, 10)], 10, 20, stepped_xyz=[(0, -8, 10)]),
        "15068": AntiStudSpec(0, [(-10, -10), (10, -10), (-10, 10), (10, 10), (0, 0)], 20, 20, stepped_xyz=[(-10, -8, 10), (10, -8, 10)]),
        "54200": AntiStudSpec(0, [(0, 0)], 10, 10),
        "85984": AntiStudSpec(0, [(-10, 0), (10, 0)], 20, 10),
        "24201": AntiStudSpec(0, [(0, -10), (0, 10)], 10, 20),
        # Wedges 41747/41748 (y_bot = 24, exact asymmetric footprint X[-30..10]/[-10..30], Z[-100..20])
        "41747": AntiStudSpec(24, [(x, z) for x in (-20, 0) for z in (-90, -70, -50, -30, -10, 10)] + [(-10, z) for z in (-80, -60, -40, -20, 0)], 30, 100, False, (-30.0, 10.0), (-100.0, 20.0)),
        "41748": AntiStudSpec(24, [(x, z) for x in (0, 20) for z in (-90, -70, -50, -30, -10, 10)] + [(10, z) for z in (-80, -60, -40, -20, 0)], 30, 100, False, (-10.0, 30.0), (-100.0, 20.0)),
    }
    return specs.get(p)


def get_part_ports(part_id: str) -> tuple[list[StudPort], list[HolePort]]:
    pid = part_id.lower().replace(".dat", "")
    if pid in _PART_PORTS_CACHE:
        return _PART_PORTS_CACHE[pid]

    raw_studs, raw_holes = _extract_raw_features(f"{pid}.dat")
    # Deduplicate studs within 0.5 LDU
    studs: list[StudPort] = []
    for sp in list(raw_studs) + EXPLICIT_STUDS.get(pid, []):
        if not any(v_dist(sp.pos, e.pos) < 0.5 and v_dot(sp.up, e.up) > 0.95 for e in studs):
            studs.append(sp)

    holes: list[HolePort] = []
    if pid in EXPLICIT_HOLES:
        for p0, p1, hkind in EXPLICIT_HOLES[pid]:
            d = v_sub(p1, p0)
            L = v_len(d)
            holes.append(HolePort(p0, p1, v_norm(d), hkind, L))
    elif pid not in PIN_ONLY_PARTS:
        # Collapse raw hole primitives into coaxial clusters
        used = [False] * len(raw_holes)
        for i, (hp, hd, hkind) in enumerate(raw_holes):
            if used[i]:
                continue
            used[i] = True
            cluster = [hp]
            for j in range(i + 1, len(raw_holes)):
                if used[j] or raw_holes[j][2] != hkind:
                    continue
                hp2, hd2, _ = raw_holes[j]
                if abs(v_dot(hd, hd2)) < 0.98:
                    continue
                dv = v_sub(hp2, hp)
                along = v_dot(dv, hd)
                rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
                if rad < 1.5 and abs(along) <= 22.0:
                    used[j] = True
                    cluster.append(hp2)
            ts = [v_dot(v_sub(c, hp), hd) for c in cluster]
            t_min, t_max = min(ts), max(ts)
            if t_max - t_min < 2.0:
                t_min -= 10.0
                t_max += 10.0
            p0 = v_add(hp, v_scale(hd, t_min))
            p1 = v_add(hp, v_scale(hd, t_max))
            holes.append(HolePort(p0, p1, hd, hkind, t_max - t_min))

    _PART_PORTS_CACHE[pid] = (studs, holes)
    return (studs, holes)


# =============================================================================
# MPD Flattener
# =============================================================================
def parse_mpd(path: Path) -> list[PlacedPart]:
    subs: dict[str, list[tuple[int, Vec3, Mat3, str, str]]] = {}
    cur: str | None = None
    first: str | None = None
    prev_comment = ""

    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.upper().startswith("0 FILE "):
            cur = s[7:].strip().lower()
            if first is None:
                first = cur
            subs[cur] = []
            prev_comment = ""
        elif s.startswith("0 //"):
            prev_comment = s[4:].strip()
        elif s.startswith("1 ") and cur is not None:
            toks = s.split()
            if len(toks) >= 15:
                col = int(toks[1])
                pos: Vec3 = (float(toks[2]), float(toks[3]), float(toks[4]))
                rot: Mat3 = (
                    (float(toks[5]), float(toks[6]), float(toks[7])),
                    (float(toks[8]), float(toks[9]), float(toks[10])),
                    (float(toks[11]), float(toks[12]), float(toks[13])),
                )
                ref = " ".join(toks[14:]).lower()
                subs[cur].append((col, pos, rot, ref, prev_comment))
                prev_comment = ""

    assert first is not None, f"Empty MPD: {path}"
    placed: list[PlacedPart] = []

    def flatten(name: str, p0: Vec3, r0: Mat3, stack: list[str]) -> None:
        for col, pos, rot, ref, cmt in subs[name]:
            wp = to_world(p0, r0, pos)
            wr = m_mul(r0, rot)
            if ref in subs:
                flatten(ref, wp, wr, stack + [ref.replace(".ldr", "")])
            else:
                placed.append(
                    PlacedPart(
                        idx=len(placed),
                        submodel=stack[-1],
                        part=ref.replace(".dat", ""),
                        color=col,
                        pos=wp,
                        rot=wr,
                        comment=cmt,
                    )
                )

    flatten(first, (0.0, 0.0, 0.0), IDENTITY, [first.replace(".ldr", "")])
    return placed


# =============================================================================
# Full Realistic LEGO Connection Verifier
# =============================================================================
@dataclass
class AuditReport:
    model_name: str
    part_count: int
    edges: list[JointEdge] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    islands: list[list[int]] = field(default_factory=list)
    joint_counts: dict[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "ERROR"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "WARN"]


def _part_label(p: PlacedPart) -> str:
    c = f" ({p.comment})" if p.comment else ""
    return f"#{p.idx} {p.submodel}:{p.part}{c} @ ({p.pos[0]:.1f},{p.pos[1]:.1f},{p.pos[2]:.1f})"


def verify_model_connections(path: Path, *, strict_rigidity: bool = False) -> AuditReport:
    parts = parse_mpd(path)
    return verify_parts_connections(
        parts,
        model_name=path.name,
        is_standalone_impl=path.name.startswith("impl_"),
        strict_rigidity=strict_rigidity,
    )


def verify_parts_connections(
    parts: list[PlacedPart],
    model_name: str = "model",
    *,
    is_standalone_impl: bool = False,
    strict_rigidity: bool = False,
) -> AuditReport:
    report = AuditReport(model_name=model_name, part_count=len(parts))

    # Precompute world-space studs, holes, bars, clips, bar-sockets
    world_studs: list[tuple[int, Vec3, Vec3, bool]] = []      # (part_idx, wpos, wup, is_open)
    world_holes: list[tuple[int, Vec3, Vec3, Vec3, str]] = [] # (part_idx, wp0, wp1, waxis, kind)
    world_bars: list[tuple[int, Vec3, Vec3, bool]] = []       # (part_idx, wp0, wp1, is_structural)
    world_clips: list[tuple[int, Vec3, Vec3]] = []            # (part_idx, wp0, wp1)
    world_sockets: list[tuple[int, Vec3, Vec3]] = []          # (part_idx, wp0, wp1)

    for p in parts:
        studs, holes = get_part_ports(p.part)
        for sp in studs:
            world_studs.append((p.idx, to_world(p.pos, p.rot, sp.pos), v_norm(m_vec(p.rot, sp.up)), sp.is_open))
        for hp in holes:
            wp0 = to_world(p.pos, p.rot, hp.p0)
            wp1 = to_world(p.pos, p.rot, hp.p1)
            world_holes.append((p.idx, wp0, wp1, v_norm(v_sub(wp1, wp0)), hp.kind))
        for bp0, bp1, is_str in BAR_SEGMENTS.get(p.part, []):
            world_bars.append((p.idx, to_world(p.pos, p.rot, bp0), to_world(p.pos, p.rot, bp1), is_str))
        for cp0, cp1 in CLIP_JAWS.get(p.part, []):
            world_clips.append((p.idx, to_world(p.pos, p.rot, cp0), to_world(p.pos, p.rot, cp1)))
        for sp0, sp1 in BAR_SOCKETS.get(p.part, []):
            world_sockets.append((p.idx, to_world(p.pos, p.rot, sp0), to_world(p.pos, p.rot, sp1)))

    edges: list[JointEdge] = []
    edge_dedup: set[tuple[int, int, str]] = set()

    def add_edge(a: int, b: int, kind: str, detail: str, err: float = 0.0) -> None:
        if a == b:
            return
        key = (min(a, b), max(a, b), kind)
        if key not in edge_dedup:
            edge_dedup.add(key)
            edges.append(JointEdge(a, b, kind, detail, err))

    # -------------------------------------------------------------------------
    # 1. STUD <-> ANTI-STUD (Exact seating + underside stud-clash detection!)
    # -------------------------------------------------------------------------
    for p in parts:
        spec = get_antistud_spec(p.part)
        if spec is None:
            continue
        clashes: list[str] = []
        for si, spos, sup, _ in world_studs:
            if si == p.idx:
                continue
            ls = to_local(p.pos, p.rot, spos)
            ld = m_vec(m_T(p.rot), sup)
            # Stud pointing UP (-Y in p's frame) into p's underside at y_bot (or stepped_xyz cavity)
            if ld[1] < -0.96 and abs(ls[1] - spec.y_bot) < 2.2:
                if spec.is_round_1x1:
                    in_foot = math.hypot(ls[0], ls[2]) < 13.8
                elif spec.x_bounds and spec.z_bounds:
                    in_foot = (
                        spec.x_bounds[0] - 3.5 < ls[0] < spec.x_bounds[1] + 3.5
                        and spec.z_bounds[0] - 3.5 < ls[2] < spec.z_bounds[1] + 3.5
                    )
                else:
                    in_foot = abs(ls[0]) < spec.hx + 3.5 and abs(ls[2]) < spec.hz + 3.5
                if not in_foot:
                    continue
                best_err = min(math.hypot(ls[0] - vx, ls[2] - vz) for vx, vz in spec.valid_xz)
                if best_err <= 1.6:
                    add_edge(si, p.idx, "STUD", f"stud->{p.part}@({ls[0]:.0f},{ls[2]:.0f})", best_err)
                else:
                    clashes.append(f"{parts[si].part}@local({ls[0]:.1f},{ls[2]:.1f})")
            elif ld[1] < -0.96 and spec.stepped_xyz:
                for sx_c, sy_c, sz_c in spec.stepped_xyz:
                    if abs(ls[1] - sy_c) < 2.2:
                        err = math.hypot(ls[0] - sx_c, ls[2] - sz_c)
                        if err <= 1.6:
                            add_edge(si, p.idx, "STUD", f"stud->{p.part}@({ls[0]:.0f},{ls[1]:.0f},{ls[2]:.0f})", err)
                            break
        if clashes:
            report.findings.append(
                Finding("ERROR", "STUD_CLASH", p.idx, f"{_part_label(p)} bottom hit by off-grid/blocked studs: {', '.join(clashes)}")
            )

    # 1b. Stud-vs-Stud direct collision check (two studs protruding into the same 4-LDU volume)
    for i in range(len(world_studs)):
        pi, pos_i, up_i, _ = world_studs[i]
        tip_i = v_add(pos_i, v_scale(up_i, 2.0))
        for j in range(i + 1, len(world_studs)):
            pj, pos_j, up_j, _ = world_studs[j]
            if pi == pj:
                continue
            if abs(pos_i[0] - pos_j[0]) > 12.0 or abs(pos_i[1] - pos_j[1]) > 12.0 or abs(pos_i[2] - pos_j[2]) > 12.0:
                continue
            tip_j = v_add(pos_j, v_scale(up_j, 2.0))
            if v_dist(tip_i, tip_j) < 6.5 and v_dot(up_i, up_j) < -0.5:
                report.findings.append(
                    Finding("ERROR", "STUD_INTERFERENCE", pi, f"Opposing stud clash: {_part_label(parts[pi])} <-> {_part_label(parts[pj])}")
                )

    # -------------------------------------------------------------------------
    # 2. PIN <-> PIN-HOLE (Every 1L segment must enter a coaxial real pin-hole,
    #    and no two distinct pins may occupy the exact same pin-hole cavity!)
    # -------------------------------------------------------------------------
    pin_hole_occupants: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for p in parts:
        segs = PIN_SEGMENTS.get(p.part)
        if not segs:
            continue
        engaged_parts_all: set[int] = set()
        for seg_c, seg_ax, half_l, seg_label in segs:
            wc = to_world(p.pos, p.rot, seg_c)
            wax = v_norm(m_vec(p.rot, seg_ax))
            wp0 = v_add(wc, v_scale(wax, -half_l))
            wp1 = v_add(wc, v_scale(wax, half_l))
            seg_hits: list[tuple[int, float]] = []
            for h_idx, (hi, hp0, hp1, hax, hkind) in enumerate(world_holes):
                if hi == p.idx:
                    continue
                if hkind != "pin":
                    # Friction/standard pins CANNOT go into axle-only cross-holes!
                    continue
                ok, rad, ov = segments_coaxial_overlap(wp0, wp1, hp0, hp1, max_radial=2.0, min_cos=0.98)
                if ok and ov >= 4.0:
                    seg_hits.append((hi, rad))
                    engaged_parts_all.add(hi)
                    pin_hole_occupants[h_idx].append((p.idx, seg_label))
                    add_edge(p.idx, hi, "PIN", f"{p.part}({seg_label})->{parts[hi].part}", rad)
            if not seg_hits:
                # Special valid case: standalone implement quick-hitch 15100 pin waiting for tractor hitch eye!
                is_external_hitch = (
                    p.part == "15100"
                    and "quick-hitch" in p.comment.lower()
                    and is_standalone_impl
                )
                is_ackerschiene = (
                    p.part == "15100"
                    and "ackerschiene" in p.comment.lower()
                    and is_standalone_impl
                )
                if is_external_hitch or is_ackerschiene:
                    report.findings.append(
                        Finding("INFO", "EXTERNAL_HITCH_PORT", p.idx, f"Standalone implement coupler pin ready for tractor: {_part_label(p)}")
                    )
                else:
                    report.findings.append(
                        Finding("ERROR", "PIN_EMPTY_SEGMENT", p.idx, f"{_part_label(p)} segment '{seg_label}' @ ({wc[0]:.1f},{wc[1]:.1f},{wc[2]:.1f}) has NO aligned pin hole!")
                    )
        if p.part in ("2780", "3673", "6558") and len(engaged_parts_all) < 2:
            report.findings.append(
                Finding("ERROR", "PIN_SINGLE_PART", p.idx, f"{_part_label(p)} only engages {len(engaged_parts_all)} part(s) (must join >=2 parts!)")
            )

    for h_idx, occ in pin_hole_occupants.items():
        distinct_pins = sorted({pi for pi, _ in occ})
        if len(distinct_pins) > 1:
            hi, hp0, hp1, _, _ = world_holes[h_idx]
            hmid = v_scale(v_add(hp0, hp1), 0.5)
            desc = " & ".join(_part_label(parts[pi]) for pi in distinct_pins)
            report.findings.append(
                Finding(
                    "ERROR",
                    "DOUBLE_PIN_HOLE",
                    hi,
                    f"Multiple pins inserted into the same hole of {_part_label(parts[hi])} @ ({hmid[0]:.1f},{hmid[1]:.1f},{hmid[2]:.1f}): {desc}",
                )
            )

    # -------------------------------------------------------------------------
    # 3. AXLE <-> AXLE_HOLE / PIN_HOLE (also records hits for post-UJOINT check)
    # -------------------------------------------------------------------------
    part_has_axle: set[int] = set()
    axle_hits_map: dict[int, set[int]] = {}
    axle_hole_matches: dict[int, list[tuple[int, str, float, float]]] = defaultdict(list)
    for p in parts:
        aseg = AXLE_SEGMENTS.get(p.part)
        if not aseg:
            continue
        wp0 = to_world(p.pos, p.rot, aseg[0])
        wp1 = to_world(p.pos, p.rot, aseg[1])
        ax_len = max(v_dist(wp0, wp1), 1e-6)
        ax_dir = v_norm(v_sub(wp1, wp0))
        hits: set[int] = set()
        for hi, hp0, hp1, hax, hkind in world_holes:
            if hi == p.idx:
                continue
            ok, rad, ov = segments_coaxial_overlap(wp0, wp1, hp0, hp1, max_radial=2.0, min_cos=0.98)
            if ok and ov >= 3.5:
                hits.add(hi)
                part_has_axle.add(hi)
                add_edge(p.idx, hi, "AXLE", f"{p.part}->{parts[hi].part}({hkind})", rad)
                # Record overlap interval along [0..1] of the axle for axial retention check
                _, t0, _ = point_to_segment_radial_and_t(hp0, wp0, wp1)
                _, t1, _ = point_to_segment_radial_and_t(hp1, wp0, wp1)
                lo = max(0.0, min(t0, t1)) / ax_len
                hi_t = min(ax_len, max(t0, t1)) / ax_len
                axle_hole_matches[p.idx].append((hi, hkind, lo, hi_t))
        axle_hits_map[p.idx] = hits
        if p.part in ("3749", "43093") and not any(k == "axle" for _, k, _, _ in axle_hole_matches[p.idx]):
            report.findings.append(
                Finding("ERROR", "AXLE_PIN_NO_AXLE_GRIP", p.idx, f"{_part_label(p)} axle half does NOT engage any axle hole!")
            )

    # Multi-axle hubs (e.g. 57585 radial male axles)
    for p in parts:
        msegs = MULTI_AXLE_SEGMENTS.get(p.part)
        if not msegs:
            continue
        for s_idx, (sp0, sp1) in enumerate(msegs):
            wp0 = to_world(p.pos, p.rot, sp0)
            wp1 = to_world(p.pos, p.rot, sp1)
            for hi, hp0, hp1, hax, hkind in world_holes:
                if hi == p.idx:
                    continue
                ok, rad, ov = segments_coaxial_overlap(wp0, wp1, hp0, hp1, max_radial=2.0, min_cos=0.98)
                if ok and ov >= 3.5:
                    part_has_axle.add(hi)
                    add_edge(p.idx, hi, "AXLE", f"{p.part}[arm{s_idx}]->{parts[hi].part}({hkind})", rad)

    # Built-in differential spider cross-pin inside 62821 cage (holds 6589 spider bevel without an external axle!)
    for dpart in parts:
        if dpart.part != "62821":
            continue
        for sp in parts:
            if sp.part == "6589" and v_dist(dpart.pos, sp.pos) <= 20.0:
                part_has_axle.add(sp.idx)
                add_edge(dpart.idx, sp.idx, "AXLE", "6589-on-62821-spider-pin", 0.0)

    for p in parts:
        if p.part in AXLE_REQUIRED_PARTS and p.idx not in part_has_axle:
            report.findings.append(
                Finding("ERROR", "MISSING_AXLE", p.idx, f"{_part_label(p)} requires a coaxial axle through its axle hole, but NONE found!")
            )

    # -------------------------------------------------------------------------
    # 4. BAR <-> CLIP JAW & BAR <-> OPEN-STUD / TUBE SOCKET
    # -------------------------------------------------------------------------
    bar_held: set[int] = set()
    clip_engaged: set[tuple[int, int]] = set()

    for ci_idx, (ci, cp0, cp1) in enumerate(world_clips):
        for bi, bp0, bp1, _ in world_bars:
            if ci == bi:
                continue
            ok, rad, ov = segments_coaxial_overlap(cp0, cp1, bp0, bp1, max_radial=2.6, min_cos=0.98)
            if ok and ov >= 2.0:
                clip_engaged.add((ci, ci_idx))
                bar_held.add(bi)
                add_edge(ci, bi, "BAR_CLIP", f"{parts[ci].part} grips {parts[bi].part}", rad)

    for si, sp0, sp1 in world_sockets:
        for bi, bp0, bp1, _ in world_bars:
            if si == bi:
                continue
            ok, rad, ov = segments_coaxial_overlap(sp0, sp1, bp0, bp1, max_radial=2.2, min_cos=0.98)
            if ok and ov >= 2.0:
                bar_held.add(bi)
                add_edge(si, bi, "BAR_SOCKET", f"{parts[bi].part} in {parts[si].part}", rad)

    # Verify every clip actually grips a bar
    for ci_idx, (ci, cp0, cp1) in enumerate(world_clips):
        if (ci, ci_idx) not in clip_engaged:
            report.findings.append(
                Finding("ERROR", "CLIP_EMPTY", ci, f"{_part_label(parts[ci])} clip jaw does NOT grip any aligned bar!")
            )

    # Verify every standalone bar (87994, 30374) is held by a clip or socket
    for bi, bp0, bp1, is_str in world_bars:
        if is_str and bi not in bar_held:
            report.findings.append(
                Finding("ERROR", "BAR_UNHELD", bi, f"{_part_label(parts[bi])} is NOT gripped by any clip or seated in any bar socket!")
            )

    # -------------------------------------------------------------------------
    # 5. HINGE 3937 <-> 3938 (Exact pivot axis coincidence)
    # -------------------------------------------------------------------------
    hinge_bases = [p for p in parts if p.part == "3937"]
    hinge_tops = [p for p in parts if p.part == "3938"]
    for ht in hinge_tops:
        tp = to_world(ht.pos, ht.rot, (0.0, 10.0, 0.0))
        tax = v_norm(m_vec(ht.rot, (1.0, 0.0, 0.0)))
        matched = False
        for hb in hinge_bases:
            bp = to_world(hb.pos, hb.rot, (0.0, 10.0, 0.0))
            bax = v_norm(m_vec(hb.rot, (1.0, 0.0, 0.0)))
            d = v_dist(tp, bp)
            if d <= 2.5 and abs(v_dot(tax, bax)) >= 0.98:
                add_edge(hb.idx, ht.idx, "HINGE", f"3937<->3938 pivot err={d:.2f}", d)
                matched = True
        if not matched:
            report.findings.append(
                Finding("ERROR", "HINGE_UNMATED", ht.idx, f"{_part_label(ht)} pivot has NO matching 3937 hinge base!")
            )

    # -------------------------------------------------------------------------
    # 6. TOWBALL 2736 <-> SOCKET 31794 (position + open +Y socket mouth cone!)
    # -------------------------------------------------------------------------
    balls = [p for p in parts if p.part == "2736"]
    arms = [p for p in parts if p.part == "31794"]
    for tb in balls:
        bpos = to_world(tb.pos, tb.rot, (-12.0, 0.0, 0.0))
        stem_dir = v_norm(m_vec(tb.rot, (1.0, 0.0, 0.0)))  # ball (-12,0,0) -> collar/axle (+17.5,0,0)
        matched = False
        for arm in arms:
            spos = to_world(arm.pos, arm.rot, (0.0, 0.0, -80.0))
            d = v_dist(bpos, spos)
            if d <= 3.0:
                mouth_dir = v_norm(m_vec(arm.rot, (0.0, 1.0, 0.0)))  # 31794 open snap-in mouth (+Y); -Y is solid cap, +-X are side walls!
                cos_ang = max(-1.0, min(1.0, v_dot(stem_dir, mouth_dir)))
                ang_deg = math.degrees(math.acos(cos_ang))
                if ang_deg <= 35.0:
                    add_edge(tb.idx, arm.idx, "TOWBALL", f"2736<->31794 err={d:.2f} ang={ang_deg:.1f}deg", d)
                else:
                    report.findings.append(
                        Finding(
                            "ERROR",
                            "TOWBALL_SOCKET_ORIENTATION",
                            arm.idx,
                            f"{_part_label(tb)} stem exits at {ang_deg:.1f}° from {_part_label(arm)} open +Y socket mouth (max 35° — socket is inverted or 90°-sideways!)",
                        )
                    )
                matched = True
        if not matched:
            report.findings.append(
                Finding("ERROR", "TOWBALL_UNMATED", tb.idx, f"{_part_label(tb)} ball @ ({bpos[0]:.1f},{bpos[1]:.1f},{bpos[2]:.1f}) has NO matching 31794 socket!")
            )

    # -------------------------------------------------------------------------
    # 7. TIRE <-> RIM
    # -------------------------------------------------------------------------
    tires = [p for p in parts if p.part in TIRE_PARTS]
    rims = [p for p in parts if p.part in RIM_PARTS]
    for t in tires:
        tax = v_norm(m_vec(t.rot, (0.0, 0.0, 1.0)))
        matched = False
        for r in rims:
            if (t.part, r.part) not in VALID_TIRE_RIM:
                continue
            rax = v_norm(m_vec(r.rot, (0.0, 0.0, 1.0)))
            dv = v_sub(t.pos, r.pos)
            along = abs(v_dot(dv, rax))
            rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
            if abs(v_dot(tax, rax)) >= 0.99 and rad <= 2.0 and along <= 12.0:
                add_edge(t.idx, r.idx, "TIRE_RIM", f"{t.part} on {r.part}", rad)
                matched = True
        if not matched:
            report.findings.append(
                Finding("ERROR", "TIRE_NO_RIM", t.idx, f"{_part_label(t)} is NOT seated coaxially on a matching rim!")
            )

    # -------------------------------------------------------------------------
    # 7b. UNIVERSAL JOINT 61903 BENDABLE SOCKETS (up to 45 deg articulation!)
    # -------------------------------------------------------------------------
    ujoints = [p for p in parts if p.part == "61903"]
    for uj in ujoints:
        uj_ax = v_norm(m_vec(uj.rot, (0.0, 0.0, 1.0)))
        for ap in parts:
            aseg = AXLE_SEGMENTS.get(ap.part)
            if not aseg:
                continue
            wp0 = to_world(ap.pos, ap.rot, aseg[0])
            wp1 = to_world(ap.pos, ap.rot, aseg[1])
            a_ax = v_norm(v_sub(wp1, wp0))
            cos_ang = abs(v_dot(uj_ax, a_ax))
            # Check if axle axis passes within <= 3.0 LDU of U-joint center pivot at <= 45 deg and reaches within 25 LDU of pivot
            if cos_ang >= 0.70:  # <= 45.5 deg realistic LEGO U-joint articulation
                rad, t, L = point_to_segment_radial_and_t(uj.pos, wp0, wp1)
                if rad <= 3.0 and -25.0 <= t <= L + 25.0:
                    add_edge(uj.idx, ap.idx, "UJOINT", f"61903<->{ap.part} bend={math.degrees(math.acos(min(1.0, cos_ang))):.1f}deg", rad)
                    if ap.idx in axle_hits_map:
                        axle_hits_map[ap.idx].add(uj.idx)
                    if L > 1e-6:
                        tc = max(0.0, min(L, t)) / L
                        axle_hole_matches[ap.idx].append((uj.idx, "axle", max(0.0, tc - 0.1), min(1.0, tc + 0.1)))

    # Articulated 3L Universal Joint subparts (62519 spider <-> twin 62520 yokes sharing exact pivot center!)
    spiders = [p for p in parts if p.part == "62519"]
    yokes = [p for p in parts if p.part == "62520"]
    for sp in spiders:
        sp_ax = v_norm(m_vec(sp.rot, (0.0, 0.0, 1.0)))
        matched_yokes: list[PlacedPart] = []
        for yk in yokes:
            dist = v_len(v_sub(sp.pos, yk.pos))
            yk_ax = v_norm(m_vec(yk.rot, (0.0, 0.0, 1.0)))
            cos_ang = abs(v_dot(sp_ax, yk_ax))
            if dist <= 1.2 and cos_ang >= 0.70:
                bend_deg = math.degrees(math.acos(min(1.0, cos_ang)))
                add_edge(sp.idx, yk.idx, "UJOINT", f"62519<->62520 bend={bend_deg:.1f}deg", dist)
                matched_yokes.append(yk)
        if len(matched_yokes) < 2:
            report.findings.append(
                Finding("ERROR", "UJOINT_INCOMPLETE", sp.idx, f"{_part_label(sp)} only connected to {len(matched_yokes)}/2 62520 yokes!")
            )
        else:
            for i in range(len(matched_yokes)):
                for j in range(i + 1, len(matched_yokes)):
                    y1, y2 = matched_yokes[i], matched_yokes[j]
                    add_edge(y1.idx, y2.idx, "UJOINT", "62520<->62520 shared-spider", v_len(v_sub(y1.pos, y2.pos)))

    # Emit axle engagement errors/warnings now that both straight holes AND bendable U-joint sockets are counted
    for p_idx, hits in axle_hits_map.items():
        p = parts[p_idx]
        if len(hits) == 0:
            report.findings.append(
                Finding("ERROR", "AXLE_UNMOUNTED", p.idx, f"{_part_label(p)} does NOT pass through ANY aligned hole!")
            )
        elif len(hits) == 1 and p.part not in ("2736", "3749", "43093", "22961"):
            only_p = parts[next(iter(hits))]
            if "tow pin" in p.comment.lower() or (only_p.part == "32013" and p.part == "32062"):
                report.findings.append(
                    Finding("INFO", "REMOVABLE_TOW_PIN", p.idx, f"Removable hitch/tow pin in clevis: {_part_label(p)}")
                )
            else:
                report.findings.append(
                    Finding("WARN", "AXLE_SINGLE_PART", p.idx, f"{_part_label(p)} only engages 1 part ({only_p.part} {only_p.comment})")
                )

    # -------------------------------------------------------------------------
    # 7c. AXIAL RETENTION & SLIP-OUT AUDIT (Prevents wheels/arms/axles falling off!)
    # -------------------------------------------------------------------------
    for p_idx, matches in axle_hole_matches.items():
        p = parts[p_idx]
        # Skip towballs, snap-in axle-pins/hubs (already retained by snap-pin collar!), and intentional telescoping piston/ram rods
        cmt_lo = p.comment.lower()
        if p.part in ("2736", "3749", "43093", "22961") or any(k in cmt_lo for k in ("piston rod", "telescoping", "sliding ram")):
            continue
        grips = [(lo, hi_t, hi) for hi, k, lo, hi_t in matches if k == "axle"]
        frees = [(lo, hi_t, hi) for hi, k, lo, hi_t in matches if k == "pin"]
        if not frees:
            continue  # Pure axle-to-axle-hole shaft (e.g. firewood logs, steering bevels) — gripped along entire length
        if len(grips) == 0:
            report.findings.append(
                Finding(
                    "ERROR",
                    "AXLE_NO_RETENTION",
                    p.idx,
                    f"{_part_label(p)} sits ONLY in round pin holes with ZERO axle-hole retainers/bushes — will slide right out!",
                )
            )
            continue
        gmin = min(lo for lo, _, _ in grips)
        gmax = max(hi_t for _, hi_t, _ in grips)
        # Check if ALL free bearings sit strictly outside one side of the ONLY grip (e.g., wheel on 2L axle in round beam -> slips out!)
        if len(grips) == 1:
            g0, g1, _ = grips[0]
            if all(f1 <= g0 + 0.05 for _, f1, _ in frees) or all(f0 >= g1 - 0.05 for f0, _, _ in frees):
                report.findings.append(
                    Finding(
                        "ERROR",
                        "AXLE_ONE_SIDED_SLIP",
                        p.idx,
                        f"{_part_label(p)} only grips 1 axle-hole on one side of round bearing(s) — use 3749/43093 axle-pin or add a retainer bush on the far side!",
                    )
                )
                continue
        # Check if any rotating/free part sits cleanly outside [gmin, gmax] with nothing retaining it axially
        unretained = []
        for f0, f1, hi in frees:
            mid = 0.5 * (f0 + f1)
            if mid < gmin - 0.04 or mid > gmax + 0.04:
                unretained.append(f"{parts[hi].part}({parts[hi].comment})")
        if unretained:
            report.findings.append(
                Finding(
                    "ERROR",
                    "AXLE_UNRETAINED_END",
                    p.idx,
                    f"{_part_label(p)} has free round-hole part(s) outside axial retainers ({', '.join(unretained)}) — add a bush/half-bush or axle-locked beam!",
                )
            )

    # -------------------------------------------------------------------------
    # 8. ENGINE INTERNALS (2850b cylinder, 2851 piston, 2852 conrod, 2853a crank)
    # -------------------------------------------------------------------------
    cyls = [p for p in parts if p.part == "2850b"]
    pistons = [p for p in parts if p.part == "2851"]
    conrods = [p for p in parts if p.part == "2852"]
    cranks = [p for p in parts if p.part == "2853a"]

    # 8a. 2850b cylinder bottom cradle slots at local (±20, +26, 0) sit onto parallel Technic beams OR studs!
    # Also check if 2850b bottom pins/slots actually seat onto a Technic beam/brick at local (±20, 26, ±20)!
    beam_parts = [p for p in parts if p.part in {"32523", "32316", "32524", "40490", "32525", "41239", "32278"}]
    for c in cyls:
        # Check if pistons ride inside cylinder bore (local X=0, Z=0, Y in [0..44])
        for pi in pistons:
            lp = to_local(c.pos, c.rot, pi.pos)
            if math.hypot(lp[0], lp[2]) <= 3.0 and -6.0 <= lp[1] <= 48.0:
                add_edge(c.idx, pi.idx, "ENGINE", "piston-in-2850b-bore", math.hypot(lp[0], lp[2]))
        # Check real structural mount of 2850b (bottom side slots at local Y=+26, X=±20 or top studs)
        # Note: in real LEGO, 2850b has 2 cylindrical cutouts on its underside at local (X=±20, Y=+26, Z=±20)
        # that clip/seat directly onto Technic bricks/beams running along Z at X=±20 OR pins at X=±40!
        # Let's check if ANY beam/brick/pin/axle actually seats in its bottom slot or connects to its top studs!
        # (Top studs are already handled by Step 1; here check bottom slot against nearby beams/axles!)
        for slot_x in (-20.0, 20.0):
            slot_w = to_world(c.pos, c.rot, (slot_x, 26.0, 0.0))
            for bp in beam_parts:
                # Distance from slot_w to beam centerline (local X=0, Y=0)
                lb = to_local(bp.pos, bp.rot, slot_w)
                if abs(lb[0]) <= 12.0 and abs(lb[1]) <= 12.0:
                    # Check along beam length
                    holes_b = EXPLICIT_HOLES.get(bp.part, [])
                    if holes_b:
                        zs = [h[0][2] for h in holes_b]
                        if min(zs) - 10.0 <= lb[2] <= max(zs) + 10.0:
                            add_edge(c.idx, bp.idx, "ENGINE", "2850b-slot-on-beam", math.hypot(lb[0], lb[1]))

    # 8b. Conrod 2852 wrist-pin (local (0, -40, 0)) <-> Piston 2851 (local (0, 0, 0))
    for cr in conrods:
        wrist_w = to_world(cr.pos, cr.rot, (0.0, -40.0, 0.0))
        w_ok = False
        for pi in pistons:
            d = v_dist(wrist_w, pi.pos)
            if d <= 2.5:
                add_edge(cr.idx, pi.idx, "ENGINE", f"conrod-wrist-pin err={d:.2f}", d)
                w_ok = True
        if not w_ok:
            report.findings.append(
                Finding("ERROR", "CONROD_NO_PISTON", cr.idx, f"{_part_label(cr)} wrist-pin not inside any 2851 piston!")
            )
        # Conrod big-end (local (0, 0, -5)) <-> Crankshaft 2853a throw journal (local (-10, 0, 0))
        big_w = to_world(cr.pos, cr.rot, (0.0, 0.0, 0.0))
        c_ok = False
        for ck in cranks:
            throw_w = to_world(ck.pos, ck.rot, (-10.0, 0.0, 0.0))
            d = v_dist(big_w, throw_w)
            if d <= 6.0:
                add_edge(cr.idx, ck.idx, "ENGINE", f"conrod-on-crank-throw err={d:.2f}", d)
                c_ok = True
        if not c_ok:
            report.findings.append(
                Finding("ERROR", "CONROD_NO_CRANK", cr.idx, f"{_part_label(cr)} big-end not on any 2853a crank throw!")
            )

    # 8b. 2854 Crankshaft Center offset holes ((-10,0,-5) & (+10,0,+5)) <-> 2853a crankpin tips (local (-10,0,+15))
    crank_centers = [p for p in parts if p.part == "2854"]
    for cc in crank_centers:
        for hole_local in ((-10.0, 0.0, -5.0), (10.0, 0.0, 5.0)):
            hw = to_world(cc.pos, cc.rot, hole_local)
            for ck in cranks:
                tip_w = to_world(ck.pos, ck.rot, (-10.0, 0.0, 15.0))
                d = v_dist(hw, tip_w)
                if d <= 2.5:
                    add_edge(cc.idx, ck.idx, "ENGINE", f"crank-2854-coupler err={d:.2f}", d)

    # -------------------------------------------------------------------------
    # 9. TRANSMISSION CLUTCH (18948 hub <-> 18947 ring <-> 18946 gear <-> 6641 catch)
    # -------------------------------------------------------------------------
    hubs_18948 = [p for p in parts if p.part == "18948"]
    rings_18947 = [p for p in parts if p.part == "18947"]
    gears_18946 = [p for p in parts if p.part == "18946"]
    catches_6641 = [p for p in parts if p.part == "6641"]

    for rg in rings_18947:
        rax = v_norm(m_vec(rg.rot, (0.0, 0.0, 1.0)))
        hub_ok = False
        for hb in hubs_18948:
            hax = v_norm(m_vec(hb.rot, (0.0, 0.0, 1.0)))
            dv = v_sub(rg.pos, hb.pos)
            along = abs(v_dot(dv, hax))
            rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
            if abs(v_dot(rax, hax)) >= 0.99 and rad <= 1.5 and along <= 25.0:
                add_edge(rg.idx, hb.idx, "CLUTCH", f"18947-on-18948 axial={along:.1f}", rad)
                hub_ok = True
        if not hub_ok:
            report.findings.append(Finding("ERROR", "CLUTCH_RING_NO_HUB", rg.idx, f"{_part_label(rg)} not riding on coaxial 18948 hub!"))
        for cg in gears_18946:
            cax = v_norm(m_vec(cg.rot, (0.0, 0.0, 1.0)))
            dv = v_sub(rg.pos, cg.pos)
            along = abs(v_dot(dv, cax))
            rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
            if abs(v_dot(rax, cax)) >= 0.99 and rad <= 1.5 and along <= 36.0:
                add_edge(rg.idx, cg.idx, "CLUTCH", f"18947<->18946 clutch axial={along:.1f}", rad)
        for ct in catches_6641:
            fork_w = to_world(ct.pos, ct.rot, (0.0, 0.0, -42.0))
            dv = v_sub(fork_w, rg.pos)
            along = abs(v_dot(dv, rax))
            rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
            if along <= 12.0 and 10.0 <= rad <= 24.0:
                add_edge(ct.idx, rg.idx, "CLUTCH", f"6641-fork-in-18947 groove rad={rad:.1f}", abs(rad - 16.0))

    # 18946 clutch gear rides coaxially on 18948 hub or axle
    for cg in gears_18946:
        cax = v_norm(m_vec(cg.rot, (0.0, 0.0, 1.0)))
        for hb in hubs_18948:
            hax = v_norm(m_vec(hb.rot, (0.0, 0.0, 1.0)))
            dv = v_sub(cg.pos, hb.pos)
            along = abs(v_dot(dv, hax))
            rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
            if abs(v_dot(cax, hax)) >= 0.99 and rad <= 1.5 and along <= 35.0:
                add_edge(cg.idx, hb.idx, "CLUTCH", f"18946-on-18948 axial={along:.1f}", rad)

    # -------------------------------------------------------------------------
    # 10. GEAR MESH CHECK (Spur, Bevel 90°, Worm-to-Spur, Differential spiders)
    # -------------------------------------------------------------------------
    gears = [p for p in parts if p.part in GEAR_SPECS]
    for i in range(len(gears)):
        gi = gears[i]
        ki, ri, axi_l = GEAR_SPECS[gi.part]
        axi = v_norm(m_vec(gi.rot, axi_l))
        for j in range(i + 1, len(gears)):
            gj = gears[j]
            kj, rj, axj_l = GEAR_SPECS[gj.part]
            axj = v_norm(m_vec(gj.rot, axj_l))
            dot_ax = abs(v_dot(axi, axj))
            dv = v_sub(gj.pos, gi.pos)
            # Parallel spur/bevel/knob mesh
            if dot_ax >= 0.98 and "worm" not in (ki, kj):
                along = abs(v_dot(dv, axi))
                rad = math.sqrt(max(0.0, v_dot(dv, dv) - along * along))
                target = ri + rj
                if along <= 12.0 and abs(rad - target) <= 3.0:
                    add_edge(gi.idx, gj.idx, "GEAR_MESH", f"{gi.part}<->{gj.part} center={rad:.1f} (ideal {target:.1f})", abs(rad - target))
            # Perpendicular 90° bevel / diff / worm mesh
            elif dot_ax <= 0.05:
                d_tot = v_len(dv)
                if "worm" in (ki, kj):
                    # Worm gear 27938 meshes with spur gear at perpendicular distance ≈ r_spur + 10 (e.g. 24T = 40 LDU!)
                    w_ax = axi if ki == "worm" else axj
                    s_ax = axj if ki == "worm" else axi
                    s_r = rj if ki == "worm" else ri
                    w_pos = gi.pos if ki == "worm" else gj.pos
                    s_pos = gj.pos if ki == "worm" else gi.pos
                    rel = v_sub(s_pos, w_pos)
                    along_w = abs(v_dot(rel, w_ax))
                    along_s = abs(v_dot(rel, s_ax))
                    perp = math.sqrt(max(0.0, v_dot(rel, rel) - along_w * along_w - along_s * along_s))
                    if along_w <= 15.0 and along_s <= 10.0 and abs(perp - (s_r + 10.0)) <= 4.0:
                        add_edge(gi.idx, gj.idx, "GEAR_MESH", f"worm<->{gj.part if ki=='worm' else gi.part} perp={perp:.1f}", abs(perp - (s_r + 10.0)))
                elif (ki in ("bevel", "diff", "knob")) and (kj in ("bevel", "diff", "knob")):
                    # Bevel 90° mesh: along axis i ≈ rj, along axis j ≈ ri (or inside 62821 diff cage: 16 LDU spider!)
                    ai = abs(v_dot(dv, axi))
                    aj = abs(v_dot(dv, axj))
                    rem2 = max(0.0, v_dot(dv, dv) - ai * ai - aj * aj)
                    if math.sqrt(rem2) <= 3.0:
                        if "diff" in (ki, kj) and d_tot <= 42.0:
                            add_edge(gi.idx, gj.idx, "GEAR_MESH", f"diff<->{gj.part if ki=='diff' else gi.part} d={d_tot:.1f}", 0.0)
                        elif abs(ai - rj) <= 8.0 and abs(aj - ri) <= 8.0:
                            add_edge(gi.idx, gj.idx, "GEAR_MESH", f"bevel90 {gi.part}<->{gj.part}", math.hypot(ai - rj, aj - ri))

    # -------------------------------------------------------------------------
    # 11. REAL MECHANICAL JOINT CONNECTED COMPONENTS (Zero proximity guessing!)
    # -------------------------------------------------------------------------
    adj: dict[int, list[JointEdge]] = defaultdict(list)
    for e in edges:
        adj[e.a].append(e)
        adj[e.b].append(e)
        report.joint_counts[e.kind] = report.joint_counts.get(e.kind, 0) + 1
    report.edges = edges

    visited: set[int] = set()
    components: list[list[int]] = []
    for p in parts:
        if p.idx in visited:
            continue
        comp: list[int] = []
        q = deque([p.idx])
        visited.add(p.idx)
        while q:
            u = q.popleft()
            comp.append(u)
            for e in adj[u]:
                v = e.b if e.a == u else e.a
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        components.append(comp)

    components.sort(key=len, reverse=True)
    report.islands = components

    for comp in components[1:]:
        sample = parts[comp[0]]
        # Distinguish intentional gravity-resting loose cargo (e.g. firewood logs inside walled trailer bed)
        is_cargo = all(
            any(tag in parts[i].comment.lower() for tag in ("firewood log", "loose cargo", "gravity cargo"))
            for i in comp
        )
        if is_cargo:
            report.findings.append(
                Finding(
                    "INFO",
                    "GRAVITY_CARGO",
                    comp[0],
                    f"Gravity-resting loose cargo sub-assembly ({len(comp)} pcs): {_part_label(sample)}",
                )
            )
        else:
            desc = ", ".join(f"{parts[i].submodel}:{parts[i].part}({parts[i].comment})" for i in comp[:4])
            more = f" (+{len(comp)-4} more)" if len(comp) > 4 else ""
            report.findings.append(
                Finding(
                    "ERROR",
                    "DISCONNECTED_ISLAND",
                    comp[0],
                    f"NOT connected to main body via any real LEGO joint ({len(comp)} pcs): {desc}{more}",
                )
            )

    # -------------------------------------------------------------------------
    # 12. NON-90° ROTATED PART REALISM CHECK
    # -------------------------------------------------------------------------
    # Every component/sub-tree rotated at a non-90° angle must have at least one rotational/angle joint
    # connecting it to the rest of the assembly (HINGE, BAR_CLIP, BAR_SOCKET, TOWBALL, PIN, AXLE, ENGINE, CLUTCH).
    rot_joints = {"HINGE", "BAR_CLIP", "BAR_SOCKET", "TOWBALL", "PIN", "AXLE", "UJOINT", "TIRE_RIM", "ENGINE", "CLUTCH"}
    for p in parts:
        if is_90deg_rotation(p.rot):
            continue
        # Check if p (or its same-orientation stud cluster) connects to a different-orientation part via a legal rot joint!
        same_orient_q = deque([p.idx])
        seen = {p.idx}
        has_legal_pivot = False
        while same_orient_q:
            u = same_orient_q.popleft()
            for e in adj[u]:
                v = e.b if e.a == u else e.a
                if e.kind in rot_joints:
                    has_legal_pivot = True
                    break
                if v not in seen and e.kind == "STUD":
                    seen.add(v)
                    same_orient_q.append(v)
            if has_legal_pivot:
                break
        if not has_legal_pivot:
            report.findings.append(
                Finding("ERROR", "ILLEGAL_TILT", p.idx, f"Non-90° tilted part has NO hinge/clip/pin/axle/towball pivot: {_part_label(p)}")
            )

    # -------------------------------------------------------------------------
    # 13. DESIGN-RULE CHECKS (Ground clearance, PTO chain continuity, U-joint bisection)
    # -------------------------------------------------------------------------
    # 13a. Undercarriage & axle endpoint ground clearance (front axle/tie-rod >= 40 LDU; chassis/ram axles >= 28 LDU above Y=0!)
    ground_tool_subs = {"mower_bar_hinged", "mower_knife_blade", "impl_plow_body", "impl_roder_frame", "impl_roder_spinner"}
    ground_tool_tags = ("wheel", "ground tool", "outrigger", "stabilizer", "bucket", "blade", "track")
    for p in parts:
        if p.submodel in ("steering_tierod", "front_axle_beam") and p.pos[1] > -40.0:
            report.findings.append(
                Finding(
                    "ERROR",
                    "LOW_GROUND_CLEARANCE",
                    p.idx,
                    f"Low front undercarriage clearance (Y={p.pos[1]:.1f} > -40.0 LDU): {_part_label(p)}",
                )
            )
        aseg = AXLE_SEGMENTS.get(p.part)
        if (
            aseg
            and p.submodel not in ground_tool_subs
            and not p.submodel.startswith("impl_tedder_rotor")
            and not any(tag in p.comment.lower() for tag in ground_tool_tags)
        ):
            wp0 = to_world(p.pos, p.rot, aseg[0])
            wp1 = to_world(p.pos, p.rot, aseg[1])
            lowest_y = max(wp0[1], wp1[1])
            if lowest_y > -28.0:
                report.findings.append(
                    Finding(
                        "ERROR",
                        "LOW_GROUND_CLEARANCE",
                        p.idx,
                        f"Axle end dips too close to ground (Y={lowest_y:.1f} > -28.0 LDU): {_part_label(p)}",
                    )
                )

    # 13b. Coupled PTO Zapfwelle drivetrain continuity (driveshaft_pto -> front_uj -> cardan -> rear_uj -> impl_*_pto)
    sub_edges: set[tuple[str, str]] = set()
    for e in edges:
        sa, sb = parts[e.a].submodel, parts[e.b].submodel
        sub_edges.add((sa, sb))
        sub_edges.add((sb, sa))
    present_subs = {p.submodel for p in parts}
    if "driveshaft_pto" in present_subs:
        for prefix in ("impl_tedder_pto", "impl_roder_pto"):
            if prefix in present_subs:
                chain = [
                    ("driveshaft_pto", f"{prefix}_front_uj"),
                    (f"{prefix}_front_uj", f"{prefix}_cardan"),
                    (f"{prefix}_cardan", f"{prefix}_rear_uj"),
                    (f"{prefix}_rear_uj", prefix),
                ]
                for sa, sb in chain:
                    if (sa, sb) not in sub_edges:
                        report.findings.append(
                            Finding(
                                "ERROR",
                                "PTO_CHAIN_BROKEN",
                                0,
                                f"Articulating PTO Zapfwelle chain broken between '{sa}' and '{sb}'!",
                            )
                        )

    # 13c. U-joint visual bisection threshold (warn if rigid 61903 mesh bends > 21° to either mating shaft)
    for e in edges:
        if e.kind == "UJOINT":
            m_bend = re.search(r"bend=([0-9.]+)deg", e.detail)
            if m_bend and float(m_bend.group(1)) > 21.0:
                bend_deg = float(m_bend.group(1))
                report.findings.append(
                    Finding(
                        "WARN",
                        "UJOINT_UNBISECTED",
                        e.a,
                        f"High single-side U-joint angle ({bend_deg:.1f}° > 21°; bisect or articulate 61903): {_part_label(parts[e.a])} <-> {_part_label(parts[e.b])}",
                    )
                )

    # -------------------------------------------------------------------------
    # 14. RIGIDITY, ORIENTATION & DUPLICATE-PART AUDITS
    # -------------------------------------------------------------------------
    # 14a. Positive-determinant transform check (rejects physically impossible mirrored bricks & inverted normals)
    for p in parts:
        r = p.rot
        det = (
            r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1])
            - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
            + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0])
        )
        if det < 0.5:
            report.findings.append(
                Finding(
                    "ERROR",
                    "MIRRORED_TRANSFORM",
                    p.idx,
                    f"Negative/degenerate transform determinant (det={det:.2f}; use real L/R brick instead of mirroring): {_part_label(p)}",
                )
            )

    # 14b. Coincident duplicate part check (same part ID, position < 1.2 LDU, and same orientation)
    pos_buckets: dict[tuple[str, int, int, int], list[PlacedPart]] = defaultdict(list)
    for p in parts:
        key = (p.part, round(p.pos[0] / 2.0), round(p.pos[1] / 2.0), round(p.pos[2] / 2.0))
        for prev in pos_buckets[key]:
            if v_dist(p.pos, prev.pos) < 1.2:
                rot_diff = sum(abs(p.rot[r_i][c_i] - prev.rot[r_i][c_i]) for r_i in range(3) for c_i in range(3))
                if rot_diff < 0.05:
                    report.findings.append(
                        Finding(
                            "ERROR",
                            "DUPLICATE_PART",
                            p.idx,
                            f"Coincident duplicate part overlapping {_part_label(prev)}: {_part_label(p)}",
                        )
                    )
        pos_buckets[key].append(p)

    # 14c & 14d. Same-submodel single-pin bridge audit (unintended free-rotation / swivel detection)
    if components:
        main_comp_set = set(components[0])
        adj_ids: dict[int, set[int]] = {i: set() for i in main_comp_set}
        for e in edges:
            if e.a in main_comp_set and e.b in main_comp_set:
                adj_ids[e.a].add(e.b)
                adj_ids[e.b].add(e.a)

        frictionless_through = {"3673", "32556"}
        frictionless_half = {"4274"}
        friction_pins = {"2780", "6558", "89678"}
        candidate_pin_parts = frictionless_through | frictionless_half | friction_pins
        rot_parts = TIRE_PARTS | RIM_PARTS | set(GEAR_SPECS.keys()) | {"4185", "2819"}
        spacers = {"18654", "62462", "3713", "32123b"}

        # Iterative O(V + E) Tarjan articulation-point DFS (handles 2000+ part models without recursion limits)
        root_node = min(main_comp_set)
        tin: dict[int, int] = {root_node: 0}
        low: dict[int, int] = {root_node: 0}
        parent: dict[int, int] = {root_node: -1}
        articulation_points: set[int] = set()
        root_children = 0
        timer = 1
        dfs_stack: list[tuple[int, list[int], int]] = [(root_node, list(adj_ids[root_node]), 0)]
        while dfs_stack:
            u, nbr_list, ni = dfs_stack[-1]
            if ni < len(nbr_list):
                dfs_stack[-1] = (u, nbr_list, ni + 1)
                v = nbr_list[ni]
                if v == parent[u]:
                    continue
                if v not in tin:
                    parent[v] = u
                    tin[v] = low[v] = timer
                    timer += 1
                    dfs_stack.append((v, list(adj_ids[v]), 0))
                else:
                    if tin[v] < low[u]:
                        low[u] = tin[v]
            else:
                dfs_stack.pop()
                pu = parent[u]
                if pu != -1:
                    if low[u] < low[pu]:
                        low[pu] = low[u]
                    if pu == root_node:
                        root_children += 1
                    elif low[u] >= tin[pu]:
                        articulation_points.add(pu)
        if root_children >= 2:
            articulation_points.add(root_node)

        for p in parts:
            if p.idx not in articulation_points or p.part not in candidate_pin_parts:
                continue
            # Collect each detached branch when removing this articulation-point pin
            nbrs = [v for v in adj_ids[p.idx] if v != p.idx]
            if len(nbrs) < 2:
                continue
            seen_b: set[int] = {p.idx, nbrs[0]}
            q_b = deque([nbrs[0]])
            while q_b:
                u = q_b.popleft()
                for v in adj_ids[u]:
                    if v not in seen_b:
                        seen_b.add(v)
                        q_b.append(v)
            if len(seen_b) == len(main_comp_set):
                continue

            # Collect each detached branch
            remaining = main_comp_set - seen_b
            branch_a = seen_b - {p.idx}
            branches: list[set[int]] = [branch_a]
            rem_seen: set[int] = set()
            for start in sorted(remaining):
                if start in rem_seen:
                    continue
                br: set[int] = {start}
                rem_seen.add(start)
                qb2 = deque([start])
                while qb2:
                    u = qb2.popleft()
                    for v in adj_ids[u]:
                        if v in remaining and v not in rem_seen:
                            rem_seen.add(v)
                            br.add(v)
                            qb2.append(v)
                branches.append(br)
            branches.sort(key=len, reverse=True)
            primary_subs = {parts[i].submodel for i in branches[0]}

            for small in branches[1:]:
                if len(small) == 1 and parts[next(iter(small))].part in spacers:
                    continue
                small_subs = {parts[i].submodel for i in small}
                same_sub = bool(primary_subs & small_subs)
                if not same_sub:
                    continue  # Cross-submodel kinematic pivot (hinge/crank/link) is intentional
                has_rot = any(parts[i].part in rot_parts for i in small)
                if has_rot:
                    continue  # Wheel/gear/pulley on pin is intentional rotation
                sample_names = ", ".join(f"{parts[i].part}" for i in sorted(small)[:4])
                if p.part in frictionless_through:
                    report.findings.append(
                        Finding(
                            "ERROR",
                            "FRICTIONLESS_PIN_FREE_SPIN",
                            p.idx,
                            f"Rigid same-submodel assembly ({len(small)} pcs: {sample_names}) hangs solely on 1 frictionless pin {_part_label(p)} — use friction pin (2780/6558) + second bracing pin!",
                        )
                    )
                elif p.part in frictionless_half and len(small) >= 2:
                    sev = "WARN" if strict_rigidity else "INFO"
                    report.findings.append(
                        Finding(
                            sev,
                            "SINGLE_HALF_PIN_STUD_MOUNT",
                            p.idx,
                            f"Same-submodel assembly ({len(small)} pcs: {sample_names}) mounts via 1 frictionless 4274 half-pin {_part_label(p)} — prefer 89678 friction half-pin or 2-point brace for zero rotation",
                        )
                    )
                elif p.part in friction_pins and len(small) >= 6:
                    sev = "WARN" if strict_rigidity else "INFO"
                    report.findings.append(
                        Finding(
                            sev,
                            "SINGLE_PIN_SWIVEL_RISK",
                            p.idx,
                            f"Large same-submodel assembly ({len(small)} pcs: {sample_names}) relies on only 1 friction pin {_part_label(p)} — consider a second pin or stud lock against torque swivel",
                        )
                    )

    return report


def print_report(rep: AuditReport, verbose: bool = False) -> None:
    errs = rep.errors
    warns = rep.warnings
    infos = [f for f in rep.findings if f.severity == "INFO"]
    status = "PASS" if not errs else "FAIL"
    print("=" * 80)
    print(f"REALISTIC LEGO CONNECTION AUDIT: {rep.model_name} ({rep.part_count} parts)  [{status}]")
    print("=" * 80)
    jc = ", ".join(f"{k}={v}" for k, v in sorted(rep.joint_counts.items()))
    print(f"  Verified mechanical joints ({len(rep.edges)} total): {jc}")
    cargo_islands = sum(1 for f in infos if f.code == "GRAVITY_CARGO")
    bad_islands = sum(1 for f in errs if f.code == "DISCONNECTED_ISLAND")
    print(
        f"  Real joint connectivity: main body = {len(rep.islands[0])}/{rep.part_count} pcs | "
        f"disconnected islands = {bad_islands} | loose cargo sub-assemblies = {cargo_islands}"
    )
    print(f"  Findings: {len(errs)} ERROR(s), {len(warns)} WARN(s), {len(infos)} INFO(s)")

    for f in errs:
        print(f"  [ERROR] {f.code:20s}: {f.message}")
    for f in warns:
        print(f"  [WARN]  {f.code:20s}: {f.message}")
    if verbose:
        for f in infos:
            print(f"  [INFO]  {f.code:20s}: {f.message}")


def eval_rig_poses(
    mpd_path: Path,
    rig_path: Path,
    poses: list[tuple[str, dict[str, float]]],
) -> list[tuple[str, dict[str, float], list[PlacedPart]]]:
    """Evaluate one or more kinematic slider poses using docs/viewer/ldraw_parser.js via Node."""
    parser_js = (ROOT / "docs" / "viewer" / "ldraw_parser.js").resolve()
    node_code = f"""
import fs from 'fs';
import {{ parseLDrawMPD, applyRigReparenting, updateSceneTransforms, mat4Mul }} from {json.dumps("file://" + str(parser_js))};
const mpdText = fs.readFileSync({json.dumps(str(mpd_path.resolve()))}, 'utf8');
const rigDef = JSON.parse(fs.readFileSync({json.dumps(str(rig_path.resolve()))}, 'utf8'));
const poses = JSON.parse(fs.readFileSync(0, 'utf8'));
const scene = parseLDrawMPD(mpdText);
applyRigReparenting(scene, rigDef);
const defaults = {{}};
for (const s of (rigDef.sliders || [])) defaults[s.id] = s.default ?? 0;
const out = [];
for (const [label, overrides] of poses) {{
  const vals = Object.assign({{}}, defaults, overrides);
  updateSceneTransforms(scene, rigDef, vals, 0, null);
  const parts = [];
  for (const p of scene.leafParts) {{
    const m = mat4Mul(p.node.ldrawWorldMat, p.localMat);
    parts.push([
      p.index, p.partId, p.colorId, p.node.name, p.comment || '',
      m[12], m[13], m[14],
      m[0], m[4], m[8], m[1], m[5], m[9], m[2], m[6], m[10]
    ]);
  }}
  out.push([label, vals, parts]);
}}
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_code],
        input=json.dumps(poses),
        text=True,
        capture_output=True,
        check=True,
    )
    raw = json.loads(proc.stdout)
    result: list[tuple[str, dict[str, float], list[PlacedPart]]] = []
    for label, vals, raw_parts in raw:
        plist = [
            PlacedPart(
                idx=int(r[0]),
                part=str(r[1]),
                color=int(r[2]),
                pos=(float(r[5]), float(r[6]), float(r[7])),
                rot=(
                    (float(r[8]), float(r[9]), float(r[10])),
                    (float(r[11]), float(r[12]), float(r[13])),
                    (float(r[14]), float(r[15]), float(r[16])),
                ),
                submodel=str(r[3]),
                comment=str(r[4]),
            )
            for r in raw_parts
        ]
        result.append((label, vals, plist))
    return result


def build_dof_sweep_poses(
    rig_def: dict,
    only_dofs: list[str] | None = None,
) -> list[tuple[str, dict[str, float]]]:
    """Generate a comprehensive set of single-DOF extremes/midpoints + combined action poses from rig_def.
    If only_dofs is provided (e.g. ['drive_deg']), sweep only those slider(s) plus default for fast local dev."""
    sliders = {s["id"]: s for s in rig_def.get("sliders", [])}
    only_set = set(only_dofs) if only_dofs else None
    poses: list[tuple[str, dict[str, float]]] = [("default", {})]

    # Sweep each slider individually across min, midpoints, and max
    for sid, s in sliders.items():
        if only_set is not None and sid not in only_set:
            continue
        mn, mx = float(s["min"]), float(s["max"])
        if sid == "drive_deg":
            # Full 360° Pitman crank sweep (1.4x ratio -> covers 45°, 90°, 135°, 180°, 200°, 225°, 270°, 315°!)
            samples = [32.0, 64.0, 96.0, 128.6, 142.9, 161.0, 193.0, 225.0, 270.0]
        elif sid == "steer_deg":
            samples = [mn, mn * 0.5, mx * 0.5, mx]
        elif sid == "mower_clutch":
            samples = [0.0, 1.0]
        elif sid == "mower_fold_deg":
            samples = [0.0, 25.0, 45.0, 54.0, 58.0, 60.0, 62.0, mx]
        elif sid == "hitch_deg":
            samples = [mn, mx * 0.5, mx]
        elif sid == "hood_open_deg":
            samples = [mx * 0.5, mx]
        elif sid == "plow_flip_deg":
            samples = [45.0, 90.0, 135.0, 180.0]
        elif sid == "trailer_tip_deg":
            samples = [20.0, mx]
        else:
            samples = [mn, (mn + mx) * 0.5, mx]
        for val in samples:
            if abs(val - float(s.get("default", 0.0))) < 1e-6:
                continue
            ov = {sid: val}
            # Test drive_deg with mower lowered & clutched ON when possible so Pitman + knife + engine all move!
            if sid == "drive_deg" and "mower_fold_deg" in sliders and "mower_clutch" in sliders:
                ov["mower_fold_deg"] = 0.0
                ov["mower_clutch"] = 1.0
            # Test plow turnover at lifted hitch height (real operating pose) AND at rest
            if sid == "plow_flip_deg" and "hitch_deg" in sliders:
                ov["hitch_deg"] = float(sliders["hitch_deg"]["max"])
            poses.append((f"{sid}={val:g}", ov))

    # Add combined stress poses (everything active at once!) when sweeping all DOFs
    if only_set is None:
        combo: dict[str, float] = {}
        if "steer_deg" in sliders:
            combo["steer_deg"] = float(sliders["steer_deg"]["max"])
        if "drive_deg" in sliders:
            combo["drive_deg"] = 128.6
        if "mower_fold_deg" in sliders:
            combo["mower_fold_deg"] = float(sliders["mower_fold_deg"]["max"])
        if "hitch_deg" in sliders:
            combo["hitch_deg"] = float(sliders["hitch_deg"]["max"])
        if "hood_open_deg" in sliders:
            combo["hood_open_deg"] = float(sliders["hood_open_deg"]["max"])
        if "plow_flip_deg" in sliders:
            combo["plow_flip_deg"] = 90.0
        if "trailer_tip_deg" in sliders:
            combo["trailer_tip_deg"] = float(sliders["trailer_tip_deg"]["max"])
        if combo:
            poses.append(("combo_all_max", combo))
            combo_left = dict(combo)
            if "steer_deg" in sliders:
                combo_left["steer_deg"] = float(sliders["steer_deg"]["min"])
            if "mower_fold_deg" in sliders and "mower_clutch" in sliders:
                combo_left["mower_fold_deg"] = 0.0
                combo_left["mower_clutch"] = 1.0
                combo_left["drive_deg"] = 128.6
            poses.append(("combo_cut_left", combo_left))

    return poses


def ensure_inspector_bin(explicit_bin: Path | None = None) -> Path | None:
    """Locate or auto-compile tools/lego_inspector.cpp -> tools/bin/lego_inspector."""
    if explicit_bin is not None:
        return explicit_bin if explicit_bin.exists() else None
    src = ROOT / "tools" / "lego_inspector.cpp"
    out_dir = ROOT / "tools" / "bin"
    out_bin = out_dir / "lego_inspector"
    if src.exists():
        needs_build = (not out_bin.exists()) or (src.stat().st_mtime > out_bin.stat().st_mtime)
        if needs_build:
            out_dir.mkdir(parents=True, exist_ok=True)
            for flags in (["-O3", "-fopenmp"], ["-O3"]):
                res = subprocess.run(
                    ["g++", *flags, str(src), "-o", str(out_bin)],
                    capture_output=True,
                    text=True,
                )
                if res.returncode == 0 and out_bin.exists():
                    break
        if out_bin.exists():
            return out_bin
    return None


_MATE_TIRES_RIMS = {("23798", "15038"), ("32019", "86652"), ("70695", "56145"), ("61254", "42610"), ("3483", "42610")}
_MATE_GEARS = {"32270", "32269", "62821", "6589", "94925", "18946", "3648b", "27938"}


def _is_expected_mech_mate(a_sub: str, a_part: str, b_sub: str, b_part: str) -> bool:
    """Only allow truly intentional sliding/meshing mates not already in verified_pairs (vp).
    Never blindly ignore axles, pins, clips, or 15100 connectors — those must be verified in vp!"""
    pair = tuple(sorted((a_part, b_part)))
    if pair in _MATE_TIRES_RIMS and a_sub == b_sub:
        return True
    if pair in {("18947", "18948"), ("18946", "18947"), ("18947", "6641"), ("18946", "18948")}:
        return True
    if pair in {("2850b", "2851"), ("2851", "2852"), ("2852", "2853a")}:
        return True
    if a_part in _MATE_GEARS and b_part in _MATE_GEARS:
        return True
    return False


def check_pose_collisions_inspector(
    parts: list[PlacedPart],
    inspector_bin: Path,
    verified_pairs: set[tuple[int, int]] | None = None,
    inset: float = 1.4,
    min_tris: int = 8,
) -> list[dict]:
    """Run exact 3D mesh collision detection via lego_inspector binary, skipping only verified legal LEGO joints."""
    import tempfile

    parts_dir = ROOT / "docs" / "viewer" / "parts"
    vp = verified_pairs or set()
    lines = [f"COLLIDE {min_tris}"]
    for p in parts:
        r = p.rot
        m = [
            r[0][0], r[1][0], r[2][0], 0.0,
            r[0][1], r[1][1], r[2][1], 0.0,
            r[0][2], r[1][2], r[2][2], 0.0,
            p.pos[0], p.pos[1], p.pos[2], 1.0,
        ]
        m_str = " ".join(f"{x:.6f}" for x in m)
        cmt = p.comment.replace("\n", " ")
        lines.append(f"PART {p.idx} {p.part} {p.submodel} 180 180 180 {m_str} #{p.idx}|{cmt}")

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write("\n".join(lines))
        scene_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [str(inspector_bin), str(parts_dir), str(scene_path), "--inset", str(inset)],
            text=True,
            capture_output=True,
            check=True,
        )
    finally:
        scene_path.unlink(missing_ok=True)

    def _extract_idx(desc: str) -> int | None:
        pos = desc.find("(#")
        if pos < 0:
            return None
        bar = desc.find("|", pos + 2)
        if bar < 0:
            return None
        try:
            return int(desc[pos + 2 : bar])
        except ValueError:
            return None

    clashes: list[dict] = []
    for line in proc.stdout.splitlines():
        if not line.startswith("CLASH\t"):
            continue
        _, cnt_s, a_desc, b_desc, pt = line.split("\t")
        ia, ib = _extract_idx(a_desc), _extract_idx(b_desc)
        if ia is not None and ib is not None and (min(ia, ib), max(ia, ib)) in vp:
            continue
        a_sub, a_rest = a_desc.split(":", 1)
        a_part = a_rest.split("(", 1)[0]
        b_sub, b_rest = b_desc.split(":", 1)
        b_part = b_rest.split("(", 1)[0]
        if _is_expected_mech_mate(a_sub, a_part, b_sub, b_part):
            continue
        clashes.append({"tris": int(cnt_s), "a": a_desc, "b": b_desc, "pt": pt})
    return clashes


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify physical LEGO connection realism for LDraw (.mpd/.ldr) models.")
    ap.add_argument("models", nargs="+", type=Path, help="One or more .mpd/.ldr model files")
    ap.add_argument("--rig", type=Path, default=None, help="Optional rig_*.json file for kinematic DOF sweep")
    ap.add_argument("--sweep-dof", action="store_true", help="Sweep sliders in --rig across their full range")
    ap.add_argument("--dof", action="append", default=None, help="Limit --sweep-dof to specific slider ID(s) for fast dev (repeatable)")
    ap.add_argument("--collide", action="store_true", help="Also run 3D triangle-mesh collision check via lego_inspector")
    ap.add_argument("--inspector-bin", type=Path, default=None, help="Path to lego_inspector binary (auto-built from tools/lego_inspector.cpp if omitted)")
    ap.add_argument("--strict-rigidity", action="store_true", help="Promote single-half-pin stud mounts & large single-friction-pin swivel risks from INFO to WARN")
    ap.add_argument("--verbose", "-v", action="store_true", help="Show INFO findings too")
    args = ap.parse_args()

    inspector_bin = ensure_inspector_bin(args.inspector_bin) if args.collide else None
    if args.collide and inspector_bin is None:
        print("ERROR: --collide requested but tools/lego_inspector.cpp could not be compiled/found!", file=sys.stderr)
        return 1

    total_errors = 0
    total_warns = 0
    total_collisions = 0
    total_audits = 0

    for mpath in args.models:
        if args.sweep_dof and args.rig:
            rig_def = json.loads(args.rig.read_text(encoding="utf-8"))
            pose_specs = build_dof_sweep_poses(rig_def, only_dofs=args.dof)
            evaluated = eval_rig_poses(mpath, args.rig, pose_specs)
            print("=" * 80)
            print(f"KINEMATIC DOF SWEEP: {mpath.name} + {args.rig.name} ({len(evaluated)} poses)")
            print("=" * 80)
            for label, vals, posed_parts in evaluated:
                rep = verify_parts_connections(
                    posed_parts,
                    model_name=f"{mpath.name}[{label}]",
                    strict_rigidity=args.strict_rigidity,
                )
                vp = {(min(e.a, e.b), max(e.a, e.b)) for e in rep.edges}
                cols = check_pose_collisions_inspector(posed_parts, inspector_bin, vp) if (args.collide and inspector_bin) else []
                errs, warns = rep.errors, rep.warnings
                status = "PASS" if (not errs and not warns and not cols) else "FAIL"
                col_str = f" | clashes={len(cols)}" if (args.collide and inspector_bin) else ""
                print(f"  [{status}] {label:22s}: {len(errs)} ERR, {len(warns)} WARN, joints={len(rep.edges)}{col_str}")
                for f in errs:
                    print(f"         [ERROR] {f.code:20s}: {f.message}")
                for f in warns:
                    print(f"         [WARN]  {f.code:20s}: {f.message}")
                for c in cols:
                    print(f"         [CLASH] {c['a']} <-> {c['b']} (tris={c['tris']} @ {c['pt']})")
                total_errors += len(errs)
                total_warns += len(warns)
                total_collisions += len(cols)
                total_audits += 1
        else:
            parts = parse_mpd(mpath)
            rep = verify_parts_connections(
                parts,
                model_name=mpath.name,
                is_standalone_impl=mpath.name.startswith("impl_"),
                strict_rigidity=args.strict_rigidity,
            )
            print_report(rep, verbose=args.verbose)
            cols = []
            if args.collide and inspector_bin:
                vp = {(min(e.a, e.b), max(e.a, e.b)) for e in rep.edges}
                cols = check_pose_collisions_inspector(parts, inspector_bin, vp)
                print(f"  3D mesh collisions: {len(cols)}")
                for c in cols:
                    print(f"  [CLASH] {c['a']} <-> {c['b']} (tris={c['tris']} @ {c['pt']})")
            total_errors += len(rep.errors)
            total_warns += len(rep.warnings)
            total_collisions += len(cols)
            total_audits += 1

    print("=" * 80)
    if total_errors == 0 and total_warns == 0 and total_collisions == 0:
        print(f"SUMMARY: ALL {total_audits} AUDIT(S) PASSED WITH 0 ERRORS, 0 WARNINGS, 0 COLLISIONS!")
        return 0
    print(f"SUMMARY: {total_errors} ERROR(S), {total_warns} WARN(S), {total_collisions} CLASH(ES) ACROSS {total_audits} AUDIT(S).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
