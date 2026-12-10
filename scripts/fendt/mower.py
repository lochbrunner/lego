"""Classic Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) for the Fendt Dieselross (v2.1):
- Longer 12-stud (100+ mm) cutter bar with 12 Flat Silver finger guards & 11 reciprocating teeth
- Classic vintage bright Red Rasspe/Busatis livery (Red inner skid shoe, Red cutter bar cover,
  Red outer crop divider & Red swath board "Schwadbrett")
- Folds cleanly from 0 deg (horizontal grass-cutting) up to 84 deg (tall upright road-transport!)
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
    """Create the right-side Mähbalken mounting bracket, eccentric drive, long Red hinged bar & knife."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. UNDER-BELLY MOWER MOUNTING FRAME & ECCENTRIC BEARING (Static)
    # =========================================================================
    mount = proj.submodel("mower_mount", "Mähbalken Under-Chassis Bracket & Lift Linkage")
    subs["mower_mount"] = mount

    # Vertical 7L Green drop arm at X = +60, Z = -180 (spans Y = -134 .. -14)
    mount.add("32524", Color.GREEN, pos=(60, -74, S.Z_MOWER + 20), rot=BEAM_Y_HOLES_X, comment="Mower vertical drop bracket 7L")
    mount.add("2780", Color.BLACK, pos=(50, S.Y_RAIL_LOW, S.Z_MOWER + 20), rot=AXLE_X, comment="Mower mount rail pin")
    # Horizontal lower hinge clevis cleanly at Z = -180, Y = -32 (offset X=+70 -> clear of drop arm X=+60? Put at Z=-180, Y=-14 bottom hole!)
    mount.add("32523", Color.RED, pos=(76, S.Y_MOWER_HINGE, S.Z_MOWER + 20), rot=BEAM_X_HOLES_Z, comment="Red mower lower hinge clevis")
    # Longitudinal 3L hinge pin bridging cleanly from clevis (Z=-180) forward into mower inner shoe (Z=-200)
    mount.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 10), rot=AXLE_Z, comment="Mower fold hinge 3L axle")
    # Under-belly eccentric drive bearing cleanly below chassis at Y = -84, Z = -220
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
    pitman.add("3666", Color.TAN, pos=(54, 24, 0), rot=rot_z(28), comment="Wooden pitman drive rod (Treibholz)")

    # =========================================================================
    # 3. LONG BRIGHT-RED HINGED MÄHBALKEN CUTTER BAR (12-stud blade! Local X = 0 .. +295 -> global X up to +371!)
    # =========================================================================
    bar = proj.submodel("mower_bar_hinged", "Long Bright-Red Hinged Mähbalken Cutter Bar & Swath Board")
    subs["mower_bar_hinged"] = bar

    # Inner RED Hinge Shoe ("Innenschuh") cleanly at local X = 0 .. +40
    bar.add("32523", Color.RED, pos=(10, 0, 0), rot=BEAM_X_HOLES_Z, comment="Red inner shoe hinge beam 3L")
    bar.add("11477", Color.RED, pos=(20, 26, -10), rot=IDENTITY, comment="Red inner curved grass skid shoe")

    # Long 12-Stud Cutter Bar Spine (local X = +40 .. +280 = 240 LDU = 96 mm blade!):
    # Built from 1x8 (X=+40..+200, center +120) + 1x4 (X=+200..+280, center +240)
    bar.add("3460", Color.DARK_BLUISH_GRAY, pos=(120, 8, 0), comment="Mähbalken steel cutter spine inner 1x8")
    bar.add("3710", Color.DARK_BLUISH_GRAY, pos=(240, 8, 0), comment="Mähbalken steel cutter spine outer 1x4")
    # Classic bright RED Rasspe/Busatis top bar & smooth glossy Red cap tiles!
    bar.add("3460", Color.RED, pos=(120, 0, 0), comment="Bright Red Mähbalken bar cover inner 1x8")
    bar.add("3710", Color.RED, pos=(240, 0, 0), comment="Bright Red Mähbalken bar cover outer 1x4")
    bar.add("4162", Color.RED, pos=(120, -8, 0), comment="Bright Red smooth top tile inner 1x8")
    bar.add("2431", Color.RED, pos=(240, -8, 0), comment="Bright Red smooth top tile outer 1x4")

    # Row of 12 Flat Silver Metallic Mower Finger Guards (49668: teeth jutting straight FORWARD along -Z!)
    for idx in range(12):
        fx = 50.0 + idx * 20.0
        bar.add("49668", Color.FLAT_SILVER, pos=(fx, 8, -10), rot=IDENTITY, comment=f"Mower metallic finger guard #{idx+1}")

    # Classic Bright RED Outer Divider Shoe ("Außenschuh") & Longer Angled Swath Board ("Schwadbrett") at tip (X = +290)!
    bar.add("11477", Color.RED, pos=(290, 16, -24), rot=IDENTITY, comment="Red outer crop divider nose")
    bar.add("3020", Color.RED, pos=(290, 8, 20), rot=rot_y(90), comment="Red outer shoe base")
    # Angled Red swath board (1x4 + 1x2 Red smooth board) trailing rearward-inward to windrow cut grass!
    bar.add("2431", Color.RED, pos=(296, -12, 54), rot=mat_mul(rot_y(-18), rot_z(90)), comment="Classic Red swath board (Schwadbrett)")
    bar.add("3023", Color.RED, pos=(290, 0, 42), rot=rot_y(72), comment="Red swath board brace")
    # Slender swath guide stick sweeping UPWARD & BACK from the Red outer shoe
    bar.add("30374", Color.RED, pos=(296, -4, 24), rot=rot_x(150), comment="Red swath guide rod sweeping up-back")

    # =========================================================================
    # 4. LONG 12-STUD RECIPROCATING SERRATED KNIFE BAR (Nested at hinge; slides ±6 LDU along local X!)
    # =========================================================================
    knife = proj.submodel("mower_knife_blade", "Reciprocating 12-Stud Serrated Mähbalken Knife Blade")
    subs["mower_knife_blade"] = knife
    knife.add("3460", Color.LIGHT_BLUISH_GRAY, pos=(120, 0, -16), comment="Sliding steel knife bar inner 1x8")
    knife.add("3710", Color.LIGHT_BLUISH_GRAY, pos=(240, 0, -16), comment="Sliding steel knife bar outer 1x4")
    for idx in range(11):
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
        comment="Long Bright-Red hinged right-side Mähbalken cutter bar",
    )
    proj.main.add_submodel(
        knife,
        pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER),
        rot=rot_z(-mower_fold_deg),
        comment="Reciprocating 12-stud Mähbalken serrated knife blade",
    )

    return subs
