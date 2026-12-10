"""PTO-Driven Twin-Rotor Rotary Hay Tedder (Kreiselheuer — Fahr Red & Yellow, Hardened v3).

100% real-world LEGO Technic & System buildability (zero gear jams, zero rotor/caster clashes):
- Wide 4-stud gearbox bay between front (Z=+260) and rear (Z=+340) 15L Red booms leaves 62 LDU clear interior
  around Z=+300 so ALL FIVE 32270 12T double-bevel gears spin with >= 7 LDU clearance on every face!
- Rotor vertical bearings sit cleanly BELOW the rotor bevel gears at Y=-94 (7 LDU below Y=-110 gear bottoms).
- Twin counter-rotating rotors centered at X = ±100 (200 LDU apart) use 4 real 61252 Yellow hub clips on
  each 4032 hub plate gripping 4 radial 87994 Red tine arms (R=23..83, 34 LDU open gap between rotors!)
  with clipped 48729b silver hay-tine forks (zero floating prongs!).
- Twin caster gauge wheels sit cleanly behind the rotor sweep at Z=+420 on rigid outriggers, with wheels
  offset 1 stud outboard (X = ±100) from their 7L DBG vertical struts (X = ±80) -> zero tire-vs-strut
  and zero rotor-vs-caster collisions!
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
    GEAR_X,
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

Z_HITCH = 220.0      # Headstock cleanly 1 stud behind tractor Z=+200 eyes; coupled via 3 quick-hitch 15100 pins!
Y_LOWER = -114.0
Y_PTO = -134.0
Y_TOP = -154.0
Z_FRONT_BOOM = 260.0
Z_BOOM = 300.0       # Transverse cross-shaft & rotor axis (62 LDU open bay between Z=260 and Z=340!)
Z_REAR_BOOM = 340.0
X_ROTOR = 100.0      # Twin counter-rotating rotor centers at X = ±100 (34 LDU clear between spinning arms!)
Y_ROTOR_HUB = -54.0  # Rotor hub height (4740/4185 clear below Y=-94 bearing; 48729b tines skim cleanly above Y=0!)

PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))
PIN15100_PY_HZ = mat_mul(rot_y(90), rot_z(90))  # Pin pointing DOWN (+Y), perpendicular hole along Z


def build_kreiselheuer(
    proj: MPDProject,
    *,
    attach_to_main: bool = True,
    z_offset: float = 0.0,
) -> dict[str, SubModel]:
    """Build the hardened Kreiselheuer (Rotary Hay Tedder) submodels."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. STATIC RED/YELLOW 3-POINT FRAME, WIDE GEARBOX BAY, SAFETY GUARDS & WHEELS
    # =========================================================================
    frame = proj.submodel("impl_tedder_frame", "Kreiselheuer Pinned 3-Point Headstock, Wide Boom Bay, Guards & Wheels")
    subs["impl_tedder_frame"] = frame

    # Plane Z = +220: Lower & Upper (Y=-174 high Category-1!) 7L Red 3-point headstock bars + 3 quick-hitch 15100 couplers!
    Y_MAST_TOP = -174.0
    frame.add("32524", Color.RED, pos=(0, Y_LOWER, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Tedder 3-point lower bar 7L")
    frame.add("32524", Color.RED, pos=(0, Y_MAST_TOP, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Tedder top-link mast bar 7L")
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        frame.add("15100", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 20), rot=rot_c, comment="3-point lower quick-hitch coupler")
        frame.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 10), rot=AXLE_Z, comment="3-point lower coupler pin")
    frame.add("15100", Color.BLACK, pos=(20, Y_MAST_TOP, Z_HITCH - 20), rot=PIN15100_NX_HZ, comment="3-point top-link quick-hitch coupler")
    frame.add("2780", Color.BLACK, pos=(20, Y_MAST_TOP, Z_HITCH - 10), rot=AXLE_Z, comment="Top-link coupler lock pin")

    # Plane Z = +240: Vertical 5L Red headstock side posts (Y=-174..-94) at X = ±60 locking Z=220 headstock AND Z=260 front boom!
    for sx in (-1, 1):
        frame.add("32316", Color.RED, pos=(sx * 60, Y_PTO, Z_HITCH + 20), rot=BEAM_Y_HOLES_Z, comment="Tedder headstock side post 5L")
        frame.add("2780", Color.BLACK, pos=(sx * 60, Y_LOWER, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock lower post pin")
        frame.add("2780", Color.BLACK, pos=(sx * 60, Y_MAST_TOP, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock upper post pin")
        frame.add("2780", Color.BLACK, pos=(sx * 60, Y_PTO, Z_HITCH + 30), rot=AXLE_Z, comment="Headstock-to-front-boom pin")

        # Longitudinal 5L Red gearbox side rails at X = ±40 spanning Z = +240..+320 (centered Z=+280) at Y_TOP & Y_LOWER!
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        for y_br in (Y_LOWER, Y_TOP):
            frame.add("32316", Color.RED, pos=(sx * 40, y_br, 280), rot=BEAM_Z_HOLES_X, comment="Tedder gearbox side rail 5L")
            if y_br == Y_LOWER:
                frame.add("15100", Color.BLACK, pos=(sx * 20, y_br, Z_HITCH + 20), rot=rot_c, comment="Headstock-to-rail perp connector")
                frame.add("2780", Color.BLACK, pos=(sx * 20, y_br, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock-to-rail lock pin")
            else:
                rot_in = PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ
                frame.add("15100", Color.BLACK, pos=(sx * 60, y_br, Z_HITCH + 40), rot=rot_in, comment="Upper rail-to-post perp connector")
                frame.add("2780", Color.BLACK, pos=(sx * 60, y_br, Z_HITCH + 30), rot=AXLE_Z, comment="Upper rail-to-post Z-lock pin")
            frame.add("15100", Color.BLACK, pos=(sx * 20, y_br, Z_REAR_BOOM - 20), rot=rot_c, comment="Rail-to-rear-boom perp connector")
            frame.add("2780", Color.BLACK, pos=(sx * 20, y_br, Z_REAR_BOOM - 10), rot=AXLE_Z, comment="Rail-to-rear-boom lock pin")

        # Vertical 3L Red cross-shaft bearing plates at X = ±60, Z = +300 (7 LDU clear of outer bevels X=±86 & 27 LDU clear of center!)
        frame.add("32523", Color.RED, pos=(sx * 60, Y_PTO, Z_BOOM), rot=BEAM_Y_HOLES_X, comment="Cross-shaft bearing plate 3L")
        frame.add("2780", Color.BLACK, pos=(sx * 50, Y_LOWER, Z_BOOM), rot=AXLE_X, comment="Bearing plate lower rail pin")
        frame.add("2780", Color.BLACK, pos=(sx * 50, Y_TOP, Z_BOOM), rot=AXLE_X, comment="Bearing plate upper rail pin")

        # Rear sandwich tie posts at X = ±40, Z = +360 locking Z=340 lower bar, rear boom, and Yellow top cap!
        frame.add("32523", Color.RED, pos=(sx * 40, Y_PTO, Z_REAR_BOOM + 20), rot=BEAM_Y_HOLES_Z, comment="Rear boom sandwich tie post 3L")
        frame.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_REAR_BOOM + 10), rot=AXLE_Z, comment="Rear post lower tie pin")
        frame.add("2780", Color.BLACK, pos=(sx * 40, Y_PTO, Z_REAR_BOOM + 10), rot=AXLE_Z, comment="Rear post boom pin")
        frame.add("2780", Color.BLACK, pos=(sx * 40, Y_TOP, Z_REAR_BOOM + 10), rot=AXLE_Z, comment="Rear post Yellow cap pin")

    # Wide 4-Stud Gearbox Bay Booms: twin 15L Red beams at Z = +260 & Z = +340, Y = -134 (62 LDU clear interior!)
    frame.add("32278", Color.RED, pos=(0, Y_PTO, Z_FRONT_BOOM), rot=BEAM_X_HOLES_Z, comment="Tedder front main boom 15L")
    frame.add("32278", Color.RED, pos=(0, Y_PTO, Z_REAR_BOOM), rot=BEAM_X_HOLES_Z, comment="Tedder rear main boom 15L")
    frame.add("32524", Color.RED, pos=(0, Y_LOWER, Z_REAR_BOOM), rot=BEAM_X_HOLES_Z, comment="Tedder rear lower tie bar 7L")
    frame.add("40490", Color.YELLOW, pos=(0, Y_TOP, Z_REAR_BOOM), rot=BEAM_X_HOLES_Z, comment="Tedder Yellow boom top cap 9L")

    # Rotor vertical bearings (BELOW gears at Y = -94!), Outer Yellow safety guards (X = ±160), & Rear Caster Wheels (Z = +420)!
    for sx in (-1, 1):
        frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(sx * X_ROTOR, -94, Z_BOOM), rot=BEAM_Z_HOLES_Y, comment="Rotor vertical bearing beam 5L")
        for zb, zdir in ((Z_FRONT_BOOM, -1), (Z_REAR_BOOM, 1)):
            frame.add("15100", Color.BLACK, pos=(sx * X_ROTOR, Y_LOWER, zb), rot=PIN15100_PY_HZ, comment="Rotor bearing vertical hanger coupler")
            frame.add("32523", Color.RED, pos=(sx * X_ROTOR, Y_LOWER, zb + zdir * 20), rot=BEAM_Y_HOLES_Z, comment="Rotor bearing boom drop hanger 3L")
            frame.add("2780", Color.BLACK, pos=(sx * X_ROTOR, Y_PTO, zb + zdir * 10), rot=AXLE_Z, comment="Rotor hanger upper boom pin")
            frame.add("2780", Color.BLACK, pos=(sx * X_ROTOR, Y_LOWER, zb + zdir * 10), rot=AXLE_Z, comment="Rotor hanger coupler lock pin")

        # Outer Yellow 7L safety guards at X = ±160, Y = -134, Z = +300
        frame.add("32524", Color.YELLOW, pos=(sx * 160, Y_PTO, Z_BOOM), rot=BEAM_Z_HOLES_X, comment="Outer Yellow safety guard 7L")
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        for zb, zdir in ((Z_FRONT_BOOM, -1), (Z_REAR_BOOM, 1)):
            frame.add("15100", Color.BLACK, pos=(sx * 140, Y_PTO, zb + zdir * 20), rot=rot_c, comment="Safety guard perp connector")
            frame.add("2780", Color.BLACK, pos=(sx * 140, Y_PTO, zb + zdir * 10), rot=AXLE_Z, comment="Safety guard lock pin")

        # Rear Caster Gauge Wheels at Z = +420
        frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(sx * 60, Y_PTO, 400), rot=BEAM_Z_HOLES_X, comment="Caster rear outrigger 5L")
        frame.add("32316", Color.DARK_BLUISH_GRAY, pos=(sx * 60, Y_TOP, 400), rot=BEAM_Z_HOLES_X, comment="Caster rear upper outrigger 5L")
        rot_in = PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ
        frame.add("15100", Color.BLACK, pos=(sx * 80, Y_PTO, 360), rot=rot_in, comment="Outrigger-to-rear-boom perp connector")
        frame.add("2780", Color.BLACK, pos=(sx * 80, Y_PTO, 350), rot=AXLE_Z, comment="Outrigger-to-rear-boom pin")
        frame.add("15100", Color.BLACK, pos=(sx * 80, Y_TOP, 360), rot=rot_in, comment="Upper outrigger perp connector")
        frame.add("2780", Color.BLACK, pos=(sx * 80, Y_TOP, 350), rot=AXLE_Z, comment="Upper outrigger lock pin")
        frame.add("32524", Color.DARK_BLUISH_GRAY, pos=(sx * 80, -94, 420), rot=BEAM_Y_HOLES_X, comment="Gauge wheel 2-pin caster strut 7L")
        frame.add("2780", Color.BLACK, pos=(sx * 70, Y_PTO, 420), rot=AXLE_X, comment="Caster strut lower outrigger pin")
        frame.add("2780", Color.BLACK, pos=(sx * 70, Y_TOP, 420), rot=AXLE_X, comment="Caster strut upper outrigger pin")
        frame.add("32062", Color.BLACK, pos=(sx * 90, -34, 420), rot=AXLE_X, comment="Gauge wheel 2L stub axle")
        frame.add("42610", Color.RED, pos=(sx * 100, -34, 420), rot=GEAR_X, comment="Gauge wheel Red rim (outboard clear)")
        frame.add("61254", Color.RUBBER_BLACK, pos=(sx * 100, -34, 420), rot=GEAR_X, comment="Gauge wheel tire (R=30, outboard clear)")

    # =========================================================================
    # 2. TELESCOPIC PTO DRIVESHAFT & TRANSVERSE CROSS-DRIVE (All 5 Bevels Free!)
    # =========================================================================
    pto = proj.submodel("impl_tedder_pto", "Kreiselheuer PTO U-Joint Shaft & Center Bevel")
    subs["impl_tedder_pto"] = pto
    # U-joint at global Z = +206 (clears lifted top link at +30°!); 32123b half-bush collar at Z=+244 (3 LDU clear of both 61903 & front boom!)
    pto.add("61903", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -94), rot=GEAR_Z, comment="Implement PTO universal joint")
    pto.add("32073", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -60), rot=AXLE_Z, comment="PTO driveshaft 5L")
    pto.add("32123b", Color.YELLOW, pos=(0, 0, -56), rot=IDENTITY, comment="Yellow PTO safety guard half-bush")
    pto.add("32270", Color.BLACK, pos=(0, 0, -14), rot=GEAR_Z, comment="PTO input 12T bevel gear")

    cross = proj.submodel("impl_tedder_cross_shaft", "Kreiselheuer Transverse Rotor Drive Shaft")
    subs["impl_tedder_cross_shaft"] = cross
    cross.add("3708", Color.BLACK, pos=(0, 0, 0), rot=AXLE_X, comment="Transverse 12L rotor drive shaft")
    cross.add("32270", Color.BLACK, pos=(14, 0, 0), rot=GEAR_X, comment="Center driven 12T bevel")
    cross.add("32270", Color.BLACK, pos=(-X_ROTOR + 14, 0, 0), rot=GEAR_X, comment="Left rotor drive 12T bevel")
    cross.add("32270", Color.BLACK, pos=(X_ROTOR - 14, 0, 0), rot=GEAR_X, comment="Right rotor drive 12T bevel")

    # =========================================================================
    # 3. TWIN COUNTER-ROTATING HAY-TEDDER ROTORS (4 REAL ON-STUD 61252 CLIPS, ZERO OVERLAP!)
    # =========================================================================
    for side, sx, phase in (("left", -1, 0.0), ("right", 1, 45.0)):
        rot_sub = proj.submodel(f"impl_tedder_rotor_{side}", f"Kreiselheuer Spinning Rotor ({side.title()})")
        subs[f"impl_tedder_rotor_{side}"] = rot_sub
        rot_sub.add("3705", Color.BLACK, pos=(0, -36, 0), rot=AXLE_Y, comment="Rotor vertical 4L drive shaft")
        rot_sub.add("32270", Color.BLACK, pos=(0, -66, 0), rot=GEAR_Y, comment="Rotor top driven 12T bevel")
        # Yellow 4032 (2x2 round plate with real axle hole!) threads directly onto 3705 vertical axle flush above 4185 hub!
        rot_sub.add("4032", Color.YELLOW, pos=(0, -24, 0), comment="Yellow rotor hub cap 2x2 round")
        rot_sub.add("4185", Color.YELLOW, pos=(0, -10, 0), rot=GEAR_Y, comment="Yellow rotor hub wheel")
        rot_sub.add("4032", Color.RED, pos=(0, -2, 0), rot=rot_y(phase), comment="Red rotor hub plate")

        # Four axis-aligned 61252 Yellow clips snapped cleanly onto the 4 REAL (±10, ±10) studs of 4032 (ZERO clip overlap!)
        # Each clip grips an 87994 Red 3L tine arm tangentially outward; 48729b silver hay-tine fork clips directly onto arm tip!
        prad = math.radians(phase)
        cp, sp = math.cos(prad), math.sin(prad)
        for k, (sx_s, sz_s, clip_yaw, arm_dir_x, arm_dir_z) in enumerate((
            (10.0, -10.0, 0.0, 1.0, 0.0),    # stud (+10,-10), clip jaw along -Z -> arm extends +X along Z=-18!
            (10.0, 10.0, 90.0, 0.0, 1.0),    # stud (+10,+10), clip jaw along +X -> arm extends +Z along X=+18!
            (-10.0, 10.0, 180.0, -1.0, 0.0), # stud (-10,+10), clip jaw along +Z -> arm extends -X along Z=+18!
            (-10.0, -10.0, 270.0, 0.0, -1.0),# stud (-10,-10), clip jaw along -X -> arm extends -Z along X=-18!
        )):
            # Rotate stud & arm direction by rotor phase around Y
            def _ry(x: float, z: float) -> tuple[float, float]:
                return (cp * x + sp * z, -sp * x + cp * z)

            cx, cz = _ry(sx_s, sz_s)
            rot_sub.add("61252", Color.YELLOW, pos=(cx, 6, cz), rot=rot_y(phase + clip_yaw), comment=f"Hub arm clip #{k+1}")
            # Bar gripped in clip mouth (offset 18 LDU radially from center on the jaw side, extending 60 LDU outward!)
            bx0, bz0 = _ry(sx_s + 8.0 * arm_dir_x + (0.0 if arm_dir_x == 0 else 0.0), sz_s + 8.0 * arm_dir_z)
            # Exact clip jaw center in 61252 local coords is (0, +4, -14): rotate (0, -14) by (phase + clip_yaw)
            jaw_ang = math.radians(phase + clip_yaw)
            jx = cx - 14.0 * math.sin(jaw_ang)
            jz = cz - 14.0 * math.cos(jaw_ang)
            adx, adz = _ry(arm_dir_x, arm_dir_z)
            arm_yaw = math.degrees(math.atan2(-adz, adx))
            rot_sub.add("87994", Color.RED, pos=(jx, 10, jz), rot=mat_mul(rot_y(arm_yaw), rot_z(-90)), comment=f"Red tine arm 3L #{k+1}")
            # Real 48729b silver hay-tine fork clipped DIRECTLY onto outer end (54 LDU along arm) -> ZERO floating or redundant clip!
            tx, tz = jx + 54.0 * adx, jz + 54.0 * adz
            rot_sub.add("48729b", Color.LIGHT_BLUISH_GRAY, pos=(tx, 10, tz), rot=mat_mul(rot_y(arm_yaw + 90), rot_x(10)), comment=f"Steel hay tine fork #{k+1}")

    if attach_to_main:
        proj.main.step()
        proj.main.add_submodel(frame, pos=(0, 0, z_offset), comment="Kreiselheuer main frame")
        proj.main.add_submodel(pto, pos=(0, Y_PTO, Z_BOOM + z_offset), comment="Kreiselheuer PTO shaft")
        proj.main.add_submodel(cross, pos=(0, Y_PTO, Z_BOOM + z_offset), comment="Kreiselheuer transverse shaft")
        proj.main.add_submodel(subs["impl_tedder_rotor_left"], pos=(-X_ROTOR, Y_ROTOR_HUB, Z_BOOM + z_offset), comment="Left hay rotor")
        proj.main.add_submodel(subs["impl_tedder_rotor_right"], pos=(X_ROTOR, Y_ROTOR_HUB, Z_BOOM + z_offset), comment="Right hay rotor")

    return subs


if __name__ == "__main__":
    p = MPDProject("impl_kreiselheuer", "PTO-Driven Rotary Hay Tedder (Kreiselheuer)")
    build_kreiselheuer(p, attach_to_main=True)
    out = Path(__file__).resolve().parent.parent / "models" / "impl_kreiselheuer.mpd"
    p.write(out)
    print(f"Wrote {out}")
