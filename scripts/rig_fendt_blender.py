#!/usr/bin/env python3
"""Import the v2 Open-Frame Fendt Dieselross F24 + Mähbalken into Blender 5.3,
wire up live ZYX kinematic drivers for ALL 5 mechanisms (exposed side drag-link steering,
drivetrain/PTO/2-cyl engine, folding & reciprocating Mähbalken, worm-gear 3-point hitch,
and hinged stepped bonnet), keyframe a 240-frame demo simulation, save
sim/fendt_dieselross_rigged.blend, and render 6 high-res showcase views.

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
    check_collisions,
    clear_scene,
    compute_world_bounds,
    configure_render,
    ensure_importldraw_enabled,
    get_lego_meshes,
    make_framed_camera,
    setup_studio,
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
    """Create CTRL_Fendt_Dieselross control Empty with 5 interactive sliders and wire all ZYX drivers."""
    ctrl = bpy.data.objects.new("CTRL_Fendt_Dieselross", None)
    ctrl.empty_display_type = "SPHERE"
    ctrl.empty_display_size = 0.015
    ctrl.location = (0.0, 0.0, max_v.z + 0.04)
    studio_col.objects.link(ctrl)

    def define_prop(name: str, default: float, vmin: float, vmax: float, desc: str) -> None:
        ctrl[name] = float(default)
        ui = ctrl.id_properties_ui(name)
        ui.update(
            default=float(default),
            min=float(vmin),
            max=float(vmax),
            soft_min=float(vmin),
            soft_max=float(vmax),
            description=desc,
        )

    define_prop("steer_deg", 0.0, -30.0, 30.0, "Front steering lock (deg) -> wheel, Pitman arm, exposed side drag-link & tie-rod")
    define_prop("drive_deg", 0.0, -1440.0, 1440.0, "Rear wheel rotation (deg) -> PTO, 2-cyl engine & reciprocating Mähbalken knife")
    define_prop("mower_fold_deg", 0.0, 0.0, 86.0, "Right-side Mähbalken fold angle (0=cutting, 85=upright transport)")
    define_prop("hitch_deg", 0.0, -15.0, 35.0, "Rear 3-point hitch lift angle (deg) -> 24:1 worm gear")
    define_prop("hood_open_deg", 0.0, 0.0, 55.0, "Hinged stepped Green bonnet opening angle (deg)")

    def prep(name: str) -> bpy.types.Object:
        o = find_submodel_empty(name)
        o.rotation_mode = "ZYX"  # Blender ZYX computes Rx @ Ry @ Rz -> Rx(-90) stays outermost!
        return o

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
        psub = prep(f"engine_piston_{idx}")
        conrod = next((c for c in psub.children if "2852" in c.name), None)
        piston = next((c for c in psub.children if "2851" in c.name), None)
        if conrod and piston:
            conrod.rotation_mode = "ZYX"
            th = f"({phase_rad:.6f} - radians(v) * 1.4)"
            px = f"(-0.004 * cos({th}))"
            py = f"(-0.004 * sin({th}))"
            add_driver(conrod, "location", 0, ctrl, "drive_deg", px)
            add_driver(conrod, "location", 1, ctrl, "drive_deg", py)
            add_driver(conrod, "rotation_euler", 2, ctrl, "drive_deg", f"asin({px} / 0.016)")
            add_driver(piston, "location", 1, ctrl, "drive_deg", f"{py} - sqrt(max(0.016*0.016 - ({px})*({px}), 1e-8))")

    # 2. Exposed Left-Side Drag-Link Steering ("Lenkstange") — matching reference photo!
    kn_l = prep("front_knuckle_left")
    kn_r = prep("front_knuckle_right")
    tierod = prep("steering_tierod")
    pitman = prep("steering_pitman")
    draglink = prep("steering_draglink")
    col = prep("steering_column")

    # Front knuckles + front mini-mudguards steer smoothly around vertical kingpins
    add_driver(kn_l, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")
    add_driver(kn_r, "rotation_euler", 1, ctrl, "steer_deg", "radians(v)")

    # Rear Green tie-rod shifts laterally along X
    tie_x0 = tierod.location.x
    add_driver(tierod, "location", 0, ctrl, "steer_deg", f"{tie_x0:.6f} + 0.016 * sin(radians(v))")

    # Left-side exposed Green Pitman arm pivots fore-and-aft around X!
    add_driver(pitman, "rotation_euler", 0, ctrl, "steer_deg", "-pi/2 + radians(v)")

    # Exposed diagonal 13L Green side drag-link translates smoothly fore-and-aft (Blender Y = LDraw Z!)
    drag_y0 = draglink.location.y
    drag_z0 = draglink.location.z
    add_driver(draglink, "location", 1, ctrl, "steer_deg", f"{drag_y0:.6f} - 0.016 * sin(radians(v))")
    add_driver(draglink, "location", 2, ctrl, "steer_deg", f"{drag_z0:.6f} + 0.016 * (1.0 - cos(radians(v)))")

    # Tall slanted 3-spoke steering wheel spins cleanly on-axis!
    add_driver(col, "rotation_euler", 1, ctrl, "steer_deg", "radians(v) * 4.0")

    # 3. Right-Side Folding & Reciprocating Mähbalken (Sickle-Bar Mower)
    mower_ecc = prep("mower_eccentric")
    mower_pit = prep("mower_pitman_rod")
    mower_bar = prep("mower_bar_hinged")
    mower_knife = prep("mower_knife_blade")

    # Parent reciprocating knife blade cleanly under the hinged mower bar (both share identical pivot!)
    mower_knife.parent = mower_bar
    mower_knife.matrix_parent_inverse.identity()
    mower_knife.location = (0.0, 0.0, 0.0)
    mower_knife.rotation_euler = (0.0, 0.0, 0.0)

    # Eccentric pulley spins at 2x rear wheel speed; wooden pitman rod & serrated knife blade reciprocate!
    add_driver(mower_ecc, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 2.0")
    pit_x0 = mower_pit.location.x
    add_driver(mower_pit, "location", 0, ctrl, "drive_deg", f"{pit_x0:.6f} + 0.004 * sin(radians(v) * 2.0)")
    add_driver(mower_knife, "location", 0, ctrl, "drive_deg", "0.004 * sin(radians(v) * 2.0)")

    # Fold entire Mähbalken smoothly UP around longitudinal local Z (0 deg grass-cutting -> 85 deg upright transport!)
    add_driver(mower_bar, "rotation_euler", 2, ctrl, "mower_fold_deg", "-radians(v)")

    # 4. Self-Locking Worm-Gear 3-Point Rear Hitch (24:1 ratio!)
    worm = prep("hitch_worm_lever")
    rock = prep("hitch_rockshaft")
    low = prep("hitch_lower_arms")
    top = prep("hitch_top_link")

    add_driver(worm, "rotation_euler", 2, ctrl, "hitch_deg", "radians(v) * 24.0")
    for obj in (rock, low, top):
        add_driver(obj, "rotation_euler", 0, ctrl, "hitch_deg", "-pi/2 + radians(v)")

    # 5. Hinged Stepped Green Dieselross Bonnet
    hood = prep("hood_hinged")
    add_driver(hood, "rotation_euler", 0, ctrl, "hood_open_deg", "-pi/2 - radians(v)")

    return ctrl


def keyframe_demo_animation(ctrl: bpy.types.Object) -> None:
    """240-frame functional verification timeline demonstrating all 5 working mechanisms."""
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 240
    scene.render.fps = 24

    def key(frame: int, *, steer: float, drive: float, mower: float, hitch: float, hood: float) -> None:
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        ctrl["mower_fold_deg"] = float(mower)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        for prop in ("steer_deg", "drive_deg", "mower_fold_deg", "hitch_deg", "hood_open_deg"):
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # Phase 1 (1..55): Lock-to-lock exposed side drag-link steering test (mower down)
    key(1, steer=0, drive=0, mower=0, hitch=0, hood=0)
    key(20, steer=26, drive=0, mower=0, hitch=0, hood=0)
    key(42, steer=-26, drive=0, mower=0, hitch=0, hood=0)
    key(55, steer=20, drive=0, mower=0, hitch=0, hood=0)

    # Phase 2 (56..115): Cutting pass! Rear wheels spin PTO, 2-cyl engine & reciprocating Mähbalken knife!
    key(115, steer=20, drive=720, mower=0, hitch=0, hood=0)

    # Phase 3 (116..155): Fold Mähbalken upright (84 deg) into classic road-transport position!
    key(145, steer=-22, drive=720, mower=84, hitch=0, hood=0)
    key(155, steer=-22, drive=720, mower=84, hitch=0, hood=0)

    # Phase 4 (156..205): Open stepped Green hood (52 deg) & raise rear 3-point hitch (32 deg)!
    key(185, steer=24, drive=1080, mower=84, hitch=32, hood=52)
    key(205, steer=24, drive=1080, mower=84, hitch=32, hood=52)

    # Phase 5 (206..240): Close hood & lower mower into hero working pose!
    key(230, steer=22, drive=1080, mower=0, hitch=18, hood=0)
    key(240, steer=22, drive=1080, mower=0, hitch=18, hood=0)

    scene.frame_set(1)


def main() -> None:
    model_path = ROOT / "models" / "fendt_dieselross.mpd"
    blend_out = ROOT / "sim" / "fendt_dieselross_rigged.blend"
    renders_dir = ROOT / "renders"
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
