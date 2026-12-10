"""Classic Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) for the Fendt Dieselross (v2 polished).

Features:
- Under-chassis Green mounting frame & eccentric drive pulley (collision-free!)
- Reciprocating wooden-tone (Tan) pitman push-rod ("Treibholz")
- Hinged cutter bar that folds smoothly from 0 deg (horizontal grass-cutting)
  up to 85 deg (upright road-transport position beside the driver!)
- Row of 8 Flat Silver metallic finger guards (49668) + reciprocating Light Bluish Gray
  serrated knife bar (54200 cheese slopes)
- Classic bright Red outer divider shoe, angled swath board ("Schwadbrett") & upward guide rod
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from colors import Color
from ldraw_builder import (
    AXLE_X,
    AXLE_Z,
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    GEAR_Z,
    IDENTITY,
    MPDProject,
    SubModel,
    mat_mul,
    rot_x,
    rot_y,
    rot_z,
)
from fendt import specs as S


def build_mower_submodels(
    proj: MPDProject,
    *,
    mower_fold_deg: float = 0.0,
) -> dict[str, SubModel]:
    """Create the right-side Mähbalken mounting bracket, eccentric drive, hinged bar & reciprocating knife."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. UNDER-BELLY MOWER MOUNTING FRAME & ECCENTRIC BEARING (Static)
    # =========================================================================
    mount = proj.submodel("mower_mount", "Mähbalken Under-Chassis Bracket & Lift Linkage")
    subs["mower_mount"] = mount

    # Vertical 7L Green drop arm at X = +60, Z = -180 (spans Y = -134 .. -14, clear of Z=-200 rail post!)
    mount.add("32524", Color.GREEN, pos=(60, -74, S.Z_MOWER + 20), rot=BEAM_Y_HOLES_X, comment="Mower vertical drop bracket 7L")
    mount.add("2780", Color.BLACK, pos=(50, S.Y_RAIL_LOW, S.Z_MOWER + 20), rot=AXLE_X, comment="Mower mount rail pin")
    # Horizontal lower hinge clevis at Z = -180 (1 stud behind the Z=-200 mower bar -> ZERO overlap!)
    mount.add("32523", Color.GREEN, pos=(60, S.Y_MOWER_HINGE, S.Z_MOWER + 20), rot=BEAM_X_HOLES_Z, comment="Mower lower hinge clevis")
    # Longitudinal 3L hinge pin bridging cleanly from clevis (Z=-180) forward into mower inner shoe (Z=-200)!
    mount.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 10), rot=AXLE_Z, comment="Mower fold hinge 3L axle")
    # Under-belly eccentric drive bearing cleanly below chassis at Y = -84, Z = -220 (clear of 16T gear at Z=-180!)
    mount.add("32523", Color.DARK_BLUISH_GRAY, pos=(0, -84, S.Z_MOWER - 20), rot=BEAM_X_HOLES_Z, comment="Mower drive bearing 3L")

    # =========================================================================
    # 2. SPINNING ECCENTRIC CRANK WHEEL & RECIPROCATING WOODEN PITMAN ROD ("Treibholz")
    # =========================================================================
    ecc = proj.submodel("mower_eccentric", "Mähbalken Eccentric Crank Pulley")
    subs["mower_eccentric"] = ecc
    ecc.add("4185", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="Mower eccentric flywheel pulley")
    ecc.add("32062", Color.BLACK, pos=(0, 0, 0), rot=AXLE_Z, comment="Eccentric hub axle")

    pitman = proj.submodel("mower_pitman_rod", "Reciprocating Wooden Pitman Rod (Treibholz)")
    subs["mower_pitman_rod"] = pitman
    # Wooden-tan push rod connecting eccentric (0, -84, -200) cleanly down-right to inner knife head (+106, -32, -200)!
    pitman.add("3666", Color.TAN, pos=(54, 24, 0), rot=rot_z(28), comment="Wooden pitman drive rod (Treibholz)")

    # =========================================================================
    # 3. HINGED MÄHBALKEN CUTTER BAR (pivots around Z-axis at (X_MOWER_HINGE=+76, Y_MOWER_HINGE=-32, Z_MOWER=-200))
    # =========================================================================
    bar = proj.submodel("mower_bar_hinged", "Hinged Mähbalken Cutter Bar, Finger Guards & Red Swath Board")
    subs["mower_bar_hinged"] = bar

    # Inner Green Hinge Shoe ("Innenschuh") cleanly at local X = 0 .. +40 (beam at X=+10 spans [-19..+39])
    bar.add("32523", Color.GREEN, pos=(10, 0, 0), rot=BEAM_X_HOLES_Z, comment="Inner shoe hinge beam 3L")
    # Curved grass skid shoe sitting cleanly UNDERNEATH at local Y = +24 (above ground Y_local=+32!)
    bar.add("11477", Color.GREEN, pos=(20, 26, -10), rot=IDENTITY, comment="Inner curved grass skid shoe")

    # Main Slim Cutter Bar Spine starting cleanly at local X = +40 .. +200 (centered at X = +120, ZERO overlap with inner shoe!)
    bar.add("3460", Color.DARK_BLUISH_GRAY, pos=(120, 8, 0), comment="Mähbalken steel cutter spine 1x8")
    bar.add("3460", Color.GREEN, pos=(120, 0, 0), comment="Mähbalken Green top cover bar 1x8")
    bar.add("4162", Color.GREEN, pos=(120, -8, 0), comment="Mähbalken smooth Green top tile 1x8")

    # Row of 8 Flat Silver Metallic Mower Finger Guards (49668: teeth point straight FORWARD along -Z!)
    for idx in range(8):
        fx = 50.0 + idx * 20.0
        bar.add("49668", Color.FLAT_SILVER, pos=(fx, 8, -10), rot=IDENTITY, comment=f"Mower metallic finger guard #{idx+1}")

    # Classic Bright RED Outer Divider Shoe ("Außenschuh") & Angled Swath Board ("Schwadbrett") at far tip (X = +210)!
    bar.add("11477", Color.RED, pos=(210, 16, -24), rot=IDENTITY, comment="Red outer crop divider nose")
    bar.add("3020", Color.RED, pos=(210, 8, 20), rot=rot_y(90), comment="Red outer shoe base")
    # Angled Red swath board trailing rearward-inward (clearly above ground!)
    bar.add("2431", Color.RED, pos=(216, -12, 52), rot=mat_mul(rot_y(-18), rot_z(90)), comment="Classic Red swath board (Schwadbrett)")
    # Slender Green swath guide stick sweeping UPWARD & BACK from the top of the Red outer shoe (rot_x(150): local +Y -> UP & BACK!)
    bar.add("30374", Color.GREEN, pos=(216, -4, 24), rot=rot_x(150), comment="Swath guide rod sweeping up-back")

    # =========================================================================
    # 4. RECIPROCATING SERRATED KNIFE BAR (Nested at hinge; slides ±6 LDU along local X!)
    # =========================================================================
    knife = proj.submodel("mower_knife_blade", "Reciprocating Serrated Mähbalken Knife Blade")
    subs["mower_knife_blade"] = knife
    knife.add("3460", Color.LIGHT_BLUISH_GRAY, pos=(120, 0, -16), comment="Sliding steel knife bar 1x8")
    for idx in range(7):
        kx = 60.0 + idx * 20.0
        knife.add("54200", Color.LIGHT_BLUISH_GRAY, pos=(kx, 0, -16), rot=rot_y(180), comment=f"Reciprocating knife tooth #{idx+1}")

    # =========================================================================
    # ASSEMBLE MÄHBALKEN SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    proj.main.step()
    proj.main.add_submodel(mount, pos=(0, 0, 0), comment="Mähbalken under-chassis bracket")
    proj.main.add_submodel(ecc, pos=(0, -84, S.Z_MOWER), comment="Mähbalken eccentric crank pulley")
    proj.main.add_submodel(pitman, pos=(0, -84, S.Z_MOWER - 10), comment="Mähbalken wooden pitman rod")
    proj.main.add_submodel(
        bar,
        pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER),
        rot=rot_z(-mower_fold_deg),
        comment="Hinged right-side Mähbalken cutter bar",
    )
    proj.main.add_submodel(
        knife,
        pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER),
        rot=rot_z(-mower_fold_deg),
        comment="Reciprocating Mähbalken serrated knife blade",
    )

    return subs
