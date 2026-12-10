#!/usr/bin/env python3
"""Headless Blender 5.3 LDraw importer, studio renderer, and collision checker.

Usage:
    blender --background --python lib/render_scene.py -- \
        fendt_dieselross/models/fendt_dieselross.mpd \
        --blend fendt_dieselross/sim/fendt_dieselross.blend \
        --out fendt_dieselross/renders/fendt_dieselross \
        --views front_3q,rear_3q,side,top_3q \
        --samples 64 \
        --check-collisions
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    p = argparse.ArgumentParser(description="Import LDraw model into Blender 5.3, check collisions & render.")
    p.add_argument("model", type=Path, help="Input .mpd or .ldr file")
    p.add_argument("--blend", type=Path, default=None, help="Output .blend file path")
    p.add_argument("--out", type=Path, default=None, help="Output render prefix (creates <out>_<view>.png)")
    p.add_argument("--views", default="front_3q,rear_3q,side,top_3q", help="Comma-separated camera views")
    p.add_argument("--res", default="1280x960", help="Resolution WxH (default: 1280x960)")
    p.add_argument("--samples", type=int, default=64, help="Cycles samples (default: 64)")
    p.add_argument("--engine", choices=("cycles", "eevee"), default="cycles", help="Render engine")
    p.add_argument("--logo-studs", action="store_true", help="Enable LEGO logo on studs (slower import)")
    p.add_argument("--high-res", action="store_true", help="Use High-res LDraw primitives")
    p.add_argument("--no-gaps", action="store_true", help="Disable realistic 0.1 mm brick gaps")
    p.add_argument("--check-collisions", action="store_true", help="Run mesh overlap collision check")
    p.add_argument("--collision-inset-mm", type=float, default=0.55, help="Inward erosion (mm) for collision check")
    return p.parse_args(argv)


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ensure_importldraw_enabled() -> None:
    import addon_utils

    loaded, enabled = addon_utils.check("io_scene_importldraw")
    if not loaded or not enabled:
        bpy.ops.preferences.addon_enable(module="io_scene_importldraw")


def import_ldraw_model(args: argparse.Namespace) -> list[bpy.types.Object]:
    ensure_importldraw_enabled()
    ldraw_path = str(Path.home() / "ldraw")
    before = set(bpy.data.objects)

    bpy.ops.import_scene.importldraw(
        filepath=str(args.model.resolve()),
        ldrawPath=ldraw_path,
        resPrims="High" if args.high_res else "Standard",
        smoothParts=True,
        look="normal",
        colourScheme="lgeo",
        addGaps=not args.no_gaps,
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
        useLogoStuds=args.logo_studs,
        bevelEdges=True,
        bevelWidth=0.5,
        bakeBevels=True,
        addEnvironment=False,
        positionCamera=False,
    )

    imported = [o for o in bpy.data.objects if o not in before]
    return imported


def get_lego_meshes(objects: list[bpy.types.Object]) -> list[bpy.types.Object]:
    return [o for o in objects if o.type == "MESH" and o.data and len(o.data.vertices) > 0]


def compute_world_bounds(meshes: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    min_v = Vector((float("inf"), float("inf"), float("inf")))
    max_v = Vector((float("-inf"), float("-inf"), float("-inf")))
    for obj in meshes:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)
    return min_v, max_v


def check_collisions(meshes: list[bpy.types.Object], inset_mm: float = 0.55) -> list[tuple[str, str, int]]:
    """Detect genuine brick interpenetrations using inward-eroded BVH trees.

    Inward erosion ignores normal stud-in-tube contact and flush neighbors while
    catching genuine geometry overlaps (misaligned axles, overlapping beams, etc.).
    """
    import bmesh

    # Detect world scale (ImportLDraw uses real scale where 1 Blender unit = 1 meter,
    # or check if dimensions are small meters vs LDU). Default inset is in meters.
    inset = inset_mm / 1000.0
    depsgraph = bpy.context.evaluated_depsgraph_get()

    aabbs: list[tuple[Vector, Vector]] = []
    for obj in meshes:
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        bmin = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        bmax = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        aabbs.append((bmin, bmax))

    def aabb_overlap(a: tuple[Vector, Vector], b: tuple[Vector, Vector], tol: float) -> bool:
        return (
            a[0].x + tol < b[1].x
            and a[1].x - tol > b[0].x
            and a[0].y + tol < b[1].y
            and a[1].y - tol > b[0].y
            and a[0].z + tol < b[1].z
            and a[1].z - tol > b[0].z
        )

    bvh_cache: dict[int, BVHTree] = {}

    def get_eroded_bvh(idx: int) -> BVHTree:
        if idx in bvh_cache:
            return bvh_cache[idx]
        obj = meshes[idx]
        eval_obj = obj.evaluated_get(depsgraph)
        bm = bmesh.new()
        bm.from_mesh(eval_obj.to_mesh())
        bm.transform(obj.matrix_world)
        bm.normal_update()
        # Shrink each vertex inward along its normal to ignore touching surfaces & stud tolerances
        for v in bm.verts:
            v.co -= v.normal * inset
        bvh = BVHTree.FromBMesh(bm)
        bm.free()
        eval_obj.to_mesh_clear()
        bvh_cache[idx] = bvh
        return bvh

    collisions: list[tuple[str, str, int]] = []
    n = len(meshes)
    for i in range(n):
        for j in range(i + 1, n):
            if not aabb_overlap(aabbs[i], aabbs[j], inset * 1.5):
                continue
            ov = get_eroded_bvh(i).overlap(get_eroded_bvh(j))
            if len(ov) >= 4:
                collisions.append((meshes[i].name, meshes[j].name, len(ov)))
    return collisions


def setup_studio(min_v: Vector, max_v: Vector) -> bpy.types.Collection:
    studio_col = bpy.data.collections.new("Studio")
    bpy.context.scene.collection.children.link(studio_col)

    center = 0.5 * (min_v + max_v)
    size = max_v - min_v
    radius = max(size.length * 0.5, 0.05)

    # Neutral bright studio world
    world = bpy.data.worlds.new("StudioWorld")
    bpy.context.scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.82, 0.85, 0.89, 1.0)
        bg.inputs[1].default_value = 0.75

    # Matte light-gray studio floor just under model bottom
    bpy.ops.mesh.primitive_plane_add(size=radius * 28.0, location=(center.x, center.y, min_v.z - 0.0002))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"
    for col in list(floor.users_collection):
        col.objects.unlink(floor)
    studio_col.objects.link(floor)

    mat = bpy.data.materials.new("StudioFloorMat")
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.76, 0.78, 0.80, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.65
    floor.data.materials.append(mat)

    def add_area_light(name: str, offset: tuple[float, float, float], energy_scale: float, size_scale: float, color: tuple[float, float, float]) -> None:
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = radius * size_scale
        ldata.size_y = radius * size_scale * 0.75
        # Scale radiant power with radius^2 so illumination stays constant across model scales
        ldata.energy = energy_scale * (radius ** 2) * 180.0
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = center + Vector(offset) * radius
        direction = center - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        studio_col.objects.link(lobj)

    # Classic 3-point product photography softboxes
    add_area_light("KeyLight", (2.4, -2.6, 2.8), 1.45, 2.2, (1.0, 0.98, 0.95))
    add_area_light("FillLight", (-2.8, -1.8, 1.8), 0.65, 2.8, (0.92, 0.96, 1.0))
    add_area_light("RimLight", (-1.0, 3.0, 2.5), 0.95, 2.0, (1.0, 0.99, 0.97))

    return studio_col


def configure_cycles_device(scene: bpy.types.Scene) -> str:
    """Enable NVIDIA GPU rendering (OPTIX -> CUDA -> CPU fallback) for Cycles.

    Respects optional CYCLES_DEVICE environment variable (AUTO, OPTIX, CUDA, CPU).
    """
    import os

    req = os.environ.get("CYCLES_DEVICE", "AUTO").strip().upper()
    if req == "CPU":
        scene.cycles.device = "CPU"
        print("Cycles compute device: CPU (forced via CYCLES_DEVICE=CPU)")
        return "CPU"

    order = (req,) if req in ("OPTIX", "CUDA") else ("OPTIX", "CUDA")
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in order:
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                gpu_devs = [d for d in prefs.devices if d.type == backend]
                if not gpu_devs:
                    continue
                for d in prefs.devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                names = ", ".join(d.name for d in gpu_devs)
                print(f"Cycles compute device: GPU ({backend}: {names})")
                return backend
            except Exception:
                continue
    except Exception:
        pass

    scene.cycles.device = "CPU"
    print("Cycles compute device: CPU (no CUDA/OptiX GPU detected)")
    return "CPU"


def configure_render(args: argparse.Namespace) -> None:
    scene = bpy.context.scene
    w_str, h_str = args.res.lower().split("x")
    scene.render.resolution_x = int(w_str)
    scene.render.resolution_y = int(h_str)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Filmic / AgX color management for crisp LEGO colors
    for look_view in ("AgX", "Filmic"):
        try:
            scene.view_settings.view_transform = look_view
            break
        except TypeError:
            continue
    scene.view_settings.exposure = 0.0

    if args.engine == "cycles":
        scene.render.engine = "CYCLES"
        backend = configure_cycles_device(scene)
        scene.cycles.samples = args.samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPTIX" if backend == "OPTIX" else "OPENIMAGEDENOISE"
        except (AttributeError, TypeError):
            try:
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
            except (AttributeError, TypeError):
                pass
    else:
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                scene.render.engine = eng
                break
            except TypeError:
                continue


VIEW_PRESETS: dict[str, tuple[float, float]] = {
    # (azimuth_deg from -Y front toward +X right, elevation_deg)
    "front_3q": (38.0, 24.0),
    "rear_3q": (218.0, 24.0),
    "side": (90.0, 12.0),
    "left": (-90.0, 12.0),
    "front": (0.0, 14.0),
    "top_3q": (35.0, 56.0),
}


def make_framed_camera(
    name: str,
    az_deg: float,
    el_deg: float,
    min_v: Vector,
    max_v: Vector,
    studio_col: bpy.types.Collection,
    lens_mm: float = 55.0,
) -> bpy.types.Object:
    center = 0.5 * (min_v + max_v)
    az = math.radians(az_deg)
    el = math.radians(el_deg)

    # Direction FROM target TO camera (az=0 is -Y, az=90 is +X)
    dir_vec = Vector((
        math.sin(az) * math.cos(el),
        -math.cos(az) * math.cos(el),
        math.sin(el),
    )).normalized()

    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.001
    cam_data.clip_end = 1000.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    studio_col.objects.link(cam_obj)

    # Compute exact bounding-sphere distance + safety margin for tight framing
    corners = [
        Vector((x, y, z))
        for x in (min_v.x, max_v.x)
        for y in (min_v.y, max_v.y)
        for z in (min_v.z, max_v.z)
    ]
    rot_quat = (-dir_vec).to_track_quat("-Z", "Y")
    rot_inv = rot_quat.conjugated()

    scene = bpy.context.scene
    aspect = scene.render.resolution_x / max(scene.render.resolution_y, 1)
    fov_x = cam_data.angle_x
    fov_y = 2.0 * math.atan(math.tan(fov_x * 0.5) / aspect)

    req_dist = 0.05
    margin = 1.18
    for c in corners:
        rel = rot_inv @ (c - center)
        # In camera local space, -Z is forward, +X right, +Y up
        dx = abs(rel.x) * margin / max(math.tan(fov_x * 0.5), 1e-4) + rel.z
        dy = abs(rel.y) * margin / max(math.tan(fov_y * 0.5), 1e-4) + rel.z
        req_dist = max(req_dist, dx, dy)

    cam_obj.location = center + dir_vec * req_dist
    cam_obj.rotation_euler = rot_quat.to_euler()
    return cam_obj


def main() -> None:
    args = parse_args()
    clear_scene()

    print(f"Importing {args.model}...")
    imported = import_ldraw_model(args)
    meshes = get_lego_meshes(imported)
    if not meshes:
        raise RuntimeError(f"No LEGO meshes imported from {args.model}")

    min_v, max_v = compute_world_bounds(meshes)
    size = max_v - min_v
    print(
        f"Imported {len(meshes)} brick meshes. "
        f"Size: {size.x*1000:.1f} x {size.y*1000:.1f} x {size.z*1000:.1f} mm"
    )

    if args.check_collisions:
        print(f"Running collision check (inset={args.collision_inset_mm} mm)...")
        cols = check_collisions(meshes, inset_mm=args.collision_inset_mm)
        cols.sort(key=lambda c: -c[2])
        major = [c for c in cols if c[2] >= 40]
        minor = [c for c in cols if c[2] < 40]
        if major:
            print(f"MAJOR COLLISIONS ({len(major)} pairs >= 40 tris; {len(minor)} minor pin/gear grazes):")
            for a, b, cnt in major[:40]:
                print(f"  - {a}  <-->  {b}  ({cnt} overlapping tri pairs)")
        else:
            print(f"Collision check PASSED: 0 major collisions ({len(minor)} minor pin-fit/gear-tooth contacts).")

    studio_col = setup_studio(min_v, max_v)
    configure_render(args)

    views = [v.strip() for v in args.views.split(",") if v.strip()]
    cameras: list[tuple[str, bpy.types.Object]] = []
    for vname in views:
        az, el = VIEW_PRESETS.get(vname, (38.0, 24.0))
        cam = make_framed_camera(f"Cam_{vname}", az, el, min_v, max_v, studio_col)
        cameras.append((vname, cam))

    if cameras:
        bpy.context.scene.camera = cameras[0][1]

    if args.blend:
        args.blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.blend.resolve()))
        print(f"Saved Blender scene: {args.blend}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        for vname, cam in cameras:
            bpy.context.scene.camera = cam
            out_file = args.out.parent / f"{args.out.name}_{vname}.png"
            bpy.context.scene.render.filepath = str(out_file.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"Rendered: {out_file}")


if __name__ == "__main__":
    main()
