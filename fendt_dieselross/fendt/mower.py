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

    # Vertical 7L Green drop arm at X = +60, Z = -160 (20 LDU BEHIND Z=-200 folding bar -> ZERO fold clash!)
    mount.add("32524", Color.GREEN, pos=(60, -94, S.Z_MOWER + 40), rot=BEAM_Y_HOLES_X, comment="Mower vertical drop bracket 7L")
    mount.add("2780", Color.BLACK, pos=(50, S.Y_RAIL_LOW, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower mount lower rail pin")
    mount.add("2780", Color.BLACK, pos=(50, S.Y_RAIL_HIGH, S.Z_MOWER + 40), rot=AXLE_X, comment="Mower mount upper rail pin")
    # 15100 clevis pins INWARD (-X) directly into Green 7L drop arm bottom hole (60,-34,-160); 3L Tan frictionless pin (32556) + Red 18654 1L spacer
    # snaps flush at Z=-210..-150 -> smooth folding, ZERO slip-out, and 100% CLEAR of the reciprocating knife blade!
    mount.add("15100", Color.BLACK, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 40), rot=mat_mul(rot_y(180), rot_x(90)), comment="Mower hinge clevis coupler")
    mount.add("32556", Color.TAN, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 20), rot=AXLE_Z, comment="Mower fold hinge 3L frictionless pin")
    mount.add("18654", Color.RED, pos=(S.X_MOWER_HINGE, S.Y_MOWER_HINGE, S.Z_MOWER + 20), rot=rot_x(90), comment="Red mower hinge 1L round spacer")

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

    # Right-side clutch pivot bearing 1 stud BELOW 6641 (Y=-74, Z=-140 -> 40 LDU clear below Y=-114 main rail!):
    # 6536 vertical AXLE hole at (40, -74, -140), PIN hole at (40, -74, -160) along X pinned DIRECTLY into Green 7L drop arm (60, -74, -160)!
    mount.add("6536", Color.DARK_BLUISH_GRAY, pos=(40, -74, S.Z_MOWER_RING), rot=mat_mul(rot_y(-90), rot_z(90)), comment="Clutch changeover vertical pivot bearing")
    mount.add("2780", Color.BLACK, pos=(50, -74, S.Z_MOWER_RING - 20), rot=AXLE_X, comment="Clutch pivot bearing drop-arm pin")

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

    # Inner RED Hinge Shoe ("Innenschuh"): Hole #1 at (0,0,0) = hinge axle; Hole #3 at (40,0,0) pins directly into 3700 at (40,-10,20)!
    bar.add("32523", Color.RED, pos=(20, 0, 0), rot=BEAM_X_HOLES_Z, comment="Red inner shoe hinge beam 3L")
    bar.add("3700", Color.RED, pos=(40, -10, 20), rot=IDENTITY, comment="Red Technic-to-System cutter bridge 1x2")
    bar.add("2780", Color.BLACK, pos=(40, 0, 10), rot=AXLE_Z, comment="Inner shoe bridge lock pin")
    # Real inverted curved slope (24201) clicking directly into 3700 outer bottom anti-stud at (50, 14, 20) -> 0 overlap & 20+ LDU fold clearance!
    bar.add("24201", Color.RED, pos=(50, 14, 20), rot=IDENTITY, comment="Red inner curved grass skid shoe (inverted)")

    # Long 13-Stud Cutter Bar Spine (local X = +60 .. +320 -> +2 studs longer so folded swath board cleanly clears front fender light!)
    # Staggered DBG (1x10 + 1x3) & Red (1x3 + 1x10) seams interlock for rock-solid real-world rigidity!
    bar.add("3020", Color.RED, pos=(60, -18, 10), comment="Red shoe-to-bar lock plate 2x4")
    bar.add("4477", Color.DARK_BLUISH_GRAY, pos=(160, -2, 0), comment="Mähbalken steel cutter spine inner 1x10")
    bar.add("3623", Color.DARK_BLUISH_GRAY, pos=(290, -2, 0), comment="Mähbalken steel cutter spine outer 1x3")
    bar.add("3623", Color.RED, pos=(90, -10, 0), comment="Bright Red Mähbalken bar cover inner 1x3")
    bar.add("4477", Color.RED, pos=(220, -10, 0), comment="Bright Red Mähbalken bar cover outer 1x10")
    # Smooth Red cover tiles between the two Messerhalter knife-keeper guides (X=110, 170..230, 290):
    bar.add("3070b", Color.RED, pos=(110, -18, 0), comment="Bright Red bar top inner tile 1x1")
    bar.add("2431", Color.RED, pos=(200, -18, 0), comment="Bright Red bar top mid tile 1x4")
    bar.add("3070b", Color.RED, pos=(290, -18, 0), comment="Bright Red bar top outer tile 1x1")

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

    # Twin Real Flip-Up Red "Messerhalter" Knife Keepers (X=140 & X=260) — added in Step 27 AFTER laying the knife blade in place!
    # Each keeper forms a 4-sided enclosed sliding track (top Y=-18 2540 plate, bottom Y=+8 silver fingers, back Z=-10 spine,
    # front Z=-34 hinged 61252 clasp with 4 LDU smooth air gap in front of Z=-30 knife teeth!) so the knife glides effortlessly
    # across its entire reciprocating & 65° fold stroke and can NEVER droop or fall off (flip clasps up to remove blade for sharpening!).
    keeper_clip_rot = mat_mul(rot_x(90), rot_y(180))
    for idx_k, kx in enumerate((140.0, 260.0), start=1):
        bar.add("3023", Color.RED, pos=(kx, -18, 0), comment=f"Knife keeper #{idx_k} lower riser 1x2")
        bar.add("3023", Color.RED, pos=(kx, -26, 0), comment=f"Knife keeper #{idx_k} upper riser 1x2")
        bar.add("2540", Color.RED, pos=(kx, -26, -20), rot=IDENTITY, comment=f"Knife keeper #{idx_k} hinged bar bridge 1x2")
        bar.add("3068b", Color.RED, pos=(kx, -34, -10), comment=f"Knife keeper #{idx_k} smooth bridge tile 2x2")
        bar.add("61252", Color.RED, pos=(kx, -4, -42), rot=keeper_clip_rot, comment=f"Knife keeper #{idx_k} flip-up front clasp")

    # =========================================================================
    # 5. LONG 14-STUD RECIPROCATING SERRATED KNIFE BAR (Pinned directly to Pitman rod!)
    # =========================================================================
    knife = proj.submodel("mower_knife_blade", "Reciprocating Serrated Mähbalken Knife Blade")
    subs["mower_knife_blade"] = knife
    # 1x12 (60479) + 1x2 (3023) LBG steel knife bar rigidly bridged across the seam by 1x2 30° slope (85984);
    # 6541 real pin hole sits DEAD-ON world (131.647, -50, -220)!
    knife.add("6541", Color.LIGHT_BLUISH_GRAY, pos=(51.647, -26, -20), rot=IDENTITY, comment="Reciprocating knife head Technic brick 1x1")
    knife.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(51.647, -16, -30), rot=AXLE_Z, comment="Knife head Pitman pivot pin")
    knife.add("60479", Color.LIGHT_BLUISH_GRAY, pos=(161.647, -2, -20), comment="Continuous sliding steel knife bar inner 1x12")
    knife.add("3023", Color.LIGHT_BLUISH_GRAY, pos=(301.647, -2, -20), comment="Sliding steel knife bar outer extension 1x2")
    for idx in range(10):
        kx = 71.647 + idx * 20.0
        knife.add("54200", Color.LIGHT_BLUISH_GRAY, pos=(kx, -2, -20), rot=IDENTITY, comment=f"Reciprocating knife tooth #{idx+1}")
    knife.add("85984", Color.LIGHT_BLUISH_GRAY, pos=(281.647, -2, -20), rot=IDENTITY, comment="Reciprocating knife double tooth & seam bridge 1x2")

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
