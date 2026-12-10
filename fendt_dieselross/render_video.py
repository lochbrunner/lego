#!/usr/bin/env python3
"""Render a crisp 9-second (216-frame @ 24 fps) 1280x720 HD YouTube-ready studio turntable &
working-mechanisms showcase video of the Fendt Dieselross F24 + Mähbalken in Blender 5.3.

Outputs (gitignored):
  - fendt_dieselross/renders/fendt_dieselross_showcase.mp4

Usage:
    blender --background fendt_dieselross/sim/fendt_dieselross_rigged.blend --python fendt_dieselross/render_video.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import bpy
from mathutils import Vector

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.blender_rig_utils import (
    compute_scene_lego_bounds,
    configure_cycles_mp4,
    create_orbit_video_camera,
    finalize_mp4_output,
)


def main() -> None:
    scene = bpy.context.scene
    ctrl = bpy.data.objects["CTRL_Fendt_Dieselross"]

    min_v, max_v = compute_scene_lego_bounds()
    center = (min_v + max_v) * 0.5
    # Gentle upward bias keeps BOTH rubber tires and +52 deg open bonnet centered with generous studio margin
    target_pt = Vector((center.x, center.y, center.z * 1.04))
    radius = (max_v - min_v).length * 0.5
    cam_dist = radius * 3.60

    total_frames = 216
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = 24

    if ctrl.animation_data:
        ctrl.animation_data_clear()

    def key_ctrl(frame: int, *, steer: float, drive: float, mower: float, hitch: float, hood: float) -> None:
        ctrl["steer_deg"] = float(steer)
        ctrl["drive_deg"] = float(drive)
        if "mower_clutch" in ctrl:
            ctrl["mower_clutch"] = 1.0 if mower <= 10.0 else 0.0
        ctrl["mower_fold_deg"] = float(mower)
        ctrl["hitch_deg"] = float(hitch)
        ctrl["hood_open_deg"] = float(hood)
        props = ["steer_deg", "drive_deg", "mower_fold_deg", "hitch_deg", "hood_open_deg"]
        if "mower_clutch" in ctrl:
            props.append("mower_clutch")
        for prop in props:
            ctrl.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # 0.0s .. 2.2s (1..54): Lock-to-lock front Option B steering & exposed left-side drag-link!
    key_ctrl(1, steer=0, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(22, steer=25, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(44, steer=-25, drive=0, mower=0, hitch=0, hood=0)
    key_ctrl(54, steer=18, drive=0, mower=0, hitch=0, hood=0)

    # 2.2s .. 4.8s (54..116): Cutting pass (rear wheels, PTO, 2-cyl engine & Mähbalken reciprocate) -> fold mower UP!
    key_ctrl(86, steer=18, drive=540, mower=0, hitch=0, hood=0)
    key_ctrl(116, steer=-18, drive=720, mower=84, hitch=0, hood=0)

    # 4.8s .. 7.3s (116..176): Open stepped Green bonnet (+52 deg) & raise worm-gear 3-point hitch (+32 deg)!
    key_ctrl(144, steer=22, drive=1080, mower=84, hitch=32, hood=52)
    key_ctrl(176, steer=22, drive=1440, mower=84, hitch=32, hood=52)

    # 7.3s .. 9.0s (176..216): Close bonnet, lower mower & hitch smoothly back to starting pose (seamless loop!)
    key_ctrl(204, steer=0, drive=1440, mower=0, hitch=0, hood=0)
    key_ctrl(216, steer=0, drive=1440, mower=0, hitch=0, hood=0)

    create_orbit_video_camera(
        scene,
        target_pt,
        cam_dist,
        total_frames,
        start_az_deg=-40.0,
        base_el_deg=19.0,
        el_wave_deg=5.0,
        lens_mm=45.0,
    )

    out_mp4 = MODEL_DIR / "renders" / "fendt_dieselross_showcase.mp4"
    configure_cycles_mp4(scene, out_mp4, res_x=1280, res_y=720, samples=10, fps=24, crf="HIGH")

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

    print(f"Rendering {total_frames}-frame 1280x720 HD H.264 YouTube showcase video to {out_mp4}...")
    bpy.ops.render.render(animation=True)
    finalize_mp4_output(out_mp4)
    print(f"SHOWCASE VIDEO COMPLETE: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
