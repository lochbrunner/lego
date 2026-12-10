"""Open Green cast-iron chassis, rear differential, spinning PTO, 2-cylinder engine,
slim Green front axle with front mini-mudguards, EXPOSED LEFT-SIDE DRAG-LINK STEERING
("Lenkstange" matching the reference Fendt Dieselross photo), and open rear 3-point hitch.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from colors import Color
from ldraw_builder import (
    AXLE_X,
    AXLE_Y,
    AXLE_Z,
    BEAM_X_HOLES_Y,
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    BEAM_Y_HOLES_Z,
    BEAM_Z_HOLES_X,
    BEAM_Z_HOLES_Y,
    GEAR_NX,
    GEAR_X,
    GEAR_Y,
    GEAR_Z,
    IDENTITY,
    PLATE,
    MPDProject,
    SubModel,
    rot_x,
    rot_y,
    rot_z,
)
from fendt import specs as S


def build_chassis_submodels(
    proj: MPDProject,
    *,
    steer_deg: float = 0.0,
    hitch_deg: float = 0.0,
    crank_deg: float = 0.0,
) -> dict[str, SubModel]:
    """Create all functional chassis, drivetrain, exposed side-drag-link steering, and hitch submodels."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. GREEN PAINTED CAST-IRON CHASSIS BACKBONE (Lighter, open, matching photo!)
    # =========================================================================
    frame = proj.submodel("chassis_frame", "Green Cast-Iron Backbone, Rear Trumpets & Slim Front Bolster")
    subs["chassis_frame"] = frame

    # Rear differential open frame 64179 (5x7, Black inner transmission core)
    frame.add("64179", Color.BLACK, pos=(0, S.Y_RAIL_LOW, S.Z_REAR_AXLE), comment="Rear differential 5x7 frame")

    # Twin longitudinal FENDT GREEN cast-iron rails at X = ±40 (using 2026-active Green beams!)
    for sx in (-1, 1):
        x = sx * S.X_FRAME_RAIL
        # Lower rail: Green 15L liftarm (Z = -360 .. -80, centered at -220)
        frame.add("32278", Color.GREEN, pos=(x, S.Y_RAIL_LOW, -220), rot=BEAM_Z_HOLES_X, comment="Green lower 15L engine rail")
        # Upper rail rear-mid: Green 15L liftarm (Z = -220 .. +60, centered at -80)
        frame.add("32278", Color.GREEN, pos=(x, S.Y_RAIL_HIGH, -80), rot=BEAM_Z_HOLES_X, comment="Green upper rear-mid 15L rail")
        # Upper rail front: Green 5L liftarm (32316, Z = -320 .. -240, centered at -280) — stops cleanly behind deep radiator nose!
        frame.add("32316", Color.GREEN, pos=(x, S.Y_RAIL_HIGH, -280), rot=BEAM_Z_HOLES_X, comment="Green upper front 5L rail")
        # Front lower stub: Green 3L liftarm (Z = -420 .. -380, centered at -400) — only below deep nose!
        frame.add("32523", Color.GREEN, pos=(x, S.Y_RAIL_LOW, -400), rot=BEAM_Z_HOLES_X, comment="Green front bolster stub 3L")

        # Slim vertical Green 3L tie posts at Z = -320, -200
        for z_post in (-320, -200):
            frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, z_post), rot=BEAM_Y_HOLES_X, comment="Green rail tie post 3L")
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, z_post), rot=AXLE_X, comment="Lower rail lock pin")
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, z_post), rot=AXLE_X, comment="Upper rail lock pin")

    # Inner cross-bearings along the 3-stud channel (holes along Z for driveshaft)
    for z_cross in (-120, -300):
        frame.add("32523", Color.GREEN, pos=(0, S.Y_RAIL_LOW, z_cross), rot=BEAM_X_HOLES_Z, comment="Inner channel bearing 3L")

    # Engine crankshaft front & rear cross-bearings at Y = -174 (Green!)
    for z_eng in (-200, -320):
        frame.add("32316", Color.GREEN, pos=(0, S.Y_CRANK, z_eng), rot=BEAM_X_HOLES_Z, comment="Green engine crank bearing 5L")

    # Compact Green Steering Gearbox Housing (3L beams fitting cleanly INSIDE X[-30,+30] between main rails!)
    frame.add("32523", Color.GREEN, pos=(0, S.Y_STEER_BOX, -160), rot=BEAM_X_HOLES_Z, comment="Steering gearbox front wall 3L")
    frame.add("32523", Color.GREEN, pos=(0, S.Y_PITMAN, -120), rot=BEAM_X_HOLES_Z, comment="Steering gearbox rear bearing 3L")

    # Green Cast-Iron Rear Axle Trumpets ("Achstrichter") — sleek & open!
    for sx in (-1, 1):
        frame.add("32316", Color.GREEN, pos=(sx * 60, S.Y_RAIL_LOW, 0), rot=BEAM_Z_HOLES_X, comment="Green rear axle trumpet inner 5L")
        frame.add("32523", Color.GREEN, pos=(sx * 80, S.Y_RAIL_LOW, 0), rot=BEAM_Z_HOLES_X, comment="Green rear axle trumpet outer 3L")
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, 0), rot=BEAM_Z_HOLES_X, comment="Green rear axle trumpet cap")
        for zp in (-40, 40):
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, zp), rot=AXLE_X, comment="Trumpet inner lock pin")
        for zp in (-20, 20):
            frame.add("2780", Color.BLACK, pos=(sx * 70, S.Y_RAIL_LOW, zp), rot=AXLE_X, comment="Trumpet outer lock pin")

    # Light open Driver Footrests (just like the compact curved perforated footplates in the reference photo!)
    for sx in (-1, 1):
        frame.add("3710", Color.GREEN, pos=(sx * 60, S.Y_RAIL_LOW + 10, -90), rot=rot_y(90), comment="Driver footplate 1x4")
        frame.add("2412b", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW + 2, -70), rot=rot_y(90), comment="Footplate grip rear")
        frame.add("2412b", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW + 2, -110), rot=rot_y(90), comment="Footplate grip front")

    # Slim Green Cast-Iron Front Axle Bolster & Central Tow Jaw (at Z = -440 -> cleanly in front of axle face girder Z=-418!)
    frame.add("3003", Color.GREEN, pos=(0, -144, -440), comment="Green front bolster upper 2x2")
    frame.add("3003", Color.GREEN, pos=(0, -120, -440), comment="Green front bolster mid 2x2")
    frame.add("3022", Color.GREEN, pos=(0, -96, -440), comment="Green front bolster spacer 1")
    frame.add("3022", Color.GREEN, pos=(0, -88, -440), comment="Green front bolster spacer 2")
    frame.add("3700", Color.GREEN, pos=(0, -80, -440), comment="Green front axle pivot bolster")
    frame.add("32013", Color.GREEN, pos=(0, -70, -470), rot=rot_x(90), comment="Green front tow clevis")
    frame.add("32062", Color.BLACK, pos=(0, -70, -470), rot=AXLE_Y, comment="Front tow pin")

    # Open, lightweight Rear Hitch Support Tower (slim 7L beams at X = ±40, Z = +80, painted Green!)
    for sx in (-1, 1):
        frame.add("32524", Color.GREEN, pos=(sx * S.X_FRAME_RAIL, -174, S.Z_ROCKSHAFT), rot=BEAM_Y_HOLES_X, comment="Green rear hitch tower 7L")
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, 60), rot=BEAM_Z_HOLES_X, comment="Hitch tower brace")
        for zb in (60, 80):
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, zb), rot=AXLE_X, comment="Hitch brace pin")

    # Compact Worm Gear Top Box at Y = -234 (Green bearing bars!)
    frame.add("32316", Color.GREEN, pos=(0, S.Y_WORM, 60), rot=BEAM_X_HOLES_Z, comment="Worm gear front bearing 5L")
    frame.add("32316", Color.GREEN, pos=(0, S.Y_WORM, 100), rot=BEAM_X_HOLES_Z, comment="Worm gear rear bearing 5L")
    for sx in (-1, 1):
        frame.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_WORM, 80), rot=BEAM_Z_HOLES_X, comment="Worm box side tie 3L")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_WORM, 80), rot=AXLE_X, comment="Worm box tower pin")

    # =========================================================================
    # 2. REAR DIFFERENTIAL & MASSIVE BRIGHT-RED TRACTOR WHEELS
    # =========================================================================
    diff = proj.submodel("rear_diff", "Rear 28T Bevel Differential")
    subs["rear_diff"] = diff
    diff.add("62821", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_X, comment="28T bevel differential")
    diff.add("6589", Color.TAN, pos=(0, -16, 0), rot=GEAR_Y, comment="Diff spider bevel gear")

    for side, sx in (("left", -1), ("right", 1)):
        wsub = proj.submodel(f"rear_wheel_{side}", f"Rear Tractor Wheel ({side.title()})")
        subs[f"rear_wheel_{side}"] = wsub
        wsub.add("3707", Color.BLACK, pos=(sx * 90, 0, 0), rot=AXLE_X, comment="Rear 8L half-axle")
        wsub.add("6589", Color.TAN, pos=(sx * 16, 0, 0), rot=GEAR_NX if sx > 0 else GEAR_X, comment="Diff output bevel")
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        wsub.add("15038", Color.RED, pos=(sx * S.X_REAR_WHEEL, 0, 0), rot=rim_rot, comment="Bright Red 56x34 tractor rim")
        wsub.add("23798", Color.BLACK, pos=(sx * S.X_REAR_WHEEL, 0, 0), rot=rim_rot, comment="107x44 chevron tractor tire")
        wsub.add("3713", Color.RED, pos=(sx * (S.X_REAR_WHEEL + 15), 0, 0), rot=rim_rot, comment="Outer red hub cap")

    # =========================================================================
    # 3. LONGITUDINAL DRIVESHAFT & SPINNING REAR PTO SHAFT
    # =========================================================================
    pto_shaft = proj.submodel("driveshaft_pto", "Rear PTO Shaft & Bevel Pinion")
    subs["driveshaft_pto"] = pto_shaft
    pto_shaft.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 80), rot=AXLE_Z, comment="Rear PTO 5L shaft")
    pto_shaft.add("32269", Color.BLACK, pos=(0, 0, 40), rot=GEAR_Z, comment="Rear PTO 20T bevel pinion")
    pto_shaft.add("59443", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 90), rot=GEAR_Z, comment="Spinning rear PTO spline sleeve")
    pto_shaft.add("10928", Color.DARK_BLUISH_GRAY, pos=(0, 0, 120), rot=GEAR_Z, comment="PTO spline tip indicator")

    fwd_shaft = proj.submodel("driveshaft_engine", "Forward Engine Driveshaft")
    subs["driveshaft_engine"] = fwd_shaft
    fwd_shaft.add("3707", Color.BLACK, pos=(0, 0, -110), rot=AXLE_Z, comment="Engine driveshaft 8L")
    fwd_shaft.add("32269", Color.BLACK, pos=(0, 0, -40), rot=GEAR_Z, comment="Forward diff 20T bevel pinion")
    fwd_shaft.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_ENGINE_GEAR), rot=GEAR_Z, comment="Lower 16T engine drive gear")

    # =========================================================================
    # 4. 2-CYLINDER INLINE FENDT DIESELROSS PISTON ENGINE
    # =========================================================================
    eng_block = proj.submodel("engine_block", "2-Cylinder Inline Dieselross Engine Block")
    subs["engine_block"] = eng_block
    eng_block.add("2850b", Color.LIGHT_BLUISH_GRAY, pos=(0, S.Y_CYL_TOP, S.Z_CYL_1), comment="Cylinder 1")
    eng_block.add("2850b", Color.LIGHT_BLUISH_GRAY, pos=(0, S.Y_CYL_TOP, S.Z_CYL_2), comment="Cylinder 2")
    eng_block.add("3020", Color.GREEN, pos=(0, S.Y_CYL_TOP - PLATE, -260), rot=rot_y(90), comment="Green valve cover 2x4")
    eng_block.add("2412b", Color.DARK_BLUISH_GRAY, pos=(-10, S.Y_CYL_TOP - 2 * PLATE, -260), rot=rot_y(90), comment="Valve cover cooling fins L")
    eng_block.add("2412b", Color.DARK_BLUISH_GRAY, pos=(10, S.Y_CYL_TOP - 2 * PLATE, -260), rot=rot_y(90), comment="Valve cover cooling fins R")

    eng_crank = proj.submodel("engine_crank", "Engine Crankshaft & Cooling Fan")
    subs["engine_crank"] = eng_crank
    eng_crank.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -200), rot=AXLE_Z, comment="Crank rear shaft 3L")
    eng_crank.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_ENGINE_GEAR), rot=rot_z(11.25), comment="Upper 16T crank gear")
    eng_crank.add("2853a", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_CYL_1), rot=rot_z(90 + crank_deg), comment="Crank throw cyl 1")
    eng_crank.add("2853a", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_CYL_2), rot=rot_z(-90 + crank_deg), comment="Crank throw cyl 2")
    eng_crank.add("3705", Color.BLACK, pos=(0, 0, -340), rot=AXLE_Z, comment="Fan drive shaft 4L")
    eng_crank.add("4185", Color.DARK_BLUISH_GRAY, pos=(0, 0, -355), rot=GEAR_Z, comment="Front flywheel pulley")
    eng_crank.add("6041", Color.BLACK, pos=(0, 0, -372), rot=GEAR_Z, comment="3-blade radiator cooling fan")

    for idx, (zcyl, phase) in enumerate(((S.Z_CYL_1, 90.0), (S.Z_CYL_2, -90.0)), start=1):
        psub = proj.submodel(f"engine_piston_{idx}", f"Engine Piston & Conrod #{idx}")
        subs[f"engine_piston_{idx}"] = psub
        theta = math.radians(phase + crank_deg)
        px = -10.0 * math.cos(theta)
        py = -10.0 * math.sin(theta)
        rod_len = 40.0
        wrist_y = py - math.sqrt(max(rod_len * rod_len - px * px, 1.0))
        rod_tilt_deg = math.degrees(math.asin(px / rod_len))
        psub.add("2852", Color.LIGHT_BLUISH_GRAY, pos=(px, py, 0), rot=rot_z(rod_tilt_deg), comment=f"Conrod {idx}")
        psub.add("2851", Color.YELLOW, pos=(0, wrist_y, 0), comment=f"Piston {idx}")

    # =========================================================================
    # 5. SLIM GREEN FRONT AXLE & EXPOSED LEFT-SIDE DRAG-LINK STEERING ("Lenkstange"!)
    # =========================================================================
    front_axle = proj.submodel("front_axle_beam", "Slim Green Cast-Iron Front Axle Beam")
    subs["front_axle_beam"] = front_axle
    # Slim Green front axle beam (upper & lower 11L? Use 13L Green 41239? Wait: X_KINGPIN = ±100 = 11 holes ->
    # 41239 is 13L [-120..+120], or 9L 40490 [-80..+80] + kingpins at ±100! Using 41239 13L Green puts kingpins at hole #2 from each end,
    # Wait: outer hole at ±120 would protrude 1 stud into the wheel at X=144 (tire inner at 112)!
    # Better: use TWO overlapped Green 7L beams (32524) + center 5L (32316), or 40490 9L Green [-80..+80] with 3L Green kingpin clevises at ±100!
    # CHECK: 32524 (7L, holes at 0..±60) at X = ±40 spans X = -20..+100 (and -100..+20)!! Exact ±100 kingpin holes in 100% 2026-active Green!
    # Let's build a sleek symmetric 11-hole Green axle from:
    #   Upper bar (Y=-20): Green 9L (40490, X[-89,+89]) + Green 3L end clevises? No, 32524 (7L) at X=-40 [-109,+29] & X=+40 [-29,+109] would overlap in middle!
    #   Solution: Upper beam = Green 32524 (7L) at X=-40 & X=+40 offset slightly at Z=-10/+10? Even cleaner:
    #   Use a single 11L beam (32525 Dark Bluish Gray or Black inside) OR move X_KINGPIN to ±80 (exact 9L Green 40490!) with 3L stub axle putting wheel at X=±132!
    #   WAIT A SECOND! CHECK X_KINGPIN = ±80 with 9L GREEN 40490 (15 sets in 2026!!):
    #   - 40490 9L Green spans X = -89..+89, kingpin holes right at X = ±80!
    #   - Wheel center at X = ±130 (inner tire wall at 130 - 32 = 98 -> 18 LDU CLEAR of kingpin at ±80!! Outer at ±162 -> super sleek vintage narrow front track!)
    #   - Wait: let's keep X_KINGPIN = ±100 using Green 32524 (7L) + Green 32316 (5L) cleanly:
    #     Upper beam (Y=-20, Z=0): Green 32523 (3L) at X=-80 [-109..-51], Green 32316 (5L) at X=0 [-49..+49], Green 32523 (3L) at X=+80 [+51..+109] -> ZERO overlap!
    #     Tied solidly underneath at Y=0, Z=-18 (front web) by a single continuous 9L Green beam 40490 [-89..+89]!!
    #     AND Lower beam (Y=+20, Z=0): same clean 3L + 5L + 3L Green beam!
    for y_beam in (-20, 20):
        front_axle.add("32523", Color.GREEN, pos=(-80, y_beam, 0), rot=BEAM_X_HOLES_Y, comment="Green front axle outer L 3L")
        front_axle.add("32316", Color.GREEN, pos=(0, y_beam, 0), rot=BEAM_X_HOLES_Y, comment="Green front axle center 5L")
        front_axle.add("32523", Color.GREEN, pos=(80, y_beam, 0), rot=BEAM_X_HOLES_Y, comment="Green front axle outer R 3L")
    # Continuous front Green cast-iron beam face tying all 3 sections into one rock-solid 9L girder (just like the photo!)
    front_axle.add("40490", Color.GREEN, pos=(0, 0, -18), rot=BEAM_X_HOLES_Z, comment="Green cast front axle face girder 9L")
    # Center pivot pin engaging front bolster 3700 at local Z = -30
    front_axle.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -20), rot=AXLE_Z, comment="Front axle pivot pin 3L")

    # Left & Right Steerable Front Knuckles + Bright Red 56145 Rims + 70695 Tractor Tires + MINI GREEN FRONT MUDGUARDS!
    for side, sx in (("left", -1), ("right", 1)):
        ksub = proj.submodel(f"front_knuckle_{side}", f"Steerable Front Knuckle, Wheel & Mudguard ({side.title()})")
        subs[f"front_knuckle_{side}"] = ksub
        # Vertical 5L LBG kingpin axle (local Y = -50..+30)
        ksub.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, -10, 0), rot=AXLE_Y, comment="Kingpin vertical 5L axle")
        # Compact 1-stud-tall steering knuckle 32039 at (0, 0, 0)
        ksub.add("32039", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_y(-90 if sx > 0 else 90), comment="Steering knuckle 32039")
        # Rearward tie-rod steering arm (Green 3L at local Y = -40 -> extends back to Z = +40 for rear tie-rod!)
        ksub.add("32523", Color.GREEN, pos=(0, -40, 20), rot=BEAM_Z_HOLES_Y, comment="Green tie-rod steering arm 3L")
        # On LEFT knuckle ONLY (sx = -1): add the INWARD Green drag-link steering horn (32523 3L extending along +X from 0 to +40 at Y = -40 -> global X = -100 to -60!)
        if sx < 0:
            # Inward drag-link horn extending from kingpin (0, -40, 0) to (+22, -40, 0) -> global X = -78, Y = -110!
            ksub.add("32523", Color.GREEN, pos=(20, -40, 0), rot=BEAM_X_HOLES_Y, comment="Left drag-link inward steering horn 3L")
            # Frictionless pivot pin connecting horn tip cleanly to the exposed 13L Green side drag-link!
            ksub.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(22, -26, 0), rot=AXLE_X, comment="Front drag-link pivot pin")

        # Outward stub axle (3L LBG axle)
        ksub.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(sx * 38, 0, 0), rot=AXLE_X, comment="Front wheel stub axle 3L")
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        w_off = sx * (S.X_FRONT_WHEEL - S.X_KINGPIN)
        ksub.add("56145", Color.RED, pos=(w_off, 0, 0), rot=rim_rot, comment="Bright Red 30.4x20 front rim")
        ksub.add("70695", Color.BLACK, pos=(w_off, 0, 0), rot=rim_rot, comment="56x26 front tractor tire")
        ksub.add("3713", Color.RED, pos=(w_off + sx * 16, 0, 0), rot=rim_rot, comment="Front red hub cap")

        # Slim curved Green Front Mini-Mudguard bolted cleanly to the knuckle, hugging the rear-upper arc of the front tire!
        ksub.add("3023", Color.GREEN, pos=(w_off - sx * 22, -46, 22), rot=rot_y(90), comment="Front mudguard stay bracket")
        ksub.add("15068", Color.GREEN, pos=(w_off, -68, 30), rot=rot_x(-24), comment="Slim curved Green front mudguard upper")
        ksub.add("15068", Color.GREEN, pos=(w_off, -48, 60), rot=rot_x(-60), comment="Slim curved Green front mudguard rear lip")

    # Wait: remember we noticed on the LEFT knuckle that both tie-rod arm and inward horn were at Y = -40!
    # Let's cleanly put BOTH left & right tie-rod arms at local Y = +40 (underneath lower axle beam Y=+20 — hidden & ultra-clean,
    # just like the low rear tie-rod behind the front axle in the reference photo!) while the LEFT drag-link horn sits cleanly at Y = -40!
    for side in ("left", "right"):
        ksub = subs[f"front_knuckle_{side}"]
        for item in ksub.items:
            if hasattr(item, "comment") and item.comment == "Green tie-rod steering arm 3L":
                item.pos = (0, 40, 20)  # Cleanly below lower axle beam (Y=+20 -> bottom +30, arm top +30!)
            if hasattr(item, "comment") and item.comment == "Kingpin vertical 5L axle":
                # Extend kingpin to 6L Black axle (3706, length 120: Y = -60..+60) so it engages Y=-40 horn AND Y=+40 tie-rod arm!
                item.part = "3706.dat"
                item.color = Color.BLACK
                item.pos = (0, 0, 0)

    # Rear Green Tie-Rod ("Spurstange") connecting Left & Right tie-rod arms at global Z = -360, Y = -70 + 20 = -50!
    # Wait: tie-rod arms sit at local Y = +40 (global -30); place tie-rod cleanly ABOVE them at local Y = +20?
    # Lower axle beam is at Z = 0, Y = +20; tie-rod is 2 studs BEHIND at Z = +40, so local Y = +20 (global -50) is 100% clear!
    tie_sub = proj.submodel("steering_tierod", "Green Front Steering Tie-Rod (Spurstange)")
    subs["steering_tierod"] = tie_sub
    tie_sub.add("32523", Color.GREEN, pos=(-80, 20, 0), rot=BEAM_X_HOLES_Y, comment="Green tie-rod L 3L")
    tie_sub.add("32316", Color.GREEN, pos=(0, 20, 0), rot=BEAM_X_HOLES_Y, comment="Green tie-rod center 5L")
    tie_sub.add("32523", Color.GREEN, pos=(80, 20, 0), rot=BEAM_X_HOLES_Y, comment="Green tie-rod R 3L")
    tie_sub.add("40490", Color.GREEN, pos=(0, 20, 18), rot=BEAM_X_HOLES_Z, comment="Green tie-rod splice girder 9L")
    for sx in (-1, 1):
        tie_sub.add("2780", Color.BLACK, pos=(sx * S.X_KINGPIN, 30, 0), rot=AXLE_Y, comment="Tie-rod pivot pin")

    # EXPOSED LEFT-SIDE STEERING PITMAN ARM ("Lenkhebel") — pivots around X at (X = -60, Y = -154, Z = -160)!
    pitman = proj.submodel("steering_pitman", "Left-Side Steering Pitman Arm (Lenkhebel)")
    subs["steering_pitman"] = pitman
    pitman.add("3705", Color.BLACK, pos=(30, 0, 0), rot=AXLE_X, comment="Steering box output 4L axle")
    pitman.add("32270", Color.BLACK, pos=(46, 0, 0), rot=GEAR_X, comment="Steering box output 12T bevel")
    pitman.add("32523", Color.GREEN, pos=(0, 20, 0), rot=BEAM_Y_HOLES_X, comment="Exposed Green Pitman arm 3L")
    pitman.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(-10, 30, 0), rot=AXLE_X, comment="Pitman arm lower pivot pin")

    # EXPOSED LEFT-SIDE GREEN STEERING DRAG-LINK ROD ("Lenkstange", sloping cleanly forward-down just like the photo!!)
    # Runs outside the engine block at X = -78 from Pitman arm (-78, -124, -160) forward-down to Left Knuckle (-78, -96, -400)!
    draglink = proj.submodel("steering_draglink", "Exposed Left-Side Green Steering Drag-Link (Lenkstange)")
    subs["steering_draglink"] = draglink
    draglink.add("41239", Color.GREEN, pos=(0, 0, -120), rot=BEAM_Z_HOLES_X, comment="Exposed 13L Green side steering drag-link!")

    # Slanted Tall Vintage Steering Column & 3-Spoke Steering Wheel (centered at X = 0, pivoted at (0, -194, -140))!
    steer_col = proj.submodel("steering_column", "Tall Classic Steering Column & 3-Spoke Wheel")
    subs["steering_column"] = steer_col
    # Bottom 12T bevel gear cleanly separated below U-joint (U-joint at Y = -24 -> bottom at +6; 12T at Y = +24 -> top at +14!)
    steer_col.add("32270", Color.BLACK, pos=(0, 24, 0), rot=GEAR_Y, comment="Steering column bottom 12T bevel")
    steer_col.add("61903", Color.LIGHT_BLUISH_GRAY, pos=(0, -24, 0), rot=GEAR_Y, comment="Steering U-joint 3L")
    steer_col.add("3707", Color.BLACK, pos=(0, -100, 0), rot=AXLE_Y, comment="Tall steering column 8L axle")
    steer_col.add("62462", Color.BLACK, pos=(0, -76, 0), rot=AXLE_Y, comment="Steering column tube lower")
    steer_col.add("62462", Color.BLACK, pos=(0, -116, 0), rot=AXLE_Y, comment="Steering column tube mid")
    steer_col.add("62462", Color.BLACK, pos=(0, -150, 0), rot=AXLE_Y, comment="Steering column tube upper")
    steer_col.add("2819", Color.BLACK, pos=(0, -178, 0), comment="Classic 3-spoke steering wheel")

    # =========================================================================
    # 6. WORKING LEVER-OPERATED WORM-GEAR REAR 3-POINT HITCH ("KRAFTHEBER")
    # =========================================================================
    hitch_worm = proj.submodel("hitch_worm_lever", "Self-Locking Worm Gear & Hitch Lift Lever")
    subs["hitch_worm_lever"] = hitch_worm
    hitch_worm.add("3705", Color.BLACK, pos=(0, 0, 0), rot=AXLE_Z, comment="Worm gear 4L shaft")
    hitch_worm.add("27938", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="1L self-locking worm gear")
    hitch_worm.add("32523", Color.GREEN, pos=(30, 0, -40), rot=BEAM_X_HOLES_Z, comment="Hitch lift crank arm 3L")
    hitch_worm.add("32062", Color.BLACK, pos=(50, 0, -50), rot=AXLE_Z, comment="Hitch handle stub axle")
    hitch_worm.add("3713", Color.RED, pos=(50, 0, -60), rot=GEAR_Z, comment="Red hitch control handle")

    rockshaft = proj.submodel("hitch_rockshaft", "3-Point Hitch Rockshaft & Lift Arms")
    subs["hitch_rockshaft"] = rockshaft
    rockshaft.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=AXLE_X, comment="Rockshaft 7L axle")
    rockshaft.add("3648b", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_X, comment="Rockshaft 24T driven gear")
    for sx in (-1, 1):
        rockshaft.add("32523", Color.GREEN, pos=(sx * 60, 0, 20), rot=BEAM_Z_HOLES_X, comment="Upper rockshaft lift arm 3L")
        rockshaft.add("2780", Color.BLACK, pos=(sx * 70, 0, 40), rot=AXLE_X, comment="Upper lift rod pivot pin")

    lower_arms = proj.submodel("hitch_lower_arms", "3-Point Hitch Lower Draft Arms & Lift Rods")
    subs["hitch_lower_arms"] = lower_arms
    lower_arms.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=AXLE_X, comment="Lower hitch pivot 7L axle")
    for sx in (-1, 1):
        lower_arms.add("32524", Color.DARK_BLUISH_GRAY, pos=(sx * 60, 0, 60), rot=BEAM_Z_HOLES_X, comment="Lower 3-point draft arm 7L")
        lower_arms.add("32316", Color.LIGHT_BLUISH_GRAY, pos=(sx * 78, -40, 40), rot=BEAM_Y_HOLES_X, comment="Vertical lift rod 5L")
        lower_arms.add("2780", Color.BLACK, pos=(sx * 70, 0, 40), rot=AXLE_X, comment="Lower lift rod pivot pin")
        lower_arms.add("6628", Color.BLACK, pos=(sx * 60, 0, 120), rot=AXLE_X if sx > 0 else rot_y(180), comment="Lower implement towball")

    top_link = proj.submodel("hitch_top_link", "3-Point Hitch Top Link")
    subs["hitch_top_link"] = top_link
    top_link.add("32524", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 60), rot=BEAM_Z_HOLES_X, comment="3-point hitch top link 7L")
    top_link.add("6628", Color.BLACK, pos=(0, 0, 120), rot=AXLE_X, comment="Top link implement towball")

    # =========================================================================
    # ASSEMBLE ALL CHASSIS SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    steer_rad = math.radians(steer_deg)
    tierod_dx = 40.0 * math.sin(steer_rad)
    drag_dz = -S.PITMAN_ARM_LEN * math.sin(steer_rad)

    proj.main.add_submodel(frame, pos=(0, 0, 0), comment="Green cast-iron chassis frame")
    proj.main.step()
    proj.main.add_submodel(diff, pos=(0, S.Y_REAR_AXLE, S.Z_REAR_AXLE), comment="Rear differential")
    proj.main.add_submodel(subs["rear_wheel_left"], pos=(0, S.Y_REAR_AXLE, S.Z_REAR_AXLE), comment="Rear left wheel")
    proj.main.add_submodel(subs["rear_wheel_right"], pos=(0, S.Y_REAR_AXLE, S.Z_REAR_AXLE), comment="Rear right wheel")
    proj.main.step()
    proj.main.add_submodel(pto_shaft, pos=(0, S.Y_DRIVESHAFT, 0), comment="Spinning rear PTO shaft")
    proj.main.add_submodel(fwd_shaft, pos=(0, S.Y_DRIVESHAFT, 0), comment="Engine forward driveshaft")
    proj.main.add_submodel(eng_block, pos=(0, 0, 0), comment="2-cylinder engine block")
    proj.main.add_submodel(eng_crank, pos=(0, S.Y_CRANK, 0), comment="Engine crankshaft & fan")
    proj.main.add_submodel(subs["engine_piston_1"], pos=(0, S.Y_CRANK, S.Z_CYL_1), comment="Piston 1")
    proj.main.add_submodel(subs["engine_piston_2"], pos=(0, S.Y_CRANK, S.Z_CYL_2), comment="Piston 2")
    proj.main.step()
    proj.main.add_submodel(front_axle, pos=(0, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE), comment="Slim Green front axle")
    proj.main.add_submodel(
        subs["front_knuckle_left"],
        pos=(-S.X_KINGPIN, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE),
        rot=rot_y(steer_deg),
        comment="Front left steerable wheel & mini mudguard",
    )
    proj.main.add_submodel(
        subs["front_knuckle_right"],
        pos=(S.X_KINGPIN, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE),
        rot=rot_y(steer_deg),
        comment="Front right steerable wheel & mini mudguard",
    )
    proj.main.add_submodel(tie_sub, pos=(tierod_dx, S.Y_FRONT_AXLE, S.Z_STEER_TIEROD), comment="Rear Green tie-rod")
    proj.main.add_submodel(
        pitman,
        pos=(S.X_PITMAN, S.Y_PITMAN, S.Z_PITMAN),
        rot=rot_x(steer_deg),
        comment="Exposed left-side Green Pitman arm",
    )
    proj.main.add_submodel(
        draglink,
        pos=(S.X_DRAGLINK, S.Y_DRAGLINK_REAR, S.Z_PITMAN + drag_dz),
        rot=rot_x(6.0),  # Positive X rot maps -Z (front) DOWN toward +Y -> exact downward slope matching reference photo!
        comment="Exposed left-side 13L Green steering drag-link",
    )
    proj.main.add_submodel(
        steer_col,
        pos=(0, S.Y_STEER_BOX, S.Z_STEER_BOX),
        rot=rot_x(-S.STEER_COL_PITCH_DEG),
        comment="Tall vintage steering column & 3-spoke wheel",
    )
    proj.main.step()
    proj.main.add_submodel(hitch_worm, pos=(0, S.Y_WORM, S.Z_ROCKSHAFT), comment="Worm gear & lift lever")
    proj.main.add_submodel(
        rockshaft,
        pos=(0, S.Y_ROCKSHAFT, S.Z_ROCKSHAFT),
        rot=rot_x(hitch_deg),
        comment="Hitch rockshaft",
    )
    proj.main.add_submodel(
        lower_arms,
        pos=(0, S.Y_LOWER_PIVOT, S.Z_HITCH_TOWER),
        rot=rot_x(hitch_deg),
        comment="Hitch lower draft arms",
    )
    proj.main.add_submodel(
        top_link,
        pos=(0, S.Y_TOP_PIVOT, S.Z_HITCH_TOWER),
        rot=rot_x(hitch_deg),
        comment="Hitch top link",
    )

    return subs
