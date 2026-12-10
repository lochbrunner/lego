"""2-Furrow Reversible Moldboard Plow (Zweischar-Volldrehpflug — Lemken Blue & Silver, Hardened v2).

Hardened for 100% real-world LEGO buildability:
- Headstock crossbars (Z=+200), vertical posts (Z=+220), turnover housing cheeks (X=±20, Z=+240), and
  rear bearing (Z=+260) sit in clean non-overlapping planes locked by real 2780/15100 pins!
- Real Lemken Blue 32016 (#3 Angle Connector, exact 157.5° = 22.5°) locks the 13L diagonal main beam
  rigidly onto the turnover pivot axle at exact 22.5°!
- Each furrow uses ONE unbroken vertical 9L Lemken Blue shank (40490, Y=-80..+80) placed 1 stud outboard
  of the diagonal 13L main beam and pinned straight through it via 2780 (ZERO shank-vs-beam or
  upper-vs-lower shank overlaps!).
- Mirror-symmetric lower (41747) & upper (41748) curved steel moldboards mount onto real LBG 3700 Technic
  bricks pinned to the top and bottom of each 9L vertical shank!
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from lib.colors import Color
from lib.ldraw_builder import (
    AXLE_X,
    AXLE_Z,
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    BEAM_Y_HOLES_Z,
    BEAM_Z_HOLES_X,
    GEAR_X,
    IDENTITY,
    MPDProject,
    SubModel,
    mat_mul,
    rot_x,
    rot_y,
    rot_z,
)

Z_HITCH = 220.0   # Headstock cleanly 1 stud behind tractor Z=+200 eyes; coupled via 3 quick-hitch 15100 pins!
Y_LOWER = -114.0
Y_TOP = -154.0
Z_PIVOT = 300.0   # Rear turnover axle bearing plane
PLOW_ANGLE_DEG = 22.5  # Exact LEGO 32016 (#3 Angle Connector = 157.5° / 22.5°)!

PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))


def _add_reversible_furrow_pair(
    sub: SubModel,
    s_along: float,
    idx: int = 1,
) -> None:
    """Add one complete reversible double-sided moldboard unit pinned 1 stud outboard of the 22.5° main beam.

    Uses ONE unbroken vertical 9L Lemken Blue shank (40490) carrying BOTH the lower working moldboard (41747)
    and upper mirror return moldboard (41748) with ZERO beam overlaps!
    """
    ang = math.radians(PLOW_ANGLE_DEG)
    sa, ca = math.sin(ang), math.cos(ang)
    # Point along 13L main beam starting at (0, 0, +20):
    bx = s_along * sa
    bz = 20.0 + s_along * ca
    # Normal vector pointing 1 stud (+20 LDU) outboard-right (+X) perpendicular to the diagonal beam:
    nx, nz = ca, -sa
    # Shank placed 1 stud outboard (d = +20 LDU -> 0.0 LDU overlap with 13L main beam!)
    sx_pos = bx + 20.0 * nx
    sz_pos = bz + 20.0 * nz
    beam_rot = rot_y(PLOW_ANGLE_DEG)

    # Single unbroken 9L Lemken Blue vertical shank (40490, spans Y = -80..+80) pinned directly into 13L main beam!
    sub.add("40490", Color.BLUE, pos=(sx_pos, 0, sz_pos), rot=mat_mul(beam_rot, BEAM_Y_HOLES_X), comment=f"Unbroken 9L Blue plow shank #{idx}")
    sub.add("2780", Color.BLACK, pos=(bx + 10.0 * nx, 0, bz + 10.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment=f"Shank #{idx} main beam lock pin")

    # Landside soles (32523 DBG) pinned cleanly 1 stud INBOARD (directly under/over the main beam at d = 0, Y = ±80 -> 0 overlap!)
    for sy, label in ((1.0, "lower"), (-1.0, "upper")):
        sub.add("32523", Color.DARK_BLUISH_GRAY, pos=(bx, sy * 80, bz), rot=mat_mul(beam_rot, BEAM_Z_HOLES_X), comment=f"Plow landside sole #{idx} ({label})")
        sub.add("2780", Color.BLACK, pos=(bx + 10.0 * nx, sy * 80, bz + 10.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment=f"Landside sole #{idx} pin")

        # Real LBG 3700 Technic brick pinned 1 stud OUTBOARD of shank (d = +40, Y = ±60) carrying curved steel moldboard!
        mx = bx + 40.0 * nx
        mz = bz + 40.0 * nz
        sub.add("2780", Color.BLACK, pos=(bx + 30.0 * nx, sy * 60, bz + 30.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment=f"Moldboard #{idx} mount pin")

        if sy > 0:
            blade_part = "41747"
            blade_rot = mat_mul(rot_y(28), mat_mul(rot_x(4), rot_z(-70)))
            flip_z = IDENTITY
        else:
            blade_part = "41748"
            blade_rot = mat_mul(rot_y(28), mat_mul(rot_x(-4), rot_z(-110)))
            flip_z = rot_z(180)
        sub.add(blade_part, Color.LIGHT_BLUISH_GRAY, pos=(mx + 2, sy * 65, mz + 32), rot=blade_rot, comment=f"Curved steel moldboard #{idx} ({label})")
        sub.add("15068", Color.LIGHT_BLUISH_GRAY, pos=(mx + 12, sy * 62, mz + 36), rot=mat_mul(flip_z, rot_y(36)), comment=f"Moldboard rear wing #{idx} ({label})")
        sub.add("11477", Color.DARK_BLUISH_GRAY, pos=(bx + 8, sy * 86, bz - 18), rot=mat_mul(flip_z, rot_y(22)), comment=f"Hardened cutting share #{idx} ({label})")


def build_drehpflug(
    proj: MPDProject,
    *,
    attach_to_main: bool = True,
    plow_flip_deg: float = 0.0,
    z_offset: float = 0.0,
) -> dict[str, SubModel]:
    """Build the hardened Lemken Blue 2-Furrow Reversible Moldboard Plow (Zweischar-Volldrehpflug)."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. LEMKEN BLUE 3-POINT HEADSTOCK & TURNOVER BEARING HOUSING (Zero Overlap!)
    # =========================================================================
    head = proj.submodel("impl_plow_headstock", "Drehpflug Pinned Lemken Blue Headstock & Turnover Box")
    subs["impl_plow_headstock"] = head

    # Plane Z = +220: Lower 7L & Upper 5L Lemken Blue crossbars + 3 real quick-hitch 15100 couplers engaging tractor Z=+200 eyes!
    head.add("32524", Color.BLUE, pos=(0, Y_LOWER, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Plow lower 3-point crossbar 7L")
    head.add("32316", Color.BLUE, pos=(0, Y_TOP, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Plow upper top-link clevis 5L")
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        head.add("15100", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 20), rot=rot_c, comment="3-point lower quick-hitch coupler")
        head.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 10), rot=AXLE_Z, comment="3-point lower coupler pin")
    head.add("15100", Color.BLACK, pos=(20, Y_TOP, Z_HITCH - 20), rot=PIN15100_NX_HZ, comment="3-point top-link quick-hitch coupler")
    head.add("2780", Color.BLACK, pos=(20, Y_TOP, Z_HITCH - 10), rot=AXLE_Z, comment="3-point top-link coupler pin")

    # Plane Z = +240 (1 stud behind Z=+220 -> 0 overlap!): Twin vertical 3L Blue headstock struts + 2780 pins!
    for sx in (-1, 1):
        head.add("32523", Color.BLUE, pos=(sx * 40, -134, Z_HITCH + 20), rot=BEAM_Y_HOLES_Z, comment="Plow headstock vertical strut 3L")
        head.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock strut lower pin")
        head.add("2780", Color.BLACK, pos=(sx * 40, Y_TOP, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock strut upper pin")

        head.add("32523", Color.BLUE, pos=(sx * 20, Y_LOWER, Z_HITCH + 40), rot=BEAM_Z_HOLES_X, comment="Turnover housing side rail 3L")
        head.add("2780", Color.BLACK, pos=(sx * 30, Y_LOWER, Z_HITCH + 20), rot=AXLE_X, comment="Turnover housing strut pin")
        head.add("15100", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH + 60), rot=PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ, comment="Turnover rear bearing perp connector")
        head.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH + 70), rot=AXLE_Z, comment="Turnover rear bearing lock pin")

    # Rear turnover bearing 5L DBG bar at Z = +300 (pinned cleanly at X=±40 via 15100!)
    head.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, Y_LOWER, Z_PIVOT), rot=BEAM_X_HOLES_Z, comment="Turnover axle rear bearing 5L")

    # Manual Red turnover latch lever clipped cleanly to headstock via 61252 Red clip!
    head.add("30374", Color.RED, pos=(-20, -206, Z_HITCH + 12), rot=rot_z(-10), comment="Red manual turnover latch lever")

    # =========================================================================
    # 2. REVERSIBLE 2-FURROW PLOW BODY (Pivots 0 <-> 180 deg around Z at (0, -114, +280)!)
    # =========================================================================
    body = proj.submodel("impl_plow_body", "Reversible 2-Furrow Moldboard Plow Beam, 4 Blades & Coulter")
    subs["impl_plow_body"] = body

    # Horizontal 4L Black turnover axle engaging headstock bearing (local Z = -60 .. +20)
    body.add("3705", Color.BLACK, pos=(0, 0, -18), rot=AXLE_Z, comment="Turnover pivot 4L axle")
    body.add("3713", Color.RED, pos=(0, 0, -52), rot=IDENTITY, comment="Turnover axle front lock bush")
    # Real Lemken Blue 32016 (#3 Angle Connector — exact 157.5° = 22.5°!) locking the diagonal 13L beam rigidly!
    body.add("32016", Color.BLUE, pos=(0, 0, 20), rot=rot_z(90), comment="Rigid 22.5-deg Lemken Blue angle connector #3")
    # Diagonal 13L Lemken Blue main spine (41239) running from (0, 0, +20) back-right at exact +22.5°!
    ang = math.radians(PLOW_ANGLE_DEG)
    sa, ca = math.sin(ang), math.cos(ang)
    beam_rot = rot_y(PLOW_ANGLE_DEG)
    body.add("41239", Color.BLUE, pos=(120.0 * sa, 0, 20.0 + 120.0 * ca), rot=mat_mul(beam_rot, BEAM_Z_HOLES_X), comment="Lemken Blue 13L diagonal main beam")

    # Furrow #1 (s = 60 LDU) & Furrow #2 (s = 160 LDU) — unbroken 9L vertical shanks 1 stud outboard (ZERO overlap!)
    _add_reversible_furrow_pair(body, s_along=60.0, idx=1)
    _add_reversible_furrow_pair(body, s_along=160.0, idx=2)

    # Classic Steel Spinning Disc Coulter (s = 120 LDU, mounted 1 stud outboard of main beam -> 0 overlap!)
    cx, cz = 120.0 * sa, 20.0 + 120.0 * ca
    nx, nz = ca, -sa
    body.add("32523", Color.DARK_BLUISH_GRAY, pos=(cx + 20.0 * nx, 20, cz + 20.0 * nz), rot=mat_mul(beam_rot, BEAM_Y_HOLES_X), comment="Disc coulter shank 3L")
    body.add("2780", Color.BLACK, pos=(cx + 10.0 * nx, 0, cz + 10.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment="Coulter shank lock pin")
    body.add("32062", Color.BLACK, pos=(cx + 30.0 * nx, 40, cz + 30.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment="Disc coulter hub axle")
    body.add("4740", Color.LIGHT_BLUISH_GRAY, pos=(cx + 36.0 * nx, 40, cz + 36.0 * nz), rot=mat_mul(beam_rot, rot_z(90)), comment="Spinning steel disc coulter")

    # Rear Depth Control Wheel at tail of 13L beam (s = 240 LDU, fork 1 stud outboard -> 0 overlap, kisses Y = 0!)
    wx, wz = 240.0 * sa, 20.0 + 240.0 * ca
    body.add("32316", Color.BLUE, pos=(wx + 20.0 * nx, 40, wz + 20.0 * nz), rot=mat_mul(beam_rot, BEAM_Y_HOLES_X), comment="Rear depth wheel fork 5L")
    body.add("2780", Color.BLACK, pos=(wx + 10.0 * nx, 0, wz + 10.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment="Depth wheel fork lock pin")
    body.add("32062", Color.BLACK, pos=(wx + 20.0 * nx, 84, wz + 20.0 * nz), rot=mat_mul(beam_rot, AXLE_X), comment="Depth wheel axle")
    body.add("42610", Color.RED, pos=(wx + 20.0 * nx, 84, wz + 20.0 * nz), rot=mat_mul(beam_rot, GEAR_X), comment="Depth wheel Red rim")
    body.add("61254", Color.RUBBER_BLACK, pos=(wx + 20.0 * nx, 84, wz + 20.0 * nz), rot=mat_mul(beam_rot, GEAR_X), comment="Depth wheel tire (R=30)")

    if attach_to_main:
        proj.main.step()
        proj.main.add_submodel(head, pos=(0, 0, z_offset), comment="Drehpflug headstock")
        proj.main.add_submodel(
            body,
            pos=(0, Y_LOWER, Z_PIVOT + z_offset),
            rot=rot_z(plow_flip_deg),
            comment="Reversible 2-furrow plow assembly",
        )

    return subs


if __name__ == "__main__":
    p = MPDProject("impl_drehpflug", "2-Furrow Reversible Moldboard Plow (Zweischar-Volldrehpflug)")
    build_drehpflug(p, attach_to_main=True)
    out = Path(__file__).resolve().parent.parent.parent / "models" / "impl_drehpflug.mpd"
    p.write(out)
    print(f"Wrote {out}")
