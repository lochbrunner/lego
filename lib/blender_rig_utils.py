#!/usr/bin/env python3
"""Reusable Blender 5.3 kinematic rigging and studio turntable MP4 helpers."""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector


def find_submodel_empty(suffix: str) -> bpy.types.Object:
    """Locate an ImportLDraw submodel Empty whose name ends with '_<suffix>.ldr'."""
    target = f"_{suffix}.ldr"
    for obj in bpy.data.objects:
        if obj.type == "EMPTY" and obj.name.endswith(target):
            return obj
    raise KeyError(f"Submodel empty ending with '{target}' not found in scene")


def prep_zyx_empty(suffix: str) -> bpy.types.Object:
    """Find a submodel Empty and configure ZYX Euler order so ImportLDraw's Rx(-90) stays outermost."""
    obj = find_submodel_empty(suffix)
    obj.rotation_mode = "ZYX"
    return obj


def define_prop(
    ctrl: bpy.types.Object,
    name: str,
    default: float,
    vmin: float,
    vmax: float,
    desc: str,
) -> None:
    """Register a custom slider property on a Blender control Empty."""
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


def add_driver(
    obj: bpy.types.Object,
    data_path: str,
    index: int,
    ctrl: bpy.types.Object,
    prop_name: str,
    expr: str,
) -> None:
    """Bind a Blender scripted driver reading custom property `prop_name` (as variable `v`) from `ctrl`."""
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


def add_multi_driver(
    obj: bpy.types.Object,
    data_path: str,
    index: int,
    ctrl: bpy.types.Object,
    prop_map: dict[str, str],
    expr: str,
) -> None:
    """Bind a Blender scripted driver reading multiple custom properties from `ctrl`."""
    fcurve = obj.driver_add(data_path, index)
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    for var_name, prop_name in prop_map.items():
        var = drv.variables.new()
        var.name = var_name
        var.type = "SINGLE_PROP"
        tgt = var.targets[0]
        tgt.id_type = "OBJECT"
        tgt.id = ctrl
        tgt.data_path = f'["{prop_name}"]'
    drv.expression = expr


def compute_scene_lego_bounds(exclude_prefixes: tuple[str, ...] = ("Studio",)) -> tuple[Vector, Vector]:
    """Compute world-space (min_v, max_v) across all non-studio MESH objects in the current scene."""
    meshes = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.name.startswith(exclude_prefixes)
    ]
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for obj in meshes:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x, min_v.y, min_v.z = min(min_v.x, wc.x), min(min_v.y, wc.y), min(min_v.z, wc.z)
            max_v.x, max_v.y, max_v.z = max(max_v.x, wc.x), max(max_v.y, wc.y), max(max_v.z, wc.z)
    return min_v, max_v


def create_orbit_video_camera(
    scene: bpy.types.Scene,
    target_pt: Vector,
    cam_dist: float,
    total_frames: int,
    *,
    start_az_deg: float = -40.0,
    base_el_deg: float = 19.0,
    el_wave_deg: float = 5.0,
    lens_mm: float = 45.0,
) -> bpy.types.Object:
    """Create a tracked camera orbiting smoothly 360 degrees around target_pt across 1..total_frames."""
    target_empty = bpy.data.objects.new("Video_Cam_Target", None)
    target_empty.location = target_pt
    scene.collection.objects.link(target_empty)

    cam_data = bpy.data.cameras.new("Video_Cam")
    cam_data.lens = lens_mm
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.005
    cam_data.clip_end = 50.0
    cam_obj = bpy.data.objects.new("Video_Cam", cam_data)
    scene.collection.objects.link(cam_obj)

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target_empty
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = cam_obj

    for f in range(1, total_frames + 1):
        u = (f - 1) / float(total_frames)
        az = math.radians(start_az_deg + 360.0 * u)
        el = math.radians(base_el_deg + el_wave_deg * math.sin(2.0 * math.pi * u))
        dx = math.sin(az) * math.cos(el)
        dy = -math.cos(az) * math.cos(el)
        dz = math.sin(el)
        cam_obj.location = target_pt + Vector((dx, dy, dz)) * cam_dist
        cam_obj.keyframe_insert(data_path="location", frame=f)

    return cam_obj


def configure_cycles_mp4(
    scene: bpy.types.Scene,
    out_mp4: Path,
    *,
    res_x: int = 1280,
    res_y: int = 720,
    samples: int = 10,
    fps: int = 24,
    crf: str = "HIGH",
) -> None:
    """Configure Cycles (GPU OptiX/CUDA auto-detect with CPU fallback) + denoised H.264 MP4 rendering."""
    from lib.render_scene import configure_cycles_device

    scene.render.engine = "CYCLES"
    backend = configure_cycles_device(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPTIX" if backend == "OPTIX" else "OPENIMAGEDENOISE"
    except (AttributeError, TypeError):
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3

    scene.render.fps = fps
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    for old in out_mp4.parent.glob(f"{out_mp4.stem}*.mp4"):
        old.unlink()
    scene.render.filepath = str(out_mp4.resolve())
    scene.render.use_file_extension = False

    img = scene.render.image_settings
    if hasattr(img, "media_type"):
        img.media_type = "VIDEO"
    else:
        img.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = crf
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"


def finalize_mp4_output(out_mp4: Path) -> Path:
    """Normalize Blender's animation output filename (strips appended frame range if present)."""
    if not out_mp4.exists():
        matches = sorted(out_mp4.parent.glob(f"{out_mp4.stem}*.mp4"))
        if matches:
            matches[0].rename(out_mp4)
    if not out_mp4.exists():
        raise FileNotFoundError(f"Expected rendered video at {out_mp4}, found none.")
    return out_mp4
