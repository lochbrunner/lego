"""Classic Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) — Hardened for 100% Real-World Buildability!

Upgrades over v2.1:
- Zero overlap between vertical drop arm (X=+60) and Red lower hinge clevis (X=+80, pinned cleanly via 2780!).
- Under-belly eccentric drive bearing hung solidly from the main chassis rails via twin vertical 3L DBG hangers!
- Real hardwood-tone Reddish Brown 5L Technic Pitman liftarm (32316) with frictionless pins (instead of unpinned plate)!
- Red Technic inner shoe bridged cleanly into the 12-stud Red System cutter bar via a real Red 3700 Technic brick!
- Outer Red swath board & guide stick attached via real LEGO bar-plate (2540) + clip (61252) + bar-holder (11090)!
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from lib.colors import Color
from lib.ldraw_builder import (
    AXLE_X,
    AXLE_Y,
    AXLE_Z,
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    BEAM_Y_HOLES_Z,
    BEAM_Z_HOLES_X,
    GEAR_Y,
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
    mower_clutch: float = 1.0,
) -> dict[str, SubModel]:
    """Create the right-side Mähbalken bracket, real Technic driving-ring clutch, eccentric drive,
    aligned hardwood Pitman rod, long Red hinged bar & reciprocating knife."""
    subs: dict[str, SubModel] = {}

    # Automatic fold-up shutoff interlock: raising the Mähbalken > 10° disengages the driving ring to Neutral!
    engaged = 1.0 if (mower_clutch >= 0.5 and mower_fold_deg <= 10.0) else 0.0

    # =========================================================================
    # 1. UNDER-BELLY MOWER MOUNTING FRAME, DUAL ECCENTRIC BEARINGS & CLUTCH SUPPORT
    # =========================================================================
    mount = proj.submodel("mower_mount", "Mähbalken Under-Chassis Bracket, Dual Bearings & Clutch Frame")
    subs["mower_mount"] = mount

    # Double-shear, axle-locked Green right-side mower drop bracket at X = +60/+80, Z = -160:
    # - Upper 3L Green 32523 (Y=-154..-114) + Lower 2x4 Green L-beam 32140 (Y=-94..-34, AXLE hole at Y=-34, foot at Z=-180)
    #   sandwiched solidly by outboard 5L Green cheek 32316 (X=+80, Y=-154..-74) via 3L triple-shear pins (6558) + 2L pins (2780)!
    # - 22961 Black axle-locked clevis inserts its cross-axle INWARD (-X) into 32140's bottom axle hole (60,-34,-160) -> ZERO rotation!
    # - 3L Tan frictionless pin (32556) spans Z=-210..-150 through 22961 (-160), Red 3894 cutter bridge (-180) & Red 32523 inner shoe (-200)!
    L32140_MOWER_DROP = ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (-1.0, 0.0, 0.0))  # holes X, leg UP (-Y), foot FRONT (-Z)
    AXLE22961_NX_HZ = ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))     # axle -X, pin hole Z
    AXLE22961_PY_HX = ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0))     # axle +Y (down), pin hole X
    mount.add("32523", Color.GREEN, pos=(60, -134, S.Z_MOWER + 40), rot=BEAM_Y_HOLES_X, comment="Mower upper drop bracket 3L")
    mount.add("32140", Color.GREEN, pos=(60, S.Y_MOWER_HINGE, S.Z_MOWER + 40), rot=L32140_MOWER_DROP, comment="Mower lower axle-hole drop L-beam 2x4")
    mount.add("32316", Color.GREEN, pos=(80, -114, S.Z_MOWER + 40), rot=BEAM_Y_HOLES_X, comment="Mower drop bracket outboard cheek 5L")
    mount.add("6558", Color.BLACK, pos=(60, S.Y_RAIL_HIGH, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower mount upper rail 3L lock pin")
    mount.add("6558", Color.BLACK, pos=(60, S.Y_RAIL_LOW, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower mount lower rail 3L lock pin")
    mount.add("2780", Color.BLACK, pos=(70, -114, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower drop splice upper pin")
    mount.add("2780", Color.BLACK, pos=(70, -94, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower drop splice mid pin")
    mount.add("22961", Color.BLACK, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 40), rot=AXLE22961_NX_HZ, comment="Axle-locked mower hinge clevis coupler")
    mount.add("32556", Color.TAN, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 20), rot=AXLE_Z, comment="Mower fold hinge 3L frictionless pin")

    # Dual under-belly eccentric shaft bearings BOTH BEHIND the Z=-220 flywheel (textbook cantilevered crank — ZERO Pitman clash!):
    # 1) Rear bearing at Z = -100 (hanger Z=-80)
    # 2) Front bearing at Z = -200 (6 LDU clear behind 4185 flywheel, 2 LDU clear ahead of Z=-180 red clutch gear!),
    #    double-pinned to BOTH upper & lower Green chassis rails at (sx*20, -134, -200) and braced cleanly at X=±40, Z=-220 (11 LDU outside 4185)!
    PIN15100_PX_HZ = rot_x(90)
    PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))
    # Rear bearing (Z = -100, hanger Z = -80)
    mount.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_MOWER_DRIVE, -100.0), rot=BEAM_X_HOLES_Z, comment="Mower drive shaft rear bearing 5L")
    for sx in (-1, 1):
        mount.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 20, -114, -80.0), rot=BEAM_Y_HOLES_X, comment="Mower rear bearing hanger 3L")
        rot_in = PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ
        mount.add("15100", Color.BLACK, pos=(sx * 40, S.Y_MOWER_DRIVE, -80.0), rot=rot_in, comment="Mower rear bearing perp connector")
        mount.add("2780", Color.BLACK, pos=(sx * 40, S.Y_MOWER_DRIVE, -90.0), rot=AXLE_Z, comment="Mower rear bearing lock pin")

    # Front cantilevered bearing (Z = -200, directly behind Z = -220 eccentric flywheel!)
    mount.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_MOWER_DRIVE, -200.0), rot=BEAM_X_HOLES_Z, comment="Mower drive shaft front bearing 5L")
    for sx in (-1, 1):
        mount.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 20, S.Y_RAIL_LOW, -200.0), rot=BEAM_Y_HOLES_X, comment="Mower front bearing upper hanger 3L")
        mount.add("2780", Color.BLACK, pos=(sx * 30, S.Y_RAIL_HIGH, -200.0), rot=AXLE_X, comment="Mower front hanger upper rail pin")
        mount.add("2780", Color.BLACK, pos=(sx * 30, S.Y_RAIL_LOW, -200.0), rot=AXLE_X, comment="Mower front hanger lower rail pin")
        rot_in = PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ
        mount.add("15100", Color.BLACK, pos=(sx * 40, -114.0, -200.0), rot=rot_in, comment="Mower front bearing perp connector")
        mount.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 40, S.Y_MOWER_DRIVE, -220.0), rot=BEAM_Y_HOLES_Z, comment="Mower front bearing drop strap 3L")
        mount.add("2780", Color.BLACK, pos=(sx * 40, -114.0, -210.0), rot=AXLE_Z, comment="Mower front strap upper pin")
        mount.add("2780", Color.BLACK, pos=(sx * 40, S.Y_MOWER_DRIVE, -210.0), rot=AXLE_Z, comment="Mower front strap bearing pin")

    # Double-anchored right-side clutch pivot bearing (Y=-74, Z=-160):
    # 32184 (Axle/Pin/Axle) has rear vertical pivot at (40,-74,-140), center pin hole locked in triple shear (6558) through 32140+32316,
    # AND front axle hole at (40,-74,-180) locked via 22961 + 2780 straight into 32140's front foot (60,-94,-180) -> ZERO lever-torque rotation!
    mount.add("32184", Color.DARK_BLUISH_GRAY, pos=(40, -74, S.Z_MOWER_RING - 20), rot=mat_mul(rot_y(-90), rot_z(90)), comment="Double-anchored clutch pivot bearing 3L")
    mount.add("6558", Color.BLACK, pos=(60, -74, S.Z_MOWER_RING - 20), rot=AXLE_X, comment="Clutch pivot bearing 3L triple-shear pin")
    mount.add("22961", Color.BLACK, pos=(40, -94, S.Z_MOWER_RING - 40), rot=AXLE22961_PY_HX, comment="Clutch bearing front anti-rotation coupler")
    mount.add("2780", Color.BLACK, pos=(50, -94, S.Z_MOWER_RING - 40), rot=AXLE_X, comment="Clutch anti-rotation foot lock pin")

    # =========================================================================
    # 2. REAL LEGO TECHNIC MÄHBALKEN CLUTCH (18946 + 18947 + 18948 + 6641 + RED LEVER)
    # =========================================================================
    clutch_gear = proj.submodel("mower_clutch_gear", "Mähbalken 16T Red Clutch Gear (Freewheels when Disengaged)")
    subs["mower_clutch_gear"] = clutch_gear
    clutch_gear.add("18946", Color.RED, pos=(0, 0, 0), rot=GEAR_Z, comment="Red 16T mower drive clutch gear")

    clutch_ring = proj.submodel("mower_clutch_ring", "Mähbalken 3L Driving Ring (Slides Z=-150 Engaged / Z=-140 Neutral)")
    subs["mower_clutch_ring"] = clutch_ring
    clutch_ring.add("18947", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="3L transmission driving ring")

    clutch_lever = proj.submodel("mower_clutch_lever", "Mähbalken Changeover Catch & Driver-Side Shutoff Lever")
    subs["mower_clutch_lever"] = clutch_lever
    # 6641 placed at local (+20, 0, 0) with mat_mul(rot_y(90), rot_z(90)):
    #   - Vertical pivot hole sits DEAD-ON local (0, 0, 0) = world (40, -94, -140) on 2L axle down into Y=-74 6536 bearing!
    #   - Fork pin sits at local (-22, 0, 0) = world (18, -94, -140) inside 18947 driving ring groove!
    #   - Rear lever axle socket points OUTBOARD (+X) to X=+66, carrying horizontal 2L axle -> Red 32039 elbow -> vertical Red shutoff handle at X=+75!
    clutch_lever.add("6641", Color.RED, pos=(20, 0, 0), rot=mat_mul(rot_y(90), rot_z(90)), comment="Red transmission changeover catch")
    clutch_lever.add("32062", Color.BLACK, pos=(0, 10, 0), rot=AXLE_Y, comment="Clutch selector vertical 2L pivot axle")
    clutch_lever.add("32062", Color.BLACK, pos=(26, 0, 0), rot=AXLE_X, comment="Outboard clutch handle stub axle")
    # 32039 thru-hole sits on horizontal 32062 at (36,0,0) and its perpendicular socket points straight UP (-Y) at world X=+75 (12+ LDU clear of rear tire!)
    clutch_lever.add("32039", Color.RED, pos=(36, -20, 0), rot=rot_x(90), comment="Outboard Red clutch handle elbow")
    clutch_lever.add("3706", Color.BLACK, pos=(36, -70, 0), rot=AXLE_Y, comment="Outboard clutch handle vertical 6L axle")
    clutch_lever.add("3713", Color.RED, pos=(36, -120, 0), rot=GEAR_Y, comment="Red driver-side mower shutoff knob")

    # =========================================================================
    # 3. SPINNING ECCENTRIC CRANK WHEEL & DOUBLE-PINNED HARDWOOD PITMAN ROD ("Treibholz")
    # =========================================================================
    ecc = proj.submodel("mower_eccentric", "Mähbalken Eccentric Shaft, Driving Ring Hub & Crank Pulley")
    subs["mower_eccentric"] = ecc
    # Origin at world (0, -94, -220) — coplanar with 6541 knife head at world Z=-220!
    # 7L LBG axle (44294) centered at local Z=+65 -> spans global Z = -225 .. -85 through BOTH bearings (-100 & -200),
    # retained in front by 4185 flywheel (Z=-220) & behind rear bearing by 32123b half-bush (Z=-86)!
    ecc.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 67), rot=AXLE_Z, comment="Mower eccentric 7L cantilevered drive axle")
    ecc.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 136), rot=GEAR_Z, comment="Mower drive shaft rear retainer half-bush")
    ecc.add("18948", Color.WHITE, pos=(0, 0, 80), rot=GEAR_Z, comment="White 3L driving ring connector hub")
    # 4185 rotated rot_z(90) places a REAL circular pin hole dead-on local (+20, 0, 0) while keeping cross axle hole aligned!
    ecc.add("4185", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_z(90), comment="Mower eccentric flywheel pulley")
    # 3673 frictionless 2L pin spans local Z=-30..+10 (world Z=-250..-210): rear half in 4185, front half carries Pitman rod at world Z=-240!
    ecc.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(20, 0, -10), rot=AXLE_Z, comment="Eccentric crank drive pin")

    pitman = proj.submodel("mower_pitman_rod", "Reciprocating Hardwood-Tone Technic Pitman Rod (Treibholz)")
    subs["mower_pitman_rod"] = pitman
    # Origin at exact rest crank pin world (20, -94, -240):
    # Exact crank-slider match! Crank (20, -94) -> Knife 6541 real pin hole (131.647, -50): dx=111.647, dy=44.0 -> L = 120.000 LDU = 7L (32524)!
    # Hole #1 sits dead-on local (0,0,0) = crank pin; Hole #7 sits dead-on local (111.647, 44.0, 0) = knife head 3673 pin!
    pitman.add("32524", Color.REDDISH_BROWN, pos=(55.823, 22.0, 0), rot=mat_mul(rot_z(21.5105), BEAM_X_HOLES_Z), comment="Hardwood Technic pitman rod 7L")

    # =========================================================================
    # 4. LONG BRIGHT-RED HINGED MÄHBALKEN CUTTER BAR (12-stud blade, 0.0 LDU overlap!)
    # =========================================================================
    bar = proj.submodel("mower_bar_hinged", "Long Bright-Red Hinged Mähbalken Cutter Bar & Swath Board")
    subs["mower_bar_hinged"] = bar

    # Inner RED Hinge Shoe ("Innenschuh") & Double-Wide Hinge Bridge:
    # - Red 32523 (3L beam, Z=0) + Red 3702 (1x8 Technic brick, Z=+20) BOTH sit directly on the 32556 3L fold hinge pin at X=0
    #   AND lock together with TWO friction pins at X=20 and X=40 -> zero single-pin rotation, double-wide bearing!
    # - Red 3034 (2x8 lock plate) bridges 7 studs on 3702 (X=10..130, 120 LDU span!) straight across 5 studs on the cutter bar (X=70..150)!
    bar.add("32523", Color.RED, pos=(20, 0, 0), rot=BEAM_X_HOLES_Z, comment="Red inner shoe hinge beam 3L")
    bar.add("3702", Color.RED, pos=(60, -10, 20), rot=IDENTITY, comment="Red Technic-to-System cutter bridge 1x8")
    bar.add("2780", Color.BLACK, pos=(20, 0, 10), rot=AXLE_Z, comment="Inner shoe bridge inner lock pin")
    bar.add("2780", Color.BLACK, pos=(40, 0, 10), rot=AXLE_Z, comment="Inner shoe bridge outer lock pin")
    # Real inverted curved slope (24201) clicking directly into 3702 bottom anti-stud at (50, 14, 20) -> 0 overlap & 20+ LDU fold clearance!
    bar.add("24201", Color.RED, pos=(50, 14, 20), rot=IDENTITY, comment="Red inner curved grass skid shoe (inverted)")

    # Long 13-Stud Cutter Bar Spine (local X = +60 .. +320 -> +2 studs longer so folded swath board cleanly clears front fender light!)
    # Staggered DBG (1x10 + 1x3) & Red (1x3 + 1x10) seams interlock for rock-solid real-world rigidity!
    bar.add("3034", Color.RED, pos=(80, -18, 10), comment="Red shoe-to-bar wide lock plate 2x8")
    bar.add("3070b", Color.RED, pos=(-10, -18, 20), comment="Bright Red inner hinge bridge cap tile 1x1")
    bar.add("4477", Color.DARK_BLUISH_GRAY, pos=(160, -2, 0), comment="Mähbalken steel cutter spine inner 1x10")
    bar.add("3623", Color.DARK_BLUISH_GRAY, pos=(290, -2, 0), comment="Mähbalken steel cutter spine outer 1x3")
    bar.add("3623", Color.RED, pos=(90, -10, 0), comment="Bright Red Mähbalken bar cover inner 1x3")
    bar.add("4477", Color.RED, pos=(220, -10, 0), comment="Bright Red Mähbalken bar cover outer 1x10")
    # Smooth Red cover tiles between the two Messerhalter knife-keeper guides (X=160..200 & X=260..300):
    bar.add("63864", Color.RED, pos=(230, -18, 0), comment="Bright Red bar top mid tile 1x3")

    # Row of 13 Flat Silver Metallic Mower Finger Guards (49668: teeth jutting forward along -Z!)
    for idx in range(13):
        fx = 70.0 + idx * 20.0
        bar.add("49668", Color.FLAT_SILVER, pos=(fx, 8, 0), rot=IDENTITY, comment=f"Mower metallic finger guard #{idx+1}")

    # Classic Bright RED Outer Divider Shoe & Real Bar-Clip Attached Swath Board ("Schwadbrett") — 100% clear of knife slide & folded fender light!
    bar.add("3021", Color.RED, pos=(320, -18, 20), rot=rot_y(90), comment="Red outer shoe base 2x3")
    bar.add("11477", Color.RED, pos=(330, -18, 10), rot=IDENTITY, comment="Red outer crop divider nose 1x2")
    bar.add("2540", Color.RED, pos=(320, -26, 40), rot=rot_y(180), comment="Outer shoe swath hinge bar")
    # 2540 bar centerline at (320, -24, 60) -> 10 LDU clear behind 3021 (Z=+50); 61252 at (320, -26, 80) grips bar with 0.00 LDU error!
    bar.add("61252", Color.RED, pos=(320, -26, 80), rot=IDENTITY, comment="Swath board hinge clip")
    bar.add("3069b", Color.RED, pos=(330, -34, 80), rot=IDENTITY, comment="Classic Red swath board (Schwadbrett)")
    # 11090 grips outer end of 2540 bar at (335, -24, 60) with local +Y sweeping up-and-slightly-back (160°) clear of folded fender!
    rod_rot = mat_mul(rot_x(160), rot_y(90))
    bar.add("11090", Color.RED, pos=(335, -24, 60), rot=rod_rot, comment="Swath guide stick bar holder")
    bar.add("30374", Color.RED, pos=(335, -33.397, 63.420), rot=rod_rot, comment="Red swath guide rod sweeping up-back")

    # Twin Real Flip-Up Red "Messerhalter" Knife Keepers (X=180 & X=280) — 22+ LDU clear of 3701 knife head even at 65° fold!
    keeper_clip_rot = mat_mul(rot_x(90), rot_y(180))
    for idx_k, kx in enumerate((180.0, 280.0), start=1):
        bar.add("3023", Color.RED, pos=(kx, -18, 0), comment=f"Knife keeper #{idx_k} lower riser 1x2")
        bar.add("3023", Color.RED, pos=(kx, -26, 0), comment=f"Knife keeper #{idx_k} upper riser 1x2")
        bar.add("2540", Color.RED, pos=(kx, -26, -20), rot=IDENTITY, comment=f"Knife keeper #{idx_k} hinged bar bridge 1x2")
        bar.add("3068b", Color.RED, pos=(kx, -34, -10), comment=f"Knife keeper #{idx_k} smooth bridge tile 2x2")
        bar.add("61252", Color.RED, pos=(kx, -4, -42), rot=keeper_clip_rot, comment=f"Knife keeper #{idx_k} flip-up front clasp")

    # =========================================================================
    # 5. LONG 15-STUD RECIPROCATING SERRATED KNIFE BAR (Pinned directly to Pitman rod!)
    # =========================================================================
    knife = proj.submodel("mower_knife_blade", "Reciprocating Serrated Mähbalken Knife Blade")
    subs["mower_knife_blade"] = knife
    # Rock-solid 4-stud Technic knife head (3701 1x4 LBG Technic brick) grips 60479 across 4 direct integral studs
    # (21.647, 41.647, 61.647, 81.647 -> 60 LDU span!) with center hole DEAD-ON world (131.647, -50, -220)!
    knife.add("3701", Color.LIGHT_BLUISH_GRAY, pos=(51.647, -26, -20), rot=IDENTITY, comment="Reciprocating knife head Technic brick 1x4")
    knife.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(51.647, -16, -30), rot=AXLE_Z, comment="Knife head Pitman pivot pin")
    knife.add("60479", Color.LIGHT_BLUISH_GRAY, pos=(131.647, -2, -20), comment="Continuous sliding steel knife bar inner 1x12")
    knife.add("3623", Color.LIGHT_BLUISH_GRAY, pos=(281.647, -2, -20), comment="Sliding steel knife bar outer extension 1x3")
    for idx in range(7):
        kx = 101.647 + idx * 20.0
        knife.add("54200", Color.LIGHT_BLUISH_GRAY, pos=(kx, -2, -20), rot=IDENTITY, comment=f"Reciprocating knife tooth #{idx+1}")
    knife.add("85984", Color.LIGHT_BLUISH_GRAY, pos=(251.647, -2, -20), rot=IDENTITY, comment="Reciprocating knife double tooth & seam bridge 1x2")
    for idx, kx in enumerate((281.647, 301.647), start=8):
        knife.add("54200", Color.LIGHT_BLUISH_GRAY, pos=(kx, -2, -20), rot=IDENTITY, comment=f"Reciprocating knife tooth #{idx}")

    # =========================================================================
    # ASSEMBLE MÄHBALKEN SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    ring_z = S.Z_MOWER_RING - 10.0 * engaged  # -150 engaged, -140 neutral (disengaged!)
    lever_yaw = -14.0 if engaged > 0.5 else 0.0  # -14° swings fork forward (-Z) into ring & handle rearward (+Z) clear of drop arm!

    proj.main.step()
    proj.main.add_submodel(mount, pos=(0, 0, 0), comment="Mähbalken under-chassis bracket & clutch bearings")
    proj.main.add_submodel(clutch_gear, pos=(0, S.Y_MOWER_DRIVE, S.Z_MOWER_CLUTCH_GEAR), comment="Mähbalken 16T Red clutch gear")
    proj.main.add_submodel(clutch_ring, pos=(0, S.Y_MOWER_DRIVE, ring_z), comment="Mähbalken 3L driving ring")
    proj.main.add_submodel(clutch_lever, pos=(40, S.Y_MOWER_DRIVE, S.Z_MOWER_RING), rot=rot_y(lever_yaw), comment="Mähbalken shutoff clutch lever")
    proj.main.add_submodel(ecc, pos=(0, S.Y_MOWER_DRIVE, S.Z_MOWER - 20), comment="Mähbalken eccentric crank pulley")
    proj.main.add_submodel(pitman, pos=(20, S.Y_MOWER_DRIVE, S.Z_MOWER - 40), comment="Mähbalken hardwood Technic pitman rod")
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
        comment="Reciprocating 14-stud Mähbalken serrated knife blade",
    )

    return subs
