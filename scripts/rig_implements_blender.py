#!/usr/bin/env python3
"""Import any of the 4 coupled Fendt Dieselross + Implement .mpd models into Blender 5.3,
wire up full ZYX kinematic drivers for BOTH the tractor AND the coupled implement,
keyframe a 240-frame working showcase animation, save sim/fendt_with_<impl>_rigged.blend,
and render high-res studio showcase views (working pose + action pose).

Usage:
    blender --background --python scripts/rig_implements_blender.py -- kreiselheuer
    blender --background --python scripts/rig_implements_blender.py -- all --samples 64
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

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
from rig_fendt_blender import (
    add_driver,
    build_kinematic_rig,
    find_submodel_empty,
)

ALL_IMPLEMENTS = ("kreiselheuer", "kartoffelroder", "drehpflug", "kipper")

# Exact lower draft arm length = 120 LDU = 0.048 m -> parallel 4-bar 3-point hitch lift!
HITCH_ARM_M = 0.048


def define_prop(ctrl: bpy.types.Object, name: str, default: float, vmin: float, vmax: float, desc: str) -> None:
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


def prep(name: str) -> bpy.types.Object:
    o = find_submodel_empty(name)
    o.rotation_mode = "ZYX"
    return o


def bind_parallel_hitch_lift(obj: bpy.types.Object, ctrl: bpy.types.Object) -> None:
    """Move a 3-point hitch implement cleanly along the 4-bar parallel lift arc."""
    y0 = obj.location.y
    z0 = obj.location.z
    add_driver(obj, "location", 1, ctrl, "hitch_deg", f"{y0:.6f} + {HITCH_ARM_M:.6f} * (cos(radians(v)) - 1.0)")
    add_driver(obj, "location", 2, ctrl, "hitch_deg", f"{z0:.6f} + {HITCH_ARM_M:.6f} * sin(radians(v))")


def rig_implement(impl: str, ctrl: bpy.types.Object) -> None:
    """Attach live Blender ZYX kinematic drivers for the selected rear implement."""
    if impl == "kreiselheuer":
        frame = prep("impl_tedder_frame")
        pto = prep("impl_tedder_pto")
        cross = prep("impl_tedder_cross_shaft")
        rot_l = prep("impl_tedder_rotor_left")
        rot_r = prep("impl_tedder_rotor_right")

        for o in (frame, pto, cross, rot_l, rot_r):
            bind_parallel_hitch_lift(o, ctrl)

        # PTO input shaft spins at 1.4x rear wheel speed (matching tractor PTO stub!)
        add_driver(pto, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
        # 12T:12T bevel drives transverse shaft at 1:1
        add_driver(cross, "rotation_euler", 0, ctrl, "drive_deg", "-pi/2 + radians(v) * 1.4")
        # Twin 12T:12T bevels spin left & right hay rotors in OPPOSITE directions (45 deg phased!)
        add_driver(rot_l, "rotation_euler", 1, ctrl, "drive_deg", "radians(v) * 1.4")
        add_driver(rot_r, "rotation_euler", 1, ctrl, "drive_deg", "-radians(v) * 1.4")

    elif impl == "kartoffelroder":
        frame = prep("impl_roder_frame")
        pto = prep("impl_roder_pto")
        spinner = prep("impl_roder_spinner")

        for o in (frame, pto, spinner):
            bind_parallel_hitch_lift(o, ctrl)

        # PTO input shaft drives 16T:16T spur step-down -> radial 8-spoked spinner wheel!
        add_driver(pto, "rotation_euler", 2, ctrl, "drive_deg", "radians(v) * 1.4")
        add_driver(spinner, "rotation_euler", 2, ctrl, "drive_deg", "-radians(v) * 1.4")

    elif impl == "drehpflug":
        define_prop(
            ctrl,
            "plow_flip_deg",
            0.0,
            0.0,
            180.0,
            "Reversible 2-furrow plow turnover angle (0=right furrow, 180=left furrow)",
        )
        head = prep("impl_plow_headstock")
        body = prep("impl_plow_body")

        for o in (head, body):
            bind_parallel_hitch_lift(o, ctrl)

        # 180-degree horizontal reversible turnover pivot around local Z!
        add_driver(body, "rotation_euler", 2, ctrl, "plow_flip_deg", "radians(v)")

    elif impl == "kipper":
        define_prop(
            ctrl,
            "trailer_tip_deg",
            0.0,
            0.0,
            42.0,
            "Einachs-Kipper wooden flatbed tipping angle (0=flat, 42=dumping with swinging tailgate)",
        )
        wheels = prep("impl_kipper_wheels")
        ram = prep("impl_kipper_ram")
        bed = prep("impl_kipper_bed")
        gate = prep("impl_kipper_tailgate")

        # Trailer 56x26 wheels roll in exact ground-speed sync with tractor 107x44 rear wheels (ratio 133.9/69.8)
        add_driver(wheels, "rotation_euler", 0, ctrl, "drive_deg", "-pi/2 - radians(v) * 1.9183")

        # Telescoping chrome hydraulic ram extends upward smoothly to lift the tipping wooden bed!
        ram_z0 = ram.location.z
        add_driver(ram, "location", 2, ctrl, "trailer_tip_deg", f"{ram_z0:.6f} + 0.058 * sin(radians(v))")

        # Parent swinging rear wooden tailgate under tipping bed (preserving exact hinge offset, zero double-shift!)
        dw = gate.location - bed.location
        gate.parent = bed
        gate.matrix_parent_inverse.identity()
        gate.location = (dw.x, -dw.z, dw.y)
        gate.rotation_euler = (0.0, 0.0, 0.0)

        # Tip wooden flatbed UP & BACK while tailgate hangs open vertically under gravity!
        add_driver(bed, "rotation_euler", 0, ctrl, "trailer_tip_deg", "-pi/2 - radians(v)")
        add_driver(gate, "rotation_euler", 0, ctrl, "trailer_tip_deg", "radians(v)")

    else:
        raise ValueError(f"Unknown implement: {impl!r}")


def keyframe_implement_demo(impl: str, ctrl: bpy.types.Object) -> None:
    """240-frame functional animation showcasing tractor + coupled implement."""
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 240
    scene.render.fps = 24

    extra_props: list[str] = []
    if impl == "drehpflug":
        extra_props.append("plow_flip_deg")
    elif impl == "kipper":
        extra_props.append("trailer_tip_deg")

    all_props = ["steer_deg", "drive_deg", "mower_fold_deg", "hitch_deg", "hood_open_deg", *extra_props]

    def key(
        frame: int,
        *,
        steer: float = 0.0,
        drive: float = 0.0,
        mower: float = 84.0,
        hitch: float = 0.0,
        hood: float = 0.0,
        extra: float = 0.0,
    ) -> None:
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        ctrl["mower_fold_deg"] = float(mower)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        for ep in extra_props:
            ctrl[ep] = float(extra)
        for prop in all_props:
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    if impl == "kreiselheuer":
        # Working pass (mower folded upright 84 deg for transport while tedding hay!), then lift high on headland!
        key(1, steer=18, drive=0, mower=84, hitch=0)
        key(100, steer=18, drive=720, mower=84, hitch=0)      # Rotors counter-rotating rapidly!
        key(150, steer=-20, drive=900, mower=84, hitch=30)    # Raised cleanly on 3-point hitch!
        key(200, steer=-20, drive=1080, mower=84, hitch=30)
        key(240, steer=18, drive=1260, mower=84, hitch=0)

    elif impl == "kartoffelroder":
        # Digging pass (spinner wheel flinging potatoes into Fangkorb), then lift high on headland!
        key(1, steer=16, drive=0, mower=84, hitch=0)
        key(100, steer=16, drive=720, mower=84, hitch=0)
        key(150, steer=-18, drive=900, mower=84, hitch=30)
        key(200, steer=-18, drive=1080, mower=84, hitch=30)
        key(240, steer=16, drive=1260, mower=84, hitch=0)

    elif impl == "drehpflug":
        # Furrow pass (0 deg) -> lift 32 deg -> smooth 180 deg turnover flip -> lower for return furrow!
        key(1, steer=16, drive=0, mower=84, hitch=0, extra=0)
        key(60, steer=16, drive=360, mower=84, hitch=0, extra=0)
        key(95, steer=-20, drive=360, mower=84, hitch=32, extra=0)
        key(145, steer=-20, drive=360, mower=84, hitch=32, extra=90)   # Mid-flip action frame!
        key(185, steer=-20, drive=360, mower=84, hitch=32, extra=180)  # Fully flipped 180 deg!
        key(220, steer=16, drive=360, mower=84, hitch=0, extra=180)
        key(240, steer=16, drive=540, mower=84, hitch=0, extra=180)

    elif impl == "kipper":
        # Driving haul (level bed) -> stop -> tip wooden flatbed 40 deg with swinging rear tailgate!
        key(1, steer=20, drive=0, mower=84, hitch=0, extra=0)
        key(80, steer=20, drive=540, mower=84, hitch=0, extra=0)
        key(130, steer=-16, drive=540, mower=84, hitch=0, extra=40)    # Full 40 deg dump!
        key(185, steer=-16, drive=540, mower=84, hitch=0, extra=40)
        key(230, steer=18, drive=540, mower=84, hitch=0, extra=0)
        key(240, steer=18, drive=720, mower=84, hitch=0, extra=0)

    scene.frame_set(1)


def process_implement(impl: str, *, samples: int, res: str, render_shots: bool) -> None:
    model_path = ROOT / "models" / f"fendt_with_{impl}.mpd"
    blend_out = ROOT / "sim" / f"fendt_with_{impl}_rigged.blend"
    renders_dir = ROOT / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    ensure_importldraw_enabled()

    print(f"\n=== Importing & Rigging {model_path.name} ===")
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

    cols = check_collisions(meshes, inset_mm=0.55)
    cols.sort(key=lambda c: -c[2])
    major = [c for c in cols if c[2] >= 40]
    print(f"Collision summary ({impl}, inset=0.55mm): {len(major)} pairs >= 40 tris")

    min_v, max_v = compute_world_bounds(meshes)
    studio_col = setup_studio(min_v, max_v)
    ctrl = build_kinematic_rig(studio_col, max_v)
    rig_implement(impl, ctrl)
    keyframe_implement_demo(impl, ctrl)

    class _Cfg:
        engine = "cycles"

    cfg = _Cfg()
    cfg.res = res  # type: ignore[attr-defined]
    cfg.samples = samples  # type: ignore[attr-defined]
    configure_render(cfg)  # type: ignore[arg-type]

    # Tailored studio cameras framing the whole tractor + rear implement heroically!
    cams: dict[str, bpy.types.Object] = {}
    for vname, (az, el, lens) in {
        "rear_left_hero": (222.0, 22.0, 52.0),     # Classic rear-left 3/4 showcasing the implement & open tractor rear!
        "rear_right_hero": (138.0, 22.0, 52.0),    # Rear-right 3/4 showing catch screen / mower / tipping bed!
        "side_action": (-108.0, 14.0, 52.0),       # Profile 3/4 ideal for lifted hitch, flipping plow & tipping trailer!
    }.items():
        cams[vname] = make_framed_camera(f"Cam_{vname}", az, el, min_v, max_v, studio_col, lens_mm=lens)

    bpy.context.scene.camera = cams["rear_left_hero"]
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out.resolve()))
    print(f"Saved rigged Blender scene: {blend_out}")

    if not render_shots:
        return

    shot_map = {
        "kreiselheuer": [
            ("impl_kreiselheuer_work.png", "rear_left_hero", 45),
            ("impl_kreiselheuer_lifted.png", "rear_right_hero", 175),
        ],
        "kartoffelroder": [
            ("impl_kartoffelroder_work.png", "rear_right_hero", 45),
            ("impl_kartoffelroder_lifted.png", "rear_left_hero", 175),
        ],
        "drehpflug": [
            ("impl_drehpflug_work.png", "rear_left_hero", 30),
            ("impl_drehpflug_flip.png", "rear_right_hero", 155),
        ],
        "kipper": [
            ("impl_kipper_haul.png", "rear_left_hero", 40),
            ("impl_kipper_tipping.png", "rear_right_hero", 155),
        ],
    }

    for fname, cam_key, frame in shot_map[impl]:
        bpy.context.scene.frame_set(frame)
        bpy.context.scene.camera = cams[cam_key]
        out_file = renders_dir / fname
        bpy.context.scene.render.filepath = str(out_file.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Rendered: {out_file}")


def main() -> None:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser(description="Rig and render coupled Fendt Dieselross + Implement scenes.")
    p.add_argument("target", choices=[*ALL_IMPLEMENTS, "all"], default="all", nargs="?")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--res", default="1280x960")
    p.add_argument("--no-render", action="store_true")
    args = p.parse_args(argv)

    targets = ALL_IMPLEMENTS if args.target == "all" else (args.target,)
    for impl in targets:
        process_implement(impl, samples=args.samples, res=args.res, render_shots=not args.no_render)


if __name__ == "__main__":
    main()
