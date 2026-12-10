"""Authentic v2 Classic 1950s Fendt Dieselross F24 Bodywork (modeled directly on reference photo!):
- Stepped-side hinged rounded Green bonnet: deep vertical radiator nose with crisp WHITE vertical
  grille slats, bright Yellow FENDT nose trim & dipping yellow outline stripe, and a HIGH-CUT open
  engine waist behind the nose showing the exposed engine block & side steering drag-link!
- Left-side Black cylindrical muffler + tall vertical exhaust stack tucked beside the rear of the
  hood & low-mounted classic round bug-eye headlights flanking the exposed engine waist!
- Ultra-airy, lightweight, OPEN rear end:
  * Slim curved 1-plate-thick Green arched rear fenders hugging the upper tire arc (NO chunky inner
    brick walls, NO bulky square rear mudflaps!)
  * See-through tubular Green passenger handrails ("Kotflügel-Bügel") built from skinny 4L Green bars
  * Compact vintage amber/red fender edge marker lights
  * High-perched Medium Nougat sprung bucket pan seat floating on a slender curved stalk in the open!
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from colors import Color
from ldraw_builder import (
    BEAM_Y_HOLES_X,
    BEAM_Z_HOLES_X,
    IDENTITY,
    MPDProject,
    SubModel,
    mat_mul,
    rot_x,
    rot_y,
    rot_z,
)

HOOD_HINGE_POS = (0.0, -280.0, -140.0)


def build_bodywork_submodels(
    proj: MPDProject,
    *,
    hood_open_deg: float = 0.0,
) -> dict[str, SubModel]:
    """Create all v2 lightweight classic Fendt Dieselross bodywork submodels."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. STEPPED-SIDE HINGED ROUNDED GREEN BONNET (pivoted at HOOD_HINGE_POS = (0, -280, -140))
    #    Local Z = 0 (global -140) to local Z = -280 (global -420)
    #    Look at the reference photo's iconic silhouette:
    #      - Rear/Mid hood (Z = 0 .. -180): HIGH-CUT sleek upper bonnet (local Y = -8 .. +64 -> global -288 .. -216!)
    #        with bright Yellow side stripe running neatly along the upper side!
    #      - Deep Radiator Shroud Nose (Z = -180 .. -280): steps sharply DOWN all the way to local Y = +144 (global -136!),
    #        outlined in Yellow, framing a tall crisp WHITE vertical radiator grille!
    # =========================================================================
    hood = proj.submodel("hood_hinged", "Stepped-Side Hinged Green Fendt Dieselross Bonnet")
    subs["hood_hinged"] = hood

    # A) High-Cut Slim Upper Bonnet Sides (Z = 0 .. -180, ONLY 2 bricks tall: local Y = +16 .. +64 -> open engine waist below!)
    for sx in (-1, 1):
        x = sx * 50
        # Top row (local Y = +16 .. +40): 1x8 ([-160..0]) + 1x1 ([-180..-160])
        hood.add("3008", Color.GREEN, pos=(x, 16, -80), rot=rot_y(90), comment="Upper bonnet side top 1x8")
        hood.add("3005", Color.GREEN, pos=(x, 16, -170), comment="Upper bonnet side top step 1x1")
        # Signature bright YELLOW Dieselross side stripe (local Y = +40 .. +48, 1 plate thin — crisp like the photo!)
        hood.add("3460", Color.YELLOW, pos=(x, 40, -80), rot=rot_y(90), comment="Yellow Dieselross hood stripe 1x8")
        hood.add("3024", Color.YELLOW, pos=(x, 40, -170), comment="Yellow stripe step corner")
        # Lower trim green plate right under yellow stripe (local Y = +48 .. +56 -> clean high-cut skirt edge at global Y = -224!)
        hood.add("3460", Color.GREEN, pos=(x, 48, -80), rot=rot_y(90), comment="High-cut hood lower lip 1x8")

    # B) Deep Vertical Front Radiator Shroud (Z = -180 .. -280 -> global Z = -320 .. -420, drops down to local Y = +136!)
    for sx in (-1, 1):
        x = sx * 50
        # Radiator shroud side cheeks (Z = -180 .. -280 = 5 studs: 1x4 at -220 [-260..-180] + 1x1 at -270 [-280..-260])
        # Drops 4 bricks below top: Y = +16, +40, +64, +88, +112 (down to local Y = +136 = global Y = -144, right above front axle!)
        for y_row in (16, 40, 64, 88, 112):
            if y_row == 40:
                # Signature Yellow stripe continuing forward into radiator nose cheek!
                hood.add("3710", Color.YELLOW, pos=(x, 40, -220), rot=rot_y(90), comment="Nose yellow stripe 1x4")
                hood.add("3024", Color.YELLOW, pos=(x, 40, -270), comment="Nose yellow corner")
                hood.add("3710", Color.GREEN, pos=(x, 48, -220), rot=rot_y(90), comment="Nose cheek green filler 1")
                hood.add("3024", Color.GREEN, pos=(x, 48, -270), comment="Nose corner green filler 1")
                hood.add("3710", Color.GREEN, pos=(x, 56, -220), rot=rot_y(90), comment="Nose cheek green filler 2")
                hood.add("3024", Color.GREEN, pos=(x, 56, -270), comment="Nose corner green filler 2")
            else:
                hood.add("3010", Color.GREEN, pos=(x, y_row, -220), rot=rot_y(90), comment="Deep radiator cheek 1x4")
                hood.add("3005", Color.GREEN, pos=(x, y_row, -270), comment="Deep radiator front corner 1x1")
        # Yellow chin outline stripe wrapping the bottom of the deep radiator nose (local Y = +136, just like the photo!)
        hood.add("3710", Color.YELLOW, pos=(x, 136, -220), rot=rot_y(90), comment="Yellow lower radiator chin outline")
        hood.add("3024", Color.YELLOW, pos=(x, 136, -270), comment="Yellow chin corner")

    # C) Structural Top Bridge Plates tying bonnet walls together (local Y = +8, bottom +16 -> clears engine cylinders cleanly!)
    hood.add("3032", Color.GREEN, pos=(0, 8, -40), comment="Bonnet top bridge 4x6 rear")
    hood.add("3032", Color.GREEN, pos=(0, 8, -120), comment="Bonnet top bridge 4x6 mid")
    hood.add("3032", Color.GREEN, pos=(0, 8, -200), comment="Bonnet top bridge 4x6 front")
    hood.add("3795", Color.GREEN, pos=(0, 8, -260), comment="Bonnet top bridge 2x6 nose")

    # D) Smooth Rounded Green Hood Shoulders (15068 2x2 curved slopes along Z = [-240, 0])
    for z_sl in (-20, -60, -100, -140, -180, -220):
        hood.add("15068", Color.GREEN, pos=(-40, 8, z_sl), rot=rot_y(90), comment="Left rounded hood shoulder 2x2")
        hood.add("15068", Color.GREEN, pos=(40, 8, z_sl), rot=rot_y(-90), comment="Right rounded hood shoulder 2x2")

    # E) Smooth Green Bonnet Top Crown Spine (flush with 15068 crests at local Y = -8)
    hood.add("3034", Color.GREEN, pos=(0, 0, -80), rot=rot_y(90), comment="Bonnet spine riser rear 2x8")
    hood.add("3020", Color.GREEN, pos=(0, 0, -200), rot=rot_y(90), comment="Bonnet spine riser front 2x4")
    for zt in (-20, -60, -100, -140, -180):
        hood.add("3068b", Color.GREEN, pos=(0, -8, zt), comment="Bonnet crown smooth tile 2x2")
    hood.add("3022", Color.GREEN, pos=(0, -8, -220), comment="Radiator cap pad 2x2")
    hood.add("3069b", Color.GREEN, pos=(0, -16, -210), comment="Trim behind radiator cap")
    hood.add("6141", Color.LIGHT_BLUISH_GRAY, pos=(0, -16, -230), comment="Chrome radiator filler cap")

    # F) FLUSH Rounded Radiator Forehead + Tall CRISP WHITE Vertical Grille (just like the reference photo!)
    hood.add("15068", Color.GREEN, pos=(-20, 8, -260), rot=IDENTITY, comment="Flush rounded nose forehead L 2x2")
    hood.add("15068", Color.GREEN, pos=(20, 8, -260), rot=IDENTITY, comment="Flush rounded nose forehead R 2x2")
    hood.add("11477", Color.GREEN, pos=(-50, 8, -260), rot=IDENTITY, comment="Flush rounded nose corner L 2x1")
    hood.add("11477", Color.GREEN, pos=(50, 8, -260), rot=IDENTITY, comment="Flush rounded nose corner R 2x1")

    # Deep front nose SNOT backing column (Z = -270, 5 bricks tall from local Y = +16 down to +136!)
    for y_row in (16, 40, 64, 88, 112):
        for xs in (-30, -10, 10, 30):
            hood.add("87087", Color.BLACK, pos=(xs, y_row, -270), rot=IDENTITY, comment="Radiator grille SNOT backing")
    # Yellow lower chin apron right below the tall white grille (local Y = +136, Z = -270)
    hood.add("3710", Color.YELLOW, pos=(0, 136, -270), comment="Yellow lower nose chin bar 1x4")

    # Iconic Yellow "FENDT" nose emblem + TALL CRISP WHITE vertical grille slats (matching the photo!)
    # Exact 120 LDU (6-stud) vertical face from Y = 16 to Y = 136 with ZERO overlap:
    #   Y=16..36  (center 26): Yellow 1x4 FENDT emblem bar (2431)
    #   Y=36..76  (center 56): Upper tall WHITE vertical 1x2 grille slats (2412b x 4)
    #   Y=76..116 (center 96): Lower tall WHITE vertical 1x2 grille slats (2412b x 4)
    #   Y=116..136 (center 126): Green lower nose bezel tile (2431 Green) above Yellow chin!
    TILE_FRONT = rot_x(90)
    M_GRILLE_FRONT = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    hood.add("2431", Color.YELLOW, pos=(0, 26, -288), rot=TILE_FRONT, comment="Yellow FENDT front nose badge 1x4")
    for xg in (-30, -10, 10, 30):
        hood.add("2412b", Color.WHITE, pos=(xg, 56, -288), rot=M_GRILLE_FRONT, comment="Tall White radiator grille upper")
        hood.add("2412b", Color.WHITE, pos=(xg, 96, -288), rot=M_GRILLE_FRONT, comment="Tall White radiator grille lower")
    hood.add("2431", Color.GREEN, pos=(0, 126, -288), rot=TILE_FRONT, comment="Lower green radiator chin panel 1x4")

    # =========================================================================
    # 2. STATIC BODYWORK: OPEN ENGINE WAIST DETAILS, LEFT EXHAUST STACK, HEADLIGHTS,
    #    HIGH-PERCHED PAN SEAT & AIRY CURVED REAR FENDERS WITH TUBULAR HANDRAILS!
    # =========================================================================
    body = proj.submodel("body_static", "Exhaust, Headlights, Open Cockpit, Sprung Seat & Airy Rear Fenders")
    subs["body_static"] = body

    # --- A) Twin Classic Round Bug-Eye Headlights Mounted Proudly Beside Open Engine Waist (just like photo!) ---
    for sx in (-1, 1):
        # Short Black horizontal stalk projecting from engine frame (Z = -300, right behind radiator nose!)
        body.add("3023", Color.BLACK, pos=(sx * 68, -178, -300), comment="Headlight mounting stalk")
        # Round Black teardrop headlight bucket + gleaming Trans-Clear lens at X = ±88, Y = -196, Z = -300
        body.add("4589", Color.BLACK, pos=(sx * 88, -196, -260), rot=rot_x(-90), comment="Headlight tapered rear shell")
        body.add("3941", Color.BLACK, pos=(sx * 88, -196, -308), rot=rot_x(90), comment="Headlight round Black housing")
        body.add("4740", Color.TRANS_CLEAR, pos=(sx * 88, -196, -316), rot=rot_x(90), comment="Trans-Clear bug-eye headlight lens")

    # --- B) Left-Side Black Cylindrical Muffler & Tall Vertical Exhaust Stack (EXACTLY like the reference photo!) ---
    # In the reference photo, the chunky Black cylindrical muffler sits on the LEFT (-X) side just behind the headlight
    # (Z = -230, X = -78), with the tall Black vertical exhaust stack rising cleanly up beside the steering wheel!
    body.add("3023", Color.BLACK, pos=(-60, -178, -230), comment="Left exhaust manifold stub")
    body.add("3941", Color.BLACK, pos=(-78, -202, -230), comment="Black cylindrical muffler lower")
    body.add("3941", Color.BLACK, pos=(-78, -226, -230), comment="Black cylindrical muffler upper")
    for ye in (-250, -274, -298, -322, -346):
        body.add("3062b", Color.BLACK, pos=(-78, ye, -230), comment="Tall Black vertical exhaust pipe")
    body.add("4599b", Color.BLACK, pos=(-78, -370, -230), rot=rot_y(-90), comment="Exhaust curved top spout")

    # --- C) Compact, Open Green Instrument Cowl & Driver Controls (Z = -140..-120 — NO chunky wall box!) ---
    # Just a sleek 1-stud-deep Green cowl neck meeting the rear edge of the bonnet cleanly!
    for sx in (-1, 1):
        for yd in (-208, -232, -256):
            body.add("3004", Color.GREEN, pos=(sx * 40, yd, -130), comment="Slim open dashboard cowl")
        body.add("11477", Color.GREEN, pos=(sx * 40, -264, -130), rot=rot_y(90 if sx < 0 else -90), comment="Dashboard top curve")
    body.add("3023", Color.DARK_BLUISH_GRAY, pos=(0, -268, -130), comment="Slim instrument bridge")
    body.add("6141", Color.WHITE, pos=(-10, -276, -130), comment="Vintage dial gauge")
    body.add("6141", Color.RED, pos=(10, -276, -130), comment="Ignition warning lamp")
    # Classic slender gear shifter & hand throttle in the open cockpit
    body.add("3024", Color.BLACK, pos=(20, -172, -70), comment="Gear lever boot")
    body.add("3957b", Color.BLACK, pos=(20, -180, -70), rot=rot_x(-14), comment="Classic tractor gear shifter")
    body.add("3957b", Color.LIGHT_BLUISH_GRAY, pos=(36, -224, -110), rot=rot_x(-30), comment="Hand throttle lever")

    # --- D) High-Perched Vintage Sprung Bucket Pan Seat (raised +40 LDU to match reference photo!) ---
    # Cushion now sits proudly level with the rear fender tops (Y = -284) and the high curved Medium Nougat
    # backrest with Black top rim rises to Y = -332 right at steering-wheel & handrail height!
    body.add("3004", Color.BLACK, pos=(0, -188, 0), comment="Slender seat spring base")
    body.add("3004", Color.BLACK, pos=(0, -212, 8), comment="Curved leaf-spring stalk lower")
    body.add("3004", Color.BLACK, pos=(0, -236, 16), comment="Curved leaf-spring stalk mid")
    body.add("3004", Color.BLACK, pos=(0, -260, 22), comment="Curved leaf-spring stalk upper")
    body.add("3022", Color.BLACK, pos=(0, -276, 22), comment="Seat mount plate")
    # High, sculpted Medium Nougat vintage bucket pan seat (Y = -284..-332, Z = 0..+56)
    body.add("3020", Color.MEDIUM_NOUGAT, pos=(0, -284, 22), comment="Pan seat cushion base 2x4")
    body.add("3068b", Color.MEDIUM_NOUGAT, pos=(0, -292, 22), comment="Pan seat center cushion")
    body.add("11477", Color.MEDIUM_NOUGAT, pos=(-30, -284, 22), rot=rot_y(90), comment="Pan seat curved left rim")
    body.add("11477", Color.MEDIUM_NOUGAT, pos=(30, -284, 22), rot=rot_y(-90), comment="Pan seat curved right rim")
    # High curved backrest shell in Medium Nougat with crisp Black top rim (matching the reference photo!)
    body.add("3010", Color.MEDIUM_NOUGAT, pos=(0, -308, 48), comment="Pan seat high backrest wall")
    body.add("15068", Color.MEDIUM_NOUGAT, pos=(-20, -308, 48), rot=rot_y(180), comment="Pan seat curved backrest L")
    body.add("15068", Color.MEDIUM_NOUGAT, pos=(20, -308, 48), rot=rot_y(180), comment="Pan seat curved backrest R")
    body.add("2431", Color.BLACK, pos=(0, -332, 48), comment="Black seat top edge trim")

    # --- E) AIRY, SLIM CURVED GREEN REAR FENDERS + SEE-THROUGH TUBULAR GREEN HANDRAILS! ---
    # Look at the reference photo:
    #   - NO chunky inner brick walls blocking the view! Just two slim curved Green L-brackets rising from the rear axle trumpet!
    #   - Slim 1-plate-thick arched shell hugging the TOP 130° of the 107mm tire (R = 134 -> inner arch radius ~ 152 LDU!)
    #   - NO boxy square vertical rear mudflap slabs! The rear curve tapers gracefully down behind the tire and stops open & clean!
    #   - See-through TUBULAR GREEN HANDRAIL HOOP ("Kotflügel-Bügel") perched above each fender made from skinny 30374 4L Green bars!
    for sx in (-1, 1):
        # 1) Minimalist slim mounting stay (single Green 7L Technic beam rising cleanly at X = ±72, Z = 0 -> ZERO overlap!)
        body.add("32524", Color.GREEN, pos=(sx * 72, -214, 0), rot=BEAM_Y_HOLES_X, comment="Slim single Green fender support stay 7L")

        # 2) Gracefully Arched 3-Segment Slim Green Clamshell Shell (6 studs wide X = ±75..±195, centered at X = ±135!)
        # Built as a smooth circular arc of radius R_arc = 152 LDU around the rear axle (Y = -134, Z = 0):
        #   - Center crown segment (angle 0°, Z = [-40..+40], 4x6 plate 3032 at Y = -286 -> 18 LDU crisp mud clearance!)
        #   - Front curved segment (angle +34°, 3x6 slim Green shell curving smoothly down the front shoulder!)
        #   - Rear curved segment (angle -34°, 3x6 slim Green shell curving smoothly down the rear shoulder — OPEN below!)
        r_arc = 154.0
        # Center crown (4 studs along Z [-40..+40], 6 studs wide X [±75..±195])
        body.add("3032", Color.GREEN, pos=(sx * 135, -134 - r_arc, 0), comment="Slim arched fender crown 4x6")
        # Smooth Green tiled top crown + slim rounded edges (leaving open stud holes for tubular handrail posts!)
        body.add("2431", Color.GREEN, pos=(sx * 85, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown inner tile 1x4")
        body.add("2431", Color.GREEN, pos=(sx * 105, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown mid tile 1x4")
        body.add("2431", Color.GREEN, pos=(sx * 125, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown mid-outer tile 1x4")
        body.add("2431", Color.GREEN, pos=(sx * 145, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown outer-mid tile 1x4")
        body.add("3069b", Color.GREEN, pos=(sx * 165, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown inner-rail tile")
        body.add("3069b", Color.GREEN, pos=(sx * 185, -134 - r_arc - 8, 0), rot=rot_y(90), comment="Fender crown outer edge tile")

        # Curved Front & Rear Arched Fender Wings (at ±34° along the circular arc — sleek, thin, airy!)
        for dir_z, ang_deg, label in ((-1, 34.0, "Front"), (1, -34.0, "Rear")):
            rad = math.radians(abs(ang_deg))
            # Center of 4-stud-long curved panel at arc angle 34° from top vertical:
            cy = -134.0 - r_arc * math.cos(rad)
            cz = dir_z * r_arc * math.sin(rad)
            # Subtle outer lip offset along outward normal (-cos(rad) in Y, dir_z*sin(rad) in Z)
            ny = -math.cos(rad)
            nz = dir_z * math.sin(rad)
            body.add("3032", Color.GREEN, pos=(sx * 135, cy, cz), rot=rot_x(ang_deg), comment=f"{label} slim arched fender wing 4x6")
            # Smooth glossy Green 2x2 tiles across the curved wing (3 across x 2 along -> silky metal finish!)
            ty_dir = dir_z * math.sin(rad)  # tangent vector along panel (+Z for rear, -Z for front) -> actually use local offset!
            for tx in (95, 135, 175):
                for s_off in (-20.0, 20.0):
                    # Tangent along local +Z after rot_x(ang_deg): (0, -sin(ang), cos(ang))
                    ar = math.radians(ang_deg)
                    py = cy - s_off * math.sin(ar) + 8.0 * ny
                    pz = cz + s_off * math.cos(ar) + 8.0 * nz
                    body.add("3068b", Color.GREEN, pos=(sx * tx, py, pz), rot=rot_x(ang_deg), comment=f"{label} fender smooth tile")

        # 3) AIRY SEE-THROUGH TUBULAR GREEN PASSENGER HANDRAIL ("Kotflügel-Bügel", matching reference photo!)
        # Built from skinny 4L Green bars (30374, Y[0, 80], radius 4 LDU!) plugged into round open studs (85861 Green)!
        # Front & Rear vertical Green handrail posts along the outer fender top (X = ±175, Z = -30 & +30)
        for zp in (-30, 30):
            body.add("85861", Color.GREEN, pos=(sx * 175, -134 - r_arc - 8, zp), comment="Handrail post base open stud")
            # Vertical 4L bar (shortened visually by sinking 24 LDU or rising 56 LDU cleanly above fender deck!)
            # 30374 spans Y[0, 80] -> placing at Y = -134 - r_arc - 64 puts bar from Y = -352 down to -272 (sits cleanly inside open stud at -296!)
            body.add("30374", Color.GREEN, pos=(sx * 175, -134 - r_arc - 56, zp), comment="Tubular Green handrail vertical post")
            # Clip holding the horizontal top bar cleanly at Y = -344
            body.add("61252", Color.GREEN, pos=(sx * 175, -134 - r_arc - 54, zp), rot=rot_y(90 if sx > 0 else -90), comment="Handrail top corner clip")
        # Horizontal top tubular Green handrail bar spanning front-to-rear (Z = -40 .. +40 -> 30374 rotated along Z!)
        # rot_x(90) maps local Y[0, 80] -> global Z[0, +80] -> place at Z = -40 -> spans [-40, +40]!
        body.add("30374", Color.GREEN, pos=(sx * 175, -134 - r_arc - 50, -40), rot=rot_x(90), comment="Tubular Green top handrail bar 4L")
        # Subtle inner grab bar rail on the back of the passenger bench (transverse bar at Z = +30 from X = ±115 to ±175!)
        body.add("85861", Color.GREEN, pos=(sx * 115, -134 - r_arc - 8, 30), comment="Handrail rear-inner post base")
        body.add("30374", Color.GREEN, pos=(sx * 115, -134 - r_arc - 56, 30), comment="Handrail rear-inner vertical post")
        # Transverse rear handrail bar connecting X = ±115 to ±175 (rot_z(±90) maps Y[0,80] -> ±X!)
        bar_x_start = sx * 105
        body.add("30374", Color.GREEN, pos=(bar_x_start, -134 - r_arc - 50, 30), rot=rot_z(-90 if sx > 0 else 90), comment="Tubular Green rear backrest rail")

        # 4) Compact Vintage Marker & Taillight Bullets right on the slim curved fender edge (just like the orange fender lamp in the photo!)
        # Front amber turn-signal bullet on outer front fender corner (X = ±185, Y = -256, Z = -96)
        body.add("3062b", Color.BLACK, pos=(sx * 185, -248, -90), rot=rot_x(90), comment="Front fender indicator pod")
        body.add("6141", Color.TRANS_ORANGE, pos=(sx * 185, -248, -106), rot=rot_x(90), comment="Front amber fender turn signal")
        # Rear compact vintage round red taillight & amber indicator cleanly clear of the rear curved fender lip!
        body.add("3023", Color.BLACK, pos=(sx * 165, -242, 138), rot=rot_x(-55), comment="Compact rear taillight bracket")
        body.add("6141", Color.TRANS_RED, pos=(sx * 175, -238, 146), rot=rot_x(-55), comment="Compact rear red taillight")
        body.add("6141", Color.TRANS_ORANGE, pos=(sx * 155, -238, 146), rot=rot_x(-55), comment="Compact rear amber signal")

    # =========================================================================
    # ASSEMBLE BODYWORK SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    proj.main.step()
    proj.main.add_submodel(
        hood,
        pos=HOOD_HINGE_POS,
        rot=rot_x(-hood_open_deg),
        comment="Stepped-side hinged Green Fendt Dieselross bonnet",
    )
    proj.main.step()
    proj.main.add_submodel(body, pos=(0, 0, 0), comment="Static bodywork, exhaust, headlights, seat & airy rear fenders")

    return subs
