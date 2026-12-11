"""Authentic v2.3 Classic 1950s Fendt Dieselross F24 Bodywork — Hardened for 100% Real-World LEGO Buildability!

Upgrades over v2.2 (zero visual compromise, 100% physically snap-together in real plastic):
- Real LEGO Hinge Bricks (3937 Green Base + 3938 Black Top) hinge the stepped Green bonnet to the cowl!
- Exact 20-LDU SNOT spacing on the tall White radiator grille using 87087 + 2-plate spacers + 99780 brackets!
- Headlights & Left Black muffler/exhaust stack pinned cleanly into the X=±40 Green chassis via 3700 Technic bricks!
- Dashboard cowl anchored solidly down onto the X=±40 upper rails via 3700 Green Technic bricks!
- High Medium Nougat bucket seat mounted on a legal stud-grid Black Technic/brick stalk (zero floating island)!
- Arched slim Green rear fenders pinned to X=±80 rear fender stays via 3700 Green Technic bricks, with
  REAL LEGO 2540/61252 bar-clip hinges attaching both angled front & rear wings!
- Tubular Green handrails (Kotflügel-Bügel) joined with real 11090 bar-holders & 85861 open round studs!
- Vintage amber/red fender edge lights mounted directly via real brackets/clips!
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
from . import specs as S

HOOD_HINGE_POS = (0.0, -258.0, -150.0)


def build_bodywork_submodels(
    proj: MPDProject,
    *,
    hood_open_deg: float = 0.0,
) -> dict[str, SubModel]:
    """Create all hardened, 100% physically connected classic Fendt Dieselross bodywork submodels."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. STEPPED-SIDE HINGED ROUNDED GREEN BONNET (pivoted on exact 3937/3938 axis (0, -258, -150))
    #    Deep radiator cheeks (X=±50, world Z=-380..-420) sit 31+ LDU CLEAR ahead of Z=-349 cradle,
    #    15+ LDU ahead of cooling fan, and 20+ LDU clear of slanted steering column when opened 52°!
    # =========================================================================
    hood = proj.submodel("hood_hinged", "Stepped-Side Hinged Green Fendt Dieselross Bonnet")
    subs["hood_hinged"] = hood

    # Real LEGO Hinge Top Plates (3938 Black) centered on exact pivot Y=0, Z=0 -> top studs at local Y=-10, Z=0!
    for sx in (-1, 1):
        hood.add("3938", Color.BLACK, pos=(sx * 40, -10, 0), rot=IDENTITY, comment="Real bonnet hinge top plate")

    # A) High-Cut Slim Upper Bonnet Sides (Z = -170 .. -30, 20 LDU clear ahead of Z=0 3937/3938 hinges & high above engine waist!)
    for sx in (-1, 1):
        x = sx * 50
        hood.add("3009", Color.GREEN, pos=(x, -10, -110), rot=rot_y(90), comment="Upper bonnet side top 1x6")
        hood.add("3005", Color.GREEN, pos=(x, -10, -40), comment="Upper bonnet side rear 1x1")
        hood.add("3666", Color.YELLOW, pos=(x, 14, -110), rot=rot_y(90), comment="Yellow Dieselross hood stripe 1x6")
        hood.add("3024", Color.YELLOW, pos=(x, 14, -40), comment="Yellow Dieselross hood stripe rear 1x1")
        hood.add("3666", Color.GREEN, pos=(x, 22, -110), rot=rot_y(90), comment="High-cut hood lower lip 1x6")
        hood.add("3024", Color.GREEN, pos=(x, 22, -40), comment="High-cut hood lower lip rear 1x1")

    # B) Deep Vertical Front Radiator Shroud (Z = -270 .. -170 -> world Z = -420 .. -320, stepped chin clears Z=-349 cradle!)
    for sx in (-1, 1):
        x = sx * 50
        hood.add("3010", Color.GREEN, pos=(x, -10, -210), rot=rot_y(90), comment="Deep radiator upper cheek 1x4")
        hood.add("3005", Color.GREEN, pos=(x, -10, -260), comment="Deep radiator upper front corner 1x1")
        hood.add("3710", Color.YELLOW, pos=(x, 14, -210), rot=rot_y(90), comment="Nose yellow stripe 1x4")
        hood.add("3024", Color.YELLOW, pos=(x, 14, -260), comment="Nose yellow corner")
        for y_fill in (22, 30):
            hood.add("3710", Color.GREEN, pos=(x, y_fill, -210), rot=rot_y(90), comment="Nose cheek green filler")
            hood.add("3024", Color.GREEN, pos=(x, y_fill, -260), comment="Nose corner green filler")
        hood.add("3010", Color.GREEN, pos=(x, 38, -210), rot=rot_y(90), comment="Deep radiator mid cheek 1x4")
        hood.add("3005", Color.GREEN, pos=(x, 38, -260), comment="Deep radiator mid front corner 1x1")
        # Classic Fendt stepped lower radiator chin (local Z=-270..-230 -> world Z=-420..-380 -> 31 LDU clear ahead of cradle!)
        hood.add("3004", Color.GREEN, pos=(x, 62, -250), rot=rot_y(90), comment="Stepped lower radiator cheek 1x2")
        for y_low in (86, 94):
            hood.add("3023", Color.GREEN, pos=(x, y_low, -250), rot=rot_y(90), comment="Deep radiator lower cheek plate 1x2")
        hood.add("3023", Color.YELLOW, pos=(x, 102, -250), rot=rot_y(90), comment="Yellow lower radiator chin outline 1x2")

    # C) Structural Top Bridge Plates tying bonnet walls & 3938 hinges together solidly (bottom at local Y=-10 -> snaps onto 3938!)
    hood.add("3032", Color.GREEN, pos=(0, -18, -30), comment="Bonnet top bridge 4x6 rear")
    hood.add("3032", Color.GREEN, pos=(0, -18, -110), comment="Bonnet top bridge 4x6 mid")
    hood.add("3032", Color.GREEN, pos=(0, -18, -190), comment="Bonnet top bridge 4x6 front")
    hood.add("3795", Color.GREEN, pos=(0, -18, -250), comment="Bonnet top bridge 2x6 nose")

    # D) Smooth Rounded Green Hood Shoulders (15068 2x2 curved slopes along Z = [-230, +10], bottom at -18, crest at -34)
    for z_sl in (-10, -50, -90, -130, -170, -210):
        hood.add("15068", Color.GREEN, pos=(-40, -18, z_sl), rot=rot_y(90), comment="Left rounded hood shoulder 2x2")
        hood.add("15068", Color.GREEN, pos=(40, -18, z_sl), rot=rot_y(-90), comment="Right rounded hood shoulder 2x2")

    # E) Smooth Green Bonnet Top Crown Spine (risers at -26 click directly onto -18 bridges; tiles at -34 flush with 15068 crests!)
    hood.add("3023", Color.GREEN, pos=(0, -26, 0), comment="Bonnet spine rear cap plate 1x2")
    hood.add("3034", Color.GREEN, pos=(0, -26, -90), rot=rot_y(90), comment="Bonnet spine riser rear 2x8")
    hood.add("3022", Color.GREEN, pos=(0, -26, -190), comment="Bonnet spine riser front 2x2")
    hood.add("3023", Color.GREEN, pos=(0, -26, -220), comment="Bonnet spine radiator cap riser 1x2")
    for zt in (-10, -50, -90, -130, -170):
        hood.add("3068b", Color.GREEN, pos=(0, -34, zt), comment="Bonnet crown smooth tile 2x2")
    hood.add("3069b", Color.GREEN, pos=(0, -34, -200), comment="Trim behind radiator cap")
    hood.add("15573", Color.GREEN, pos=(0, -34, -220), comment="Radiator cap center-stud jumper 1x2")
    hood.add("6141", Color.LIGHT_BLUISH_GRAY, pos=(0, -42, -220), comment="Chrome radiator filler cap")

    # F) FLUSH Rounded Radiator Forehead + EXACT 20-LDU SNOT White Vertical Grille!
    hood.add("15068", Color.GREEN, pos=(-20, -18, -250), rot=IDENTITY, comment="Flush rounded nose forehead L 2x2")
    hood.add("15068", Color.GREEN, pos=(20, -18, -250), rot=IDENTITY, comment="Flush rounded nose forehead R 2x2")
    hood.add("11477", Color.GREEN, pos=(-50, -18, -250), rot=IDENTITY, comment="Flush rounded nose corner L 2x1")
    hood.add("11477", Color.GREEN, pos=(50, -18, -250), rot=IDENTITY, comment="Flush rounded nose corner R 2x1")

    for y_snot in (-10, 30, 70):
        for xs in (-30, -10, 10, 30):
            hood.add("87087", Color.BLACK, pos=(xs, y_snot, -260), rot=IDENTITY, comment="Radiator grille SNOT brick (exact 40-LDU pitch)")
    for y_pl in (14, 22, 54, 62):
        hood.add("3710", Color.BLACK, pos=(0, y_pl, -260), comment="Radiator SNOT 8-LDU plate spacer 1x4")
    hood.add("3710", Color.GREEN, pos=(0, 94, -260), comment="Lower green radiator chin apron 1x4")
    hood.add("3710", Color.YELLOW, pos=(0, 102, -260), comment="Yellow lower nose chin bar 1x4")

    TILE_FRONT = rot_x(90)
    M_GRILLE_FRONT = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    hood.add("2431", Color.YELLOW, pos=(0, 0, -278), rot=TILE_FRONT, comment="Yellow FENDT front nose badge 1x4")
    for xg in (-30, -10, 10, 30):
        hood.add("2412b", Color.WHITE, pos=(xg, 30, -278), rot=M_GRILLE_FRONT, comment="Tall White radiator grille upper")
        hood.add("2412b", Color.WHITE, pos=(xg, 70, -278), rot=M_GRILLE_FRONT, comment="Tall White radiator grille lower")

    # =========================================================================
    # 2. STATIC BODYWORK: PINNED EXHAUST, PINNED HEADLIGHTS, SOLID COWL & SEAT,
    #    HINGED ARCHED GREEN REAR FENDERS & REAL BAR-HOLDER TUBULAR HANDRAILS!
    # =========================================================================
    body = proj.submodel("body_static", "Exhaust, Headlights, Cowl, Sprung Seat & Hinged Arched Rear Fenders")
    subs["body_static"] = body

    # --- A) Twin Classic Round Bug-Eye Headlights (Pinned to X=±40 engine cradle at Z=-260 via 3700 + 3022 + 87087 + 3941 + 18674 + 4740!) ---
    for sx in (-1, 1):
        body.add("3700", Color.BLACK, pos=(sx * 60, -184, -260), rot=rot_y(90), comment="Headlight chassis Technic mount")
        body.add("2780", Color.BLACK, pos=(sx * 50, -174, -260), rot=AXLE_X, comment="Headlight mount lock pin")
        # 3022 (2x2) clicks onto BOTH 3700 studs (Z=-270 & -250 -> zero rotation!); 87087 sits dead-on front stud (sx*80, -270)!
        body.add("3022", Color.BLACK, pos=(sx * 70, -192, -260), comment="Headlight stalk mount plate 2x2")
        body.add("3070b", Color.BLACK, pos=(sx * 80, -200, -250), comment="Headlight stalk rear trim tile 1x1")
        body.add("87087", Color.BLACK, pos=(sx * 80, -216, -270), rot=IDENTITY, comment="Headlight forward SNOT stud brick")
        body.add("3941", Color.BLACK, pos=(sx * 80, -206, -304), rot=rot_x(90), comment="Headlight round Black housing")
        # Light Bluish Gray 18674 (2x2 round jumper) acts as silver reflector bezel covering all 4 black studs + exposing 1 center stud for 4740!
        body.add("18674", Color.LIGHT_BLUISH_GRAY, pos=(sx * 80, -206, -312), rot=rot_x(90), comment="Headlight silver reflector bezel 2x2")
        body.add("4740", Color.TRANS_CLEAR, pos=(sx * 80, -206, -320), rot=rot_x(90), comment="Trans-Clear bug-eye headlight lens")

    # --- B) Left-Side Black Cylindrical Muffler & Tall Vertical Exhaust Stack (Pinned to open X=-40 cradle hole at Z=-200!) ---
    body.add("3700", Color.BLACK, pos=(-60, -184, -200), rot=rot_y(90), comment="Exhaust chassis Technic mount")
    body.add("2780", Color.BLACK, pos=(-50, -174, -200), rot=AXLE_X, comment="Exhaust mount lock pin")
    # 3021 (2x3) clicks onto BOTH 3700 studs at X=-60 and provides ALL 4 studs ({-100,-80}x{-210,-190}) for 3941 muffler at X=-90!
    body.add("3021", Color.BLACK, pos=(-80, -192, -200), comment="Exhaust muffler mounting pad 2x3")
    body.add("3941", Color.BLACK, pos=(-90, -216, -200), comment="Black cylindrical muffler lower")
    body.add("3941", Color.BLACK, pos=(-90, -240, -200), comment="Black cylindrical muffler upper")
    # Black 18674 (2x2 round jumper cap) bridges muffler's 4 studs cleanly onto the centered 1x1 stud-stacked exhaust pipe!
    body.add("18674", Color.BLACK, pos=(-90, -248, -200), comment="Black muffler top cap jumper 2x2")
    for ye in (-272, -296, -320, -344, -368):
        body.add("3062b", Color.BLACK, pos=(-90, ye, -200), comment="Tall Black vertical exhaust pipe")
    body.add("4599b", Color.BLACK, pos=(-90, -392, -200), rot=rot_y(-90), comment="Exhaust curved top spout")

    # --- C) Solidly Anchored Open Green Instrument Cowl, Steering Bearings & Real Bonnet Hinge Bases ---
    # 6541 at even-20 (X=±60, Z=-100) -> 15573 (Z=-110) -> 15573 (X=±50, Z=-110) shifts cleanly onto odd-10 X=±50 & Z=-110!
    for sx in (-1, 1):
        body.add("6541", Color.GREEN, pos=(sx * 60, -164, -100), rot=rot_y(90), comment="Cowl base Technic brick 1x1")
        body.add("2780", Color.BLACK, pos=(sx * 50, -154, -100), rot=AXLE_X, comment="Cowl base rail pin")
        body.add("15573", Color.GREEN, pos=(sx * 60, -172, -110), rot=rot_y(90), comment="Cowl base Z half-stud jumper 1x2")
        body.add("15573", Color.GREEN, pos=(sx * 50, -180, -110), rot=IDENTITY, comment="Cowl base X half-stud jumper 1x2")
        body.add("3023", Color.GREEN, pos=(sx * 50, -188, -140), rot=rot_y(90), comment="Cowl base front outer rail 1x2")
        body.add("3023", Color.GREEN, pos=(sx * 50, -196, -120), rot=rot_y(90), comment="Cowl front-to-rear tie plate 1x2")
        for yd in (-212, -236):
            body.add("3004", Color.GREEN, pos=(sx * 40, yd, -150), comment="Slim open dashboard cowl")
        body.add("3024", Color.GREEN, pos=(sx * 50, -244, -150), comment="Cowl outer hinge base spacer 1x1")
        # Real LEGO Hinge Brick Base (3937 Green, rot_y(180) -> open hinge throat faces +Z opening direction -> 0 clash to 90°!)
        body.add("3937", Color.GREEN, pos=(sx * 40, -268, -150), rot=rot_y(180), comment="Real bonnet hinge base brick")
    # Real vertical steering input bearing: 3709 (2x4 DBG Technic Plate with 3 Holes) centered at (0, -188, -140) -> center hole at X=0, Z=-140!
    body.add("3709", Color.DARK_BLUISH_GRAY, pos=(0, -188, -140), comment="Vertical steering box bearing plate 2x4")
    body.add("3795", Color.GREEN, pos=(0, -188, -100), comment="Rear steering column bearing deck 2x6")
    # Real upper slanted steering column bearing: twin Green pillars at X=±20, Z=-120..-80 holding Black 87082 at (0, -274, -110) (+10.8 LDU clear of opening hood!)
    for sx in (-1, 1):
        body.add("15573", Color.GREEN, pos=(sx * 20, -196, -110), comment="Steering bearing mid jumper 1x2")
        body.add("15573", Color.GREEN, pos=(sx * 20, -196, -90), comment="Steering bearing rear jumper 1x2")
        body.add("3004", Color.GREEN, pos=(sx * 20, -220, -100), rot=rot_y(90), comment="Steering column pillar base 1x2")
        body.add("3004", Color.GREEN, pos=(sx * 20, -244, -100), rot=rot_y(90), comment="Steering column pillar mid 1x2")
        body.add("3023", Color.GREEN, pos=(sx * 20, -252, -100), rot=rot_y(90), comment="Steering column pillar spacer lower 1x2")
        body.add("3023", Color.GREEN, pos=(sx * 20, -260, -100), rot=rot_y(90), comment="Steering column pillar spacer upper 1x2")
        body.add("6541", Color.GREEN, pos=(sx * 20, -284, -110), rot=rot_y(90), comment="Steering column bearing Technic brick 1x1")
    body.add(
        "87082",
        Color.BLACK,
        pos=(0, -274, -110),
        rot=rot_x(-S.STEER_COL_PITCH_DEG),
        comment="Upper slanted steering column bearing hub",
    )
    # 1x4 DBG bridge spans X=-40..+40 catching BOTH cowl inner studs (X=±30) AND carrying both vintage dials at X=±10!
    body.add("3710", Color.DARK_BLUISH_GRAY, pos=(0, -244, -150), comment="Slim instrument bridge 1x4")
    body.add("6141", Color.WHITE, pos=(-10, -252, -150), comment="Vintage dial gauge")
    body.add("6141", Color.RED, pos=(10, -252, -150), comment="Ignition warning lamp")
    # Classic slender hand throttle mounted cleanly BEHIND cowl at (-60, -196, -90) clicking dead-on (-50, -188, -90) stud!
    body.add("3023", Color.DARK_BLUISH_GRAY, pos=(-60, -196, -90), comment="Throttle quadrant bracket 1x2")
    body.add("3957b", Color.LIGHT_BLUISH_GRAY, pos=(-70, -204, -90), rot=IDENTITY, comment="Hand throttle lever")

    # --- D) Rock-Solid High-Perched Sprung Bucket Pan Seat (Anchored OUTBOARD at X=±60, Z=-60 -> 100% clear of 5L trumpets & diff!) ---
    for sx in (-1, 1):
        body.add("6541", Color.BLACK, pos=(sx * 60, -164, -60), rot=rot_y(90), comment="Seat crossbeam Technic mount 1x1")
        body.add("2780", Color.BLACK, pos=(sx * 50, -154, -60), rot=AXLE_X, comment="Seat mount rail pin")
        # 15573 jumper bridges even-20 6541 (X=±60) cleanly onto odd-10 3460 bridge (X=±50)!
        body.add("15573", Color.BLACK, pos=(sx * 50, -172, -60), comment="Seat anchor half-stud jumper 1x2")
    body.add("3460", Color.BLACK, pos=(0, -180, -60), comment="Seat deck cross-bridge 1x8")
    body.add("3957b", Color.BLACK, pos=(30, -188, -60), rot=IDENTITY, comment="Classic tractor gear shifter")
    body.add("3020", Color.BLACK, pos=(0, -188, -30), rot=rot_y(90), comment="Seat deck longitudinal bridge 2x4")
    # Legal 100%-stud-locked stepped Black curved leaf-spring stalk rising cleanly from -188 up to -276!
    body.add("3004", Color.BLACK, pos=(0, -212, 0), comment="Seat spring stalk base 1x2")
    body.add("3003", Color.BLACK, pos=(0, -236, 10), comment="Seat spring stalk step 2x2")
    body.add("3004", Color.BLACK, pos=(0, -260, 20), comment="Seat spring stalk mid 1x2")
    # Twin 15573 jumpers bridge even-20 Z=20 of 3004 cleanly onto odd-10 Z={10,30} of 3022 & 3021 pan seat!
    body.add("15573", Color.BLACK, pos=(-10, -268, 30), rot=rot_y(90), comment="Seat spring stalk jumper L 1x2")
    body.add("15573", Color.BLACK, pos=(10, -268, 30), rot=rot_y(90), comment="Seat spring stalk jumper R 1x2")
    body.add("3022", Color.BLACK, pos=(0, -276, 20), comment="Seat mount plate 2x2")
    # High, sculpted Medium Nougat vintage bucket pan seat (twin 3021 2x3 bases support BOTH cushion AND Z=+50 backrest!)
    body.add("3021", Color.MEDIUM_NOUGAT, pos=(-20, -284, 30), rot=rot_y(90), comment="Pan seat cushion base L 2x3")
    body.add("3021", Color.MEDIUM_NOUGAT, pos=(20, -284, 30), rot=rot_y(90), comment="Pan seat cushion base R 2x3")
    body.add("3068b", Color.MEDIUM_NOUGAT, pos=(0, -292, 20), comment="Pan seat center cushion")
    body.add("11477", Color.MEDIUM_NOUGAT, pos=(-30, -284, 20), rot=IDENTITY, comment="Pan seat curved left rim")
    body.add("11477", Color.MEDIUM_NOUGAT, pos=(30, -284, 20), rot=IDENTITY, comment="Pan seat curved right rim")
    body.add("3010", Color.MEDIUM_NOUGAT, pos=(0, -308, 50), comment="Pan seat high backrest wall")
    body.add("3710", Color.MEDIUM_NOUGAT, pos=(0, -316, 50), comment="Pan seat backrest upper lip 1x4")
    body.add("2431", Color.BLACK, pos=(0, -324, 50), comment="Black seat top edge trim")

    # --- E) AIRY, SLIM HINGED ARCHED GREEN REAR FENDERS + REAL BAR-HOLDER TUBULAR HANDRAILS! ---
    for sx in (-1, 1):
        # 1) Slim vertical Green 9L fender stay at X = ±80, Z = 0 (holes Y=-154..-314 -> 12+ LDU clear above R=133.9 rear tire!)
        body.add("40490", Color.GREEN, pos=(sx * 80, -234, 0), rot=BEAM_Y_HOLES_X, comment="Slim Green fender support stay 9L")
        body.add("2780", Color.BLACK, pos=(sx * 70, -154, 0), rot=AXLE_X, comment="Fender stay trumpet pin")
        # Top Green 3700 Technic brick pinned at Y = -294 -> brick bottom at -280 (12 LDU above tire!), top studs at -304!
        body.add("3700", Color.GREEN, pos=(sx * 100, -304, 0), rot=rot_y(90), comment="Fender crown Technic mount brick")
        body.add("2780", Color.BLACK, pos=(sx * 90, -294, 0), rot=AXLE_X, comment="Fender crown stay lock pin")

        # 2) Gracefully Arched 3-Segment Slim Green Clamshell Fender (6 studs wide X = ±90..±210, centered at X = ±150!)
        #    Studs at X = sx*{100, 120, 140, 160, 180, 200}, Z = {-30, -10, +10, +30} -> open studs at (sx*200, ±30) & (sx*140, +30)!
        y_crown = -312.0  # Bottom of 3032 crown sits at Y = -304 -> snaps DIRECTLY onto top studs of 3700 mount brick!
        body.add("3032", Color.GREEN, pos=(sx * 150, y_crown, 0), comment="Slim arched fender crown 4x6")
        body.add("2431", Color.GREEN, pos=(sx * 100, y_crown - 8, 0), rot=rot_y(90), comment="Fender crown inner tile 1x4")
        body.add("2431", Color.GREEN, pos=(sx * 120, y_crown - 8, 0), rot=rot_y(90), comment="Fender crown mid tile 1x4")
        body.add("3069b", Color.GREEN, pos=(sx * 140, y_crown - 8, -20), rot=rot_y(90), comment="Fender crown mid-outer front tile 1x2")
        body.add("3070b", Color.GREEN, pos=(sx * 140, y_crown - 8, 10), comment="Fender crown mid-outer filler tile 1x1")
        body.add("2431", Color.GREEN, pos=(sx * 160, y_crown - 8, 0), rot=rot_y(90), comment="Fender crown outer-mid tile 1x4")
        body.add("2431", Color.GREEN, pos=(sx * 180, y_crown - 8, 0), rot=rot_y(90), comment="Fender crown inner-rail tile 1x4")
        body.add("3069b", Color.GREEN, pos=(sx * 200, y_crown - 8, 0), rot=rot_y(90), comment="Fender crown outer edge tile 1x2")

        # Real LEGO Bar-Plate (2540 Green) + Clip (61252 Green) Hinges connecting BOTH Front & Rear curved wings at exact 0.0 LDU bar & stud error!
        for dir_z, ang_deg, label in ((-1, 34.0, "Front"), (1, -34.0, "Rear")):
            bar_rot = IDENTITY if dir_z < 0 else rot_y(180)
            body.add("2540", Color.GREEN, pos=(sx * 150, y_crown + 8, dir_z * 30), rot=bar_rot, comment=f"{label} fender hinge bar plate")
            # 2540 bar centerline sits at exact (y_h = y_crown + 10, z_h = dir_z * 50); 61252 clip jaw is at wing-local (+10, -dir_z*50)!
            y_h = y_crown + 10.0
            z_h = dir_z * 50.0
            ar = math.radians(ang_deg)
            ca, sa = math.cos(ar), math.sin(ar)
            cy = y_h - (10.0 * ca + dir_z * 50.0 * sa)
            cz = z_h - (10.0 * sa - dir_z * 50.0 * ca)
            ny = -ca
            nz = -sa
            y_cl = cy + (8.0 * ca + dir_z * 30.0 * sa)
            z_cl = cz + (8.0 * sa - dir_z * 30.0 * ca)
            clip_rot = rot_x(ang_deg) if dir_z > 0 else mat_mul(rot_x(ang_deg), rot_y(180))
            for xc in (140, 160):
                body.add("61252", Color.GREEN, pos=(sx * xc, y_cl, z_cl), rot=clip_rot, comment=f"{label} fender hinge clip")
            body.add("3032", Color.GREEN, pos=(sx * 150, cy, cz), rot=rot_x(ang_deg), comment=f"{label} slim arched fender wing 4x6")
            for tx in (110, 150, 190):
                for s_off in (-20.0, 20.0):
                    # Leave outer-lip 1x2 row (tx=190, s_off=dir_z*30) EXPOSED as real Green studs for the lamp bracket!
                    if tx == 190 and (s_off * dir_z) > 0:
                        s_in = dir_z * 10.0
                        body.add(
                            "3069b",
                            Color.GREEN,
                            pos=(sx * tx, cy - s_in * math.sin(ar) + 8.0 * ny, cz + s_in * math.cos(ar) + 8.0 * nz),
                            rot=rot_x(ang_deg),
                            comment=f"{label} fender lamp-border tile 1x2",
                        )
                    else:
                        py = cy - s_off * math.sin(ar) + 8.0 * ny
                        pz = cz + s_off * math.cos(ar) + 8.0 * nz
                        body.add("3068b", Color.GREEN, pos=(sx * tx, py, pz), rot=rot_x(ang_deg), comment=f"{label} fender smooth tile")

            # 4) Physically Attached Vintage Fender Edge Lights — snapped 100% FLUSH onto the 2 exposed studs (sx*{180,200}, s_off=dir_z*30)!
            s_lip = dir_z * 30.0
            ly_brk = cy - s_lip * math.sin(ar) + 8.0 * ny
            lz_brk = cz + s_lip * math.cos(ar) + 8.0 * nz
            ly_lns = cy - s_lip * math.sin(ar) + 16.0 * ny
            lz_lns = cz + s_lip * math.cos(ar) + 16.0 * nz
            if dir_z < 0:
                body.add("3023", Color.BLACK, pos=(sx * 190, ly_brk, lz_brk), rot=rot_x(ang_deg), comment="Front amber lamp bracket")
                body.add("6141", Color.TRANS_ORANGE, pos=(sx * 200, ly_lns, lz_lns), rot=rot_x(ang_deg), comment="Front amber fender turn signal")
                body.add("6141", Color.TRANS_CLEAR, pos=(sx * 180, ly_lns, lz_lns), rot=rot_x(ang_deg), comment="Front clear position lamp")
            else:
                body.add("3023", Color.BLACK, pos=(sx * 190, ly_brk, lz_brk), rot=rot_x(ang_deg), comment="Rear taillight bracket")
                body.add("6141", Color.TRANS_RED, pos=(sx * 200, ly_lns, lz_lns), rot=rot_x(ang_deg), comment="Rear red taillight")
                body.add("6141", Color.TRANS_ORANGE, pos=(sx * 180, ly_lns, lz_lns), rot=rot_x(ang_deg), comment="Rear amber turn signal")

        # 3) AIRY SEE-THROUGH TUBULAR BLACK STEEL HANDRAILS ("Kotflügel-Bügel") — snapped onto REAL exposed crown studs (sx*200, ±30) & (sx*140, +30)!
        #    Vertical 87994 posts (Y=-378..-318) seat 6 LDU into 85861 sockets (-324..-312) & 10 LDU into 11090 top sockets (-388..-368)!
        for zp in (-30, 30):
            body.add("85861", Color.GREEN, pos=(sx * 200, y_crown - 8, zp), comment="Handrail post base open stud")
            body.add("87994", Color.BLACK, pos=(sx * 200, y_crown - 66, zp), comment="Tubular steel handrail vertical post 3L")
            body.add("11090", Color.BLACK, pos=(sx * 200, y_crown - 86, zp), rot=IDENTITY, comment="Handrail bar-holder corner clip")
        body.add("87994", Color.BLACK, pos=(sx * 200, y_crown - 86, -30), rot=rot_x(90), comment="Tubular steel top handrail bar 3L")
        body.add("85861", Color.GREEN, pos=(sx * 140, y_crown - 8, 30), comment="Handrail rear-inner post base")
        body.add("87994", Color.BLACK, pos=(sx * 140, y_crown - 66, 30), comment="Handrail rear-inner vertical post 3L")
        body.add("11090", Color.BLACK, pos=(sx * 140, y_crown - 86, 30), rot=rot_y(90), comment="Handrail inner corner clip")
        body.add("87994", Color.BLACK, pos=(sx * 130, y_crown - 86, 30), rot=rot_z(-90 if sx > 0 else 90), comment="Tubular steel rear backrest rail 3L")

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
    proj.main.add_submodel(body, pos=(0, 0, 0), comment="Static bodywork, exhaust, headlights, seat & hinged rear fenders")

    return subs
