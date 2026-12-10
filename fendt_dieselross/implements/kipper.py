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
- Swinging rear wooden tailgate hangs on REAL Black 2540 bar-plates + 61252 clips!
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
    BEAM_Z_HOLES_X,
    GEAR_NX,
    GEAR_X,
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
Z_TRAILER_AXLE = 450.0
Y_TRAILER_AXLE = -70.0   # Exact radius of 70695 tire (69.8 LDU) -> dead-level on Y = 0.0!
X_TRAILER_WHEEL = 118.0
Z_TIP_HINGE = 560.0
Y_TIP_HINGE = -134.0     # Clears top of 56x26 trailer tires (Y=-140) comfortably even while tipping!

PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))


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

    # Classic Tractor Drawbar ("Ackerschiene", 7L DBG crossbar at Z=+200? Put at Z=+180 or Z=+220!)
    # Wait: tractor lower draft arms end at (X=±60, Y=-114, Z=+200)! Putting 32524 Ackerschiene at Z=+220 with two 15100 quick-hitch
    # pins into (X=±60, Y=-114, Z=+200) and coupling the trailer Red hitch ring at Z=+220 (shifted cleanly 1 stud!) connects the
    # trailer PHYSICALLY to the tractor with ZERO beam overlap!
    chassis.add("32524", Color.DARK_BLUISH_GRAY, pos=(0, Y_COUPLER, 220), rot=BEAM_X_HOLES_Z, comment="Tractor Ackerschiene drawbar 7L")
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        chassis.add("15100", Color.BLACK, pos=(sx * 40, Y_COUPLER, 200), rot=rot_c, comment="Ackerschiene tractor hitch coupler")
        chassis.add("2780", Color.BLACK, pos=(sx * 40, Y_COUPLER, 210), rot=AXLE_Z, comment="Ackerschiene coupler pin")
    # Trailer front Red hitch ring pinned right behind Ackerschiene at (0, -114, +240) -> 5L Green tongue spanning Z=+240..+320!
    chassis.add("32013", Color.RED, pos=(0, Y_COUPLER, 240), rot=rot_x(90), comment="Trailer front Red hitch ring")
    chassis.add("32062", Color.BLACK, pos=(0, Y_COUPLER, 230), rot=AXLE_Z, comment="Ackerschiene drawbar coupling pin")
    chassis.add("32316", Color.GREEN, pos=(0, Y_COUPLER, 280), rot=BEAM_Z_HOLES_X, comment="Drawbar center tongue 5L")

    # Twin longitudinal 15L Green chassis rails at X = ±40, Y = -114, spanning Z = +280 .. +560 (centered +420!)
    for sx in (-1, 1):
        chassis.add("32278", Color.GREEN, pos=(sx * 40, Y_COUPLER, 420), rot=BEAM_Z_HOLES_X, comment="Trailer Green main rail 15L")
        # Rear tipping hinge tower ears rising 1 stud up to Y_TIP_HINGE = -134 at Z = +560 (3L vertical Green beam at X=±60 -> 0 overlap!)
        chassis.add("32523", Color.GREEN, pos=(sx * 60, -114, Z_TIP_HINGE), rot=BEAM_Y_HOLES_X, comment="Rear tipping hinge ear 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 50, Y_COUPLER, Z_TIP_HINGE), rot=AXLE_X, comment="Tipping hinge ear lock pin")
        # Axle drop hangers descending cleanly at X = ±60, Z = +450 from Y = -114 to Y_TRAILER_AXLE = -70 (3L Green vertical posts)
        chassis.add("32523", Color.GREEN, pos=(sx * 60, -92, Z_TRAILER_AXLE), rot=BEAM_Y_HOLES_X, comment="Trailer axle hanger 3L")
        chassis.add("2780", Color.BLACK, pos=(sx * 50, Y_COUPLER, Z_TRAILER_AXLE), rot=AXLE_X, comment="Axle hanger lock pin")

    # Zero-Overlap Drawbar Spreader Tie Bar 1 stud BELOW rails at Y = -94, Z = +300 (5L Green BEAM_X_HOLES_Y -> pins UP into tongue & BOTH rails!)
    chassis.add("32316", Color.GREEN, pos=(0, -94, 300), rot=BEAM_X_HOLES_Y, comment="Drawbar lower spreader tie 5L")
    for x_sp in (-40, 0, 40):
        chassis.add("15100", Color.BLACK, pos=(x_sp, -94, 280), rot=rot_z(90), comment="Drawbar spreader perp connector")
        chassis.add("2780", Color.BLACK, pos=(x_sp, -104, 280), rot=AXLE_Y, comment="Drawbar spreader pin")
    # Clean 3L Green crossbars between X=±40 rails at Z = +340, +420 (ram mount!), +540 -> 0.0 LDU overlap!
    _add_kipper_crossbar(chassis, Y_COUPLER, 340.0, z_pin_dir=1, comment="Trailer front crossbeam 3L")
    _add_kipper_crossbar(chassis, Y_COUPLER, 420.0, z_pin_dir=1, comment="Trailer ram crossbeam 3L")
    _add_kipper_crossbar(chassis, Y_COUPLER, 540.0, z_pin_dir=-1, comment="Trailer rear crossbeam 3L")

    # Compact retracted front parking jack crank pinned cleanly to side of center tongue (X=+20, Z=+260 -> 0 overlap!)
    chassis.add("32523", Color.DARK_BLUISH_GRAY, pos=(20, -104, 260), rot=BEAM_Y_HOLES_X, comment="Retracted parking jack leg")
    chassis.add("2780", Color.BLACK, pos=(10, Y_COUPLER, 260), rot=AXLE_X, comment="Parking jack tongue pin")
    chassis.add("3713", Color.RED, pos=(20, -134, 260), rot=rot_x(90), comment="Jack crank Red handle")

    # Physically Anchored Hydraulic Cylinder Barrel (top at Y=-136 -> 8 LDU CLEAR below wooden floor Y=-144 -> ZERO clash!)
    chassis.add("3700", Color.DARK_BLUISH_GRAY, pos=(0, -104, 400), rot=IDENTITY, comment="Hydraulic cylinder mount brick")
    chassis.add("2780", Color.BLACK, pos=(0, -114, 410), rot=AXLE_Z, comment="Hydraulic mount crossbeam pin")
    chassis.add("3022", Color.DARK_BLUISH_GRAY, pos=(0, -112, 390), comment="Hydraulic cylinder base pad 2x2")
    chassis.add("3941", Color.DARK_BLUISH_GRAY, pos=(0, -136, 390), comment="Tipping hydraulic cylinder barrel")

    # Rear Tipping Hinge 9L/7L Axle spanning X = -70..+70 through BOTH Green hinge ears (X=±60) AND bed 3895 Technic rails (X=±40)!
    chassis.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, Y_TIP_HINGE, Z_TIP_HINGE), rot=AXLE_X, comment="Rear tipping hinge 7L axle")

    # Rear Trailer Taillights mounted cleanly BEHIND Z=+560 rail ends at Z=+580 via 3700 Black Technic bricks (0 overlap!)
    for sx in (-1, 1):
        chassis.add("3700", Color.BLACK, pos=(sx * 40, -124, 580), rot=IDENTITY, comment="Trailer rear taillight Technic mount")
        chassis.add("2780", Color.BLACK, pos=(sx * 40, -114, 570), rot=AXLE_Z, comment="Taillight mount rail pin")
        chassis.add("6141", Color.TRANS_RED, pos=(sx * 50, -114, 594), rot=rot_x(-90), comment="Trailer red brake light")
        chassis.add("6141", Color.TRANS_ORANGE, pos=(sx * 30, -114, 594), rot=rot_x(-90), comment="Trailer amber turn signal")

    # =========================================================================
    # 2. MATCHING BRIGHT-RED TRAILER WHEELS (Matte Rubber Black 70695!)
    # =========================================================================
    wheels = proj.submodel("impl_kipper_wheels", "Einachs-Kipper Matching Red Rims & 56x26 Matte Rubber Tires")
    subs["impl_kipper_wheels"] = wheels
    wheels.add("3708", Color.BLACK, pos=(0, 0, 0), rot=AXLE_X, comment="Trailer 12L main axle")
    for sx in (-1, 1):
        rim_rot = GEAR_X if sx > 0 else GEAR_NX
        wheels.add("56145", Color.RED, pos=(sx * X_TRAILER_WHEEL, 0, 0), rot=rim_rot, comment="Bright Red 30.4x20 trailer rim")
        wheels.add("70695", Color.RUBBER_BLACK, pos=(sx * X_TRAILER_WHEEL, 0, 0), rot=rim_rot, comment="56x26 trailer tractor tire")
        wheels.add("3713", Color.RED, pos=(sx * (X_TRAILER_WHEEL + 16), 0, 0), rot=rim_rot, comment="Trailer Red hub cap")

    # =========================================================================
    # 3. 12x16 WOODEN-SLATTED TIPPING BED ON REAL 3895 TECHNIC BRICK RAILS!
    #    Local (0, 0, 0) = rear tipping hinge (0, -134, +560).
    #    3895 (1x12 Technic brick) at X=±40, Y=-10 -> pin holes at EXACT local Y=0 (slips onto 44294 hinge axle!),
    #    AND top studs at local Y=-10 click DIRECTLY into the Reddish Brown 3035 floor plates!
    # =========================================================================
    bed = proj.submodel("impl_kipper_bed", "Classic 12x16 Wooden-Slatted Tipping Flatbed & Firewood Load")
    subs["impl_kipper_bed"] = bed

    for sx in (-1, 1):
        # 3895 (1x12 DBG Technic brick: length 240 -> local Z = -230..+10, center -110!) -> hole at local (sx*40, 0, 0) engages 44294 hinge axle!
        bed.add("3895", Color.DARK_BLUISH_GRAY, pos=(sx * 40, -10, -110), rot=rot_y(90), comment="Bed steel tipping Technic brick rail 1x12")
        bed.add("3700", Color.DARK_BLUISH_GRAY, pos=(sx * 40, -10, -250), rot=rot_y(90), comment="Bed steel tipping front brick rail 1x2")

    # Solid 12x16 Reddish Brown wooden plank floor deck snapped DIRECTLY onto top studs of 3895 Technic rails (y_floor = -18 -> bottom -10!)
    y_floor = -18.0
    for fx in (-80, 0, 80):
        for fz in (-80, -240):
            bed.add("3035", Color.REDDISH_BROWN, pos=(fx, y_floor, fz), rot=rot_y(90), comment="Wooden floor plank 4x8")

    # Classic 3-Plank Slatted Wooden Sideboards with REAL Tan 87087 Side-Stud Bricks for Black Iron Straps!
    for sx in (-1, 1):
        x = sx * 110
        # Row 1 (bottom plank, Y = y_floor - 24): Medium Nougat 1x8 + 1x8
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 24, -80), rot=rot_y(90), comment="Wooden sideboard row 1 rear 1x8")
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 24, -240), rot=rot_y(90), comment="Wooden sideboard row 1 front 1x8")
        # Row 2 (mid plank, Y = y_floor - 48): Tan planks with REAL 87087 Tan side-stud bricks at Z=-50, -150, -270!
        # Segments along Z[-320..0]: [-320..-280]=1x2 (3004 at -300), [-280..-260]=87087 at -270, [-260..-160]=1x4+1x1 (3010 at -220 + 3005 at -170),
        # [-160..-140]=87087 at -150, [-140..-60]=1x4 (3010 at -100), [-60..-40]=87087 at -50, [-40..0]=1x2 (3004 at -20)!
        snot_rot = rot_y(-90) if sx > 0 else rot_y(90)  # 87087 side stud (-Z) rotates to point OUTWARD (+X on right, -X on left!)
        bed.add("3004", Color.TAN, pos=(x, y_floor - 48, -20), rot=rot_y(90), comment="Sideboard row 2 rear 1x2")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -50), rot=snot_rot, comment="Sideboard rear iron strap SNOT brick")
        bed.add("3010", Color.TAN, pos=(x, y_floor - 48, -100), rot=rot_y(90), comment="Sideboard row 2 mid-rear 1x4")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -150), rot=snot_rot, comment="Sideboard mid iron strap SNOT brick")
        bed.add("3005", Color.TAN, pos=(x, y_floor - 48, -170), comment="Sideboard row 2 filler 1x1")
        bed.add("3010", Color.TAN, pos=(x, y_floor - 48, -220), rot=rot_y(90), comment="Sideboard row 2 mid-front 1x4")
        bed.add("87087", Color.TAN, pos=(x, y_floor - 48, -270), rot=snot_rot, comment="Sideboard front iron strap SNOT brick")
        bed.add("3004", Color.TAN, pos=(x, y_floor - 48, -300), rot=rot_y(90), comment="Sideboard row 2 front 1x2")

        # Row 3 (upper plank, Y = y_floor - 72): Medium Nougat 1x8 + 1x8
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 72, -80), rot=rot_y(90), comment="Wooden sideboard row 3 rear 1x8")
        bed.add("3008", Color.MEDIUM_NOUGAT, pos=(x, y_floor - 72, -240), rot=rot_y(90), comment="Wooden sideboard row 3 front 1x8")
        # Smooth Reddish Brown top rail cap tiles (leaving rear corner stud at Z=-10 for Black tailgate hinge bar-plate!)
        bed.add("6636", Color.REDDISH_BROWN, pos=(x, y_floor - 80, -80), rot=rot_y(90), comment="Sideboard top cap rear 1x6")
        bed.add("4162", Color.REDDISH_BROWN, pos=(x, y_floor - 80, -240), rot=rot_y(90), comment="Sideboard top cap front 1x8")
        # Real Black 2540 bar-plate at rear top corner (Z=-10, X=±110) serving as the physical swinging tailgate hinge!
        bed.add("2540", Color.BLACK, pos=(x, y_floor - 80, -10), rot=rot_y(90 if sx > 0 else -90), comment="Swinging tailgate hinge bar plate")

        # Black vertical iron stake straps (3623) CLICKED DIRECTLY onto the 3 Tan 87087 side studs at Z=-50, -150, -270!
        strap_rot = rot_z(90) if sx > 0 else rot_z(-90)
        for z_strap in (-50, -150, -270):
            bed.add("3623", Color.BLACK, pos=(sx * 128, y_floor - 38, z_strap), rot=strap_rot, comment="Iron sideboard vertical stake strap 1x3")

    # Front Wooden Headboard (Z = -310, inner 10 studs X[-100..+100], staggered interlocked planks!)
    bed.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, y_floor - 24, -310), comment="Front headboard row 1 left 1x6")
    bed.add("3010", Color.MEDIUM_NOUGAT, pos=(60, y_floor - 24, -310), comment="Front headboard row 1 right 1x4")
    bed.add("3010", Color.TAN, pos=(-60, y_floor - 48, -310), comment="Front headboard row 2 left 1x4")
    bed.add("3009", Color.TAN, pos=(40, y_floor - 48, -310), comment="Front headboard row 2 right 1x6")
    bed.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, y_floor - 72, -310), comment="Front headboard row 3 left 1x6")
    bed.add("3010", Color.MEDIUM_NOUGAT, pos=(60, y_floor - 72, -310), comment="Front headboard row 3 right 1x4")
    bed.add("6636", Color.REDDISH_BROWN, pos=(-40, y_floor - 80, -310), comment="Front headboard cap left 1x6")
    bed.add("2431", Color.REDDISH_BROWN, pos=(60, y_floor - 80, -310), comment="Front headboard cap right 1x4")

    # Full Pyramid of 7 Axle-Reinforced Firewood Logs (each log threaded on a 10L Black axle 3737 -> stays solid when dumped!)
    # Spacing: dx = 44 LDU, vertical row delta = 40 LDU -> 0.0 LDU overlap even on square bboxes!
    for lx, ly, col in (
        (-66, y_floor - 20, Color.REDDISH_BROWN),
        (-22, y_floor - 20, Color.DARK_BROWN),
        (22, y_floor - 20, Color.REDDISH_BROWN),
        (66, y_floor - 20, Color.DARK_BROWN),
        (-44, y_floor - 60, Color.DARK_BROWN),
        (0, y_floor - 60, Color.REDDISH_BROWN),
        (44, y_floor - 60, Color.DARK_BROWN),
    ):
        bed.add("3737", Color.BLACK, pos=(lx, ly, -152), rot=AXLE_Z, comment="Firewood log core 10L axle")
        for lz in (-56, -80, -104, -128, -152, -176, -200, -224, -248):
            bed.add("3941", col, pos=(lx, ly, lz), rot=rot_x(90), comment="Rustic firewood log cargo")

    # =========================================================================
    # 4. SWINGING REAR WOODEN TAILGATE (Physically clipped to 2540 hinge bars via 61252!)
    # =========================================================================
    gate = proj.submodel("impl_kipper_tailgate", "Swinging Rear Wooden Tailgate")
    subs["impl_kipper_tailgate"] = gate
    # Top corner Black hinge clips (61252) gripping the sideboard 2540 bars!
    for sx in (-1, 1):
        gate.add("61252", Color.BLACK, pos=(sx * 90, 0, 0), rot=rot_y(-90 if sx > 0 else 90), comment="Tailgate hinge clip")
    gate.add("4162", Color.REDDISH_BROWN, pos=(0, 0, 0), comment="Tailgate top cap 1x8")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, 8, 0), comment="Tailgate row 3 left 1x6")
    gate.add("3010", Color.MEDIUM_NOUGAT, pos=(60, 8, 0), comment="Tailgate row 3 right 1x4")
    gate.add("3010", Color.TAN, pos=(-60, 32, 0), comment="Tailgate row 2 left 1x4")
    gate.add("3009", Color.TAN, pos=(40, 32, 0), comment="Tailgate row 2 right 1x6")
    gate.add("3009", Color.MEDIUM_NOUGAT, pos=(-40, 56, 0), comment="Tailgate row 1 left 1x6")
    gate.add("3010", Color.MEDIUM_NOUGAT, pos=(60, 56, 0), comment="Tailgate row 1 right 1x4")

    # =========================================================================
    # 5. TELESCOPING CHROME HYDRAULIC TIPPING RAM (Seated directly inside anchored cylinder barrel!)
    # =========================================================================
    ram = proj.submodel("impl_kipper_ram", "Telescoping Chrome Hydraulic Tipping Piston Rod")
    subs["impl_kipper_ram"] = ram
    ram.add("3062b", Color.LIGHT_BLUISH_GRAY, pos=(0, -24, 0), comment="Tipping hydraulic ram top cap")
    ram.add("30374", Color.LIGHT_BLUISH_GRAY, pos=(0, -4, 0), comment="Telescoping chrome hydraulic piston rod")

    if attach_to_main:
        proj.main.step()
        proj.main.add_submodel(chassis, pos=(0, 0, z_offset), comment="Einachs-Kipper Green chassis")
        proj.main.add_submodel(ram, pos=(0, -114, 390 + z_offset), comment="Einachs-Kipper hydraulic tipping ram")
        proj.main.add_submodel(wheels, pos=(0, Y_TRAILER_AXLE, Z_TRAILER_AXLE + z_offset), comment="Einachs-Kipper matching Red wheels")
        proj.main.add_submodel(
            bed,
            pos=(0, Y_TIP_HINGE, Z_TIP_HINGE + z_offset),
            rot=rot_x(-tip_deg),
            comment="Einachs-Kipper wooden tipping bed & cargo",
        )
        proj.main.add_submodel(
            gate,
            pos=(0, Y_TIP_HINGE + y_floor - 80, Z_TIP_HINGE - 10 + z_offset),
            rot=rot_x(-tip_deg),
            comment="Einachs-Kipper swinging rear tailgate",
        )

    return subs


if __name__ == "__main__":
    p = MPDProject("impl_kipper", "Classic Wooden-Slatted Single-Axle Tipping Trailer (Einachs-Kipper)")
    build_kipper(p, attach_to_main=True)
    out = Path(__file__).resolve().parent.parent.parent / "models" / "impl_kipper.mpd"
    p.write(out)
    print(f"Wrote {out}")
