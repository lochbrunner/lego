#!/usr/bin/env python3
"""Import the v2 Open-Frame Fendt Dieselross F24 + Mähbalken into Blender 5.3,
wire up live ZYX kinematic drivers for ALL 5 mechanisms (exposed side drag-link steering,
drivetrain/PTO/2-cyl engine, folding & reciprocating Mähbalken, worm-gear 3-point hitch,
and hinged stepped bonnet), keyframe a 240-frame demo simulation, save
save fendt_dieselross/sim/fendt_dieselross_rigged.blend, and render 6 high-res showcase views.

Usage:
    blender --background --python fendt_dieselross/rig_tractor.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.blender_rig_utils import add_driver, add_multi_driver, define_prop, find_submodel_empty, prep_zyx_empty
from lib.render_scene import (
    check_collisions,
    clear_scene,
    compute_world_bounds,
    configure_render,
    ensure_importldraw_enabled,
    get_lego_meshes,
    make_framed_camera,
    setup_studio,
)


def build_kinematic_rig(studio_col: bpy.types.Collection, max_v: Vector) -> bpy.types.Object:
    """Create CTRL_Fendt_Dieselross control Empty with 6 interactive sliders and wire all ZYX drivers."""
    ctrl = bpy.data.objects.new("CTRL_Fendt_Dieselross", None)
    ctrl.empty_display_type = "SPHERE"
    ctrl.empty_display_size = 0.015
    ctrl.location = (0.0, 0.0, max_v.z + 0.04)
    studio_col.objects.link(ctrl)

    define_prop(ctrl, "steer_deg", 0.0, -30.0, 30.0, "Front steering lock (deg) -> wheel, Pitman arm, towball drag-link & tie-rod")
    define_prop(ctrl, "drive_deg", 0.0, -1440.0, 1440.0, "Rear wheel rotation (deg) -> PTO, 2-cyl engine & clutched Mähbalken knife")
    define_prop(ctrl, "mower_clutch", 1.0, 0.0, 1.0, "Mähbalken PTO driving-ring clutch (1=ON, 0=OFF; auto-OFF when folded >10 deg)")
    define_prop(ctrl, "mower_fold_deg", 0.0, 0.0, 65.0, "Right-side Mähbalken fold angle (0=cutting, 65=upright transport)")
    define_prop(ctrl, "hitch_deg", 0.0, -12.0, 32.0, "Rear 3-point hitch lift angle (deg) -> 24:1 worm gear")
    define_prop(ctrl, "hood_open_deg", 0.0, 0.0, 42.0, "Hinged stepped Green bonnet opening angle (deg)")

    prep = prep_zyx_empty

    # 1. Rear Wheels, Diff, Spinning PTO & 2-Cylinder Engine (driven by drive_deg)
    rw_l = prep("rear_wheel_left")
    rw_r = prep("rear_wheel_right")
    rdiff = prep("rear_diff")
    pto = prep("driveshaft_pto")
    fwd = prep("driveshaft_engine")
    crank = prep("engine_crank")

    for obj in (rw_l, rw_r, rdiff):
        add_driver(obj, "rotation_euler", 0, ctrl, "drive_deg", "-pi/2 - radians(v)")

    add_driver(pto, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
    add_driver(fwd, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
    add_driver(crank, "rotation_euler", 2, ctrl, "drive_deg", "-radians(v) * 1.4")

    for idx, phase_rad in ((1, math.pi * 0.5), (2, -math.pi * 0.5)):
        csub = prep(f"engine_conrod_{idx}")
        psub = prep(f"engine_piston_{idx}")
        th = f"({phase_rad:.6f} - radians(v) * 1.4)"
        px = f"(-0.004 * cos({th}))"
        py = f"(-0.004 * sin({th}))"
        py0 = -0.004 * math.sin(phase_rad)
        cx0, cz0 = csub.location.x, csub.location.z
        pz0 = psub.location.z
        add_driver(csub, "location", 0, ctrl, "drive_deg", f"{cx0:.6f} + ({px})")
        add_driver(csub, "location", 2, ctrl, "drive_deg", f"{cz0:.6f} - (({py}) - ({py0:.6f}))")
        add_driver(csub, "rotation_euler", 2, ctrl, "drive_deg", f"-asin(({px}) / 0.016)")
        add_driver(psub, "location", 2, ctrl, "drive_deg", f"{pz0:.6f} - ((({py}) - sqrt(max(0.016*0.016 - ({px})*({px}), 1e-8))) - ({py0 - 0.016:.6f}))")

    # 2. Exposed Left-Side Towball Drag-Link Steering ("Lenkstange") — exact 1:1 kinematics!
    kn_l = prep("front_knuckle_left")
    kn_r = prep("front_knuckle_right")
    tierod = prep("steering_tierod")
    pitman = prep("steering_pitman")
    draglink = prep("steering_draglink")
    box_in = prep("steering_box_input")
    uj_spider = prep("steering_uj_spider")
    col = prep("steering_column")

    # Front knuckles + front mini-mudguards steer smoothly around vertical kingpins
    add_driver(kn_l, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")
    add_driver(kn_r, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")

    # Rear tie-rod tracks exact circular arc of steering arms (dx = +40*sin, dz = -40*(1-cos) -> Blender +X, -Y)
    tie_x0 = tierod.location.x
    tie_y0 = tierod.location.y
    add_driver(tierod, "location", 0, ctrl, "steer_deg", f"{tie_x0:.6f} + 0.016 * sin(radians(v))")
    add_driver(tierod, "location", 1, ctrl, "steer_deg", f"{tie_y0:.6f} + 0.016 * (1.0 - cos(radians(v)))")

    # Left-side axle-locked Green Pitman arm swings fore-and-aft (-steer_deg around X -> matches 1:1 front horn stroke!)
    add_driver(pitman, "rotation_euler", 0, ctrl, "steer_deg", "-pi/2 - radians(v)")

    # Exposed Green towball drag-link stays locked onto BOTH Pitman (-79) & front horn (-80) towballs across full ±26° lock!
    drag_y0 = draglink.location.y
    drag_z0 = draglink.location.z
    add_driver(draglink, "location", 1, ctrl, "steer_deg", f"{drag_y0:.6f} - 0.016 * sin(radians(v))")
    add_driver(draglink, "location", 2, ctrl, "steer_deg", f"{drag_z0:.6f} + 0.016 * (1.0 - cos(radians(v)))")
    add_driver(draglink, "rotation_euler", 0, ctrl, "steer_deg", "-pi/2 + atan2(40.0 * (1.0 - cos(radians(v))), 260.0)")
    add_driver(draglink, "rotation_euler", 1, ctrl, "steer_deg", "atan2(1.0 + 40.0 * (1.0 - cos(radians(v))), 260.0)")

    # Vertical steering box input bevel + articulated U-joint spider + slanted 3-spoke steering wheel spin cleanly on-axis!
    add_driver(box_in, "rotation_euler", 1, ctrl, "steer_deg", "radians(v) * 4.0")
    add_driver(uj_spider, "rotation_euler", 1, ctrl, "steer_deg", "radians(v) * 4.0")
    add_driver(col, "rotation_euler", 1, ctrl, "steer_deg", "radians(v) * 4.0")

    # 3. Right-Side Clutched, Folding & Reciprocating Mähbalken (Sickle-Bar Mower)
    clutch_gear = prep("mower_clutch_gear")
    clutch_ring = prep("mower_clutch_ring")
    clutch_lever = prep("mower_clutch_lever")
    mower_ecc = prep("mower_eccentric")
    mower_pit = prep("mower_pitman_rod")
    mower_bar = prep("mower_bar_hinged")
    mower_knife = prep("mower_knife_blade")

    # Parent reciprocating knife blade cleanly under the hinged mower bar (both share identical pivot!)
    mower_knife.parent = mower_bar
    mower_knife.matrix_parent_inverse.identity()
    mower_knife.location = (0.0, 0.0, 0.0)
    mower_knife.rotation_euler = (0.0, 0.0, 0.0)

    # 16T Red clutch gear ALWAYS idles/spins with drivetrain; driving ring & Red shutoff lever disengage when clutch=0 OR folded >10°!
    add_driver(clutch_gear, "rotation_euler", 2, ctrl, "drive_deg", "-radians(v) * 1.4")

    ring_y0 = clutch_ring.location.y
    clutch_vars = {"c": "mower_clutch", "f": "mower_fold_deg"}
    engaged_expr = "(1.0 if (c >= 0.5 and f <= 10.0) else 0.0)"
    add_multi_driver(clutch_ring, "location", 1, ctrl, clutch_vars, f"{ring_y0:.6f} + 0.004 * (1.0 - {engaged_expr})")
    add_multi_driver(clutch_lever, "rotation_euler", 1, ctrl, clutch_vars, f"radians(-14.0) * {engaged_expr}")

    # Eccentric flywheel, 7L hardwood Pitman rod & serrated knife follow EXACT crank-slider kinematics while clutch engaged & lowered!
    drive_clutch_vars = {"v": "drive_deg", "c": "mower_clutch", "f": "mower_fold_deg"}
    th_m = f"(radians(v) * 1.4 * {engaged_expr})"
    add_multi_driver(mower_ecc, "rotation_euler", 2, ctrl, drive_clutch_vars, th_m)
    pit_x0, pit_z0 = mower_pit.location.x, mower_pit.location.z
    # LDraw R=20 LDU = 0.008 m, L=120 LDU = 0.048 m, dy0=44 LDU = 0.0176 m (LDraw +Y down -> Blender -Z)
    add_multi_driver(mower_pit, "location", 0, ctrl, drive_clutch_vars, f"{pit_x0:.6f} - 0.008 * (1.0 - cos({th_m}))")
    add_multi_driver(mower_pit, "location", 2, ctrl, drive_clutch_vars, f"{pit_z0:.6f} - 0.008 * sin({th_m})")
    add_multi_driver(mower_pit, "rotation_euler", 2, ctrl, drive_clutch_vars, f"asin((44.0 - 20.0 * sin({th_m})) / 120.0) - asin(44.0 / 120.0)")
    add_multi_driver(
        mower_knife, "location", 0, ctrl, drive_clutch_vars,
        f"0.0004 * (20.0 * cos({th_m}) + sqrt(max(1.0, 14400.0 - (44.0 - 20.0 * sin({th_m}))**2)) - (20.0 + sqrt(14400.0 - 1936.0)))",
    )

    # Fold entire Mähbalken smoothly UP around longitudinal local Z (0 deg grass-cutting -> 65 deg upright transport!)
    add_driver(mower_bar, "rotation_euler", 2, ctrl, "mower_fold_deg", "-radians(v)")

    # 4. Self-Locking Worm-Gear 3-Point Rear Hitch (24:1 ratio + true parallel 4-bar lift rods!)
    worm = prep("hitch_worm_lever")
    rock = prep("hitch_rockshaft")
    low = prep("hitch_lower_arms")
    lift = prep("hitch_lift_rods")
    top = prep("hitch_top_link")

    add_driver(worm, "rotation_euler", 2, ctrl, "hitch_deg", "radians(v) * 24.0")
    for obj in (rock, low):
        add_driver(obj, "rotation_euler", 0, ctrl, "hitch_deg", "-pi/2 + radians(v)")
    # 5L (80-LDU) Category-1 top link tracks 7L (120-LDU) lower arms at 1.5x angular ratio (stays locked on implement eye & clear of PTO!)
    add_driver(top, "rotation_euler", 0, ctrl, "hitch_deg", "-pi/2 + radians(v) * 1.5")
    # Parallel 4-bar vertical lift rods translate cleanly on 40-LDU (16mm) arc: dy_ldraw=-40*sin -> +Z, dz_ldraw=-40*(1-cos) -> +Y!
    lift_y0 = lift.location.y
    lift_z0 = lift.location.z
    add_driver(lift, "location", 1, ctrl, "hitch_deg", f"{lift_y0:.6f} + 0.016 * (1.0 - cos(radians(v)))")
    add_driver(lift, "location", 2, ctrl, "hitch_deg", f"{lift_z0:.6f} + 0.016 * sin(radians(v))")

    # 5. Hinged Stepped Green Dieselross Bonnet
    hood = prep("hood_hinged")
    add_driver(hood, "rotation_euler", 0, ctrl, "hood_open_deg", "-pi/2 - radians(v)")

    return ctrl


def keyframe_demo_animation(ctrl: bpy.types.Object) -> None:
    """240-frame functional verification timeline demonstrating all 6 working mechanisms."""
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 240
    scene.render.fps = 24

    def key(
        frame: int,
        *,
        steer: float,
        drive: float,
        mower: float,
        hitch: float,
        hood: float,
        clutch: float | None = None,
    ) -> None:
        eff_clutch = (1.0 if mower <= 10.0 else 0.0) if clutch is None else float(clutch)
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        ctrl["mower_clutch"] = eff_clutch
        ctrl["mower_fold_deg"] = float(mower)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        for prop in ("steer_deg", "drive_deg", "mower_clutch", "mower_fold_deg", "hitch_deg", "hood_open_deg"):
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # Phase 1 (1..55): Lock-to-lock exposed towball side drag-link steering test (mower down)
    key(1, steer=0, drive=0, mower=0, hitch=0, hood=0)
    key(20, steer=26, drive=0, mower=0, hitch=0, hood=0)
    key(42, steer=-26, drive=0, mower=0, hitch=0, hood=0)
    key(55, steer=20, drive=0, mower=0, hitch=0, hood=0)

    # Phase 2 (56..115): Cutting pass! Clutch ON -> rear wheels spin PTO, 2-cyl engine & Mähbalken knife!
    key(115, steer=20, drive=720, mower=0, hitch=0, hood=0)

    # Phase 3 (116..155): Switch clutch OFF & fold Mähbalken upright (84 deg) into road-transport position!
    key(145, steer=-22, drive=720, mower=84, hitch=0, hood=0)
    key(155, steer=-22, drive=720, mower=84, hitch=0, hood=0)

    # Phase 4 (156..205): Open stepped Green hood (52 deg) & raise rear 3-point hitch (32 deg) — mower knife stays safely stopped!
    key(185, steer=24, drive=1080, mower=84, hitch=32, hood=52)
    key(205, steer=24, drive=1080, mower=84, hitch=32, hood=52)

    # Phase 5 (206..240): Close hood & lower mower into hero working pose!
    key(230, steer=22, drive=1080, mower=0, hitch=18, hood=0)
    key(240, steer=22, drive=1080, mower=0, hitch=18, hood=0)

    scene.frame_set(1)


def main() -> None:
    model_path = MODEL_DIR / "models" / "fendt_dieselross.mpd"
    blend_out = MODEL_DIR / "sim" / "fendt_dieselross_rigged.blend"
    renders_dir = MODEL_DIR / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    ensure_importldraw_enabled()

    print(f"Importing {model_path} for v2 kinematic rigging...")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.importldraw(
        filepath=str(model_path.resolve()),
        ldrawPath=str(Path.home() / "ldraw"),
        resPrims="Standard",
        smoothParts=True,
        look="normal",
        colourScheme="lgeo",
        addGaps=True,
        gapWidthMM=0.1,
        curvedWalls=True,
        importCameras=False,
        linkParts=True,
        numberNodes=True,
        positionOnGround=True,
        flatten=False,
        submodelCollections=True,
        expandSubmodels=True,
        useUnofficialParts=True,
        useTextures=True,
        packEmbeddedImages=True,
        useLogoStuds=False,
        bevelEdges=True,
        bevelWidth=0.5,
        bakeBevels=True,
        addEnvironment=False,
        positionCamera=False,
    )
    imported = [o for o in bpy.data.objects if o not in before]
    meshes = get_lego_meshes(imported)

    # Quick collision diagnostic summary on final v2 geometry
    cols = check_collisions(meshes, inset_mm=0.55)
    cols.sort(key=lambda c: -c[2])
    major = [c for c in cols if c[2] >= 40]
    print(f"Collision summary (inset=0.55mm): {len(major)} pairs >= 40 tris (top 12):")
    for a, b, cnt in major[:12]:
        print(f"  - {a} <--> {b} ({cnt})")

    min_v, max_v = compute_world_bounds(meshes)
    studio_col = setup_studio(min_v, max_v)
    ctrl = build_kinematic_rig(studio_col, max_v)
    keyframe_demo_animation(ctrl)

    class _Cfg:
        res = "1280x960"
        samples = 64
        engine = "cycles"

    configure_render(_Cfg())  # type: ignore[arg-type]

    cams: dict[str, bpy.types.Object] = {}
    for vname, (az, el) in {
        # Front-LEFT 3/4 matching the exact perspective of the user's reference photo!
        "ref_front_left": (-40.0, 18.0),
        # Front-RIGHT 3/4 showcasing the Mähbalken cutter bar & wooden pitman rod!
        "front_right_3q": (42.0, 22.0),
        # Rear 3/4 showing the airy open rear, curved fenders, tubular handrails, 3-point hitch & PTO!
        "rear_3q": (214.0, 20.0),
        # Clean left profile showing the exposed side Green steering drag-link!
        "side_left": (-90.0, 8.0),
        # Mechanical action view (open hood + folded Mähbalken + steered wheels + raised hitch)
        "action_open": (-44.0, 26.0),
        # Transport fold view (right-front 3/4 showing Mähbalken folded upright 84 deg!)
        "transport_right": (48.0, 18.0),
    }.items():
        cams[vname] = make_framed_camera(f"Cam_{vname}", az, el, min_v, max_v, studio_col, lens_mm=56.0)

    bpy.context.scene.camera = cams["ref_front_left"]
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out.resolve()))
    print(f"Saved rigged Blender scene: {blend_out}")

    shots = [
        ("fendt_v2_ref_front_left.png", "ref_front_left", 235),       # Exact reference photo angle! Steered +22, mower down
        ("fendt_v2_front_right_mower.png", "front_right_3q", 235),    # Mähbalken extended cutting position!
        ("fendt_v2_transport_fold.png", "transport_right", 150),      # Mähbalken folded upright 84 deg + steered -22!
        ("fendt_v2_rear_open.png", "rear_3q", 1),                     # Airy open rear, curved fenders, tubular handrails, PTO & hitch
        ("fendt_v2_side_left.png", "side_left", 20),                  # Exposed left-side steering drag-link & open frame profile
        ("fendt_v2_action_hood_hitch.png", "action_open", 195),       # Hood open 52 deg + hitch up 32 deg + mower upright 84 deg!
    ]
    for fname, cam_key, frame in shots:
        bpy.context.scene.frame_set(frame)
        bpy.context.scene.camera = cams[cam_key]
        out_file = renders_dir / fname
        bpy.context.scene.render.filepath = str(out_file.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Rendered: {out_file}")


if __name__ == "__main__":
    main()
