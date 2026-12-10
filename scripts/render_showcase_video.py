#!/usr/bin/env python3
"""Render a crisp 9-second (216-frame @ 24 fps) studio turntable & working-mechanisms
showcase video of the Fendt Dieselross F24 + Mähbalken in Blender 5.3 directly to H.264 MP4.

Loads sim/fendt_dieselross_rigged.blend, animates a smooth 360-degree orbiting studio camera
synchronized with all 5 working tractor mechanisms (exposed side drag-link steering, rolling
drivetrain + PTO + 2-cyl pistons + fan, folding & reciprocating Mähbalken, hinged stepped
bonnet, and worm-gear 3-point hitch), and outputs:
  - renders/fendt_dieselross_showcase.mp4
  - docs/media/fendt_dieselross_showcase.mp4

Usage:
    blender --background sim/fendt_dieselross_rigged.blend --python scripts/render_showcase_video.py
"""

from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def main() -> None:
    scene = bpy.context.scene
    ctrl = bpy.data.objects["CTRL_Fendt_Dieselross"]

    # Compute clean visual bounding center of tractor meshes
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Studio")]
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for obj in meshes:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x, min_v.y, min_v.z = min(min_v.x, wc.x), min(min_v.y, wc.y), min(min_v.z, wc.z)
            max_v.x, max_v.y, max_v.z = max(max_v.x, wc.x), max(max_v.y, wc.y), max(max_v.z, wc.z)

    center = (min_v + max_v) * 0.5
    # Gentle upward bias keeps BOTH rubber tires and +52 deg open bonnet centered with generous studio margin
    target_pt = Vector((center.x, center.y, center.z * 1.04))
    radius = (max_v - min_v).length * 0.5
    cam_dist = radius * 3.60

    # Create smooth orbiting hero camera tracking target_pt
    target_empty = bpy.data.objects.new("Video_Cam_Target", None)
    target_empty.location = target_pt
    scene.collection.objects.link(target_empty)

    cam_data = bpy.data.cameras.new("Video_Cam")
    cam_data.lens = 45.0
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

    # Re-keyframe crisp 216-frame (9.0s @ 24 fps) mechanism & orbit choreography!
    total_frames = 216
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = 24

    # Clear existing animation on ctrl so we get a clean, loopable 9-second choreography
    if ctrl.animation_data:
        ctrl.animation_data_clear()

    def key_ctrl(frame: int, *, steer: float, drive: float, mower: float, hitch: float, hood: float) -> None:
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        ctrl["mower_fold_deg"] = float(mower)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        for prop in ("steer_deg", "drive_deg", "mower_fold_deg", "hitch_deg", "hood_open_deg"):
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # 0.0s .. 2.2s (1..54): Lock-to-lock front Option B steering & exposed left-side drag-link!
    key_ctrl(1, steer=0, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(22, steer=25, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(44, steer=-25, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(54, steer=18, drive=0, mower=0, hitch=0, hood=0)

    # 2.2s .. 4.8s (54..116): Cutting pass (rear wheels, PTO, 2-cyl engine & Mähbalken reciprocate) -> fold mower UP!
    key_ctrl(86, steer=18, drive=540, mower=0, hitch=0, hood=0)
    key_ctrl(116, steer=-18, drive=720, mower=84, hitch=0, hood=0)

    # 4.8s .. 7.3s (116..176): Open stepped Green bonnet (+52 deg) & raise worm-gear 3-point hitch (+32 deg) while fan spins!
    key_ctrl(144, steer=22, drive=1080, mower=84, hitch=32, hood=52)
    key_ctrl(176, steer=22, drive=1440, mower=84, hitch=32, hood=52)

    # 7.3s .. 9.0s (176..216): Close bonnet, lower mower & hitch smoothly back to starting pose (seamless loop!)
    key_ctrl(204, steer=0, drive=1440, mower=0, hitch=0, hood=0)
    key_ctrl(216, steer=0, drive=1440, mower=0, hitch=0, hood=0)

    # Smooth 360-degree camera orbit synchronized with the mechanisms (starts front-left -40 deg, sweeps right across mower, around rear hitch, and back to front-left!)
    for f in range(1, total_frames + 1):
        u = (f - 1) / float(total_frames)
        az_deg = -40.0 + 360.0 * u
        # Gentle vertical wave (18 deg front, rises slightly to 25 deg over mower & rear hitch)
        el_deg = 19.0 + 5.0 * math.sin(2.0 * math.pi * u)
        az = math.radians(az_deg)
        el = math.radians(el_deg)
        # Note: in Blender world coords from ImportLDraw, -Y is FRONT, +X is RIGHT, +Z is UP
        dx = math.sin(az) * math.cos(el)
        dy = -math.cos(az) * math.cos(el)
        dz = math.sin(el)
        cam_obj.location = target_pt + Vector((dx, dy, dz)) * cam_dist
        cam_obj.keyframe_insert(data_path="location", frame=f)

    # Configure crisp 1280x720 (720p HD YouTube-ready) Cycles CPU + OpenImageDenoise -> direct H.264 MP4!
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 10
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100

    if "--preview" in sys.argv:
        prev_dir = Path("/tmp/vid_preview")
        prev_dir.mkdir(parents=True, exist_ok=True)
        img = scene.render.image_settings
        if hasattr(img, "media_type"):
            img.media_type = "IMAGE"
        img.file_format = "PNG"
        for pf in (1, 72, 152):
            scene.frame_set(pf)
            pout = prev_dir / f"f{pf:03d}.png"
            scene.render.filepath = str(pout)
            bpy.ops.render.render(write_still=True)
            print(f"Preview frame: {pout}")
        return

    out_mp4 = ROOT / "renders" / "fendt_dieselross_showcase.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    # Remove any stale outputs first so post-render glob/check is exact
    for old in out_mp4.parent.glob("fendt_dieselross_showcase*.mp4"):
        old.unlink()
    scene.render.filepath = str(out_mp4.resolve())
    scene.render.use_file_extension = False

    # Blender 5.3 native video encoding (H.264 in MPEG-4 container, yuv420p YouTube-ready!)
    img = scene.render.image_settings
    if hasattr(img, "media_type"):
        img.media_type = "VIDEO"
    else:
        img.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"

    print(f"Rendering {total_frames}-frame 1280x720 HD H.264 YouTube showcase video to {out_mp4}...")
    bpy.ops.render.render(animation=True)

    # Guard against Blender appending frame range (e.g. 0001-0216.mp4)
    if not out_mp4.exists():
        matches = sorted(out_mp4.parent.glob("fendt_dieselross_showcase*.mp4"))
        if matches:
            matches[0].rename(out_mp4)
    if not out_mp4.exists():
        raise FileNotFoundError(f"Expected rendered video at {out_mp4}, found none.")

    print(f"SHOWCASE VIDEO COMPLETE: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
