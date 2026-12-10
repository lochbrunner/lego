"""Classic 1950s Fendt Dieselross F24/F28 bodywork (v2 — museum-polished):
- Hinged rounded Green hood flush with radiator nose (no visor overhang), Yellow trim stripe,
  vertical Flat Silver radiator grille, Yellow nose emblem, bullet bug-eye headlights
- Cast-iron engine waist side dress (starter motor, fuel filter, inspection covers)
- Tall vertical right-side exhaust stack with muffler & left-side mushroom air cleaner
- Seamless Green dashboard cowling with gauges, gear shifter & hand-throttle lever
- Classic sprung Reddish Brown pan seat
- Silky-smooth tiled wrap-around Green clamshell rear fenders ("Kotflügel") with wooden
  passenger side-bench slats, grab rails, click hinges, and amber/red rear taillights
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from colors import Color
from ldraw_builder import (
    IDENTITY,
    PLATE,
    MPDProject,
    SubModel,
    rot_x,
    rot_y,
)

HOOD_HINGE_POS = (0.0, -280.0, -140.0)


def build_bodywork_submodels(
    proj: MPDProject,
    *,
    hood_open_deg: float = 0.0,
) -> dict[str, SubModel]:
    """Create all classic Fendt Dieselross bodywork submodels and attach to proj.main."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. HINGED ROUNDED GREEN HOOD / BONNET (pivoted at HOOD_HINGE_POS = (0, -280, -140))
    #    Local Z = 0 (flush with dashboard at global Z = -140) to local Z = -290 (global Z = -430)
    #    Local Y = +96 (bottom yellow stripe, global -184) up to -8 (crown tiles, global -288)
    # =========================================================================
    hood = proj.submodel("hood_hinged", "Hinged Rounded Green Fendt Dieselross Bonnet")
    subs["hood_hinged"] = hood

    # A) Signature Yellow horizontal lower pin-stripe along both hood sides (X = ±50, local Y = +88)
    # Spans local Z = 0 .. -270 (13.5 -> 14 studs: 1x8 at -80 [-160..0], 1x4 at -200 [-240..-160], 1x2 at -260 [-280..-240]!)
    # WAIT: Let's align every single hood stud on exact 20-LDU boundaries from Z = 0 to Z = -280 (14 studs)!
    # Stud rows: [-20,0], [-40,-20], ..., [-280,-260] (centers at -10, -30, ..., -270)!
    for sx in (-1, 1):
        x = sx * 50
        # 1x8 (3460) at Z = -80 -> spans [-160, 0]
        hood.add("3460", Color.YELLOW, pos=(x, 88, -80), rot=rot_y(90), comment="Yellow trim stripe rear 1x8")
        # 1x6 (3666) at Z = -220 -> spans [-280, -160]
        hood.add("3666", Color.YELLOW, pos=(x, 88, -220), rot=rot_y(90), comment="Yellow trim stripe front 1x6")

    # B) Smooth Green vertical hood side walls (3 bricks tall: local Y = +64, +40, +16, spanning Z = [-280, 0])
    m_left = ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
    m_right = ((0.0, -1.0, 0.0), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0))

    for sx in (-1, 1):
        x = sx * 50
        snot_rot = rot_y(90) if sx < 0 else rot_y(-90)
        louver_m = m_left if sx < 0 else m_right

        # Bottom brick row (local Y = +64): 1x4 [-80..0], SNOT louver [-160..-80], 1x6 [-280..-160]
        hood.add("3010", Color.GREEN, pos=(x, 64, -40), rot=rot_y(90), comment="Hood wall row1 rear 1x4")
        for zl in (-90, -110, -130, -150):
            hood.add("87087", Color.GREEN, pos=(x, 64, zl), rot=snot_rot, comment="Hood louver SNOT brick")
        hood.add("2412b", Color.DARK_BLUISH_GRAY, pos=(sx * 68, 76, -100), rot=louver_m, comment="Engine side louver rear")
        hood.add("2412b", Color.DARK_BLUISH_GRAY, pos=(sx * 68, 76, -140), rot=louver_m, comment="Engine side louver front")
        hood.add("3009", Color.GREEN, pos=(x, 64, -220), rot=rot_y(90), comment="Hood wall row1 front 1x6")

        # Middle brick row (local Y = +40): staggered 1x6 [-120..0], 1x8 [-280..-120]
        hood.add("3009", Color.GREEN, pos=(x, 40, -60), rot=rot_y(90), comment="Hood wall row2 rear 1x6")
        hood.add("3008", Color.GREEN, pos=(x, 40, -200), rot=rot_y(90), comment="Hood wall row2 front 1x8")

        # Top brick row (local Y = +16): staggered 1x8 [-160..0], 1x6 [-280..-160]
        hood.add("3008", Color.GREEN, pos=(x, 16, -80), rot=rot_y(90), comment="Hood wall row3 rear 1x8")
        hood.add("3009", Color.GREEN, pos=(x, 16, -220), rot=rot_y(90), comment="Hood wall row3 front 1x6")

    # C) Structural Top Bridge Plates (local Y = +8, bottom +16 -> clears engine top at global -256 by 1 full plate!)
    # Three 4x6 plates (3032, Z spans 80 LDU each) + one 2x6 plate (3795, Z spans 40 LDU): total 280 LDU = [-280, 0]!
    hood.add("3032", Color.GREEN, pos=(0, 8, -40), comment="Hood top bridge 4x6 rear [-80..0]")
    hood.add("3032", Color.GREEN, pos=(0, 8, -120), comment="Hood top bridge 4x6 mid [-160..-80]")
    hood.add("3032", Color.GREEN, pos=(0, 8, -200), comment="Hood top bridge 4x6 front [-240..-160]")
    hood.add("3795", Color.GREEN, pos=(0, 8, -260), comment="Hood top bridge 2x6 nose [-280..-240]")

    # D) Rounded Green Hood Shoulders (15068 2x2 curved slopes: bottom at Y=+8, top at Y=-8!)
    # Spans local Z = [-240, 0] (6 pairs of 2x2 curved slopes = 240 LDU!), leaving Z = [-280, -240] for the FLUSH rounded nose!
    for z_sl in (-20, -60, -100, -140, -180, -220):
        hood.add("15068", Color.GREEN, pos=(-40, 8, z_sl), rot=rot_y(90), comment="Left rounded hood shoulder 2x2")
        hood.add("15068", Color.GREEN, pos=(40, 8, z_sl), rot=rot_y(-90), comment="Right rounded hood shoulder 2x2")

    # E) Smooth Green Bonnet Top Spine (X in [-20, +20], Z in [-240, 0], flush with 15068 tops at Y = -8!)
    hood.add("3034", Color.GREEN, pos=(0, 0, -80), rot=rot_y(90), comment="Bonnet spine riser rear 2x8 [-160..0]")
    hood.add("3020", Color.GREEN, pos=(0, 0, -200), rot=rot_y(90), comment="Bonnet spine riser front 2x4 [-240..-160]")
    for zt in (-20, -60, -100, -140, -180):
        hood.add("3068b", Color.GREEN, pos=(0, -8, zt), comment="Bonnet crown smooth tile 2x2")
    # Classic radiator filler cap on nose crest (Z = -220)
    hood.add("3022", Color.GREEN, pos=(0, -8, -220), comment="Radiator cap pad 2x2")
    hood.add("3069b", Color.GREEN, pos=(0, -16, -210), comment="Trim behind radiator cap")
    hood.add("6141", Color.LIGHT_BLUISH_GRAY, pos=(0, -16, -230), comment="Chrome radiator filler cap")

    # F) FLUSH Rounded Vertical Radiator Nose & Silver Grille (local Z = -240 .. -280 -> global Z = -380 .. -420!)
    # Front forehead curves (15068 x 2 + 11477 x 2 at Z = -260 -> spans [-280, -240], FLUSH with front nose face Z = -280!)
    hood.add("15068", Color.GREEN, pos=(-20, 8, -260), rot=IDENTITY, comment="Flush rounded nose forehead L 2x2")
    hood.add("15068", Color.GREEN, pos=(20, 8, -260), rot=IDENTITY, comment="Flush rounded nose forehead R 2x2")
    hood.add("11477", Color.GREEN, pos=(-50, 8, -260), rot=IDENTITY, comment="Flush rounded nose corner L 2x1")
    hood.add("11477", Color.GREEN, pos=(50, 8, -260), rot=IDENTITY, comment="Flush rounded nose corner R 2x1")

    # Front nose SNOT backing column inside Z = [-280, -260] (centered at Z = -270, forward studs at Z = -284)
    for y_row in (16, 40, 64):
        for xs in (-30, -10, 10, 30):
            hood.add("87087", Color.BLACK, pos=(xs, y_row, -270), rot=IDENTITY, comment="Radiator grille SNOT backing")
    hood.add("3710", Color.GREEN, pos=(0, 88, -270), comment="Lower radiator chin apron 1x4")

    # Iconic Yellow "DIESELROSS" front nose emblem flush on Z = -280 (tile bottom at -280 -> pos Z = -288!)
    # Exact 80 LDU (4-stud) vertical stack from Y=16 to Y=96 with ZERO overlap:
    #   Y=16..36 (center 26): Yellow 1x4 emblem (2431)
    #   Y=36..76 (center 56): Vertical Flat Silver 1x2 grille slats (2412b x 4 across X=-30,-10,+10,+30)
    #   Y=76..96 (center 86): Horizontal Flat Silver 1x2 lower grille slats (2412b x 2 at X=±20)
    TILE_FRONT = rot_x(90)
    hood.add("2431", Color.YELLOW, pos=(0, 26, -288), rot=TILE_FRONT, comment="Yellow Dieselross nose emblem 1x4")
    M_GRILLE_FRONT = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    for xg in (-30, -10, 10, 30):
        hood.add("2412b", Color.FLAT_SILVER, pos=(xg, 56, -288), rot=M_GRILLE_FRONT, comment="Vertical silver radiator grille")
    for xg in (-20, 20):
        hood.add("2412b", Color.FLAT_SILVER, pos=(xg, 86, -288), rot=TILE_FRONT, comment="Lower silver radiator grille")

    # G) Twin Classic Bullet Bug-Eye Headlights on Horizontal Stalks (cleanly outside nose cheek, ZERO overlap!)
    for sx in (-1, 1):
        # Black stalk arm emerging cleanly under headlight bucket (X = ±74 -> [±54..±94], Y = +76 below bucket bottom +76!)
        hood.add("3023", Color.BLACK, pos=(sx * 78, 76, -260), comment="Headlight stalk arm 1x2")
        # Vintage teardrop/bullet headlight shell centered at X = ±92 (inner face ±72 clear of hood wall ±60!)
        hood.add("4589", Color.BLACK, pos=(sx * 92, 56, -220), rot=rot_x(-90), comment="Headlight rear tapered cone")
        hood.add("3941", Color.BLACK, pos=(sx * 92, 56, -268), rot=rot_x(90), comment="Headlight round housing")
        hood.add("4740", Color.TRANS_CLEAR, pos=(sx * 92, 56, -276), rot=rot_x(90), comment="Trans-Clear bug-eye headlight lens")

    # =========================================================================
    # 2. STATIC BODYWORK: CAST-IRON WAIST DRESS, EXHAUST, AIR CLEANER, DASH, SEAT & FENDERS
    # =========================================================================
    body = proj.submodel("body_static", "Engine Waist Dress, Exhaust, Air Cleaner, Dashboard, Seat & Fenders")
    subs["body_static"] = body

    # --- A) Sculpted Cast-Iron Lower Engine Waist Details (flush at X = ±58 -> inner face at ±50, ZERO rail overlap!) ---
    for sx in (-1, 1):
        body.add("3020", Color.DARK_BLUISH_GRAY, pos=(sx * 58, -144, -260), rot=m_left if sx < 0 else m_right, comment="Cast-iron engine block side cover")
        body.add("3022", Color.BLACK, pos=(sx * 58, -144, -360), rot=m_left if sx < 0 else m_right, comment="Front timing cover plate")
        body.add("3023", Color.DARK_BLUISH_GRAY, pos=(sx * 58, -144, -170), rot=m_left if sx < 0 else m_right, comment="Clutch bellhousing side cover")
    # Cylindrical Black starter motor & oil filter canister tucked neatly outside the right engine cover (X = +70)
    body.add("3062b", Color.BLACK, pos=(70, -156, -240), rot=rot_x(90), comment="Cast-iron starter motor body")
    body.add("3062b", Color.DARK_BLUISH_GRAY, pos=(70, -156, -264), rot=rot_x(90), comment="Starter motor solenoid")

    # --- B) Tall Vertical Right-Side Exhaust Stack & Muffler (emerges cleanly below hood at Y = -176 -> clears hinged hood!) ---
    body.add("3023", Color.DARK_BLUISH_GRAY, pos=(66, -176, -250), comment="Exhaust manifold stub below hood")
    body.add("3062b", Color.DARK_BLUISH_GRAY, pos=(84, -200, -250), comment="Exhaust riser elbow")
    body.add("3941", Color.DARK_BLUISH_GRAY, pos=(84, -224, -250), comment="Exhaust muffler lower")
    body.add("3941", Color.DARK_BLUISH_GRAY, pos=(84, -248, -250), comment="Exhaust muffler upper")
    for ye in (-272, -296, -320, -344):
        body.add("3062b", Color.BLACK, pos=(84, ye, -250), comment="Exhaust tailpipe segment")
    body.add("4599b", Color.BLACK, pos=(84, -368, -250), rot=rot_y(90), comment="Exhaust stack angled tip")

    # --- C) Left-Side Vintage Mushroom Air-Cleaner Intake (emerges cleanly below hood at Y = -176 -> clears hinged hood!) ---
    body.add("3023", Color.BLACK, pos=(-66, -176, -310), comment="Air intake elbow stub below hood")
    for ya in (-200, -224, -248, -272, -296):
        body.add("3062b", Color.BLACK, pos=(-84, ya, -310), comment="Air cleaner vertical pipe")
    body.add("4740", Color.BLACK, pos=(-84, -304, -310), comment="Mushroom air-cleaner cap")

    # --- D) Seamless Green Dashboard / Firewall Cowling & Driver Controls (Z = -140..-100) ---
    # Flush against the rear edge of the hinged hood at Z = -140!
    for sx in (-1, 1):
        for yd in (-188, -212, -236, -260):
            body.add("3003", Color.GREEN, pos=(sx * 40, yd, -120), comment="Dashboard firewall wing 2x2")
        # Curved top cap aligned with hood shoulders at Y = -272 (15068 bottom at -272 -> top at -288, flush with hood!)
        body.add("3022", Color.GREEN, pos=(sx * 40, -268, -120), comment="Dashboard shoulder spacer")
        body.add("15068", Color.GREEN, pos=(sx * 40, -272, -120), rot=rot_y(90 if sx < 0 else -90), comment="Dashboard top curve")
        # Sloped lower dash cheek cleanly behind 2x2 wall (Z = -90 -> spans [-100, -60], ZERO overlap with [-140,-100]!)
        body.add("3039", Color.GREEN, pos=(sx * 40, -212, -90), rot=rot_y(180), comment="Dashboard sloped cheek")
    # Hood hinge knuckle & instrument cluster bridge at Z = -130
    body.add("3023", Color.DARK_BLUISH_GRAY, pos=(0, -272, -130), comment="Instrument panel bridge")
    body.add("6141", Color.WHITE, pos=(-10, -280, -130), comment="Speedometer / RPM dial gauge")
    body.add("6141", Color.RED, pos=(10, -280, -130), comment="Oil pressure warning lamp")
    # Classic long gear-shift lever rising from transmission tunnel (X = +20, Z = -60)
    body.add("3024", Color.BLACK, pos=(20, -172, -60), comment="Gear lever boot")
    body.add("3957b", Color.BLACK, pos=(20, -180, -60), rot=rot_x(-12), comment="Classic tractor gear shifter")
    # Hand-throttle lever on right side of dashboard
    body.add("3957b", Color.LIGHT_BLUISH_GRAY, pos=(40, -220, -100), rot=rot_x(-35), comment="Hand throttle lever")

    # --- E) Classic Vintage Sprung Pan Seat (Z = -10..+40, Y = -244..-288) ---
    body.add("3003", Color.DARK_BLUISH_GRAY, pos=(0, -188, 10), comment="Seat pedestal base 2x2")
    body.add("3003", Color.BLACK, pos=(0, -212, 10), comment="Seat pedestal column 2x2")
    body.add("3003", Color.DARK_BLUISH_GRAY, pos=(0, -236, 10), comment="Seat spring housing 2x2")
    body.add("3020", Color.REDDISH_BROWN, pos=(0, -244, 10), comment="Pan seat cushion base 2x4")
    body.add("3068b", Color.REDDISH_BROWN, pos=(0, -252, 10), comment="Pan seat cushion center 2x2")
    body.add("11477", Color.REDDISH_BROWN, pos=(-30, -244, 10), rot=rot_y(90), comment="Pan seat left bolster")
    body.add("11477", Color.REDDISH_BROWN, pos=(30, -244, 10), rot=rot_y(-90), comment="Pan seat right bolster")
    body.add("3010", Color.REDDISH_BROWN, pos=(0, -268, 40), comment="Pan seat backrest wall 1x4")
    body.add("15068", Color.REDDISH_BROWN, pos=(-20, -268, 40), rot=rot_y(180), comment="Pan seat curved backrest L")
    body.add("15068", Color.REDDISH_BROWN, pos=(20, -268, 40), rot=rot_y(180), comment="Pan seat curved backrest R")

    # --- F) Silky-Smooth Tiled Wrap-Around Green Clamshell Rear Fenders ("Kotflügel") ---
    # Rear tires: X in [±85, ±195], R = 134 around (Y=-134, Z=0) -> tire top at Y = -268!
    # Fender crown sits cleanly at Y = -292 (20 LDU mud clearance), tiled completely smooth in Green!
    c45 = 0.70710678
    for sx in (-1, 1):
        # Wider inner vertical fender wall at X = ±70 (spans Z = -60..+60, Y = -284..-164)
        for yf in (-188, -212, -236, -260, -284):
            body.add("3009", Color.GREEN, pos=(sx * 70, yf, 0), rot=rot_y(90), comment="Inner fender support wall 1x6")

        # Flat top clamshell deck (6x6 studs: X in [±70..±190], Z in [-60..+60])
        body.add("3032", Color.GREEN, pos=(sx * 130, -292, -20), comment="Fender crown plate 4x6 front")
        body.add("3795", Color.GREEN, pos=(sx * 130, -292, 40), comment="Fender crown plate 2x6 rear")
        # Completely tiled top deck: Green outer + inner lips, Reddish Brown wooden passenger bench slats + Black grab rail!
        body.add("6636", Color.GREEN, pos=(sx * 80, -300, 0), rot=rot_y(90), comment="Fender inner crown tile 1x6")
        body.add("6636", Color.GREEN, pos=(sx * 100, -300, 0), rot=rot_y(90), comment="Fender mid-inner crown tile 1x6")
        body.add("6636", Color.REDDISH_BROWN, pos=(sx * 120, -300, 0), rot=rot_y(90), comment="Fender passenger bench slat 1")
        body.add("6636", Color.REDDISH_BROWN, pos=(sx * 140, -300, 0), rot=rot_y(90), comment="Fender passenger bench slat 2")
        body.add("2432", Color.BLACK, pos=(sx * 160, -324, 0), rot=rot_y(90), comment="Fender passenger grab rail")
        body.add("3069b", Color.GREEN, pos=(sx * 160, -300, -40), rot=rot_y(90), comment="Fender tile front of rail")
        body.add("3069b", Color.GREEN, pos=(sx * 160, -300, 40), rot=rot_y(90), comment="Fender tile rear of rail")
        body.add("6636", Color.GREEN, pos=(sx * 180, -300, 0), rot=rot_y(90), comment="Fender outer crown tile 1x6")

        # Real click-hinge brackets underneath front & rear fender bends (Z = ±60, Y = -284)
        for sz in (-1, 1):
            body.add("3937", Color.BLACK, pos=(sx * 110, -284, sz * 60), comment="Fender bend hinge base")
            body.add("3937", Color.BLACK, pos=(sx * 150, -284, sz * 60), comment="Fender bend hinge base outer")

        # Smoothly tiled 45° Front Clamshell Skirt (pivoted right at Z = -60, Y = -292, length 4 studs = 80 LDU)
        # Center at 40 LDU down-forward along 45°: dY = +40*c45 = +28.3, dZ = -40*c45 = -28.3
        # Trailing/leading outer surface offset (-8 LDU normal to plate): normal is (-0.707 Z, -0.707 Y)!
        fy = -292.0 + 40.0 * c45
        fz = -60.0 - 40.0 * c45
        body.add("3032", Color.GREEN, pos=(sx * 130, fy, fz), rot=rot_x(45), comment="Front clamshell skirt 4x6")
        # Smooth Green tiles covering the entire 4x6 front skirt (three 2x2 tiles across X = ±90, ±130, ±170 x two rows!)
        for tx in (90, 130, 170):
            for t_along in (-20.0, 20.0):
                ty = fy + t_along * c45 - 8.0 * c45
                tz = fz - t_along * c45 - 8.0 * c45
                body.add("3068b", Color.GREEN, pos=(sx * tx, ty, tz), rot=rot_x(45), comment="Front skirt smooth green tile 2x2")

        # Smoothly tiled 45° Rear Clamshell Skirt (pivoted right at Z = +60, Y = -292, length 4 studs = 80 LDU)
        ry = -292.0 + 40.0 * c45
        rz = 60.0 + 40.0 * c45
        body.add("3032", Color.GREEN, pos=(sx * 130, ry, rz), rot=rot_x(-45), comment="Rear clamshell skirt 4x6")
        for tx in (90, 130, 170):
            for t_along in (-20.0, 20.0):
                ty = ry + t_along * c45 - 8.0 * c45
                tz = rz + t_along * c45 + 8.0 * c45
                body.add("3068b", Color.GREEN, pos=(sx * tx, ty, tz), rot=rot_x(-45), comment="Rear skirt smooth green tile 2x2")

        # Rear Lower Vertical Mudflap (meets bottom of rear 45° skirt seamlessly at Y = -235, Z = +118 -> push out to Z = +146
        # to clear 107mm tire Z_max = +134 cleanly, tied into inner fender wall with a black bracket!)
        body.add("3032", Color.GREEN, pos=(sx * 130, -196, 148), rot=rot_x(-90), comment="Rear lower mudflap 4x6")
        # Smoothly tile the upper half of the rear mudflap in Green (three 2x2 tiles at Y = -216)
        for tx in (90, 130, 170):
            body.add("3068b", Color.GREEN, pos=(sx * tx, -216, 156), rot=rot_x(-90), comment="Rear mudflap smooth tile upper")
        body.add("3068b", Color.GREEN, pos=(sx * 90, -176, 156), rot=rot_x(-90), comment="Rear mudflap smooth tile lower inner")
        if sx > 0:
            body.add("3068b", Color.GREEN, pos=(sx * 130, -176, 156), rot=rot_x(-90), comment="Rear mudflap smooth tile lower mid R")
        # Classic round vintage taillights (Black housing at X=±170 [±150..±190] + Trans-Red + Trans-Orange!)
        body.add("3023", Color.BLACK, pos=(sx * 170, -176, 156), rot=rot_x(-90), comment="Rear taillight housing")
        body.add("6141", Color.TRANS_RED, pos=(sx * 180, -176, 164), rot=rot_x(-90), comment="Rear brake/tail light")
        body.add("6141", Color.TRANS_ORANGE, pos=(sx * 160, -176, 164), rot=rot_x(-90), comment="Rear amber turn signal")
        # Inner mudflap structural bracket tying Z = +148 back to inner fender wall at X = ±70
        body.add("3020", Color.BLACK, pos=(sx * 70, -216, 108), rot=rot_y(90), comment="Rear mudflap support bracket")

    # Classic White vintage German license plate on left rear mudflap (X=-130 -> [-150..-110], flush between inner tile and taillight!)
    body.add("3068b", Color.WHITE, pos=(-130, -176, 156), rot=rot_x(-90), comment="Vintage rear license plate")

    # =========================================================================
    # ASSEMBLE BODYWORK SUBMODELS INTO MAIN PROJECT
    # =========================================================================
    proj.main.step()
    proj.main.add_submodel(
        hood,
        pos=HOOD_HINGE_POS,
        rot=rot_x(-hood_open_deg),
        comment="Hinged Fendt Dieselross green hood",
    )
    proj.main.step()
    proj.main.add_submodel(body, pos=(0, 0, 0), comment="Static bodywork, exhaust, seat & rear fenders")

    return subs
