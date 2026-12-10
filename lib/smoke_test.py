#!/usr/bin/env python3
"""Pipeline smoke test: builds a valid Fendt-themed Technic 2-gear test jig (.mpd)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lib.colors import Color
from lib.ldraw_builder import BRICK, STUD, MPDProject, rot_y, rot_z


def build_smoke_test() -> Path:
    proj = MPDProject(
        name="smoke_test",
        description="Fendt-colored Technic 16T Gear Pair Smoke Test",
    )

    # Submodel 1: Base plate 6x8 (3036):
    # X in [-80, 80] (8 studs: stud centers at ±10, ±30, ±50, ±70)
    # Z in [-60, 60] (6 studs: stud centers at ±10, ±30, ±50)
    # Wait: let's check parity! A 1x4 Technic brick (3701) has X in [-40, 40] (even, 4 studs:
    # stud centers at -30, -10, +10, +30) and Z in [-10, 10] (odd, 1 stud: center at 0).
    # So on an EVEN-Z plate (stud rows at Z = -50, -30, -10, +10, +30, +50),
    # 3701 sits cleanly on stud row Z = -10 (spanning Z in [-20, 0])!
    # Its 3 Technic holes sit at X = -20, 0, +20 (between the 4 studs!).
    frame_z = -10.0

    base = proj.submodel("base", "Base Platform")
    base.add("3036", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), comment="Base plate 6x8")
    # Decorative Fendt color accent bricks along the back row (Z = -40 -> spans [-60, -20],
    # cleanly behind the Technic wall at [-20, 0], and outside the rear bush at Z = -30!)
    # Put 2x2 bricks (3003) at the two back corners X = ±60, Z = -40
    base.add("3003", Color.GREEN, pos=(-60, -BRICK, -40), comment="Green 2x2 accent")
    base.add("3003", Color.DARK_GREEN, pos=(60, -BRICK, -40), comment="Dark Green 2x2 accent")
    # And two 2x2 bricks at front corners X = ±60, Z = +40 (well clear of gears at X = ±20, Z = +10)
    base.add("3003", Color.DARK_GREEN, pos=(-60, -BRICK, 40), comment="Dark Green 2x2 front-left")
    base.add("3003", Color.GREEN, pos=(60, -BRICK, 40), comment="Green 2x2 front-right")

    # Submodel 2: Technic gear frame (two stacked 1x4 Technic bricks 3701 at Z = frame_z)
    frame = proj.submodel("technic_frame", "Technic Frame")
    frame.add("3701", Color.BLACK, pos=(0, -BRICK, frame_z), comment="Lower 1x4 Technic brick")
    frame.add("3701", Color.DARK_BLUISH_GRAY, pos=(0, -2 * BRICK, frame_z), comment="Upper 1x4 Technic brick")
    # Cap top with a smooth Dark Green 1x4 tile (2431) at Y = -2*BRICK - 8
    frame.add("2431", Color.DARK_GREEN, pos=(0, -2 * BRICK - 8, frame_z), comment="Dark Green 1x4 tile cap")

    # Submodel 3: Two meshing 16T gears on 4L axles with Red Technic bushes
    # Upper 3701 holes are at Y = -2*BRICK + 10 = -38, X = -20 and +20, centered at Z = frame_z (-10)
    hole_y = -2 * BRICK + 10
    gear_left = proj.submodel("gear_axle_left", "Left 16T Gear Assembly")
    gear_left.add("3705", Color.BLACK, pos=(0, 0, 0), rot=rot_y(90), comment="4L axle along Z")
    gear_left.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 20), comment="16T gear front")
    gear_left.add("3713", Color.RED, pos=(0, 0, -20), comment="Red bush rear")

    gear_right = proj.submodel("gear_axle_right", "Right 16T Gear Assembly (phased 11.25 deg)")
    gear_right.add("3705", Color.BLACK, pos=(0, 0, 0), rot=rot_y(90), comment="4L axle along Z")
    gear_right.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 20), rot=rot_z(11.25), comment="16T gear meshed")
    gear_right.add("3713", Color.RED, pos=(0, 0, -20), comment="Red bush rear")

    # Assemble into main model
    proj.main.add_submodel(base, pos=(0, 0, 0))
    proj.main.step()
    proj.main.add_submodel(frame, pos=(0, 0, 0))
    proj.main.step()
    proj.main.add_submodel(gear_left, pos=(-STUD, hole_y, frame_z))
    proj.main.add_submodel(gear_right, pos=(STUD, hole_y, frame_z))

    out = Path("/tmp/lego_smoke_test/smoke_test.mpd")
    out.parent.mkdir(parents=True, exist_ok=True)
    proj.write(out)
    print(f"Wrote {out}")
    return out


if __name__ == "__main__":
    build_smoke_test()
