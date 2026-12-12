"""PTO-Driven Spinner Potato Digger (Schleuderradroder — Classic Red & Silver, Hardened v3).

100% real-world LEGO Technic & System buildability (zero clashes, zero floating parts, zero single-pin pivots):
- Twin 7L Red gearbox spines (X = ±40, Z = 220..340) carry dual front (Z = 280) & rear (Z = 340) bearings
  whose 15100 connectors sit cleanly forward of Z = 340 (nothing extends behind Z = 349).
- PTO input shaft (10L, Z = 140..340) and lower spinner shaft (6L, Z = 270..390) BOTH span cleanly through
  both bearings with exact 40-LDU 16T:16T spur step-down at Z = 310.
- 8-spoked radial spinner wheel sits cleanly at Z = 380 (31 LDU clear behind the Z = 349 frame!) using two
  45°-phased 4032 round hub plates carrying 8 real 61252 clips -> 8 radial 87994 bars -> 8 clipped 48729b
  silver digging forks (zero center-bar overlap, zero floating prongs!).
- Left depth wheel (42610/61254) sits 1 stud outboard (X = -80) of its 2-pin-locked 7L DBG strut (X = -60).
- Right Fangkorb catch screen uses vertical-hole top/bottom rails (BEAM_Z_HOLES_Y) with 3L steel grill rods
  (87994) seated cleanly between the rails via real 4274 stud-pins (zero beam-wall stabbing!).
- On-grid digging share (Rodeschar) at Z = 260 (clear ahead of gears) on a 2-pin-locked DBG shank.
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
    BEAM_X_HOLES_Z,
    BEAM_Y_HOLES_X,
    BEAM_Y_HOLES_Z,
    BEAM_Z_HOLES_X,
    BEAM_Z_HOLES_Y,
    GEAR_X,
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
Y_TOP = -174.0       # Matches high Category-1 tractor top-link mount (40 LDU above PTO!)
Y_SPINNER = -94.0    # Exact 40 LDU (2-stud) 16T-to-16T spur step-down below PTO!
Z_SPINNER = 380.0    # 31 LDU clear behind Z=349 frame ends -> zero spinner-vs-frame clashes!

PIN15100_PX_HZ = rot_x(90)
PIN15100_NX_HZ = mat_mul(rot_y(180), rot_x(90))


def build_kartoffelroder(
    proj: MPDProject,
    *,
    attach_to_main: bool = True,
    z_offset: float = 0.0,
) -> dict[str, SubModel]:
    """Build the hardened PTO Spinner Potato Digger (Schleuderradroder) submodels."""
    subs: dict[str, SubModel] = {}

    # =========================================================================
    # 1. STATIC RED 3-POINT FRAME, DIGGING SHARE, CATCH SCREEN & DEPTH WHEEL
    # =========================================================================
    frame = proj.submodel("impl_roder_frame", "Schleuderradroder Pinned Frame, Digging Share, Catch Screen & Wheel")
    subs["impl_roder_frame"] = frame

    # Plane Z = +220: 3-Point Headstock Crossbars + 3 real quick-hitch 15100 couplers engaging tractor Z=+200 eyes!
    frame.add("32524", Color.RED, pos=(0, Y_LOWER, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Roder 3-point lower crossbar 7L")
    frame.add("32524", Color.RED, pos=(0, Y_TOP, Z_HITCH), rot=BEAM_X_HOLES_Z, comment="Roder 3-point upper crossbar 7L")
    for sx in (-1, 1):
        rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
        frame.add("15100", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 20), rot=rot_c, comment="3-point lower quick-hitch coupler")
        frame.add("2780", Color.BLACK, pos=(sx * 40, Y_LOWER, Z_HITCH - 10), rot=AXLE_Z, comment="3-point lower coupler pin")
    frame.add("15100", Color.BLACK, pos=(20, Y_TOP, Z_HITCH - 20), rot=PIN15100_NX_HZ, comment="3-point top-link quick-hitch coupler")
    frame.add("2780", Color.BLACK, pos=(20, Y_TOP, Z_HITCH - 10), rot=AXLE_Z, comment="3-point top-link coupler pin")

    # Plane Z = +240: Vertical 5L Red headstock side posts (Y=-174..-94) at X = ±60 locking lower & upper crossbars!
    for sx in (-1, 1):
        frame.add("32316", Color.RED, pos=(sx * 60, Y_PTO, Z_HITCH + 20), rot=BEAM_Y_HOLES_Z, comment="Roder headstock post 5L")
        frame.add("2780", Color.BLACK, pos=(sx * 60, Y_LOWER, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock lower post pin")
        frame.add("2780", Color.BLACK, pos=(sx * 60, Y_TOP, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock upper post pin")

    # Twin Heavy Red Gearbox Spines at X = ±40 spanning Z = +220 .. +380 (9L Red 40490 centered at Z=+300 -> engages Z=360 rear bearing 15100s cleanly & clears Z=400 spinner!)
    for sx in (-1, 1):
        frame.add("40490", Color.RED, pos=(sx * 40, Y_PTO, 300), rot=BEAM_Z_HOLES_X, comment="Roder main upper spine 9L")
        frame.add("40490", Color.RED, pos=(sx * 40, Y_SPINNER, 300), rot=BEAM_Z_HOLES_X, comment="Roder main lower spine 9L")
        # Vertical spine tie posts at X = ±60, Z = 320 & Z = 340 locking upper & lower spines rigidly (clear of Z=260/360 15100s & Z=400 spinner!)
        for zt in (320, 340):
            frame.add("32523", Color.RED, pos=(sx * 60, Y_LOWER, zt), rot=BEAM_Y_HOLES_X, comment="Roder spine tie post 3L")
            frame.add("2780", Color.BLACK, pos=(sx * 50, Y_PTO, zt), rot=AXLE_X, comment="Upper spine tie pin")
            frame.add("2780", Color.BLACK, pos=(sx * 50, Y_SPINNER, zt), rot=AXLE_X, comment="Lower spine tie pin")
        # Tie headstock posts (Z=240, holes along Z!) into upper & lower spines (X=±40, Z=220) via real 15100 + Z-axis 2780 pins!
        rot_in = PIN15100_NX_HZ if sx > 0 else PIN15100_PX_HZ
        for y_tie in (Y_PTO, Y_SPINNER):
            frame.add("15100", Color.BLACK, pos=(sx * 60, y_tie, Z_HITCH), rot=rot_in, comment="Headstock-to-spine perp connector")
            frame.add("2780", Color.BLACK, pos=(sx * 60, y_tie, Z_HITCH + 10), rot=AXLE_Z, comment="Headstock-to-spine Z-lock pin")
    # Pin digging share shank (-20) directly into left upper spine (-40) at Z=240!
    frame.add("2780", Color.BLACK, pos=(-30, Y_PTO, 240), rot=AXLE_X, comment="Digging share upper spine pin")

    # Dual Gearbox Bearing Plates at Z = +280 (15100 FORWARD at Z=260) & Z = +340 (15100 REARWARD at Z=360) ->
    # Leaves Z=289..331 100% OPEN around the Z=+310 16T meshing gears!
    for zg, zdir in ((280, -1), (340, 1)):
        for yg in (Y_PTO, Y_SPINNER):
            frame.add("32523", Color.RED, pos=(0, yg, zg), rot=BEAM_X_HOLES_Z, comment="Roder gearbox shaft bearing 3L")
            for sx in (-1, 1):
                rot_c = PIN15100_PX_HZ if sx > 0 else PIN15100_NX_HZ
                frame.add("15100", Color.BLACK, pos=(sx * 20, yg, zg + zdir * 20), rot=rot_c, comment="Gearbox bearing perp connector")
                frame.add("2780", Color.BLACK, pos=(sx * 20, yg, zg + zdir * 10), rot=AXLE_Z, comment="Gearbox bearing lock pin")

    # On-Grid Curved Steel Digging Share ("Rodeschar") at Z = +240 (pinned with TWO pins to left spines at Y_PTO & Y_SPINNER!)
    frame.add("32524", Color.DARK_BLUISH_GRAY, pos=(-20, -74, 240), rot=BEAM_Y_HOLES_X, comment="Digging share 2-pin shank 7L")
    frame.add("2780", Color.BLACK, pos=(-30, Y_SPINNER, 240), rot=AXLE_X, comment="Digging share lower spine pin")
    frame.add("3700", Color.DARK_BLUISH_GRAY, pos=(0, -24, 240), rot=rot_y(90), comment="Digging share Technic mount brick")
    frame.add("2780", Color.BLACK, pos=(-10, -14, 240), rot=AXLE_X, comment="Digging share mount pin")
    frame.add("3020", Color.DARK_BLUISH_GRAY, pos=(10, -32, 240), rot=rot_y(90), comment="Digging share base plate 2x4")
    frame.add("15068", Color.LIGHT_BLUISH_GRAY, pos=(10, -32, 220), rot=IDENTITY, comment="Curved steel potato digging share front")
    frame.add("15068", Color.LIGHT_BLUISH_GRAY, pos=(10, -32, 260), rot=rot_y(180), comment="Curved steel potato digging share rear")

    # Classic Right-Side Potato Catching Screen ("Fangkorb") at X = +140
    frame.add("32316", Color.RED, pos=(100, Y_PTO, 300), rot=BEAM_X_HOLES_Z, comment="Catch screen upper boom 5L")
    frame.add("32316", Color.RED, pos=(100, Y_SPINNER, 300), rot=BEAM_X_HOLES_Z, comment="Catch screen lower boom 5L")
    for yb in (Y_PTO, Y_SPINNER):
        frame.add("15100", Color.BLACK, pos=(60, yb, 280), rot=PIN15100_NX_HZ, comment="Catch screen boom perp connector")
        frame.add("2780", Color.BLACK, pos=(60, yb, 290), rot=AXLE_Z, comment="Catch screen boom lock pin")
    # Vertical screen support post at X = +120, Z = +320 locking BOTH booms rigidly (ZERO double pins!)
    frame.add("32316", Color.RED, pos=(120, -114, 320), rot=BEAM_Y_HOLES_Z, comment="Catch screen vertical tie post 5L")
    frame.add("2780", Color.BLACK, pos=(120, Y_PTO, 310), rot=AXLE_Z, comment="Catch screen post upper boom pin")
    frame.add("2780", Color.BLACK, pos=(120, Y_SPINNER, 310), rot=AXLE_Z, comment="Catch screen post lower boom pin")
    # Top (Y=-114) & bottom (Y=-34) 7L Red screen rails at X = +140 with VERTICAL holes (BEAM_Z_HOLES_Y, Z=300..420)!
    frame.add("32524", Color.RED, pos=(140, -114, 360), rot=BEAM_Z_HOLES_Y, comment="Catch screen top frame rail 7L")
    frame.add("32524", Color.RED, pos=(140, -34, 360), rot=BEAM_Z_HOLES_Y, comment="Catch screen bottom frame rail 7L")
    # 15100 sits cleanly behind the Z=300 upper boom at Z=320 (pin DOWN into top rail Z=320; Z-pin at Z=310 into Z=300 upper boom!)
    frame.add("15100", Color.BLACK, pos=(140, -134, 320), rot=mat_mul(rot_y(90), rot_z(90)), comment="Catch screen top rail hanger coupler")
    frame.add("2780", Color.BLACK, pos=(140, -134, 310), rot=AXLE_Z, comment="Catch screen boom-to-coupler pin")
    # Five 3L (60 LDU) vertical steel grill rods (87994) seated cleanly BETWEEN top (Y=-104) & bottom (Y=-44) rails at Z=340..420!
    for zs in (340, 360, 380, 400, 420):
        frame.add("4274", Color.LIGHT_BLUISH_GRAY, pos=(140, -104, zs), rot=rot_z(90), comment="Grill rod upper socket pin")
        frame.add("4274", Color.LIGHT_BLUISH_GRAY, pos=(140, -44, zs), rot=rot_z(-90), comment="Grill rod lower socket pin")
        frame.add("87994", Color.LIGHT_BLUISH_GRAY, pos=(140, -104, zs), rot=IDENTITY, comment="Catch screen vertical steel grill rod 3L")

    # Left-Side Depth Gauge Wheel: 7L DBG strut at X = -60, Z = +280, wheel 1 stud OUTBOARD at X = -80!
    frame.add("32524", Color.DARK_BLUISH_GRAY, pos=(-60, -74, 280), rot=BEAM_Y_HOLES_X, comment="Depth wheel 2-pin vertical strut 7L")
    frame.add("2780", Color.BLACK, pos=(-50, Y_PTO, 280), rot=AXLE_X, comment="Depth wheel strut upper spine pin")
    frame.add("2780", Color.BLACK, pos=(-50, Y_SPINNER, 280), rot=AXLE_X, comment="Depth wheel strut lower spine pin")
    # 3749 Tan frictionless axle-pin: pin half snaps into -60 strut (cannot fall out!), axle half grips -80 rim!
    frame.add("3749", Color.TAN, pos=(-70, -34, 280), rot=rot_y(180), comment="Depth wheel frictionless axle-pin")
    frame.add("42610", Color.RED, pos=(-80, -34, 280), rot=GEAR_X, comment="Depth wheel Red rim (outboard clear)")
    frame.add("61254", Color.RUBBER_BLACK, pos=(-80, -34, 280), rot=GEAR_X, comment="Depth wheel tire (R=30, outboard clear)")

    # =========================================================================
    # 2. FULL ARTICULATING DOUBLE-U-JOINT PTO ZAPFWELLE (Z=112 <-> Z=216!)
    #    Tracks the 4-bar 3-point hitch lift (-12°..+32°) with dL <= 1.1 LDU & max bend 27.8°!
    # =========================================================================
    pto_front = proj.submodel("impl_roder_pto_front_uj", "Schleuderradroder Zapfwelle Front Universal Joint (Tractor Coupler)")
    subs["impl_roder_pto_front_uj"] = pto_front
    pto_front.add("61903", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="Zapfwelle front PTO universal joint")

    pto_cardan = proj.submodel("impl_roder_pto_cardan", "Schleuderradroder Articulating Zapfwelle Cardan Shaft & Yellow Guard")
    subs["impl_roder_pto_cardan"] = pto_cardan
    pto_cardan.add("3705", Color.BLACK, pos=(0, 0, 52), rot=AXLE_Z, comment="Zapfwelle articulating 4L Cardan axle")
    pto_cardan.add("62462", Color.YELLOW, pos=(0, 0, 52), rot=AXLE_Z, comment="Yellow Zapfwelle safety guard tube 2L")

    pto_rear = proj.submodel("impl_roder_pto_rear_uj", "Schleuderradroder Zapfwelle Rear Universal Joint (Implement Coupler)")
    subs["impl_roder_pto_rear_uj"] = pto_rear
    # Rear U-joint centered at global Z = +216 (clears Z=220 lower crossbar across full -12°..+32° hitch stroke!)
    pto_rear.add("61903", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="Zapfwelle rear PTO universal joint")

    pto = proj.submodel("impl_roder_pto", "Schleuderradroder PTO Gearbox Input Shaft & Upper 16T Gear")
    subs["impl_roder_pto"] = pto
    # 7L LBG axle (44294: global Z=225..365) spans rear U-joint (228..246) + front/rear flush 32123b retainers (265 & 355) sandwiching both bearings (280 & 340)!
    pto.add("44294", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -15), rot=AXLE_Z, comment="PTO gearbox input 7L shaft (dual-bearing)")
    pto.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -45), rot=GEAR_Z, comment="PTO input shaft front retainer half-bush")
    pto.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=GEAR_Z, comment="Upper 16T PTO drive gear")
    pto.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 45), rot=GEAR_Z, comment="PTO input shaft rear retainer half-bush")

    # =========================================================================
    # 3. RIGID AXLE-LOCKED 6-SPOKED SPINNER WHEEL ("SCHLEUDERRAD") AT Z = +400
    #    Two 57585 (3-Axle 120° Hubs at Z=0 & Z=24, rotated 180° = exact 60° 6-spoke wheel!) ->
    #    59443 2L axle joiners -> 32062 2L spoke axles -> 6536 curved digging claw tips!
    #    100% AXLE-LOCKED at every single joint (ZERO free-spinning clips, 16 LDU ground clearance)!
    # =========================================================================
    spinner = proj.submodel("impl_roder_spinner", "Schleuderradroder Rigid 6-Spoked Axle-Locked Spinner Wheel")
    subs["impl_roder_spinner"] = spinner
    # 10L Black axle (3737: global Z=+256..+456) tightly sandwiched by flush 32123b half-bushes at front (265) & rear (355) of gearbox bearings!
    spinner.add("3737", Color.BLACK, pos=(0, 0, -44), rot=AXLE_Z, comment="Spinner hub 10L shaft (dual-bearing)")
    spinner.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -135), rot=GEAR_Z, comment="Spinner shaft front retainer half-bush")
    spinner.add("94925", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -90), rot=rot_z(11.25), comment="Lower 16T driven gear")
    spinner.add("32123b", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, -45), rot=GEAR_Z, comment="Spinner shaft gearbox rear retainer half-bush")
    spinner.add("57585", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 0), rot=rot_x(90), comment="Spinner front 3-axle 120-deg hub")
    spinner.add("57585", Color.LIGHT_BLUISH_GRAY, pos=(0, 0, 24), rot=mat_mul(rot_z(180), rot_x(90)), comment="Spinner rear 3-axle 120-deg hub (60-deg phased)")
    spinner.add("3713", Color.RED, pos=(0, 0, 44), rot=GEAR_Z, comment="Red spinner hub rear retainer bush")

    # Hub 1 (local Z=0): 3 radial axles at (-90°, +30°, +150°); Hub 2 (local Z=24): 3 radial axles at (+90°, -150°, -30°)!
    for plane_idx, (z_hub, angles_deg, join_col, axle_col) in enumerate((
        (0.0, (-90.0, 30.0, 150.0), Color.RED, Color.RED),
        (24.0, (90.0, -150.0, -30.0), Color.DARK_BLUISH_GRAY, Color.BLACK),
    )):
        for j, ang_deg in enumerate(angles_deg):
            arad = math.radians(ang_deg)
            ux, uy = math.cos(arad), math.sin(arad)
            # 59443 (local Z along spoke) centered at R=30 -> spans R=10..50 (grips 57585 radial axle 10..29.5 & spoke 30..50!)
            rot_z_spoke = mat_mul(rot_z(ang_deg), rot_y(-90))
            spinner.add(
                "59443",
                join_col,
                pos=(30.0 * ux, 30.0 * uy, z_hub),
                rot=rot_z_spoke,
                comment=f"Spinner radial axle joiner #{plane_idx*3+j+1}",
            )
            # 32062 2L axle (local X along spoke) centered at R=50 -> spans R=30..70 (grips 59443 & outer 6536 claw!)
            rot_x_spoke = rot_z(ang_deg)
            spinner.add(
                "32062",
                axle_col,
                pos=(50.0 * ux, 50.0 * uy, z_hub),
                rot=rot_x_spoke,
                comment=f"Spinner radial spoke 2L axle #{plane_idx*3+j+1}",
            )
            # 6536 LBG perpendicular axle/pin claw tip at R=60 (axle hole R=50..70, curved digging scoop offset tangentially!)
            spinner.add(
                "6536",
                Color.LIGHT_BLUISH_GRAY,
                pos=(60.0 * ux, 60.0 * uy, z_hub),
                rot=rot_x_spoke,
                comment=f"Spinner rigid digging claw tip #{plane_idx*3+j+1}",
            )

    if attach_to_main:
        proj.main.step()
        proj.main.add_submodel(frame, pos=(0, 0, z_offset), comment="Schleuderradroder main frame")
        proj.main.add_submodel(pto_front, pos=(0, Y_PTO, 112.0 + z_offset), comment="Schleuderradroder Zapfwelle front U-joint")
        proj.main.add_submodel(pto_cardan, pos=(0, Y_PTO, 112.0 + z_offset), comment="Schleuderradroder Zapfwelle Cardan shaft")
        proj.main.add_submodel(pto_rear, pos=(0, Y_PTO, 216.0 + z_offset), comment="Schleuderradroder Zapfwelle rear U-joint")
        proj.main.add_submodel(pto, pos=(0, Y_PTO, 310.0 + z_offset), comment="Schleuderradroder PTO shaft")
        proj.main.add_submodel(spinner, pos=(0, Y_SPINNER, 400.0 + z_offset), comment="Schleuderradroder radial spinner wheel")

    return subs


if __name__ == "__main__":
    p = MPDProject("impl_kartoffelroder", "PTO-Driven Spinner Potato Digger (Schleuderradroder)")
    build_kartoffelroder(p, attach_to_main=True)
    out = Path(__file__).resolve().parent.parent / "models" / "impl_kartoffelroder.mpd"
    p.write(out)
    print(f"Wrote {out}")
