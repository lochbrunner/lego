"""Functional Technic chassis, drivetrain, 2-cylinder engine, rack-and-pinion steering,
and self-locking worm-gear 3-point hitch for the Fendt Dieselross F24/F28 (collision-free v3).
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
    """Create all functional chassis & mechanism submodels and attach them to proj.main."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. CHASSIS FRAME (Static cast-iron backbone, rear trumpets, floorboards, front bolster)
    # =========================================================================
    frame = proj.submodel("chassis_frame", "Cast-Iron Backbone, Rear Axle Trumpets & Front Bolster")
    subs["chassis_frame"] = frame

    # Rear differential open frame 64179 (5x7, Black): X[-50,50], Y[-10,10], Z[-70,70]
    frame.add("64179", Color.BLACK, pos=(0, S.Y_RAIL_LOW, S.Z_REAR_AXLE), comment="Rear differential 5x7 frame")

    # Twin longitudinal main Technic rails at X = ±40 (holes along X)
    for sx in (-1, 1):
        x = sx * S.X_FRAME_RAIL
        frame.add("32278", Color.DARK_BLUISH_GRAY, pos=(x, S.Y_RAIL_LOW, -220), rot=BEAM_Z_HOLES_X, comment="Main lower 15L rail")
        frame.add("32278", Color.DARK_BLUISH_GRAY, pos=(x, S.Y_RAIL_HIGH, -80), rot=BEAM_Z_HOLES_X, comment="Upper rear-mid 15L rail")
        frame.add("32525", Color.DARK_BLUISH_GRAY, pos=(x, S.Y_RAIL_HIGH, -340), rot=BEAM_Z_HOLES_X, comment="Upper mid-front 11L rail")
        frame.add("32316", Color.BLACK, pos=(x, S.Y_RAIL_LOW, -420), rot=BEAM_Z_HOLES_X, comment="Front lower 5L nose rail")

        # Vertical 3L side splice posts at X = ±60 tying upper & lower rails cleanly via X-axis pins
        for z_post in (-400, -320, -200, -160):
            frame.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_HIGH, z_post), rot=BEAM_Y_HOLES_X, comment="Rail splice post 3L")
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, z_post), rot=AXLE_X, comment="Lower rail splice pin")
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, z_post), rot=AXLE_X, comment="Upper rail splice pin")

    # Inner driveshaft bearing cross-bars (3L inside X[-30,+30], holes along Z!)
    for z_cross in (-120, -300):
        frame.add("32523", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_RAIL_LOW, z_cross), rot=BEAM_X_HOLES_Z, comment="Inner channel bearing 3L")
    # Steering shaft bearing cross-bars at Y_STEER_PINION = -114 (clear of 16T engine gear at Z=-180!)
    for z_sb in (-220, -340):
        frame.add("32316", Color.BLACK, pos=(0, S.Y_STEER_PINION, z_sb), rot=BEAM_X_HOLES_Z, comment="Steering shaft bearing 5L")

    # Engine crankshaft front & rear cross-bearings at Y = -174 (holes along Z)
    for z_eng in (-200, -320):
        frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_CRANK, z_eng), rot=BEAM_X_HOLES_Z, comment="Engine crankshaft bearing 5L")

    # Cast-iron Rear Axle Trumpets ("Achstrichter") at Z = 0, Y = -134, X = ±60 and ±80
    # 64179 frame side rails have X-axis holes at Z = -40, 0, +40 (5L trumpet pins cleanly at Z = ±40!)
    for sx in (-1, 1):
        frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW, 0), rot=BEAM_Z_HOLES_X, comment="Rear axle trumpet inner 5L")
        frame.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 80, S.Y_RAIL_LOW, 0), rot=BEAM_Z_HOLES_X, comment="Rear axle trumpet outer 3L")
        frame.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_HIGH, 0), rot=BEAM_Z_HOLES_X, comment="Rear axle trumpet cap")
        for zp in (-40, 40):
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, zp), rot=AXLE_X, comment="Trumpet inner lock pin")
        for zp in (-20, 20):
            frame.add("2780", Color.BLACK, pos=(sx * 70, S.Y_RAIL_LOW, zp), rot=AXLE_X, comment="Trumpet outer lock pin")

    # Driver Floorboards / Footplates (Z = -130 .. -50, X = ±60 -> clear of both trumpet Z=-49 & splice post Z=-140!)
    for sx in (-1, 1):
        frame.add("3710", Color.DARK_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW + 10, -90), rot=rot_y(90), comment="Driver footplate 1x4")
        frame.add("2412b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW + 2, -70), rot=rot_y(90), comment="Footplate grip rear")
        frame.add("2412b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 60, S.Y_RAIL_LOW + 2, -110), rot=rot_y(90), comment="Footplate grip front")

    # Cast-iron Front Axle Bolster (drops cleanly at Z = -430 [spans -450..-410], flush in front of axle beam at -410!)
    frame.add("3003", Color.DARK_BLUISH_GRAY, pos=(0, -144, -430), comment="Front bolster upper 2x2")
    frame.add("3003", Color.BLACK, pos=(0, -120, -430), comment="Front bolster mid 2x2")
    frame.add("3022", Color.DARK_BLUISH_GRAY, pos=(0, -96, -430), comment="Front bolster spacer plate 1")
    frame.add("3022", Color.DARK_BLUISH_GRAY, pos=(0, -88, -430), comment="Front bolster spacer plate 2")
    # Lower bolster Technic brick 3700 (hole at Y = -80 + 10 = -70.0 = Y_FRONT_AXLE EXACTLY!) at Z = -430
    frame.add("3700", Color.BLACK, pos=(0, -80, -430), comment="Front axle pivot bolster")

    # Front cast-iron bumper weight bar at Z = -480 (cleanly clear of front rails ending at -469!)
    frame.add("32524", Color.BLACK, pos=(0, S.Y_RAIL_LOW, -480), rot=BEAM_X_HOLES_Z, comment="Front cast-iron bumper 7L")
    # Connect bumper back to front lower rails cleanly using 2L notched axles along Z at X = ±40?
    # Wait: front lower rail at X = ±40 has holes along X; connect with 32013 angled connectors at X = ±40, Z = -460?
    # Better: put two 3L beams at X = ±60 spanning Z = [-480, -440] -> wait: bumper 7L spans X = [-69, +69], so X=±60 overlaps!
    # Put 5L bumper (32316, X[-49, +49]) at Z = -480, flanked cleanly by 3L mount brackets at X = ±60 (Z = -460) pinned at Z=-480 and Z=-440!!
    frame.items.pop()  # Replace 7L with 5L bumper so X=±60 brackets wrap cleanly outside X=±50!
    frame.add("32316", Color.BLACK, pos=(0, S.Y_RAIL_LOW, -480), rot=BEAM_X_HOLES_Z, comment="Front cast-iron bumper 5L")
    for sx in (-1, 1):
        frame.add("32523", Color.BLACK, pos=(sx * 60, S.Y_RAIL_LOW, -460), rot=BEAM_Z_HOLES_X, comment="Bumper side cheek 3L")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, -440), rot=AXLE_X, comment="Bumper rail lock pin")
    frame.add("32013", Color.RED, pos=(0, S.Y_RAIL_LOW, -500), rot=rot_x(90), comment="Front red tow clevis")
    frame.add("32062", Color.BLACK, pos=(0, S.Y_RAIL_LOW, -500), rot=AXLE_Y, comment="Tow clevis pin")

    # Rear Hitch Support Tower (two vertical 7L beams at X = ±40, Z = +80, holes along X!)
    for sx in (-1, 1):
        frame.add("32524", Color.DARK_BLUISH_GRAY, pos=(sx * S.X_FRAME_RAIL, -174, S.Z_ROCKSHAFT), rot=BEAM_Y_HOLES_X, comment="Rear hitch tower 7L")
        # Upper brace tying Z=+80 tower back into Z=+60/+40 frame at X = ±60, Y = -154 (clear of lower hitch arms at Y=-114!)
        frame.add("32523", Color.BLACK, pos=(sx * 60, S.Y_RAIL_HIGH, 60), rot=BEAM_Z_HOLES_X, comment="Hitch tower upper brace")
        for zb in (60, 80):
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, zb), rot=AXLE_X, comment="Hitch brace upper pin")

    # Worm gear top bearing box at Y = -234 (front/rear 5L beams at Z = +60 and +100 -> 20 LDU clean inner pocket for 27938 1L worm!)
    frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_WORM, 60), rot=BEAM_X_HOLES_Z, comment="Worm gear front bearing 5L")
    frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_WORM, 100), rot=BEAM_X_HOLES_Z, comment="Worm gear rear bearing 5L")
    for sx in (-1, 1):
        frame.add("32523", Color.BLACK, pos=(sx * 60, S.Y_WORM, 80), rot=BEAM_Z_HOLES_X, comment="Worm box side rail 3L")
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
    # 5L LBG shaft (32073, length 100 -> spans Z = +30..+130 centered at +80)
    pto_shaft.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 80), rot=AXLE_Z, comment="Rear PTO 5L shaft")
    pto_shaft.add("32269", Color.BLACK, pos=(0, 0, 40), rot=GEAR_Z, comment="Rear PTO 20T bevel pinion")
    # 59443 sleeve spans Z = +70..+110 (centered at +90); 10928 spline tip sits cleanly at Z = +120 (spans +110..+130)!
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
    eng_block.add("3020", Color.DARK_BLUISH_GRAY, pos=(0, S.Y_CYL_TOP - PLATE, -260), rot=rot_y(90), comment="Cylinder head cover 2x4")
    eng_block.add("2412b", Color.LIGHT_BLUISH_GRAY, pos=(-10, S.Y_CYL_TOP - 2 * PLATE, -260), rot=rot_y(90), comment="Valve cover cooling fins L")
    eng_block.add("2412b", Color.LIGHT_BLUISH_GRAY, pos=(10, S.Y_CYL_TOP - 2 * PLATE, -260), rot=rot_y(90), comment="Valve cover cooling fins R")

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
    # 5. EXPOSED CAST-IRON FRONT AXLE & COLLISION-FREE RACK-AND-PINION STEERING
    # =========================================================================
    front_axle = proj.submodel("front_axle_beam", "Cast-Iron Front Axle Beam & Kingpin Forks")
    subs["front_axle_beam"] = front_axle
    # Upper (Y=-20) and Lower (Y=+20) 11L axle crossbeams (holes along Y for vertical kingpins at X = ±100!)
    front_axle.add("32525", Color.DARK_BLUISH_GRAY, pos=(0, -20, 0), rot=BEAM_X_HOLES_Y, comment="Upper front axle beam 11L")
    front_axle.add("32525", Color.DARK_BLUISH_GRAY, pos=(0, 20, 0), rot=BEAM_X_HOLES_Y, comment="Lower front axle beam 11L")
    # Center horizontal pivot pin (3L LBG axle) extending forward to engage front bolster 3700 at local Z = -20!
    front_axle.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -10), rot=AXLE_Z, comment="Front axle pivot pin 3L")
    # Vertical axle webs cleanly offset in front (Z=-18) / behind (Z=+18) so they don't touch the crossbeams!
    for sx in (-1, 1):
        front_axle.add("32523", Color.BLACK, pos=(sx * 20, 0, 18), rot=BEAM_Y_HOLES_Z, comment="Front axle center tie")
        front_axle.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 60, 0, -18), rot=BEAM_Y_HOLES_Z, comment="Front axle mid web")
    # Smooth rack glide rail directly beneath the sliding tie-rod (tie-rod sits at local Y = -20, Z = +40 -> bottom at Y = -10!)
    front_axle.add("2431", Color.DARK_BLUISH_GRAY, pos=(0, -10, 40), comment="Steering rack glide tile")
    front_axle.add("3666", Color.BLACK, pos=(0, -2, 40), comment="Steering rack slide base 1x6")
    # Side rack-guide support arms at local Y = 0, Z = +20 (cleanly between upper Y=-20 and lower Y=+20 axle beams!)
    for sx in (-1, 1):
        front_axle.add("32523", Color.BLACK, pos=(sx * 60, 0, 20), rot=BEAM_Z_HOLES_Y, comment="Rack guide bracket")

    # Left & Right Steerable Front Knuckles (using compact 1-stud-tall 32039 connector -> ZERO overlap with axle beams!)
    for side, sx in (("left", -1), ("right", 1)):
        ksub = proj.submodel(f"front_knuckle_{side}", f"Steerable Front Knuckle & Wheel ({side.title()})")
        subs[f"front_knuckle_{side}"] = ksub
        # Vertical 5L LBG kingpin axle (32073: spans local Y = -50..+30, centered at Y = -10!)
        ksub.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, -10, 0), rot=AXLE_Y, comment="Kingpin vertical 5L axle")
        # Compact 1-stud-tall steering knuckle 32039 at (0, 0, 0): vertical hole along Y at (0,0,0),
        # horizontal axle socket extending OUTWARD along sx*X (local -Z mapped to sx*X via rot_y(-sx*90))!
        ksub.add("32039", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_y(-90 if sx > 0 else 90), comment="Steering knuckle 32039")
        # Rearward steering arm 32523 sitting cleanly ON TOP of upper axle beam at local Y = -40 (bottom -30, flush with upper beam top -30!)
        ksub.add("32523", Color.BLACK, pos=(0, -40, 20), rot=BEAM_Z_HOLES_Y, comment="Steering arm 3L (top)")
        # Outward stub axle (3L LBG axle starting at X = sx*10 to avoid crossing kingpin axle at X=0!)
        ksub.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(sx * 38, 0, 0), rot=AXLE_X, comment="Front wheel stub axle 3L")
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        w_off = sx * (S.X_FRONT_WHEEL - S.X_KINGPIN)
        ksub.add("56145", Color.RED, pos=(w_off, 0, 0), rot=rim_rot, comment="Bright Red 30.4x20 front rim")
        ksub.add("70695", Color.BLACK, pos=(w_off, 0, 0), rot=rim_rot, comment="56x26 front tractor tire")
        ksub.add("3713", Color.RED, pos=(w_off + sx * 16, 0, 0), rot=rim_rot, comment="Front red hub cap")

    # Sliding Steering Tie-Rod & 1x4 Gear Rack (centered at X=0, global Y=-90 [local Y=-20], Z=Z_STEER_RACK=-360)
    rack_sub = proj.submodel("steering_rack", "Sliding Steering Tie-Rod & 1x4 Gear Rack")
    subs["steering_rack"] = rack_sub
    # 11L tie-rod bar at local Y = -20 (flush below steering arm at Y = -40, flush above glide tile at Y = -10!)
    rack_sub.add("32525", Color.LIGHT_BLUISH_GRAY, pos=(0, -20, 0), rot=BEAM_X_HOLES_Y, comment="Steering tie-rod 11L")
    for sx in (-1, 1):
        # Vertical 2L pin centered at Y = -30 cleanly coupling tie-rod (Y=-20) to steering arm (Y=-40)!
        rack_sub.add("2780", Color.BLACK, pos=(sx * S.X_KINGPIN, -30, 0), rot=AXLE_Y, comment="Tie-rod pivot pin")
    # 1x4 Gear Rack 3743 mounted cleanly FLUSH on top of tie-rod center (local Y = -38 -> bottom -30 flush with tie-rod top -30!)
    rack_sub.add("3743", Color.BLACK, pos=(0, -38, 0), comment="1x4 steering gear rack")

    # Continuous Steering Gear Train (Pinion at X=-20, Y=-114; rear bevel below lower rail at Y=-98 -> clears rail completely!):
    steer_shaft = proj.submodel("steering_pinion_shaft", "Lower Steering Pinion Shaft")
    subs["steering_pinion_shaft"] = steer_shaft
    steer_shaft.add("10928", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="8T steering pinion gear")
    steer_shaft.add("3737", Color.BLACK, pos=(0, 0, 100), rot=AXLE_Z, comment="Lower steering shaft 10L")
    steer_shaft.add("32270", Color.BLACK, pos=(0, 0, 200), rot=GEAR_Z, comment="Steering box lower 12T bevel")

    steer_riser = proj.submodel("steering_riser", "Vertical Steering Riser & Dashboard Offset")
    subs["steering_riser"] = steer_riser
    # Riser bottom bevel sits at global Y = -98 (cleanly below lower rail bottom -124!), meshing with shaft bevel at Y = -114!
    steer_riser.add("32270", Color.BLACK, pos=(0, 0, 0), rot=GEAR_Y, comment="Steering riser bottom 12T bevel")
    # 5L LBG axle rising vertically at X = -20 (R=6 -> clears rail at X=-30!) from global Y = -98 up to -198!
    steer_riser.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, -50, 0), rot=AXLE_Y, comment="Steering riser 5L axle")
    steer_riser.add("10928", Color.DARK_BLUISH_GRAY, pos=(0, -96, 0), rot=GEAR_Y, comment="Dashboard step-over 8T gear L")

    steer_col = proj.submodel("steering_column", "Steering Column & 3-Spoke Steering Wheel")
    subs["steering_column"] = steer_col
    # Centerline 8T gear at base (local Y = 0), U-joint cleanly separated above at local Y = -42 (spans [-72, -12], 2 LDU clear of 8T gear [-10,+10]!)
    steer_col.add("10928", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Y, comment="Dashboard step-over 8T gear C")
    steer_col.add("61903", Color.LIGHT_BLUISH_GRAY, pos=(0, -42, 0), rot=GEAR_Y, comment="Steering U-joint 3L")
    # 7L LBG steering column axle 44294 extending UP from U-joint (local Y = -42 .. -182 -> centered at -112)
    steer_col.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, -112, 0), rot=AXLE_Y, comment="Steering column 7L axle")
    steer_col.add("62462", Color.BLACK, pos=(0, -92, 0), rot=AXLE_Y, comment="Steering column tube lower")
    steer_col.add("62462", Color.BLACK, pos=(0, -132, 0), rot=AXLE_Y, comment="Steering column tube upper")
    steer_col.add("2819", Color.BLACK, pos=(0, -180, 0), comment="Classic 3-spoke steering wheel")

    # =========================================================================
    # 6. WORKING LEVER-OPERATED WORM-GEAR REAR 3-POINT HITCH ("KRAFTHEBER")
    # =========================================================================
    # Centered at X = 0 (clears X=±40 tower walls by 12+ LDU AND clears lowered top_link at Y=-154!)
    hitch_worm = proj.submodel("hitch_worm_lever", "Self-Locking Worm Gear & Hitch Lift Lever")
    subs["hitch_worm_lever"] = hitch_worm
    hitch_worm.add("3705", Color.BLACK, pos=(0, 0, 0), rot=AXLE_Z, comment="Worm gear 4L shaft")
    hitch_worm.add("27938", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="1L self-locking worm gear")
    # Side lift crank arm extending cleanly to driver's right hip at X = +50 (clears pan seat [-40,+40] & inner fender +60!)
    hitch_worm.add("32523", Color.DARK_BLUISH_GRAY, pos=(30, 0, -40), rot=BEAM_X_HOLES_Z, comment="Hitch lift crank arm 3L")
    hitch_worm.add("32062", Color.BLACK, pos=(50, 0, -50), rot=AXLE_Z, comment="Hitch handle stub axle")
    hitch_worm.add("3713", Color.RED, pos=(50, 0, -60), rot=GEAR_Z, comment="Red hitch control handle")

    rockshaft = proj.submodel("hitch_rockshaft", "3-Point Hitch Rockshaft & Lift Arms")
    subs["hitch_rockshaft"] = rockshaft
    rockshaft.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=AXLE_X, comment="Rockshaft 7L axle")
    # 24T gear centered at X = 0 directly under the 27938 worm gear (40 LDU = 2 studs center distance!)
    rockshaft.add("3648b", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_X, comment="Rockshaft 24T driven gear")
    for sx in (-1, 1):
        rockshaft.add("32523", Color.DARK_BLUISH_GRAY, pos=(sx * 60, 0, 20), rot=BEAM_Z_HOLES_X, comment="Upper rockshaft lift arm 3L")
        rockshaft.add("2780", Color.BLACK, pos=(sx * 70, 0, 40), rot=AXLE_X, comment="Upper lift rod pivot pin")

    lower_arms = proj.submodel("hitch_lower_arms", "3-Point Hitch Lower Draft Arms & Lift Rods")
    subs["hitch_lower_arms"] = lower_arms
    # Pivots directly through the hitch tower lower hole at Z = +80, Y = -114!
    lower_arms.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=AXLE_X, comment="Lower hitch pivot 7L axle")
    for sx in (-1, 1):
        lower_arms.add("32524", Color.DARK_BLUISH_GRAY, pos=(sx * 60, 0, 60), rot=BEAM_Z_HOLES_X, comment="Lower 3-point draft arm 7L")
        # Vertical 5L lift rod at local Z = +40 (global Z = 80 + 40 = +120, matching rockshaft arm tip Z = 80 + 40 = +120!)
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
    rack_dx = 40.0 * math.sin(steer_rad)

    proj.main.add_submodel(frame, pos=(0, 0, 0), comment="Static cast-iron chassis frame")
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
    proj.main.add_submodel(front_axle, pos=(0, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE), comment="Front axle beam")
    proj.main.add_submodel(
        subs["front_knuckle_left"],
        pos=(-S.X_KINGPIN, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE),
        rot=rot_y(steer_deg),
        comment="Front left steerable wheel",
    )
    proj.main.add_submodel(
        subs["front_knuckle_right"],
        pos=(S.X_KINGPIN, S.Y_FRONT_AXLE, S.Z_FRONT_AXLE),
        rot=rot_y(steer_deg),
        comment="Front right steerable wheel",
    )
    proj.main.add_submodel(rack_sub, pos=(rack_dx, S.Y_FRONT_AXLE, S.Z_STEER_RACK), comment="Steering tie-rod & rack")
    proj.main.add_submodel(steer_shaft, pos=(-20, S.Y_STEER_PINION, S.Z_STEER_RACK), comment="Steering pinion shaft (X=-20)")
    proj.main.add_submodel(steer_riser, pos=(-20, -98, -140), comment="Steering vertical riser")
    proj.main.add_submodel(
        steer_col,
        pos=(0, -194, -140),
        rot=rot_x(-S.STEER_COL_PITCH_DEG),
        comment="Angled steering column & wheel",
    )
    proj.main.step()
    proj.main.add_submodel(hitch_worm, pos=(0, S.Y_WORM, S.Z_ROCKSHAFT), comment="Worm gear & lift lever (X=0)")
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
