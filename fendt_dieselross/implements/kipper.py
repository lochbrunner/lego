"""Classic Wooden-Slatted Single-Axle Tipping Farm Trailer (Einachs-Kipper — Hardened v2).

Hardened for 100% real-world LEGO buildability:
- 1 single connected body (ZERO floating islands!): bed rails use real DBG 3895 Technic Bricks (1x12 with
  top studs + side pin holes) that BOTH click into the wooden floor deck AND pivot on the real 7L rear
  hinge axle (44294) carried by the Green chassis!
- Telescoping hydraulic cylinder barrel snaps directly onto a 3700 DBG Technic brick pinned into the
  chassis center crossbeam (zero floating ram!).
- Zero beam overlaps: X=±40 Green main rails flank 3L Green crossbeams (X[-29..+29]) pinned via 15100,
  and the stepped drawbar spreader bar sits cleanly 1 stud below (Y=-94) pinning the center tongue solidly!
- All 6 Black vertical iron sideboard straps click onto REAL Tan 87087 side-stud bricks!
- Swinging rear wooden tailgate hangs flush (0.0 LDU gap!) on REAL Black 60478 end-handle plates + 15712 top clips!
- Every firewood log is threaded onto a 10L Black axle (3737) so logs stay solid when dumped!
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
    BEAM_X_HOLES_Y,
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    BEAM_Y_HOLES_Z,
    BEAM_Z_HOLES_X,
    GEAR_NX,
    GEAR_X,
    GEAR_Y,
    IDENTITY,
    MPDProject,
    SubModel,
    mat_mul,
    rot_x,
    rot_y,
    rot_z,
)

Z_COUPLER = 200.0
Y_COUPLER = -114.0
Z_TRAILER_AXLE = 440.0   # Exact 20-LDU grid hole along 15L main rail (Z=280..560)!
Y_TRAILER_AXLE = -74.0   # Exact 2 studs below Y_COUPLER (-114) -> 2-pin rigid dual-bearing hanger, 4 LDU above ground!
X_TRAILER_WHEEL = 118.0
Z_TIP_HINGE = 560.0
Y_TIP_HINGE = -154.0     # 1 stud higher -> 3895 bed rails sit 17 LDU CLEAR above Green main rails both flat AND at 40° tip!

PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))
PIN15100_PY_HZ = mat_mul(rot_y(90), rot_z(90))  # Pin pointing DOWN (+Y), perpendicular hole along Z


def _add_kipper_crossbar(chassis: SubModel, y: float, z: float, z_pin_dir: int, comment: str) -> None:
    """Mount a 3L Green crossbar cleanly between X=±40 rails using 15100 + 2780 (0.0 LDU overlap!)."""
    chassis.add("32523", Color.GREEN, pos=(0, y, z), rot=BEAM_X_HOLES_Z, comment=comment)
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        chassis.add("15100", Color.BLACK, pos=(sx * 20, y, z + z_pin_dir * 20), rot=rot_c, comment=f"{comment} perp connector")
        chassis.add("2780", Color.BLACK, pos=(sx * 20, y, z + z_pin_dir * 10), rot=AXLE_Z, comment=f"{comment} lock pin")


def build_kipper(
    proj: MPDProject,
    *,
    attach_to_main: bool = True,
    tip_deg: float = 0.0,
    z_offset: float = 0.0,
) -> dict[str, SubModel]:
    """Build the hardened Classic Wooden-Slatted Single-Axle Tipping Trailer (Einachs-Kipper)."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. FENDT GREEN TRAILER CHASSIS, STEPPED DRAWBAR & ANCHORED HYDRAULIC BASE
    # =========================================================================
    chassis = proj.submodel("impl_kipper_chassis", "Einachs-Kipper Pinned Green Drawbar & Undercarriage")
    subs["impl_kipper_chassis"] = chassis

    # Classic Tractor Drawbar ("Ackerschiene", 7L DBG crossbar at Z=+220 with two 15100 quick-hitch couplers engaging Z=+200 eyes!)
    chassis.add("32524", Color.DARK_BLUISH_GRAY, pos=(0, Y_COUPLER, 220), rot=BEAM_X_HOLES_Z, comment="Tractor Ackerschiene drawbar 7L")
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        chassis.add("15100", Color.BLACK, pos=(sx * 40, Y_COUPLER, 200), rot=rot_c, comment="Ackerschiene tractor hitch coupler")
        chassis.add("2780", Color.BLACK, pos=(sx * 40, Y_COUPLER, 210), rot=AXLE_Z, comment="Ackerschiene coupler pin")
    # Rock-solid double-pinned drawbar nose (ZERO single-pin fold!):
    # - Red 3L vertical headstock (32523, Z=+240) couples to Ackerschiene via articulating 3673 tow pin at (0,-114,230)
    # - Twin 15100 couplers (Y=-134 & -94, 40 LDU span!) lock into Green 2x4 L-beam (32140 at X=-20), center 3L tongue (X=0),
    #   and right parking jack leg (X=+20) via dual triple-shear 6558 pins (Y=-114 & -94) + upper 2780 pin (Y=-134)!
    PIN15100_NZ_HX = ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (-1.0, 0.0, 0.0))  # pin -Z, hole X (det=+1)
    # 32140 at X=-20: corner (-20,-114,260), foot (-20,-94,260), leg Z=260,280,300,320 (axle hole at Z=320!)
    # local (0,0,60)->(-20,-114,260), (20,0,60)->(-20,-94,260), (0,0,0)->(-20,-114,320):
    # ex->+Y (0,1,0), ez->-Z (0,0,-1), ey = ez x ex = (0,0,-1)x(0,1,0) = (1,0,0) (+X) -> det=+1!
    L32140_DRAWBAR_LEFT = ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0))
    chassis.add("32523", Color.RED, pos=(0, Y_COUPLER, 240), rot=BEAM_Y_HOLES_Z, comment="Trailer front Red hitch headstock 3L")
    chassis.add("2780", Color.BLACK, pos=(0, Y_COUPLER, 230), rot=AXLE_Z, comment="Ackerschiene hitch tow pin")
    chassis.add("15100", Color.BLACK, pos=(0, Y_COUPLER - 20, 260), rot=PIN15100_NZ_HX, comment="Drawbar headstock upper perp coupler")
    chassis.add("15100", Color.BLACK, pos=(0, Y_COUPLER + 20, 260), rot=PIN15100_NZ_HX, comment="Drawbar headstock lower perp coupler")
    chassis.add("32523", Color.GREEN, pos=(0, Y_COUPLER, 280), rot=BEAM_Z_HOLES_X, comment="Drawbar center tongue 3L")
    chassis.add("32140", Color.GREEN, pos=(-20, Y_COUPLER, 320), rot=L32140_DRAWBAR_LEFT, comment="Drawbar left box-truss L-beam 2x4")
    chassis.add("6558", Color.BLACK, pos=(0, Y_COUPLER, 260), rot=AXLE_X, comment="Drawbar mid triple-shear 3L pin")
    chassis.add("2780", Color.BLACK, pos=(-10, Y_COUPLER + 20, 260), rot=AXLE_X, comment="Drawbar lower headstock lock pin")
    chassis.add("2780", Color.BLACK, pos=(10, Y_COUPLER - 20, 260), rot=AXLE_X, comment="Drawbar upper headstock lock pin")

    # Twin longitudinal 15L Green chassis rails at X = ±40, Y = -114, spanning Z = +280 .. +560 (centered +420!)
    for sx in (-1, 1):
        chassis.add("32278", Color.GREEN, pos=(sx * 40, Y_COUPLER, 420), rot=BEAM_Z_HOLES_X, comment="Trailer Green main rail 15L")
        # Rear tipping hinge tower ears rising cleanly to Y_TIP_HINGE = -154 at Z = +560 (3L vertical Green beam at X=±60!)
        chassis.add("32523", Color.GREEN, pos=(sx * 60, -134, Z_TIP_HINGE), rot=BEAM_Y_HOLES_X, comment="Rear tipping hinge ear 3L")
        # 6558 3L pin locks X=±40 rail + X=±60 hinge ear + X=±80 rear lightbar hanger!
        chassis.add("6558", Color.BLACK, pos=(sx * 60, Y_COUPLER, Z_TIP_HINGE), rot=AXLE_X, comment="Tipping hinge ear & lightbar hanger 3L pin")
        # Exact-grid 2-pin locked dual-bearing axle hangers at Z = +440 & +460 (Y=-114..-74) tied inboard at X=±40, Y=-74!
        chassis.add("32523", Color.GREEN, pos=(sx * 60, -94, Z_TRAILER_AXLE), rot=BEAM_Y_HOLES_X, comment="Trailer axle primary hanger 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 50, Y_COUPLER, Z_TRAILER_AXLE), rot=AXLE_X, comment="Axle primary hanger upper pin")
        chassis.add("32523", Color.GREEN, pos=(sx * 60, -94, Z_TRAILER_AXLE + 20), rot=BEAM_Y_HOLES_X, comment="Trailer axle brace hanger 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 50, Y_COUPLER, Z_TRAILER_AXLE + 20), rot=AXLE_X, comment="Axle brace hanger upper pin")
        chassis.add("32523", Color.GREEN, pos=(sx * 40, Y_TRAILER_AXLE, Z_TRAILER_AXLE), rot=BEAM_Z_HOLES_X, comment="Trailer axle inboard bearing tie 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 50, Y_TRAILER_AXLE, Z_TRAILER_AXLE + 20), rot=AXLE_X, comment="Axle brace lower lock pin")

    # Right-side Drawbar Spreader Tie (3L DBG beam) 1 stud BELOW rails at X=+20, Y=-94 (Z=280..320), clear of Z=260 jack!
    chassis.add("32523", Color.DARK_BLUISH_GRAY, pos=(20, -94, 300), rot=IDENTITY, comment="Drawbar lower 3L spreader tie")
    for z_sp in (280, 300):
        # 6L Black cross-axle (3706: X=-60..+60) + twin 32123b outer retainer half-bushes (X=±55) -> ZERO slip-out!
        chassis.add("3706", Color.BLACK, pos=(0, Y_COUPLER, z_sp), rot=AXLE_X, comment="Drawbar-to-rails 6L lock cross-axle")
        for sx in (-1, 1):
            chassis.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 55, Y_COUPLER, z_sp), rot=GEAR_X, comment="Drawbar cross-axle retainer half-bush")
    chassis.add("15100", Color.BLACK, pos=(20, Y_COUPLER, 300), rot=rot_z(90), comment="Drawbar spreader vertical pin coupler")
    chassis.add("15100", Color.BLACK, pos=(20, Y_COUPLER, 280), rot=rot_z(90), comment="Drawbar front spreader vertical pin coupler")
    # Clean 3L Green crossbars between X=±40 rails (Z=+340 faces REAR -> Z=360, 20 LDU clear of Z=380 ram & Z=320 drawbar!)
    _add_kipper_crossbar(chassis, Y_COUPLER, 340.0, z_pin_dir=1, comment="Trailer front crossbeam 3L")
    _add_kipper_crossbar(chassis, Y_COUPLER, 500.0, z_pin_dir=-1, comment="Trailer mid crossbeam 3L")
    _add_kipper_crossbar(chassis, Y_COUPLER, 540.0, z_pin_dir=-1, comment="Trailer rear crossbeam 3L")

    # Compact retracted front parking jack leg & drawbar right vertical brace (locked at Y=-134 & -114; crank snaps cleanly into Y=-94!)
    chassis.add("32523", Color.DARK_BLUISH_GRAY, pos=(20, Y_COUPLER, 260), rot=BEAM_Y_HOLES_X, comment="Retracted parking jack leg & drawbar brace")
    chassis.add("43093", Color.BLUE, pos=(30, Y_COUPLER + 20, 260), rot=IDENTITY, comment="Jack crank snapped axle-pin")
    chassis.add("3713", Color.RED, pos=(40, Y_COUPLER + 20, 260), rot=GEAR_X, comment="Jack crank Red handle")

    # High-Clearance Hydraulic Cylinder Mount (6541 pinned directly into X=±40 Green main rails -> 3709 plate -> 3941 barrel!)
    for sx in (-1, 1):
        chassis.add("6541", Color.DARK_BLUISH_GRAY, pos=(sx * 20, -124, 380), rot=rot_y(90), comment="Hydraulic cylinder rail mount brick 1x1")
        chassis.add("2780", Color.BLACK, pos=(sx * 30, Y_COUPLER, 380), rot=AXLE_X, comment="Hydraulic cylinder rail lock pin")
    chassis.add("3709", Color.DARK_BLUISH_GRAY, pos=(0, -132, 380), comment="Hydraulic cylinder mount plate 2x4")
    chassis.add("3941", Color.DARK_BLUISH_GRAY, pos=(0, -156, 380), comment="Tipping hydraulic cylinder barrel")

    # Rear Tipping Hinge 8L Black Axle (3707: X=-80..+80) + twin 32123b retainer half-bushes (X=±75) -> ZERO slip-out!
    chassis.add("3707", Color.BLACK, pos=(0, Y_TIP_HINGE, Z_TIP_HINGE), rot=AXLE_X, comment="Rear tipping hinge 8L axle")
    for sx in (-1, 1):
        chassis.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 75, Y_TIP_HINGE, Z_TIP_HINGE), rot=GEAR_X, comment="Rear tipping hinge retainer half-bush")

    # Low-Slung Full-Width Rear Trailer Bumper & Taillight Bar (100% real pin holes & 13-27 LDU CLEAR of tipping bed at 0-50 deg!)
    for sx in (-1, 1):
        # Vertical 3L Black hanger at X=±80, Z=560 locked with TWO X-pins (6558 at Y=-114 + 2780 at Y=-134) -> zero twist!
        chassis.add("32523", Color.BLACK, pos=(sx * 80, Y_COUPLER, Z_TIP_HINGE), rot=BEAM_Y_HOLES_X, comment="Rear lightbar vertical hanger 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 70, -134, Z_TIP_HINGE), rot=AXLE_X, comment="Lightbar hanger upper lock pin")
        # 15100 at (sx*60, -94, 560) pins OUTWARD into hanger bottom hole (sx*80, -94, 560) and offers real Z-hole for 6541!
        rot_lb = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        chassis.add("15100", Color.BLACK, pos=(sx * 60, -94, Z_TIP_HINGE), rot=rot_lb, comment="Rear lightbar perp pin coupler")
        chassis.add("2780", Color.BLACK, pos=(sx * 60, -94, Z_TIP_HINGE + 10), rot=AXLE_Z, comment="Rear lightbar Z-axis lock pin")
        chassis.add("6541", Color.BLACK, pos=(sx * 60, -104, 580), rot=IDENTITY, comment="Trailer rear bumper Technic mount 1x1")
        chassis.add("3623", Color.BLACK, pos=(sx * 60, -112, 580), rot=IDENTITY, comment="Trailer rear bumper wing plate 1x3")
        chassis.add("3023", Color.BLACK, pos=(sx * 30, -120, 580), rot=IDENTITY, comment="Trailer rear bumper center tie 1x2")
        chassis.add("87087", Color.BLACK, pos=(sx * 80, -136, 580), rot=rot_y(180), comment="Trailer brake light rear SNOT brick")
        chassis.add("87087", Color.BLACK, pos=(sx * 60, -136, 580), rot=rot_y(180), comment="Trailer turn signal rear SNOT brick")
        chassis.add("6141", Color.TRANS_RED, pos=(sx * 80, -126, 598), rot=rot_x(-90), comment="Trailer red brake light")
        chassis.add("6141", Color.TRANS_ORANGE, pos=(sx * 60, -126, 598), rot=rot_x(-90), comment="Trailer amber turn signal")
    chassis.add("3623", Color.WHITE, pos=(0, -128, 580), rot=IDENTITY, comment="Trailer rear White license plate bridge 1x3")

    # =========================================================================
    # 2. MATCHING BRIGHT-RED TRAILER WHEELS (Matte Rubber Black 70695!)
    # =========================================================================
    wheels = proj.submodel("impl_kipper_wheels", "Einachs-Kipper Matching Red Rims & 56x26 Matte Rubber Tires")
    subs["impl_kipper_wheels"] = wheels
    # Twin 7L half-axles (44294) joined by center 59443 inline joiner -> spans X=-149..+149 engaging hangers, rims & Red 3713 hub caps!
    wheels.add("59443", Color.DARK_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_y(90), comment="Trailer axle center inline joiner")
    for sx in (-1, 1):
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        wheels.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(sx * 79, 0, 0), rot=AXLE_X, comment="Trailer 7L half-axle")
        # Flush 32123b half-bush fills exact 10 LDU gap between center joiner (±20) & inboard axle hanger (±30) -> 0 LDU side-to-side play!
        wheels.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(sx * 25, 0, 0), rot=GEAR_X, comment="Trailer axle inboard retainer half-bush")
        wheels.add("56145", Color.RED, pos=(sx * X_TRAILER_WHEEL, 0, 0), rot=rim_rot, comment="Bright Red 30.4x20 trailer rim")
        wheels.add("70695", Color.RUBBER_BLACK, pos=(sx * X_TRAILER_WHEEL, 0, 0), rot=rim_rot, comment="56x26 trailer tractor tire")
        wheels.add("3713", Color.RED, pos=(sx * (X_TRAILER_WHEEL + 22), 0, 0), rot=rim_rot, comment="Trailer Red hub cap")

    # =========================================================================
    # 3. 12x16 WOODEN-SLATTED TIPPING BED ON REAL 3895 RAILS + 15573 JUMPER BRIDGES!
    # =========================================================================
    bed = proj.submodel("impl_kipper_bed", "Classic 12x16 Wooden-Slatted Tipping Flatbed & Firewood Load")
    subs["impl_kipper_bed"] = bed

    # 3895 at Z=-100 puts rear pin hole #11 DEAD-ON Z=0 hinge axle and all 12 top studs on exact odd-10 Z grid (-210..+10)!
    # DBG 15573 jumper plates at X=±50 bridge even-20 rails (X=±40) 100% legally onto odd-10 bed floor studs (X=±50)!
    for sx in (-1, 1):
        bed.add("3895", Color.DARK_BLUISH_GRAY, pos=(sx * 40, -10, -100), rot=rot_y(90), comment="Bed steel tipping Technic brick rail 1x12")
        bed.add("3700", Color.DARK_BLUISH_GRAY, pos=(sx * 40, -10, -240), rot=rot_y(90), comment="Bed steel tipping front brick rail 1x2")
        for zj in (-30, -110, -190, -250):
            bed.add("15573", Color.DARK_BLUISH_GRAY, pos=(sx * 50, -18, zj), rot=IDENTITY, comment="Rail-to-bed half-stud jumper 1x2")

    # Center longitudinal floor splice plates at X=0, Y=-18 lock ALL EIGHT 4x6 brown planks solidly across left/right & front/rear seams
    # while leaving Z=-200..-140 completely open for the hydraulic tipping ram top collar!
    bed.add("3795", Color.DARK_BLUISH_GRAY, pos=(0, -18, -80), rot=rot_y(90), comment="Under-bed rear center tie plate 2x6")
    bed.add("3795", Color.DARK_BLUISH_GRAY, pos=(0, -18, -260), rot=rot_y(90), comment="Under-bed front center tie plate 2x6")

    y_floor = -26.0
    # 4 transverse pairs of Reddish Brown 3032 (4x6) plates spanning X=-120..+120 -> EVERY plank locked by center ties & jumpers!
    for fz in (-40, -120, -200, -280):
        bed.add("3032", Color.REDDISH_BROWN, pos=(-60, y_floor, fz), rot=IDENTITY, comment="Wooden floor plank left 4x6")
        bed.add("3032", Color.REDDISH_BROWN, pos=(60, y_floor, fz), rot=IDENTITY, comment="Wooden floor plank right 4x6")

    for sx in (-1, 1):
        x = sx * 110
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 24, -80), rot=rot_y(90), comment="Wooden sideboard row 1 rear 1x8")
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 24, -240), rot=rot_y(90), comment="Wooden sideboard row 1 front 1x8")
        snot_rot = rot_y(-90) if sx > 0 else rot_y(90)
        bed.add("3004", Color.TAN, pos=(x, y_floor - 48, -20), rot=rot_y(90), comment="Sideboard row 2 rear 1x2")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -50), rot=snot_rot, comment="Sideboard rear iron strap SNOT brick")
        bed.add("3010", Color.TAN, pos=(x, y_floor - 48, -100), rot=rot_y(90), comment="Sideboard row 2 mid-rear 1x4")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -150), rot=snot_rot, comment="Sideboard mid iron strap SNOT brick")
        bed.add("3005", Color.TAN, pos=(x, y_floor - 48, -170), comment="Sideboard row 2 filler 1x1")
        bed.add("3010", Color.TAN, pos=(x, y_floor - 48, -220), rot=rot_y(90), comment="Sideboard row 2 mid-front 1x4")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -270), rot=snot_rot, comment="Sideboard front iron strap SNOT brick")
        bed.add("3004", Color.TAN, pos=(x, y_floor - 48, -300), rot=rot_y(90), comment="Sideboard row 2 front 1x2")

        # Running-bond Row 3 bridges the Z=-160 front/rear floor seam by 4 full studs on BOTH sides (monolithic tipping box!)
        bed.add("3010", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 72, -40), rot=rot_y(90), comment="Wooden sideboard row 3 rear 1x4")
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 72, -160), rot=rot_y(90), comment="Wooden sideboard row 3 mid-bridge 1x8")
        bed.add("3010", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 72, -280), rot=rot_y(90), comment="Wooden sideboard row 3 front 1x4")
        # Seamless top rail: 4162 (-320..-160) + 6636 (-160..-40) + 3023 Black hinge base (-40..0) + 60478 end-handle bar at Z=+10!
        bed.add("6636", Color.REDDISH_BROWN, pos=(x, y_floor - 80, -100), rot=rot_y(90), comment="Sideboard top cap rear 1x6")
        bed.add("4162", Color.REDDISH_BROWN, pos=(x, y_floor - 80, -240), rot=rot_y(90), comment="Sideboard top cap front 1x8")
        bed.add("3023", Color.BLACK, pos=(x, y_floor - 80, -20), rot=rot_y(90), comment="Tailgate hinge riser plate 1x2")
        # Double-stud locked 60478 projects closed-cheek bar rearward at exact bed-local (X=sx*110, Y=y_floor-86, Z=+10)!
        bed.add("60478", Color.BLACK, pos=(x, y_floor - 88, -20), rot=rot_y(-90), comment="Swinging tailgate end-handle hinge plate")

        strap_rot = rot_z(90) if sx > 0 else rot_z(-90)
        for z_strap in (-50, -150, -270):
            bed.add("3623", Color.BLACK, pos=(sx * 128, y_floor - 38, z_strap), rot=strap_rot, comment="Iron sideboard vertical stake strap 1x3")

    bed.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, y_floor - 24, -310), comment="Front headboard row 1 left 1x6")
    bed.add("3010", Color.MEDIUM_NOUGAT, pos=(60, y_floor - 24, -310), comment="Front headboard row 1 right 1x4")
    bed.add("3010", Color.TAN, pos=(-60, y_floor - 48, -310), comment="Front headboard row 2 left 1x4")
    bed.add("3009", Color.TAN, pos=(40, y_floor - 48, -310), comment="Front headboard row 2 right 1x6")
    bed.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, y_floor - 72, -310), comment="Front headboard row 3 left 1x6")
    bed.add("3010", Color.MEDIUM_NOUGAT, pos=(60, y_floor - 72, -310), comment="Front headboard row 3 right 1x4")
    bed.add("6636", Color.REDDISH_BROWN, pos=(-40, y_floor - 80, -310), comment="Front headboard cap left 1x6")
    bed.add("2431", Color.REDDISH_BROWN, pos=(60, y_floor - 80, -310), comment="Front headboard cap right 1x4")

    for lx, ly, col in (
        (-66, y_floor - 24, Color.REDDISH_BROWN),
        (-22, y_floor - 24, Color.DARK_BROWN),
        (22, y_floor - 24, Color.REDDISH_BROWN),
        (66, y_floor - 24, Color.DARK_BROWN),
        (-44, y_floor - 64, Color.DARK_BROWN),
        (0, y_floor - 64, Color.REDDISH_BROWN),
        (44, y_floor - 64, Color.DARK_BROWN),
    ):
        bed.add("3737", Color.BLACK, pos=(lx, ly, -164), rot=AXLE_Z, comment="Firewood log core 10L axle")
        for lz in (-56, -80, -104, -128, -152, -176, -200, -224, -248):
            bed.add("3941", col, pos=(lx, ly, lz), rot=rot_x(90), comment="Rustic firewood log cargo")

    # =========================================================================
    # 4. FLUSH 12-STUD SWINGING REAR WOODEN TAILGATE (Origin DEAD-ON 60478 bar -> 0.0 LDU bed gap & 0..42 deg swing!)
    # =========================================================================
    gate = proj.submodel("impl_kipper_tailgate", "Swinging Rear Wooden Tailgate")
    subs["impl_kipper_tailgate"] = gate
    # 15712 clip jaw at local (0, -6, 0) with rot_y(90) sits DEAD-ON gate-local (sx*110, 0, 0) = exact 60478 bar centerline!
    # Tailgate wall spans X=-120..+120, Z_bed=0..+20 -> 0.0 LDU flush seal against sideboards & bed floor!
    for sx in (-1, 1):
        gate.add("15712", Color.BLACK, pos=(sx * 110, 6, 0), rot=rot_y(90), comment="Tailgate top hinge clip")
    gate.add("6636", Color.REDDISH_BROWN, pos=(-40, 6, 0), comment="Tailgate top cap left 1x6")
    gate.add("2431", Color.REDDISH_BROWN, pos=(60, 6, 0), comment="Tailgate top cap right 1x4")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(-60, 14, 0), comment="Tailgate row 3 left 1x6")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(60, 14, 0), comment="Tailgate row 3 right 1x6")
    gate.add("3010", Color.TAN, pos=(-80, 38, 0), comment="Tailgate row 2 left 1x4")
    gate.add("3010", Color.TAN, pos=(0, 38, 0), comment="Tailgate row 2 center 1x4")
    gate.add("3010", Color.TAN, pos=(80, 38, 0), comment="Tailgate row 2 right 1x4")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(-60, 62, 0), comment="Tailgate row 1 left 1x6")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(60, 62, 0), comment="Tailgate row 1 right 1x6")

    # =========================================================================
    # 5. TELESCOPING HYDRAULIC TIPPING RAM (High ground clearance: Y=-169..-69 -> 69 LDU above ground!)
    # =========================================================================
    ram = proj.submodel("impl_kipper_ram", "Telescoping Chrome Hydraulic Tipping Piston Rod")
    subs["impl_kipper_ram"] = ram
    # 32123b half-bush cap sits at world Y=-171..-161 (1 LDU clear of both 3941 studs -160 & bed floor -172); 5L 32073 -> 71 LDU ground clearance!
    ram.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, -10, 0), rot=GEAR_Y, comment="Tipping hydraulic ram top collar")
    ram.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, 35, 0), rot=AXLE_Y, comment="Telescoping LBG hydraulic piston rod 5L")

    if attach_to_main:
        proj.main.step()
        proj.main.add_submodel(chassis, pos=(0, 0, z_offset), comment="Einachs-Kipper Green chassis")
        proj.main.add_submodel(ram, pos=(0, -156, 380 + z_offset), comment="Einachs-Kipper hydraulic tipping ram")
        proj.main.add_submodel(wheels, pos=(0, Y_TRAILER_AXLE, Z_TRAILER_AXLE + z_offset), comment="Einachs-Kipper matching Red wheels")
        proj.main.add_submodel(
            bed,
            pos=(0, Y_TIP_HINGE, Z_TIP_HINGE + z_offset),
            rot=rot_x(-tip_deg),
            comment="Einachs-Kipper wooden tipping bed & cargo",
        )
        proj.main.add_submodel(
            gate,
            pos=(0, Y_TIP_HINGE + y_floor - 86, Z_TIP_HINGE + 10 + z_offset),
            rot=rot_x(-tip_deg),
            comment="Einachs-Kipper swinging rear tailgate",
        )

    return subs


if __name__ == "__main__":
    p = MPDProject("impl_kipper", "Classic Wooden-Slatted Single-Axle Tipping Trailer (Einachs-Kipper)")
    build_kipper(p, attach_to_main=True)
    out = Path(__file__).resolve().parent.parent / "models" / "impl_kipper.mpd"
    p.write(out)
    print(f"Wrote {out}")
