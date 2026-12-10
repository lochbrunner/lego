#!/usr/bin/env python3
"""Import the Fendt Dieselross LDraw model into Blender 5.3, wire up a live
driver-based kinematic rig for every working mechanism, keyframe a 200-frame
functional simulation demo, save sim/fendt_dieselross_rigged.blend, and render
showcase & mechanical-action studio views.

Usage:
    blender --background --python scripts/rig_fendt_blender.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from render_scene import (
    clear_scene,
    compute_world_bounds,
    configure_render,
    ensure_importldraw_enabled,
    get_lego_meshes,
    make_framed_camera,
    setup_studio,
    VIEW_PRESETS,
)


def find_submodel_empty(suffix: str) -> bpy.types.Object:
    target = f"_{suffix}.ldr"
    for obj in bpy.data.objects:
        if obj.type == "EMPTY" and obj.name.endswith(target):
            return obj
    raise KeyError(f"Submodel empty ending with '{target}' not found in scene")


def add_driver(
    obj: bpy.types.Object,
    data_path: str,
    index: int,
    ctrl: bpy.types.Object,
    prop_name: str,
    expr: str,
) -> None:
    fcurve = obj.driver_add(data_path, index)
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    var = drv.variables.new()
    var.name = "v"
    var.type = "SINGLE_PROP"
    tgt = var.targets[0]
    tgt.id_type = "OBJECT"
    tgt.id = ctrl
    tgt.data_path = f'["{prop_name}"]'
    drv.expression = expr


def build_kinematic_rig(studio_col: bpy.types.Collection, max_v: Vector) -> bpy.types.Object:
    """Create CTRL_Fendt_Dieselross control Empty and wire all mechanical drivers."""
    ctrl = bpy.data.objects.new("CTRL_Fendt_Dieselross", None)
    ctrl.empty_display_type = "SPHERE"
    ctrl.empty_display_size = 0.015
    ctrl.location = (0.0, 0.0, max_v.z + 0.04)
    studio_col.objects.link(ctrl)

    # Interactive control sliders (visible in Blender N-panel -> Item -> Properties!)
    def define_prop(name: str, default: float, vmin: float, vmax: float, desc: str) -> None:
        ctrl[name] = float(default)
        ui = ctrl.id_properties_ui(name)
        ui.update(default=float(default), min=float(vmin), max=float(vmax), soft_min=float(vmin), soft_max=float(vmax), description=desc)

    define_prop("steer_deg", 0.0, -30.0, 30.0, "Front wheel steering angle (deg)")
    define_prop("drive_deg", 0.0, -1440.0, 1440.0, "Rear wheel rotation angle (deg) -> drives PTO & 2-cyl engine")
    define_prop("hitch_deg", 0.0, -15.0, 35.0, "Rear 3-point hitch lift angle (deg) -> driven by 24:1 worm gear")
    define_prop("hood_open_deg", 0.0, 0.0, 55.0, "Hinged green hood opening angle (deg)")

    # Helper to guarantee ZYX Euler mode (Blender computes Rx @ Ry @ Rz for 'ZYX'!),
    # keeping Rx(-90/-124) outermost so inner local Y and local Z spin cleanly on-axis!
    def prep(name: str) -> bpy.types.Object:
        o = find_submodel_empty(name)
        o.rotation_mode = "ZYX"
        return o

    # 1. Rear Wheels, Differential, Spinning PTO & 2-Cylinder Engine (driven by drive_deg)
    # Ratio: 28T diff bevel / 20T pinion = 1.4x driveshaft & PTO speed; 16T/16T reverses crank!
    rw_l = prep("rear_wheel_left")
    rw_r = prep("rear_wheel_right")
    rdiff = prep("rear_diff")
    pto = prep("driveshaft_pto")
    fwd = prep("driveshaft_engine")
    crank = prep("engine_crank")

    for obj in (rw_l, rw_r, rdiff):
        add_driver(obj, "rotation_euler", 0, ctrl, "drive_deg", "-pi/2 - radians(v)")

    # Rear PTO & forward driveshaft spin around local Z at 1.4x rear wheel speed
    add_driver(pto, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
    add_driver(fwd, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
    # Engine crankshaft & 3-blade cooling fan spin opposite via 16T-16T spur pair
    add_driver(crank, "rotation_euler", 2, ctrl, "drive_deg", "-radians(v) * 1.4")

    # Exact slider-crank kinematics for both engine pistons & connecting rods!
    for idx, phase_rad in ((1, math.pi * 0.5), (2, -math.pi * 0.5)):
        psub = prep(f"engine_piston_{idx}")
        conrod = next((c for c in psub.children if "2852" in c.name), None)
        piston = next((c for c in psub.children if "2851" in c.name), None)
        if conrod and piston:
            conrod.rotation_mode = "ZYX"
            # theta = phase - radians(v) * 1.4  (matches crank throw rotation!)
            th = f"({phase_rad:.6f} - radians(v) * 1.4)"
            px = f"(-0.004 * cos({th}))"
            py = f"(-0.004 * sin({th}))"
            add_driver(conrod, "location", 0, ctrl, "drive_deg", px)
            add_driver(conrod, "location", 1, ctrl, "drive_deg", py)
            add_driver(conrod, "rotation_euler", 2, ctrl, "drive_deg", f"asin({px} / 0.016)")
            add_driver(piston, "location", 1, ctrl, "drive_deg", f"{py} - sqrt(max(0.016*0.016 - ({px})*({px}), 1e-8))")

    # 2. Working Steering System (driven by steer_deg)
    kn_l = prep("front_knuckle_left")
    kn_r = prep("front_knuckle_right")
    rack = prep("steering_rack")
    pinion = prep("steering_pinion_shaft")
    riser = prep("steering_riser")
    col = prep("steering_column")

    # Front knuckles pivot around vertical kingpins (local Y inside Rx(-90))
    add_driver(kn_l, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")
    add_driver(kn_r, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")

    # Tie-rod & 1x4 gear rack slide laterally along X by exact R_arm * sin(steer) = 0.016 * sin(steer)
    rack_x0 = rack.location.x
    add_driver(rack, "location", 0, ctrl, "steer_deg", f"{rack_x0:.6f} + 0.016 * sin(radians(v))")

    # Pinion shaft, vertical riser & slanted steering wheel spin cleanly (4x steering wheel ratio)
    add_driver(pinion, "rotation_euler", 2, ctrl, "steer_deg", "radians(v) * 4.0")
    add_driver(riser, "rotation_euler", 1, ctrl, "steer_deg", "-radians(v) * 4.0")
    # steering_column keeps rx = -124 deg; local Y spins the 3-spoke steering wheel cleanly around the slanted column!
    add_driver(col, "rotation_euler", 1, ctrl, "steer_deg", "radians(v) * 4.0")

    # 3. Working Worm-Gear 3-Point Rear Hitch (driven by hitch_deg, 24:1 worm gear ratio!)
    worm = prep("hitch_worm_lever")
    rock = prep("hitch_rockshaft")
    low = prep("hitch_lower_arms")
    top = prep("hitch_top_link")

    add_driver(worm, "rotation_euler", 2, ctrl, "hitch_deg", "radians(v) * 24.0")
    for obj in (rock, low, top):
        add_driver(obj, "rotation_euler", 0, ctrl, "hitch_deg", "-pi/2 + radians(v)")

    # 4. Hinged Rounded Green Bonnet (driven by hood_open_deg)
    hood = prep("hood_hinged")
    add_driver(hood, "rotation_euler", 0, ctrl, "hood_open_deg", "-pi/2 - radians(v)")

    return ctrl


def keyframe_demo_animation(ctrl: bpy.types.Object) -> None:
    """Create a 200-frame functional verification timeline demonstrating every mechanism."""
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 200
    scene.render.fps = 24

    def key(frame: int, *, steer: float, drive: float, hitch: float, hood: float) -> None:
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        for prop in ("steer_deg", "drive_deg", "hitch_deg", "hood_open_deg"):
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # Phase 1 (1..50): Steering lock-to-lock test
    key(1, steer=0, drive=0, hitch=0, hood=0)
    key(18, steer=28, drive=0, hitch=0, hood=0)
    key(38, steer=-28, drive=0, hitch=0, hood=0)
    key(50, steer=0, drive=0, hitch=0, hood=0)

    # Phase 2 (51..115): Hood swings open + wheels drive PTO & 2-cyl Dieselross engine (2 full revs)
    key(66, steer=0, drive=0, hitch=0, hood=52)
    key(115, steer=0, drive=720, hitch=0, hood=52)

    # Phase 3 (116..165): Self-locking worm-gear 3-point hitch lift & lower test
    key(138, steer=0, drive=720, hitch=32, hood=52)
    key(155, steer=0, drive=720, hitch=-10, hood=52)
    key(165, steer=0, drive=720, hitch=28, hood=52)

    # Phase 4 (166..200): Close hood into dynamic hero pose
    key(188, steer=22, drive=720, hitch=22, hood=0)
    key(200, steer=22, drive=720, hitch=22, hood=0)

    scene.frame_set(1)


def set_pose(ctrl: bpy.types.Object, *, steer: float = 0.0, drive: float = 0.0, hitch: float = 0.0, hood: float = 0.0) -> None:
    ctrl["steer_deg"] = float(steer)
    ctrl["drive_deg"] = float(drive)
    ctrl["hitch_deg"] = float(hitch)
    ctrl["hood_open_deg"] = float(hood)
    bpy.context.view_layer.update()


def main() -> None:
    model_path = ROOT / "models" / "fendt_dieselross.mpd"
    blend_out = ROOT / "sim" / "fendt_dieselross_rigged.blend"
    renders_dir = ROOT / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    ensure_importldraw_enabled()

    print(f"Importing {model_path} for kinematic rigging...")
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
    min_v, max_v = compute_world_bounds(meshes)

    studio_col = setup_studio(min_v, max_v)
    ctrl = build_kinematic_rig(studio_col, max_v)
    keyframe_demo_animation(ctrl)

    # Configure high-quality Cycles render settings (1280x960, 64 adaptive samples + OIDN)
    class _Cfg:
        res = "1280x960"
        samples = 64
        engine = "cycles"

    configure_render(_Cfg())  # type: ignore[arg-type]

    # Create all named showcase cameras in Studio collection
    cams: dict[str, bpy.types.Object] = {}
    for vname, (az, el) in {
        "front_3q": (36.0, 22.0),
        "rear_3q": (216.0, 22.0),
        "side": (90.0, 8.0),
        "top_3q": (32.0, 50.0),
        "engine_action": (46.0, 28.0),
        "hitch_closeup": (205.0, 18.0),
    }.items():
        cams[vname] = make_framed_camera(f"Cam_{vname}", az, el, min_v, max_v, studio_col, lens_mm=58.0)

    bpy.context.scene.camera = cams["front_3q"]

    # Save rigged & animated Blender 5.3 scene!
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out.resolve()))
    print(f"Saved rigged Blender scene: {blend_out}")

    # Render showcase shots from exact timeline frames (so Blender evaluates all drivers cleanly!)
    shots = [
        # (filename, camera_key, frame)
        ("fendt_final_front_3q.png", "front_3q", 195),       # Closed hood, front steered +22 deg, hitch +22 deg
        ("fendt_final_rear_3q.png", "rear_3q", 1),           # Neutral hitch down, rear PTO & red rims
        ("fendt_final_side.png", "side", 1),                 # Pure classic side silhouette
        ("fendt_final_top_3q.png", "top_3q", 195),           # Overhead 3/4 view
        ("fendt_action_mechanisms.png", "engine_action", 138),  # Hood OPEN 52 deg + hitch UP 32 deg!
        ("fendt_action_rear_hitch.png", "hitch_closeup", 138),  # Rear hitch raised +32 deg + PTO!
    ]
    # Also add an extra frame (frame 90) or temporarily pose front_steer + open hood for engine_action!
    # Wait: at frame 138, steer=0; let's set steer=+26 at frame 138 in keyframe_demo_animation? Better:
    # Render from frame 138 with steer=+26 keyed or render all 6 shots cleanly!
    ctrl["steer_deg"] = 26.0
    ctrl.keyframe_insert(data_path='["steer_deg"]', frame=138)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out.resolve()))

    for fname, cam_key, frame in shots:
        bpy.context.scene.frame_set(frame)
        bpy.context.scene.camera = cams[cam_key]
        out_file = renders_dir / fname
        bpy.context.scene.render.filepath = str(out_file.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Rendered: {out_file}")


if __name__ == "__main__":
    main()
