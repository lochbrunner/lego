"""Open Green cast-iron chassis, rear differential, spinning PTO, 2-cylinder engine,
slim Green front axle with Option B vintage front wheels & physically attached mini-mudguards,
EXPOSED LEFT-SIDE DRAG-LINK STEERING ("Lenkstange"), and worm-gear rear 3-point hitch.

Hardened for 100% real-world LEGO buildability:
- Every Technic beam crossing sits in adjacent non-overlapping planes locked by real pins/axles.
- Every perpendicular crossbar attaches via 15100 / 6536 perpendicular connectors + 2780 pins.
- Narrow X = ±20 inner nose spine clears the deep X = ±50 radiator hood cheeks with 0.0 LDU overlap
  and pins solidly into the front axle bolster (3700 Green Technic brick at exact Y = -78.0).
- Zero floating islands, zero beam-to-beam overlaps, zero solid brick clashes.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from lib.colors import Color
from lib.ldraw_builder import (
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
    mat_mul,
    rot_x,
    rot_y,
    rot_z,
)
from fendt import specs as S

# Verified orientation for 15100 (Pin +X, perpendicular hole along Y):
# rot_x(90) -> Pin along +X, hole along Z; rot_y(180)@rot_x(90) -> Pin along -X, hole along Z.
PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))


def _add_perp_crossbar_z(
    frame: SubModel,
    color: int,
    y: float,
    z: float,
    z_pin_dir: int = 1,
    comment: str = "Crossbar",
) -> None:
    """Mount a 3L BEAM_X_HOLES_Z (X[-29..+29]) cleanly between X=±40 rails using 15100 + 2780 pins."""
    frame.add("32523", color, pos=(0, y, z), rot=BEAM_X_HOLES_Z, comment=comment)
    z_conn = z + z_pin_dir * 20.0
    z_pin = z + z_pin_dir * 10.0
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        frame.add("15100", Color.BLACK, pos=(sx * 20, y, z_conn), rot=rot_c, comment=f"{comment} perp connector")
        frame.add("2780", Color.BLACK, pos=(sx * 20, y, z_pin), rot=AXLE_Z, comment=f"{comment} lock pin")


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
    # 1. GREEN PAINTED CAST-IRON CHASSIS BACKBONE (100% Pinned, Zero Double-Pins!)
    # =========================================================================
    frame = proj.submodel("chassis_frame", "Green Cast-Iron Backbone, Rear Trumpets & Pinned Front Bolster")
    subs["chassis_frame"] = frame

    # Rear differential open frame 64179 (5x7, Black core: occupies X[-50..+50], Y[-144..-124], Z[-70..+70])
    frame.add("64179", Color.BLACK, pos=(0, S.Y_RAIL_LOW, S.Z_REAR_AXLE), comment="Rear differential 5x7 frame")

    PIN15100_PY_HZ = mat_mul(rot_y(90), rot_z(90))   # Pin pointing DOWN (+Y), perpendicular hole along Z
    PIN15100_NY_HZ = mat_mul(rot_y(90), rot_z(-90))  # Pin pointing UP (-Y), perpendicular hole along Z

    # Twin longitudinal FENDT GREEN outer rails at X = ±40 (stop cleanly BEFORE Z=-320 deep radiator cheeks!)
    for sx in (-1, 1):
        x = sx * S.X_FRAME_RAIL
        # Lower rail (Y = -134): 9L Green (Z = -240..-80, ends cleanly before 64179!) + 3L Green (Z = -300..-260)
        frame.add("40490", Color.GREEN, pos=(x, S.Y_RAIL_LOW, -160), rot=BEAM_Z_HOLES_X, comment="Green lower 9L engine rail")
        frame.add("32523", Color.GREEN, pos=(x, S.Y_RAIL_LOW, -280), rot=BEAM_Z_HOLES_X, comment="Green lower front 3L rail")
        # Upper rail (Y = -154): 15L Green (Z = -300..-20, locks directly into Z=-300 vertical tie post!) + 3L Green (Z = +20..+60)
        frame.add("32278", Color.GREEN, pos=(x, S.Y_RAIL_HIGH, -160), rot=BEAM_Z_HOLES_X, comment="Green upper main 15L rail")
        frame.add("32523", Color.GREEN, pos=(x, S.Y_RAIL_HIGH, 40), rot=BEAM_Z_HOLES_X, comment="Green upper rear 3L rail")

        # Narrow INNER Green Front Nose Spine at X = ±20, Y = -134 (100% INSIDE X=±50 deep radiator cheeks!)
        # 9L Green (40490) centered at Z = -360 spans Z = -440 .. -280 (shares 6558 3L pin at Z=-280 with rail & splice!)
        frame.add("40490", Color.GREEN, pos=(sx * 20, S.Y_RAIL_LOW, -360), rot=BEAM_Z_HOLES_X, comment="Green inner front nose spine 9L")

        # Vertical 3L Green side splice post at Z=-300 (outboard X=±60): locks nose spine + lower rail + upper 15L rail + engine cradle!
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, -300), rot=BEAM_Y_HOLES_X, comment="Green front rail tie post 3L")
        frame.add("6558", Color.BLACK, pos=(sx * 40, S.Y_RAIL_LOW, -300), rot=AXLE_X, comment="Nose-rail-post 3L lock pin")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, -300), rot=AXLE_X, comment="Upper rail front tie lock pin")

        # 3L Green side splice beam at X = ±60, Y = -134, Z = -260 (spans -280..-240 -> 20 LDU clear ahead of folded mower teeth!)
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_LOW, -260), rot=BEAM_Z_HOLES_X, comment="Green lower rail splice 3L")
        frame.add("6558", Color.BLACK, pos=(sx * 40, S.Y_RAIL_LOW, -280), rot=AXLE_X, comment="Nose-rail-splice 3L lock pin")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, -260), rot=AXLE_X, comment="Lower rail splice mid pin")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_LOW, -240), rot=AXLE_X, comment="Lower rail splice pin")

    # Inner cross-bearings along the 3-stud channel (100% clear of gears & throws!)
    _add_perp_crossbar_z(frame, Color.GREEN, S.Y_RAIL_LOW, -100.0, z_pin_dir=-1, comment="Driveshaft rear bearing 3L")
    # Twin U-frame engine cradle bulkheads (Z=-205/-195 & Z=-325/-315) using thin 1x3 beams (6632) + snapped 43093 axle-pins:
    # bottom horizontal 6632 holds the crank bearing at Y=-174, while vertical 6632 uprights rise 2 studs to Y=-214
    # to lock both 2850b engine cylinders solidly into the chassis via twin 6L tie axles (zero slide / zero wobble!).
    ROT_6632_X_HZ = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))  # Hole axis +Z, beam runs +X from (0,0,0)
    ROT_6632_Y_HZ = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # Hole axis +Z, beam runs UP (-Y) from (0,0,0)
    for z_conn, z_horiz, z_vert in ((-220.0, -195.0, -205.0), (-340.0, -325.0, -315.0)):
        frame.add("6632", Color.GREEN, pos=(-20, S.Y_CRANK, z_horiz), rot=ROT_6632_X_HZ, comment="Green engine crank bearing thin 1x3")
        for sx in (-1, 1):
            rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
            frame.add("15100", Color.BLACK, pos=(sx * 20, S.Y_CRANK, z_conn), rot=rot_c, comment="Crank bearing perp connector")
            frame.add("43093", Color.BLUE, pos=(sx * 20, S.Y_CRANK, z_conn + 10.0), rot=rot_y(-90), comment="Crank bulkhead axle-pin")
            frame.add("6632", Color.GREEN, pos=(sx * 20, S.Y_CRANK, z_vert), rot=ROT_6632_Y_HZ, comment="Green engine cradle upright thin 1x3")
    for sx in (-1, 1):
        # Upper engine cradle rail at X=±40, Y=-174, Z=-260 (9L Green: Z=-340..-180 -> carries Z=-220/-340 bearings, Z=-300 post & headlights!)
        frame.add("40490", Color.GREEN, pos=(sx * S.X_FRAME_RAIL, S.Y_CRANK, -260), rot=BEAM_Z_HOLES_X, comment="Green engine cradle rail 9L")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_CRANK, -300), rot=AXLE_X, comment="Engine cradle front lock pin")

    # Compact Steering Box Rear Cross-Tie at Z = -60 (15100 forward at Z=-80 -> 100% clear of Z=-140 bevel, Z=-100 cowl & Z=-60 seat pins!)
    _add_perp_crossbar_z(frame, Color.GREEN, S.Y_PITMAN, -60.0, z_pin_dir=-1, comment="Steering box rear cross-tie 3L")

    # Green Cast-Iron Rear Axle Trumpets ("Achstrichter") — 3x5 L-Beam 32526 ties 64179 DIRECTLY to upper 15L rail at Z=-40!
    ROT_L35_UP_FRONT = ((0.0, -1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, -1.0))
    for sx in (-1, 1):
        frame.add("32526", Color.GREEN, pos=(sx * 60, S.Y_RAIL_LOW, 40), rot=ROT_L35_UP_FRONT, comment="Green rear axle trumpet inner L-beam 3x5")
        frame.add("32316", Color.GREEN, pos=(sx * 80, S.Y_RAIL_LOW, 0), rot=BEAM_Z_HOLES_X, comment="Green rear axle trumpet outer 5L")
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, 0), rot=BEAM_Z_HOLES_X, comment="Green rear axle trumpet cap 3L")
        for zp in (-40, 40):
            frame.add("6558", Color.BLACK, pos=(sx * 60, S.Y_RAIL_LOW, zp), rot=AXLE_X, comment="Trumpet 3-layer 3L lock pin")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, -40), rot=AXLE_X, comment="Trumpet L-beam to upper rail lock pin")
        for zp in (-20, 20):
            frame.add("6558", Color.BLACK, pos=(sx * 60, S.Y_RAIL_HIGH, zp), rot=AXLE_X, comment="Trumpet cap & fender stay 3L lock pin")

    # Compact Open Driver Footrests at Z=-80 (footplate extends OUTWARD along X -> 10 LDU clear of BOTH Z=-120 cowl & Z=-60 seat!)
    for sx in (-1, 1):
        frame.add("6541", Color.GREEN, pos=(sx * 60, S.Y_RAIL_LOW - 10, -80), rot=rot_y(90), comment="Footrest Technic mount brick 1x1")
        frame.add("6558", Color.BLACK, pos=(sx * 40, S.Y_RAIL_LOW, -80), rot=AXLE_X, comment="Footrest & mower rear hanger 3L lock pin")
        frame.add("3023", Color.GREEN, pos=(sx * 70, S.Y_RAIL_LOW - 18, -80), rot=IDENTITY, comment="Driver footplate 1x2")
        frame.add("2412b", Color.DARK_BLUISH_GRAY, pos=(sx * 70, S.Y_RAIL_LOW - 26, -80), rot=IDENTITY, comment="Footplate perforated grip")

    # Rock-Solid Pure-Technic Double-Shear Front Axle Bolster & Forward Tow Jaw (ZERO stud tension!)
    # Twin Green 2x4 L-beams (32140: axle hole at origin (0,0,0) -> Y=-74; corner (0,0,60) & foot (20,0,60) -> Y=-134, Z=-440/-420)
    # pin to BOTH 9L nose spines via 4 shear pins, bridged across by twin 15100 (Y=-114) + twin 22961 axle-locked couplers (Y=-74) + twin 3L Green beams (32523 at Z=-420)!
    L_BOLSTER_ROT = ((0, -1, 0), (0, 0, -1), (1, 0, 0))  # holes along X, local +Z -> -Y (up), local +X -> +Z (rear)
    AXLE22961_PX_HZ = ((1, 0, 0), (0, 0, -1), (0, 1, 0))
    AXLE22961_NX_HZ = ((-1, 0, 0), (0, 0, 1), (0, 1, 0))
    for sx in (-1, 1):
        frame.add("32140", Color.GREEN, pos=(sx * 40, S.Y_FRONT_AXLE, -440), rot=L_BOLSTER_ROT, comment="Green bolster side L-beam 2x4")
        frame.add("2780", Color.BLACK, pos=(sx * 30, S.Y_RAIL_LOW, -440), rot=AXLE_X, comment="Bolster-to-spine front lock pin")
        frame.add("2780", Color.BLACK, pos=(sx * 30, S.Y_RAIL_LOW, -420), rot=AXLE_X, comment="Bolster-to-spine rear lock pin")
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        frame.add("15100", Color.BLACK, pos=(sx * 20, S.Y_RAIL_LOW + 20, -440), rot=rot_c, comment="Bolster upper perp coupler")
        frame.add("2780", Color.BLACK, pos=(sx * 20, S.Y_RAIL_LOW + 20, -430), rot=AXLE_Z, comment="Bolster upper beam lock pin")
        rot_a = AXLE22961_PX_HZ if sx > 0 else AXLE22961_NX_HZ
        frame.add("22961", Color.BLACK, pos=(sx * 20, S.Y_FRONT_AXLE, -440), rot=rot_a, comment="Bolster lower axle-locked perp coupler")
        frame.add("2780", Color.BLACK, pos=(sx * 20, S.Y_FRONT_AXLE, -430), rot=AXLE_Z, comment="Bolster lower beam lock pin")
    frame.add("32523", Color.GREEN, pos=(0, S.Y_RAIL_LOW + 20, -420), rot=BEAM_X_HOLES_Z, comment="Green front bolster upper tie 3L")
    frame.add("32523", Color.GREEN, pos=(0, S.Y_FRONT_AXLE, -420), rot=BEAM_X_HOLES_Z, comment="Green front axle pivot bolster 3L")
    # Forward-facing Green front tow clevis at Z=-480 (socket at Z=-460) with snapped 43093 axle-pin + Red cap
    frame.add("32013", Color.GREEN, pos=(0, S.Y_FRONT_AXLE, -480), rot=mat_mul(rot_y(180), rot_z(90)), comment="Green front tow clevis")
    frame.add("43093", Color.BLUE, pos=(0, S.Y_FRONT_AXLE - 10, -480), rot=rot_z(-90), comment="Front tow snapped axle-pin")
    frame.add("32123b", Color.RED, pos=(0, S.Y_FRONT_AXLE - 15, -480), rot=GEAR_Y, comment="Front tow pin red cap")

    # Open, Lightweight Rear Hitch Support Tower (slim 7L Green beams at X = ±40, Z = +80)
    for sx in (-1, 1):
        frame.add("32524", Color.GREEN, pos=(sx * S.X_FRAME_RAIL, -174, S.Z_ROCKSHAFT), rot=BEAM_Y_HOLES_X, comment="Green rear hitch tower 7L")
        frame.add("32523", Color.GREEN, pos=(sx * 60, S.Y_RAIL_HIGH, 60), rot=BEAM_Z_HOLES_X, comment="Hitch tower upper brace 3L")
        for zb in (40, 60, 80):
            frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_RAIL_HIGH, zb), rot=AXLE_X, comment="Hitch upper brace pin")
        # High Category-1 Rear Top-Link Pivot Ears at X = ±20, Y = -174, Z = +100 (holes Z=80..120 -> 10+ LDU clear of 3648b AND 40 LDU above PTO!)
        frame.add("32523", Color.GREEN, pos=(sx * 20, S.Y_TOP_PIVOT, 100), rot=BEAM_Z_HOLES_X, comment="Hitch top-link rear ear 3L")
        frame.add("2780", Color.BLACK, pos=(sx * 30, S.Y_TOP_PIVOT, S.Z_ROCKSHAFT), rot=AXLE_X, comment="Hitch top-link ear tower pin")

    # Wide Open Worm Gear Top Box at Y = -234 (5L bearings X=-40..+40 + outboard X=±60 ties -> 100% clear around 27938 worm!)
    frame.add("32316", Color.GREEN, pos=(0, S.Y_WORM, 60), rot=BEAM_X_HOLES_Z, comment="Worm gear front bearing 5L")
    frame.add("32316", Color.GREEN, pos=(0, S.Y_WORM, 100), rot=BEAM_X_HOLES_Z, comment="Worm gear rear bearing 5L")
    for sx in (-1, 1):
        frame.add("32316", Color.GREEN, pos=(sx * 60, S.Y_WORM, 80), rot=BEAM_Z_HOLES_X, comment="Worm box outboard side tie 5L")
        frame.add("2780", Color.BLACK, pos=(sx * 50, S.Y_WORM, 80), rot=AXLE_X, comment="Worm box tower lock pin")
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        for zb, zdir in ((60, -1), (100, 1)):
            frame.add("15100", Color.BLACK, pos=(sx * 40, S.Y_WORM, zb + zdir * 20), rot=rot_c, comment="Worm box perp connector")
            frame.add("2780", Color.BLACK, pos=(sx * 40, S.Y_WORM, zb + zdir * 10), rot=AXLE_Z, comment="Worm box bearing lock pin")

    # =========================================================================
    # 2. REAR DIFFERENTIAL & MASSIVE BRIGHT-RED TRACTOR WHEELS (MATTE RUBBER!)
    # =========================================================================
    diff = proj.submodel("rear_diff", "Rear 28T Bevel Differential")
    subs["rear_diff"] = diff
    diff.add("62821", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_X, comment="28T bevel differential")
    diff.add("6589", Color.TAN, pos=(0, -16, 0), rot=GEAR_Y, comment="Diff spider bevel gear")

    for side, sx in (("left", -1), ("right", 1)):
        wsub = proj.submodel(f"rear_wheel_{side}", f"Rear Tractor Wheel ({side.title()})")
        subs[f"rear_wheel_{side}"] = wsub
        wsub.add("3707", Color.BLACK, pos=(sx * 96, 0, 0), rot=AXLE_X, comment="Rear 8L half-axle")
        wsub.add("6589", Color.TAN, pos=(sx * 16, 0, 0), rot=GEAR_NX if sx > 0 else GEAR_X, comment="Diff output bevel")
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        wsub.add("15038", Color.RED, pos=(sx * S.X_REAR_WHEEL, 0, 0), rot=rim_rot, comment="Bright Red 56x34 tractor rim")
        wsub.add("23798", Color.RUBBER_BLACK, pos=(sx * S.X_REAR_WHEEL, 0, 0), rot=rim_rot, comment="107x44 chevron tractor tire")
        wsub.add("3713", Color.RED, pos=(sx * (S.X_REAR_WHEEL + 30), 0, 0), rot=rim_rot, comment="Outer red hub cap")

    # =========================================================================
    # 3. LONGITUDINAL DRIVESHAFT & SPINNING REAR PTO SHAFT
    # =========================================================================
    pto_shaft = proj.submodel("driveshaft_pto", "Rear PTO Shaft & Bevel Pinion")
    subs["driveshaft_pto"] = pto_shaft
    # 4L Black PTO output stub (Z=26..106) engages 32269 bevel (36), 64179 rear bearing (60), 32123b collar (75),
    # and extends cleanly out to Z=106 to drive the articulating implement Zapfwelle U-joint centered at Z=112!
    pto_shaft.add("3705", Color.BLACK, pos=(0, 0, 66), rot=AXLE_Z, comment="Rear PTO 4L output stub shaft")
    pto_shaft.add("32269", Color.BLACK, pos=(0, 0, 36), rot=GEAR_Z, comment="Rear PTO 20T bevel pinion")
    pto_shaft.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 75), rot=IDENTITY, comment="Rear PTO retainer half-bush")

    fwd_shaft = proj.submodel("driveshaft_engine", "Forward Engine Driveshaft")
    subs["driveshaft_engine"] = fwd_shaft
    fwd_shaft.add("3707", Color.BLACK, pos=(0, 0, -110), rot=AXLE_Z, comment="Engine driveshaft 8L")
    fwd_shaft.add("32269", Color.BLACK, pos=(0, 0, -36), rot=GEAR_Z, comment="Forward diff 20T bevel pinion")
    # Flush 32123b half-bush at Z=-115 (-120..-110) seats directly against front face of Z=-100 bearing -> stops 60 LDU rearward slip!
    fwd_shaft.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -115), rot=GEAR_Z, comment="Driveshaft front bearing retainer half-bush")
    fwd_shaft.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_ENGINE_GEAR), rot=GEAR_Z, comment="Lower 16T engine drive gear")

    # =========================================================================
    # 4. 2-CYLINDER INLINE FENDT DIESELROSS PISTON ENGINE (Pinned into cradle!)
    # =========================================================================
    eng_block = proj.submodel("engine_block", "2-Cylinder Inline Dieselross Engine Block")
    subs["engine_block"] = eng_block
    eng_block.add("2850b", Color.LIGHT_BLUISH_GRAY, pos=(0, S.Y_CYL_TOP, S.Z_CYL_1), comment="Cylinder 1")
    eng_block.add("2850b", Color.LIGHT_BLUISH_GRAY, pos=(0, S.Y_CYL_TOP, S.Z_CYL_2), comment="Cylinder 2")
    eng_block.add("3020", Color.GREEN, pos=(0, S.Y_CYL_TOP - PLATE, -270), rot=rot_y(90), comment="Green valve cover 2x4")
    eng_block.add("2412b", Color.DARK_BLUISH_GRAY, pos=(-10, S.Y_CYL_TOP - 2 * PLATE, -270), rot=rot_y(90), comment="Valve cover cooling fins L")
    eng_block.add("2412b", Color.DARK_BLUISH_GRAY, pos=(10, S.Y_CYL_TOP - 2 * PLATE, -270), rot=rot_y(90), comment="Valve cover cooling fins R")
    # Twin 6L engine-mount tie axles (Z=-320..-200) locking both 2850b cylinders & 6632 cradle uprights flush (0 LDU axial play!)
    for sx in (-1, 1):
        eng_block.add("3706", Color.BLACK, pos=(sx * 20, S.Y_CRANK - 40, -260), rot=AXLE_Z, comment="Engine block 6L cradle tie axle")
        eng_block.add("3713", Color.LIGHT_BLUISH_GRAY, pos=(sx * 20, S.Y_CRANK - 40, -220), rot=GEAR_Z, comment="Engine tie axle rear spacer bush")

    eng_crank = proj.submodel("engine_crank", "Engine Crankshaft & Cooling Fan")
    subs["engine_crank"] = eng_crank
    # Authentic official LEGO 2-cylinder 180° crankshaft:
    #   Cyl 1 2853a (flipped via rot_y(180): axlehole Z=-240..-230, crankpin Z=-270..-240 at 90°)
    #   -> 2854 Crankshaft Center (Tan, Z=-270: joins both 180°-opposed crankpins at Z=-270..-260 & Z=-280..-270!)
    #   -> Cyl 2 2853a (normal: crankpin Z=-300..-270 at -90°, axlehole Z=-310..-300)
    eng_crank.add("2853a", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_CYL_1), rot=mat_mul(rot_z(-90 + crank_deg), rot_y(180)), comment="Crank throw cyl 1 (rear)")
    eng_crank.add("2854", Color.TAN, pos=(0, 0, -270), rot=rot_z(-90 + crank_deg), comment="Crankshaft center 180° coupler")
    eng_crank.add("2853a", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_CYL_2), rot=rot_z(-90 + crank_deg), comment="Crank throw cyl 2 (front)")
    # Outer drive & fan shafts (threaded cleanly through fixed cradle bearings Z=-195 & Z=-325 after engine core is seated!):
    eng_crank.add("3705", Color.BLACK, pos=(0, 0, -200), rot=AXLE_Z, comment="Crank rear shaft 4L (Z=-240..-160)")
    eng_crank.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, S.Z_ENGINE_GEAR), rot=rot_z(11.25), comment="Upper 16T crank gear")
    eng_crank.add("3705", Color.BLACK, pos=(0, 0, -340), rot=AXLE_Z, comment="Fan drive shaft 4L (Z=-380..-300)")
    # Flush 3713 1L spacer bush (Z=-350..-330) locks crankshaft flush against front Z=-325 bearing -> 0 LDU axial play!
    eng_crank.add("3713", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -340), rot=GEAR_Z, comment="Crank front bearing retainer bush")
    eng_crank.add("4185", Color.DARK_BLUISH_GRAY, pos=(0, 0, -359), rot=GEAR_Z, comment="Front flywheel pulley")
    # Compact 4-blade Black knob fan (32072, Z=-385..-365 -> 1 LDU clear of 4185 & 15 LDU clear behind Z=-400 grille!)
    eng_crank.add("32072", Color.BLACK, pos=(0, 0, -375), rot=GEAR_Z, comment="4-blade radiator cooling fan")

    for idx, (zcyl, phase) in enumerate(((S.Z_CYL_1, 90.0), (S.Z_CYL_2, -90.0)), start=1):
        csub = proj.submodel(f"engine_conrod_{idx}", f"Engine Connecting Rod #{idx}")
        psub = proj.submodel(f"engine_piston_{idx}", f"Engine Piston #{idx}")
        subs[f"engine_conrod_{idx}"] = csub
        subs[f"engine_piston_{idx}"] = psub
        theta = math.radians(phase + crank_deg)
        px = -10.0 * math.cos(theta)
        py = -10.0 * math.sin(theta)
        rod_len = 40.0
        rod_tilt_deg = math.degrees(math.asin(px / rod_len))
        # Conrod origin sits DEAD-ON the big-end crankpin so live Z rotation pivots on the throw!
        csub.add("2852", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_z(rod_tilt_deg), comment=f"Conrod {idx}")
        psub.add("2851", Color.YELLOW, pos=(0, 0, 0), comment=f"Piston {idx}")

    # =========================================================================
    # 5. REAL PENDULAR FRONT AXLE, WIDENED OFFSET-HOLE KINGPINS & TOWBALL STEERING
    # =========================================================================
    front_axle = proj.submodel("front_axle_beam", "Slim Green Cast-Iron Pendular Front Axle Beam")
    subs["front_axle_beam"] = front_axle
    # Main 9L Green girder (BEAM_X_HOLES_Z) at local Z = +20 (world Z = -380 -> 60 LDU clear behind Z=-440 L-beams & 40 LDU behind Z=-420 bolster!)
    # Real 6L pendular pivot axle (3706: world Z=-470..-350) runs through:
    #   32013 tow clevis (-460) -> 3713 (-440) -> 32523 bolster (-420) -> 3713 (-400) -> 40490 axle (-380) -> 3713 retainer (-360)!
    front_axle.add("40490", Color.GREEN, pos=(0, 0, 20), rot=BEAM_X_HOLES_Z, comment="Green front axle main 9L girder")
    front_axle.add("3706", Color.BLACK, pos=(0, 0, -10), rot=AXLE_Z, comment="Front axle pendular 6L pivot axle")
    front_axle.add("3713", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -40), rot=GEAR_Z, comment="Pivot axle front spacer bush")
    front_axle.add("3713", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="Pivot axle center spacer bush")
    front_axle.add("3713", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 40), rot=GEAR_Z, comment="Pivot axle rear retainer bush")

    # Double-stacked 0.5L upper clevis ears (top 32017 at Y=-25 reaches kingpin X=±120; inboard lower 32017 at Y=-15 stops at X=±100 clear of 32039 hub!)
    # -> Fills the ENTIRE 1L (20 LDU) vertical segment of BOTH 15100 & 6558 pins flush to the snap flanges with ZERO vertical slop!
    for sx in (-1, 1):
        front_axle.add("32017", Color.DARK_BLUISH_GRAY, pos=(sx * 80, -25, 0), rot=rot_y(90), comment="DBG upper kingpin clevis ear 5L thin")
        front_axle.add("32017", Color.DARK_BLUISH_GRAY, pos=(sx * 60, -15, 0), rot=rot_y(90), comment="DBG upper clevis flush lock spacer 5L thin")
        front_axle.add("32316", Color.GREEN, pos=(sx * 80, 20, 0), rot=BEAM_X_HOLES_Y, comment="Green lower kingpin clevis ear 5L")
        front_axle.add("15100", Color.BLACK, pos=(sx * 40, 0, 0), rot=PIN15100_NY_HZ, comment="Upper clevis ear perp coupler")
        front_axle.add("2780", Color.BLACK, pos=(sx * 40, 0, 10), rot=AXLE_Z, comment="Upper clevis ear lock pin")
        front_axle.add("15100", Color.BLACK, pos=(sx * 60, 0, 0), rot=PIN15100_PY_HZ, comment="Lower clevis ear perp coupler")
        front_axle.add("2780", Color.BLACK, pos=(sx * 60, 0, 10), rot=AXLE_Z, comment="Lower clevis ear lock pin")
        # 3L Black friction pin (6558) + 1L Black pin spacer (18654) lock upper clevis (-30..-10) & lower clevis (+10..+30) completely flush!
        front_axle.add("6558", Color.BLACK, pos=(sx * 100, 0, 0), rot=AXLE_Y, comment="Outer clevis 3L vertical lock pin")
        front_axle.add("18654", Color.BLACK, pos=(sx * 100, 0, 0), rot=IDENTITY, comment="Outer clevis 1L round spacer")

    # Left & Right Steerable Front Knuckles — REAL 1-stud outboard offset 32039 hubs (ZERO kingpin-vs-stub axle collision!)
    for side, sx in (("left", -1), ("right", 1)):
        ksub = proj.submodel(f"front_knuckle_{side}", f"Steerable Front Knuckle, Option B Wheel & Mudguard ({side.title()})")
        subs[f"front_knuckle_{side}"] = ksub
        # Vertical 7L LBG kingpin axle (44294: local Y = -102..+38) locked at top by axle-locked 60483 mudguard arm & at bottom by 32123b half-bush!
        ksub.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, -32, 0), rot=AXLE_Y, comment="Kingpin vertical 7L axle")
        ksub.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 35, 0), rot=GEAR_Y, comment="Kingpin lower retainer half-bush")
        # Wheel hub at local Y=-4 -> exact world Y=-78.0 so R=78.3 front tires sit dead-level on Y=0.0!
        ksub.add("32039", Color.DARK_BLUISH_GRAY, pos=(sx * 20, -4, 0), rot=mat_mul(rot_y(90 * sx), rot_z(90)), comment="Offset steering knuckle hub 32039")
        # High-clearance rearward axle-locked Green tie-rod steering arm (6632 3L thin at local Y=-36 -> tie-rod sits 2 LDU clear above Z=-380 girder!)
        ksub.add("6632", Color.GREEN, pos=(0, -36, 0), rot=IDENTITY, comment="Axle-locked Green tie-rod steering arm 3L")

        # On LEFT knuckle ONLY (sx = -1): lateral INWARD 3L Green 6632 steering horn (X=-120..-80) at local Y=-58 (world -132)
        # with vertical 2736 towball pointing DOWN to exact (-80, -114, -400) -> dead-level with Pitman towball!
        if sx < 0:
            ksub.add("6632", Color.GREEN, pos=(0, -58, 0), rot=rot_y(90), comment="Left knuckle lateral inward steering horn 3L")
            ksub.add("2736", Color.LIGHT_BLUISH_GRAY, pos=(40, -52, 0), rot=rot_z(-90), comment="Front steering horn vertical towball")

        # Outboard 3L stub axle (4519: spans sx*10..sx*70 -> 10 LDU CLEAR of vertical kingpin!) + Option B front wheel at X=±170, world Y=-78.0!
        ksub.add("4519", Color.LIGHT_BLUISH_GRAY, pos=(sx * 40, -4, 0), rot=AXLE_X, comment="Front wheel outboard 3L stub axle")
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        w_off = sx * (S.X_FRONT_WHEEL - S.X_KINGPIN)  # sx * 50
        ksub.add("86652", Color.RED, pos=(w_off, -4, 0), rot=rim_rot, comment="Bright Red 43.2x18 6-lug vintage front rim")
        ksub.add("32019", Color.RUBBER_BLACK, pos=(w_off, -4, 0), rot=rim_rot, comment="Slim tall 62.4x20 vintage front rubber tire")
        ksub.add("3713", Color.RED, pos=(w_off + sx * 22, -4, 0), rot=rim_rot, comment="Front red hub cap")

        # PHYSICALLY AXLE-LOCKED Slim Curved Green Front Mini-Mudguard (friction 89678 half-pin -> stays straight when steering, ZERO free spin!)
        ksub.add("60483", Color.GREEN, pos=(0, -94, 0), rot=rot_y(90 * sx), comment="Front mudguard axle-locked arm 2L")
        ksub.add("89678", Color.LIGHT_BLUISH_GRAY, pos=(sx * 20, -104, 0), rot=rot_z(-90), comment="Mudguard friction mounting stud pin")
        w_mud = sx * 50.0
        # 3021 (2x3) shifted 1 stud forward to Z=-10 (Z=-30..+10); rear inner cell (sx*20, -104, 0) snaps onto 89678 friction stud pin!
        # Front 15068 shifted forward & 1 plate down to Z=-30, Y=-104: its stepped tall half (Y=-112) grips 3021 front outer studs flush,
        # while its curved nose drops flush to Y=-104 and sweeps 2 full studs (40 LDU) further forward over the tire to Z=-50!
        # 2540 sits ON TOP of 3021 rear outer studs at Y=-120, Z=0 (dead flush with 15068 crest — 2 plates thinner, zero extra parts!),
        # placing bar centerline at (w_mud, -118.0, 20.0); twin 61252 clips at rot_x(-42) grip bar & seat flipped rear 15068 flush around tire arc!
        ksub.add("3021", Color.GREEN, pos=(sx * 40, -112, -10), rot=IDENTITY, comment="Front mudguard top base 2x3")
        ksub.add("15068", Color.GREEN, pos=(w_mud, -104, -30), rot=IDENTITY, comment="Slim curved Green front mudguard crown")
        ksub.add("2540", Color.GREEN, pos=(w_mud, -120, 0), rot=rot_y(180), comment="Front mudguard rear hinge bar")
        for xm in (40.0, 60.0):
            ksub.add("61252", Color.GREEN, pos=(sx * xm, -106.104, 36.201), rot=rot_x(-42), comment="Front mudguard rear hinge clip")
        ksub.add(
            "15068",
            Color.GREEN,
            pos=(w_mud, -93.467, 38.280),
            rot=mat_mul(rot_x(-42), rot_y(180)),
            comment="Slim curved Green front mudguard rear lip",
        )

    # High-Clearance Single-Piece Rigid Rear Tie-Rod ("Spurstange", 13L DBG beam 41239 tucked cleanly above Z=-380 front axle!)
    tie_sub = proj.submodel("steering_tierod", "Rigid 13L High-Clearance Rear Steering Tie-Rod (Spurstange)")
    subs["steering_tierod"] = tie_sub
    tie_sub.add("41239", Color.DARK_BLUISH_GRAY, pos=(0, -21, 0), rot=BEAM_X_HOLES_Y, comment="Rigid 13L steering tie-rod")
    for sx in (-1, 1):
        # 3749 Tan frictionless axle-pin: pin half (+Y: -31..-11) snaps into 41239 tie-rod; axle half (-Y: -31..-51) grips 6632 steering arm!
        tie_sub.add("3749", Color.TAN, pos=(sx * S.X_KINGPIN, -31, 0), rot=rot_z(-90), comment="Tie-rod kingpin frictionless axle-pin")

    # EXPOSED LEFT-SIDE AXLE-LOCKED STEERING PITMAN ARM ("Lenkhebel") — flush 32123b collar locks 5L output axle against X=-50 rail (ZERO gear un-mesh!)
    pitman = proj.submodel("steering_pitman", "Axle-Locked Left-Side Steering Pitman Arm (Lenkhebel)")
    subs["steering_pitman"] = pitman
    # Note: pitman submodel origin sits at X=-62 -> rail 32278 outer face is local X=+12, inner face X=+32;
    # 32123b half-bush at local X=+7 (+2..+12) seats flush between rail (+12) & 6632 Pitman arm (-3..+2 shifted to -3)!
    pitman.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(32, 0, 0), rot=AXLE_X, comment="Steering box output 5L axle")
    pitman.add("32270", Color.BLACK, pos=(46, 0, 0), rot=GEAR_X, comment="Steering box output 12T bevel")
    pitman.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(7, 0, 0), rot=GEAR_X, comment="Steering output axle rail retainer half-bush")
    pitman.add("6632", Color.GREEN, pos=(-3, 0, 0), rot=mat_mul(rot_x(-90), rot_z(90)), comment="Axle-locked Green Pitman arm 3L")
    pitman.add("2736", Color.LIGHT_BLUISH_GRAY, pos=(-5, 40, 0), rot=IDENTITY, comment="Pitman lower towball joint")

    # EXPOSED LEFT-SIDE GREEN TOWBALL STEERING DRAG-LINK ("Lenkstange", exact 260-LDU ball-to-ball span!)
    # BOTH 31794 sockets have their OPEN +Y mouth aligned at 0.0 deg to their mating 2736 towball:
    #   - Rear 31794: open +Y mouth faces +X (inward to horizontal Pitman towball), vertical Y pin holes at Z=-20..-80
    #   - Front 31794: open +Y mouth faces -Y (upward to vertical front steering horn towball), horizontal X pin holes at Z=-180..-240
    # Joined rigidly by a compact rear 90-deg Technic transition (2x 15100 + 5L 32316 + 2x 2L 60483) into the main 9L Green 40490 at Y=-114!
    draglink = proj.submodel("steering_draglink", "Exposed Left-Side Green Towball Steering Drag-Link (Lenkstange)")
    subs["steering_draglink"] = draglink
    # Rear 31794 (open +Y mouth -> +X, vertical Y pin holes; det = +1)
    ROT_31794_MOUTH_PX = ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0))
    # 15100 with integral pin UP (-Y into rear 31794) and perpendicular pin-hole along X (det = +1)
    PIN15100_NY_HX = ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    # 60483 vertical 2L bridge: axle hole at (0,0,z) along X, pin hole at (0,+20,z) along X (det = +1)
    BEAM60483_Y_HOLES_X = ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))

    # 0..5: Rear 31794 + 90-deg perpendicular lower 7L transition beam (Z=-60..-180, Y=+20 = world Y=-94 -> 31 LDU clear under Z=-260 rail splice!)
    draglink.add("31794", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -80), rot=ROT_31794_MOUTH_PX, comment="Rear drag-link towball socket arm 5L (mouth +X)")
    for z_r in (-60, -80):
        draglink.add("15100", Color.BLACK, pos=(0, 20, z_r), rot=PIN15100_NY_HX, comment="Rear drag-link 90-deg perpendicular coupler")
        draglink.add("2780", Color.BLACK, pos=(10, 20, z_r), rot=AXLE_X, comment="Rear transition coupler lock pin")
    draglink.add("32524", Color.GREEN, pos=(20, 20, -120), rot=BEAM_Z_HOLES_X, comment="Rear drag-link lower 7L transition beam")
    # 6..15: Twin 2L vertical bridge plates (ahead of Z=-260 splice) + upper 5L Green beam (at Y=0 = world Y=-114, clear above Z=-360 tie-rod!) + Front 31794 (mouth UP!)
    for z_b in (-140, -160):
        draglink.add("60483", Color.GREEN, pos=(0, 0, z_b), rot=BEAM60483_Y_HOLES_X, comment="Drag-link 2L vertical transition plate")
        draglink.add("2780", Color.BLACK, pos=(10, 20, z_b), rot=AXLE_X, comment="Transition plate lower lock pin")
        draglink.add("43093", Color.BLUE, pos=(10, 0, z_b), rot=rot_y(180), comment="Transition plate upper axle-pin")
    draglink.add("32316", Color.GREEN, pos=(20, 0, -180), rot=BEAM_Z_HOLES_X, comment="Exposed Green drag-link upper 5L beam")
    draglink.add("31794", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -180), rot=rot_z(180), comment="Front drag-link towball socket arm 5L (mouth UP)")
    for z_f in (-180, -200, -220):
        draglink.add("2780", Color.BLACK, pos=(10, 0, z_f), rot=AXLE_X, comment="Front drag-link socket-to-beam lock pin")

    # Vertical Steering Box Input Bevel + Coaxial Lower U-Joint Yoke (pivoted at (0, -218, -140), supported by 3709 bearing at Y=-188!)
    steer_input = proj.submodel("steering_box_input", "Vertical Steering Gearbox Input Bevel & Lower U-Joint Yoke")
    subs["steering_box_input"] = steer_input
    steer_input.add("32062", Color.BLACK, pos=(0, 39, 0), rot=AXLE_Y, comment="Steering bevel vertical 2L axle")
    steer_input.add("32270", Color.BLACK, pos=(0, 53, 0), rot=GEAR_Y, comment="Steering box vertical 12T input bevel")
    steer_input.add(
        "62520",
        Color.LIGHT_BLUISH_GRAY,
        pos=(0, 0, 0),
        rot=mat_mul(GEAR_Y, ((0, -1, 0), (-1, 0, 0), (0, 0, -1))),
        comment="Steering U-joint 3L lower yoke (vertical coaxial)",
    )

    # Center U-Joint Cross Spider (62519, bisecting vertical input shaft and slanted steering column!)
    steer_uj_spider = proj.submodel("steering_uj_spider", "Steering Universal Joint Center Cross Spider")
    subs["steering_uj_spider"] = steer_uj_spider
    steer_uj_spider.add("62519", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Y, comment="Steering U-joint 3L center spider")

    # Slanted Tall Vintage Steering Column & 3-Spoke Steering Wheel (twin flush 32123b collars sandwich 87082 dashboard bearing -> ~1 LDU play!)
    steer_col = proj.submodel("steering_column", "Tall Classic Steering Column & 3-Spoke Wheel")
    subs["steering_column"] = steer_col
    steer_col.add("62520", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Y, comment="Steering U-joint 3L upper yoke (column coaxial)")
    steer_col.add("3707", Color.BLACK, pos=(0, -94, 0), rot=AXLE_Y, comment="Tall steering column 8L axle")
    steer_col.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, -44, 0), rot=GEAR_Y, comment="Steering column lower bearing collar half-bush")
    steer_col.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, -75, 0), rot=GEAR_Y, comment="Steering column upper bearing collar half-bush")
    steer_col.add("62462", Color.BLACK, pos=(0, -100, 0), rot=AXLE_Y, comment="Steering column tube sleeve")
    steer_col.add("3713", Color.BLACK, pos=(0, -130, 0), rot=GEAR_Y, comment="Steering column upper sleeve bush")
    steer_col.add("2819", Color.BLACK, pos=(0, -176, 0), comment="Classic 3-spoke steering wheel")

    # =========================================================================
    # 6. WORKING LEVER-OPERATED WORM-GEAR REAR 3-POINT HITCH (TRUE PARALLEL 4-BAR!)
    # =========================================================================
    hitch_worm = proj.submodel("hitch_worm_lever", "Self-Locking Worm Gear & Rear Hitch Handwheel")
    subs["hitch_worm_lever"] = hitch_worm
    # 5L LBG shaft (32073: Z=-50..+50) retained in front by 32123b half-bush (-35) and in rear by yellow handwheel (+42)!
    hitch_worm.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=AXLE_Z, comment="Worm gear 5L shaft")
    hitch_worm.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -35), rot=GEAR_Z, comment="Worm shaft front retainer half-bush")
    hitch_worm.add("27938", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="1L self-locking worm gear")
    # Classic Yellow 4-spoke handwheel knob at local Z=+42 (world Z=112..132 -> 4 LDU clear of bearing & 13+ LDU clear above raised top link!)
    hitch_worm.add("32072", Color.YELLOW, pos=(0, 0, 42), rot=GEAR_Z, comment="Yellow hitch lift worm handwheel")

    rockshaft = proj.submodel("hitch_rockshaft", "3-Point Hitch Rockshaft & Lift Arms")
    subs["hitch_rockshaft"] = rockshaft
    # 8L Black rockshaft (3707: X=-80..+80) tightly sandwiched by flush inner/outer 32123b half-bushes -> 0 LDU side-to-side play!
    rockshaft.add("3707", Color.BLACK, pos=(0, 0, 0), rot=AXLE_X, comment="Rockshaft 8L axle")
    rockshaft.add("3648b", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_X, comment="Rockshaft 24T driven gear")
    for sx in (-1, 1):
        rockshaft.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 55, 0, 0), rot=GEAR_X, comment="Rockshaft tower spacer half-bush")
        rockshaft.add("6632", Color.GREEN, pos=(sx * 65, 0, 0), rot=rot_z(90), comment="Axle-locked Green upper rockshaft lift arm 3L")
        rockshaft.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 75, 0, 0), rot=GEAR_X, comment="Rockshaft outer retainer half-bush")
        # 3749 Tan frictionless axle-pin: axle half grips 6632 (X=sx*50..sx*70), pin half snaps into 32316 vertical lift rod (X=sx*70..sx*90)!
        rockshaft.add("3749", Color.TAN, pos=(sx * 70, 0, 40), rot=rot_y(180) if sx > 0 else IDENTITY, comment="Upper lift rod frictionless axle-pin")

    lower_arms = proj.submodel("hitch_lower_arms", "3-Point Hitch Lower Draft Arms")
    subs["hitch_lower_arms"] = lower_arms
    # 8L Black lower pivot axle (3707: X=-80..+80) retained on BOTH sides by 32123b half-bushes outside the draft arms!
    lower_arms.add("3707", Color.BLACK, pos=(0, 0, 0), rot=AXLE_X, comment="Lower hitch pivot 8L axle")
    for sx in (-1, 1):
        lower_arms.add("32524", Color.DARK_BLUISH_GRAY, pos=(sx * 60, 0, 60), rot=BEAM_Z_HOLES_X, comment="Lower 3-point draft arm 7L")
        lower_arms.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 75, 0, 0), rot=GEAR_X, comment="Lower hitch axle outer retainer half-bush")
        lower_arms.add("3673", Color.LIGHT_BLUISH_GRAY, pos=(sx * 70, 0, 40), rot=AXLE_X, comment="Lower lift rod pivot pin")

    # Dedicated True Parallel 4-Bar Vertical Lift Rods (at X = ±80 -> 2 LDU clear outboard of X=±60 arms, NEVER detaches!)
    lift_rods = proj.submodel("hitch_lift_rods", "3-Point Hitch Parallel Vertical Lift Rods")
    subs["hitch_lift_rods"] = lift_rods
    for sx in (-1, 1):
        lift_rods.add("32316", Color.LIGHT_BLUISH_GRAY, pos=(sx * 80, -40, 40), rot=BEAM_Y_HOLES_X, comment="Vertical parallel lift rod 5L")

    top_link = proj.submodel("hitch_top_link", "3-Point Hitch Top Link")
    subs["hitch_top_link"] = top_link
    # High Category-1 5L LBG top link pivoted on 4L Black axle (3705: X=-40..+40) + twin 32123b retainer half-bushes!
    top_link.add("32316", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 40), rot=BEAM_Z_HOLES_X, comment="3-point hitch top link 5L")
    top_link.add("3705", Color.BLACK, pos=(0, 0, 0), rot=AXLE_X, comment="Top link rear ear 4L pivot axle")
    for sx in (-1, 1):
        top_link.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 35, 0, 0), rot=GEAR_X, comment="Top link pivot retainer half-bush")

    # =========================================================================
    # ASSEMBLE ALL CHASSIS SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    steer_rad = math.radians(steer_deg)
    tierod_dx = 40.0 * math.sin(steer_rad)
    tierod_dz = -40.0 * (1.0 - math.cos(steer_rad))
    drag_dz = -S.PITMAN_ARM_LEN * math.sin(steer_rad)
    drag_dy = -S.PITMAN_ARM_LEN * (1.0 - math.cos(steer_rad))
    front_ball_x = -S.X_KINGPIN + 40.0 * math.cos(steer_rad)
    drag_yaw_deg = math.degrees(math.atan2(S.X_DRAGLINK_REAR - front_ball_x, 260.0))
    drag_pitch_deg = math.degrees(math.atan2(-drag_dy, 260.0))

    hitch_rad = math.radians(hitch_deg)
    lift_dy = -40.0 * math.sin(hitch_rad)
    lift_dz = -40.0 * (1.0 - math.cos(hitch_rad))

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
    for idx, (zcyl, phase) in enumerate(((S.Z_CYL_1, 90.0), (S.Z_CYL_2, -90.0)), start=1):
        theta = math.radians(phase + crank_deg)
        px = -10.0 * math.cos(theta)
        py = -10.0 * math.sin(theta)
        wrist_y = py - math.sqrt(max(1600.0 - px * px, 1.0))
        proj.main.add_submodel(subs[f"engine_conrod_{idx}"], pos=(px, S.Y_CRANK + py, zcyl), comment=f"Connecting rod {idx}")
        proj.main.add_submodel(subs[f"engine_piston_{idx}"], pos=(0, S.Y_CRANK + wrist_y, zcyl), comment=f"Piston {idx}")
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
    proj.main.add_submodel(tie_sub, pos=(tierod_dx, S.Y_FRONT_AXLE, S.Z_STEER_TIEROD + tierod_dz), comment="Rear tie-rod")
    proj.main.add_submodel(
        pitman,
        pos=(S.X_PITMAN, S.Y_PITMAN, S.Z_PITMAN),
        rot=rot_x(-steer_deg),
        comment="Axle-locked exposed left-side Green Pitman arm",
    )
    proj.main.add_submodel(
        draglink,
        pos=(S.X_DRAGLINK_REAR, S.Y_DRAGLINK + drag_dy, S.Z_PITMAN + drag_dz),
        rot=mat_mul(rot_y(drag_yaw_deg), rot_x(drag_pitch_deg)),
        comment="Exposed left-side Green towball steering drag-link",
    )
    proj.main.add_submodel(
        steer_input,
        pos=(0, S.Y_STEER_BOX, S.Z_STEER_BOX),
        rot=rot_y(steer_deg * 4.0),
        comment="Vertical steering gearbox input bevel & lower U-joint yoke",
    )
    proj.main.add_submodel(
        steer_uj_spider,
        pos=(0, S.Y_STEER_BOX, S.Z_STEER_BOX),
        rot=mat_mul(rot_x(-S.STEER_COL_PITCH_DEG * 0.5), rot_y(steer_deg * 4.0)),
        comment="Steering universal joint center cross spider (bisected)",
    )
    proj.main.add_submodel(
        steer_col,
        pos=(0, S.Y_STEER_BOX, S.Z_STEER_BOX),
        rot=mat_mul(rot_x(-S.STEER_COL_PITCH_DEG), rot_y(steer_deg * 4.0)),
        comment="Tall vintage steering column & 3-spoke wheel",
    )
    proj.main.step()
    proj.main.add_submodel(hitch_worm, pos=(0, S.Y_WORM, S.Z_ROCKSHAFT), comment="Worm gear & lift crank")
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
        lift_rods,
        pos=(0, S.Y_LOWER_PIVOT + lift_dy, S.Z_HITCH_TOWER + lift_dz),
        comment="Hitch parallel vertical lift rods",
    )
    proj.main.add_submodel(
        top_link,
        pos=(0, S.Y_TOP_PIVOT, S.Z_TOP_PIVOT),
        rot=rot_x(hitch_deg),
        comment="Hitch top link",
    )

    return subs
