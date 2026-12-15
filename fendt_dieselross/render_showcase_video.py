#!/usr/bin/env python3
"""Cinematic YouTube showcase director for the 1950s Fendt Dieselross F24 LEGO Collection.

Choreographs a ~75-second realistic farm-workday story ("A Day in the Field") on a
pure #FFFFFF studio infinity cyclorama (zero cluttered background) with soft grounded
shadows, smooth cinema camera moves, real zero-slip Ackermann rolling paths, and ALL
five working utilities:
  1. Act 1 — Brick-by-brick drop-in workshop assembly & hero reveal
  2. Act 2 — Morning startup: open stepped bonnet, idling 2-cyl diesel & Lenkstange check
  3. Act 3 — Utility 01: Side Mähbalken (lower, engage clutch, reciprocating cut, disengage & fold)
  4. Act 4 — Utility 02: Kreiselheuer (articulating dual-UJ Zapfwelle + counter-rotating twin rotors)
  5. Act 5 — Utility 03: Kartoffelroder (Rodeschar dig & 6-spoke Schleuderrad beside Fangkorb)
  6. Act 6 — Utility 04: Zweischar-Volldrehpflug (furrow pass, worm-gear lift & 180° headland flip!)
  7. Act 7 — Utility 05: Einachs-Kipper (curved timber haul, 42° hydraulic ram dump & finale)

Usage:
  # Fast preview stills across all 7 acts (~15s) to visually inspect framing & overlays:
  python3 fendt_dieselross/render_showcase_video.py --preview-stills /tmp/vid_stills

  # Full YouTube 1080p @ 24fps render with mastered stereo soundtrack:
  python3 fendt_dieselross/render_showcase_video.py
"""

from __future__ import annotations

import argparse
import array
import json
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))


def _collection_total_pieces(fallback: int = 1324) -> int:
    bom_json = ROOT / "docs" / "fendt_dieselross" / "data" / "collection_bom.json"
    try:
        return int(json.loads(bom_json.read_text(encoding="utf-8"))["total_pieces"])
    except Exception:
        return fallback


from video_webgpu_renderer import (  # noqa: E402
    FrameState,
    ModelAsset,
    OverlaySpec,
    ShotSpec,
    clamp,
    eval_track,
    eval_track3,
    lerp,
    local_to_world_pt,
    orbit_eye,
    render_showcase_video,
    smootherstep,
)

# ---------------------------------------------------------------------------
# Exact Fendt Dieselross WebGPU World Constants (LDRAW_SCALE = 0.004)
# ---------------------------------------------------------------------------
# World axes: +X right, +Y up, +Z front, floor Y = 0
R_REAR_TIRE = 0.536     # rear axle center Y = 0.536 -> exact zero-slip roll radius
WHEELBASE = 1.591       # front axle Z = +1.591, rear axle Z = 0.000
MOWER_SYNC_DEG = 360.0 / 1.4  # 257.142857° drive_deg == 1 full mower eccentric rev (360°)

# Submodels driven during parked engine idle (rear wheels remain stationary!)
ENGINE_IDLE_SUBMODELS = (
    "driveshaft_engine",
    "engine_crank",
    "engine_conrod_1",
    "engine_piston_1",
    "engine_conrod_2",
    "engine_piston_2",
)

MODELS = [
    ModelAsset(
        id="fendt_dieselross",
        mpd_url="/fendt_dieselross/models/fendt_dieselross.mpd",
        rig_url="/fendt_dieselross/data/rig_tractor.json",
    ),
    ModelAsset(
        id="fendt_with_kreiselheuer",
        mpd_url="/fendt_dieselross/models/fendt_with_kreiselheuer.mpd",
        rig_url="/fendt_dieselross/data/rig_kreiselheuer.json",
    ),
    ModelAsset(
        id="fendt_with_kartoffelroder",
        mpd_url="/fendt_dieselross/models/fendt_with_kartoffelroder.mpd",
        rig_url="/fendt_dieselross/data/rig_kartoffelroder.json",
    ),
    ModelAsset(
        id="fendt_with_drehpflug",
        mpd_url="/fendt_dieselross/models/fendt_with_drehpflug.mpd",
        rig_url="/fendt_dieselross/data/rig_drehpflug.json",
    ),
    ModelAsset(
        id="fendt_with_kipper",
        mpd_url="/fendt_dieselross/models/fendt_with_kipper.mpd",
        rig_url="/fendt_dieselross/data/rig_kipper.json",
    ),
]


# ---------------------------------------------------------------------------
# Zero-Slip Ackermann / Bicycle Vehicle Path Integrator
# ---------------------------------------------------------------------------

def integrate_drive_path(
    fps: int,
    duration_s: float,
    speed_fn: Callable[[float], float],
    steer_fn: Callable[[float], float],
    *,
    start_pose: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    start_drive_deg: float = 0.0,
) -> list[tuple[tuple[float, float, float, float], float, float]]:
    """Integrate (tx, ty, tz, yaw_deg), drive_deg, and steer_deg with exact zero wheel slip.

    Sign conventions verified against docs/viewer/ldraw_parser.js:
      - Forward travel (+ds along local +Z) -> drive_deg DECREASES: d(drive_deg) = -(ds / R) * 180/pi
      - steer_deg > 0 turns front wheels LEFT (-X) -> heading yaw_deg DECREASES when moving forward
      - steer_deg < 0 turns front wheels RIGHT (+X) -> heading yaw_deg INCREASES when moving forward
    """
    n = int(round(duration_s * fps))
    dt = 1.0 / fps
    tx, ty, tz, yaw_deg = start_pose
    drive_deg = start_drive_deg
    out: list[tuple[tuple[float, float, float, float], float, float]] = []
    substeps = 8
    sdt = dt / substeps

    for i in range(n):
        t = i * dt
        st_now = steer_fn(t)
        out.append(((tx, ty, tz, yaw_deg), drive_deg, st_now))
        for k in range(substeps):
            tk = t + (k + 0.5) * sdt
            v = speed_fn(tk)
            st = steer_fn(tk)
            ds = v * sdt
            yaw_rad = math.radians(yaw_deg)
            tx += ds * math.sin(yaw_rad)
            tz += ds * math.cos(yaw_rad)
            # Bicycle model heading rate (positive steer_deg steers toward -X -> decreases yaw_deg)
            d_yaw_rad = -(ds / WHEELBASE) * math.tan(math.radians(st))
            yaw_deg += math.degrees(d_yaw_rad)
            # Zero-slip rear tire roll
            drive_deg -= math.degrees(ds / R_REAR_TIRE)
    return out


def compute_exact_speed_scale(
    fps: int,
    t0: float,
    t1: float,
    raw_speed_fn: Callable[[float], float],
    target_drive_delta_deg: float,
) -> float:
    """Scale a speed profile over [t0, t1] so total Δdrive_deg hits an exact target (e.g. mower sync)."""
    steps = max(200, int((t1 - t0) * fps * 8))
    dt = (t1 - t0) / steps
    dist = sum(raw_speed_fn(t0 + (i + 0.5) * dt) * dt for i in range(steps))
    if abs(dist) < 1e-9:
        return 1.0
    target_dist = abs(target_drive_delta_deg) * math.pi / 180.0 * R_REAR_TIRE
    return target_dist / dist


def smoothed_camera_pose(
    poses: list[tuple[float, float, float, float]],
    lag_s: float,
    fps: int,
    lead_frac: float = 0.0,
) -> list[tuple[float, float, float, float]]:
    """Build a smoothly damped camera anchor pose so moving vehicles show natural floor parallax."""
    n = len(poses)
    if n == 0:
        return []
    alpha = 1.0 - math.exp(-1.0 / max(0.05, lag_s * fps))
    cx, cy, cz, cyaw = poses[0]
    res: list[tuple[float, float, float, float]] = []
    for i, (tx, ty, tz, yaw) in enumerate(poses):
        # Optional subtle forward look-ahead blend mixed with exponential lag
        j = min(n - 1, i + int(round(lead_frac * fps)))
        gx, gy, gz, gyaw = poses[j]
        cx += (gx - cx) * alpha
        cy += (gy - cy) * alpha
        cz += (gz - cz) * alpha
        cyaw += (gyaw - cyaw) * alpha
        res.append((cx, cy, cz, cyaw))
    return res


# ---------------------------------------------------------------------------
# 7-Act Realistic Farm Workday Storyboard
# ---------------------------------------------------------------------------

def build_act1_reveal(fps: int) -> ShotSpec:
    """Act 1: Progressive brick-by-brick drop-in workshop assembly & heroic studio reveal."""
    dur = 7.8
    n = int(round(dur * fps))
    frames: list[FrameState] = []

    for i in range(n):
        t = i / fps
        u_build = clamp(t / 4.7)
        reveal = 0.015 + 0.985 * (0.28 * u_build + 0.72 * smootherstep(u_build)) if t < 4.7 else 1.0

        az = eval_track([(0.0, -58.0), (4.7, -24.0), (7.8, 28.0)], t, ease="smooth")
        el = eval_track([(0.0, 14.0), (4.5, 22.0), (7.8, 20.0)], t, ease="smoother")
        dist = eval_track([(0.0, 4.55), (4.7, 5.15), (7.8, 4.95)], t, ease="smoother")
        tgt = eval_track3(
            [(0.0, (0.04, 0.68, 0.64)), (4.7, (-0.10, 0.86, 0.72)), (7.8, (-0.12, 0.84, 0.74))],
            t,
            ease="smoother",
        )
        fov = eval_track([(0.0, 38.0), (7.8, 37.0)], t, ease="smooth")

        frames.append(
            FrameState(
                model_id="fendt_dieselross",
                sliders={
                    "steer_deg": 0.0,
                    "drive_deg": 0.0,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hitch_deg": 0.0,
                    "hood_open_deg": 0.0,
                },
                eye=orbit_eye(tgt, az, el, dist),
                target=tgt,
                fov_deg=fov,
                build_reveal=reveal,
            )
        )

    return ShotSpec(
        shot_id="01_reveal",
        model_id="fendt_dieselross",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="title",
                kicker="LEGO® TECHNIC · SCALE 1:11",
                title="Fendt Dieselross F24",
                subtitle=f"{_collection_total_pieces():,} Pieces · Five Working 1950s Farm Utilities",
                accent_hex="#1B7A3E",
                start_s=3.9,
                end_s=7.4,
                fade_s=0.42,
            )
        ],
    )


def build_act2_morning_check(fps: int) -> ShotSpec:
    """Act 2: Parked morning startup — stepped bonnet opens, 2-cyl diesel idles, Lenkstange steering check."""
    dur = 8.4
    n = int(round(dur * fps))
    frames: list[FrameState] = []

    for i in range(n):
        t = i / fps
        hood = eval_track([(0.0, 0.0), (0.25, 0.0), (1.55, 42.0), (6.7, 42.0), (7.95, 0.0)], t)
        steer = eval_track(
            [(0.0, 0.0), (3.7, 0.0), (4.75, 25.0), (6.05, -25.0), (7.1, 0.0)],
            t,
            ease="smoother",
        )

        if t < 0.9:
            idle_deg = 0.0
        else:
            dt_run = t - 0.9
            ramp = smootherstep(clamp(dt_run / 0.7))
            idle_deg = -(dt_run * 245.0 * (0.35 + 0.65 * ramp))

        overrides = {sub: {"drive_deg": idle_deg} for sub in ENGINE_IDLE_SUBMODELS}

        tgt = eval_track3(
            [
                (0.0, (0.04, 0.78, 0.88)),
                (1.7, (0.02, 0.90, 1.06)),
                (3.5, (-0.04, 0.88, 1.06)),
                (4.6, (-0.24, 0.48, 1.12)),
                (6.6, (-0.22, 0.46, 1.18)),
                (8.4, (0.04, 0.72, 0.82)),
            ],
            t,
            ease="smoother",
        )
        az = eval_track(
            [(0.0, -34.0), (1.7, -54.0), (3.5, -28.0), (4.6, -78.0), (6.6, -50.0), (8.4, -38.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 22.0), (1.7, 32.0), (3.5, 30.0), (4.6, 18.0), (6.6, 16.0), (8.4, 20.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 3.85), (1.7, 2.05), (3.5, 2.00), (4.6, 2.35), (6.6, 2.45), (8.4, 4.25)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 36.0), (1.7, 30.0), (3.5, 30.0), (4.6, 32.0), (6.6, 32.0), (8.4, 37.0)],
            t,
            ease="smoother",
        )

        frames.append(
            FrameState(
                model_id="fendt_dieselross",
                sliders={
                    "steer_deg": steer,
                    "drive_deg": 0.0,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hitch_deg": 0.0,
                    "hood_open_deg": hood,
                },
                eye=orbit_eye(tgt, az, el, dist),
                target=tgt,
                fov_deg=fov,
                submodel_overrides=overrides,
            )
        )

    return ShotSpec(
        shot_id="02_morning_check",
        model_id="fendt_dieselross",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="MORNING STARTUP · MECHANICS",
                title="2-Cylinder Diesel & Lenkstange",
                subtitle="Idling pistons & crankshaft under stepped bonnet · Exposed drag-link",
                accent_hex="#1B7A3E",
                start_s=0.6,
                end_s=4.9,
                fade_s=0.38,
            )
        ],
    )


def build_act3_mower(fps: int) -> ShotSpec:
    """Act 3: Utility 01 — Side Mähbalken. Roll in folded -> lower -> engage clutch -> cut -> disengage & fold."""
    dur = 9.6

    def raw_seg_a(t: float) -> float:
        if t < 0.0 or t >= 1.8:
            return 0.0
        return 1.0 - smootherstep(clamp((t - 0.65) / 1.15))

    def raw_seg_b(t: float) -> float:
        if t < 3.4 or t >= 7.4:
            return 0.0
        ramp_in = smootherstep(clamp((t - 3.4) / 0.48))
        ramp_out = 1.0 - smootherstep(clamp((t - 6.85) / 0.55))
        return ramp_in * ramp_out

    scale_a = compute_exact_speed_scale(fps, 0.0, 1.8, raw_seg_a, MOWER_SYNC_DEG * 1.0)
    scale_b = compute_exact_speed_scale(fps, 3.4, 7.4, raw_seg_b, MOWER_SYNC_DEG * 4.0)

    def speed_fn(t: float) -> float:
        if t < 1.8:
            return raw_seg_a(t) * scale_a
        if 3.4 <= t < 7.4:
            return raw_seg_b(t) * scale_b
        if t >= 8.1:
            return 1.45 * smootherstep(clamp((t - 8.1) / 0.65))
        return 0.0

    def steer_fn(t: float) -> float:
        return eval_track([(0.0, 0.0), (7.8, 0.0), (8.8, 18.0), (9.6, 18.0)], t, ease="smoother")

    path = integrate_drive_path(fps, dur, speed_fn, steer_fn, start_pose=(0.0, 0.0, -3.4, 0.0))
    poses = [p[0] for p in path]
    cam_poses = smoothed_camera_pose(poses, lag_s=0.36, fps=fps)

    frames: list[FrameState] = []
    for i, (pose, drive_deg, steer_deg) in enumerate(path):
        t = i / fps
        fold = eval_track([(0.0, 65.0), (1.85, 65.0), (3.1, 0.0), (7.55, 0.0), (8.8, 65.0)], t, ease="smoother")
        clutch = 1.0 if 3.28 <= t < 7.45 else 0.0

        local_tgt = eval_track3(
            [
                (0.0, (0.28, 0.62, 0.78)),
                (1.9, (0.56, 0.42, 0.78)),
                (3.6, (0.72, 0.34, 0.78)),
                (7.3, (0.64, 0.38, 0.76)),
                (9.6, (0.18, 0.68, 0.75)),
            ],
            t,
            ease="smoother",
        )
        wt = local_to_world_pt(local_tgt, pose)
        ct = local_to_world_pt(local_tgt, cam_poses[i])
        tgt = (lerp(wt[0], ct[0], 0.25), wt[1], lerp(wt[2], ct[2], 0.25))

        az_local = eval_track(
            [(0.0, 36.0), (2.0, 46.0), (3.7, 34.0), (7.3, 62.0), (9.6, 34.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 19.0), (2.0, 17.0), (3.7, 15.0), (7.3, 19.0), (9.6, 22.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 4.75), (2.0, 3.60), (3.7, 3.15), (7.3, 3.35), (9.6, 4.85)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 37.0), (3.7, 32.0), (7.3, 33.0), (9.6, 37.0)],
            t,
            ease="smoother",
        )
        eye = orbit_eye(tgt, az_local + cam_poses[i][3], el, dist)

        frames.append(
            FrameState(
                model_id="fendt_dieselross",
                sliders={
                    "steer_deg": steer_deg,
                    "drive_deg": drive_deg,
                    "mower_clutch": clutch,
                    "mower_fold_deg": fold,
                    "hitch_deg": 0.0,
                    "hood_open_deg": 0.0,
                },
                eye=eye,
                target=tgt,
                fov_deg=fov,
                world_pose=pose,
            )
        )

    return ShotSpec(
        shot_id="03_mower",
        model_id="fendt_dieselross",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="UTILITY 01 · SIDE MOWER",
                title="Clutched Mähbalken",
                subtitle="Shutoff clutch lever · Pitman rod & reciprocating knife blade",
                accent_hex="#D97706",
                start_s=0.7,
                end_s=5.5,
                fade_s=0.38,
            )
        ],
    )


def build_act4_kreiselheuer(fps: int) -> ShotSpec:
    """Act 4: Utility 02 — Kreiselheuer (Hay Tedder). Articulating dual-UJ Zapfwelle & counter-rotating twin rotors."""
    dur = 9.2

    def speed_fn(t: float) -> float:
        return eval_track(
            [(0.0, 1.35), (1.3, 0.70), (2.9, 1.98), (7.4, 1.98), (8.8, 0.90), (9.2, 0.65)],
            t,
            ease="smooth",
        )

    def steer_fn(t: float) -> float:
        return eval_track([(0.0, 0.0), (3.0, 0.0), (5.0, -11.0), (7.4, -6.0), (8.8, 0.0)], t, ease="smoother")

    path = integrate_drive_path(fps, dur, speed_fn, steer_fn, start_pose=(0.0, 0.0, -4.0, 0.0))
    poses = [p[0] for p in path]
    cam_poses = smoothed_camera_pose(poses, lag_s=0.34, fps=fps)

    frames: list[FrameState] = []
    for i, (pose, drive_deg, steer_deg) in enumerate(path):
        t = i / fps
        hitch = eval_track([(0.0, 26.0), (1.2, 26.0), (2.8, -4.0), (7.4, -4.0), (8.8, 26.0)], t, ease="smoother")

        local_tgt = eval_track3(
            [
                (0.0, (0.02, 0.56, -0.78)),
                (2.9, (0.02, 0.50, -0.82)),
                (5.4, (0.00, 0.62, -0.65)),
                (7.6, (0.00, 0.66, -0.25)),
                (9.2, (0.00, 0.68, -0.10)),
            ],
            t,
            ease="smoother",
        )
        wt = local_to_world_pt(local_tgt, pose)
        ct = local_to_world_pt(local_tgt, cam_poses[i])
        tgt = (lerp(wt[0], ct[0], 0.20), wt[1], lerp(wt[2], ct[2], 0.20))

        az_local = eval_track(
            [(0.0, 126.0), (2.9, 134.0), (5.5, 174.0), (7.7, 214.0), (9.2, 224.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 21.0), (2.9, 19.0), (5.5, 32.0), (7.7, 24.0), (9.2, 21.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 2.95), (2.9, 2.85), (5.5, 4.95), (7.7, 5.25), (9.2, 5.45)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 32.0), (2.9, 32.0), (5.5, 37.0), (9.2, 38.0)],
            t,
            ease="smoother",
        )
        eye = orbit_eye(tgt, az_local + cam_poses[i][3], el, dist)

        frames.append(
            FrameState(
                model_id="fendt_with_kreiselheuer",
                sliders={
                    "steer_deg": steer_deg,
                    "drive_deg": drive_deg,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hitch_deg": hitch,
                    "hood_open_deg": 0.0,
                },
                eye=eye,
                target=tgt,
                fov_deg=fov,
                world_pose=pose,
            )
        )

    return ShotSpec(
        shot_id="04_kreiselheuer",
        model_id="fendt_with_kreiselheuer",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="UTILITY 02 · HAY TEDDER",
                title="Kreiselheuer",
                subtitle="Articulating dual-UJ Zapfwelle · Counter-rotating twin tine rotors",
                accent_hex="#DC2626",
                start_s=0.6,
                end_s=5.1,
                fade_s=0.38,
            )
        ],
    )


def build_act5_kartoffelroder(fps: int) -> ShotSpec:
    """Act 5: Utility 03 — Kartoffelroder (Potato Digger). Low dynamic sweep on 6-spoke Schleuderrad & Fangkorb."""
    dur = 8.4

    def speed_fn(t: float) -> float:
        return eval_track(
            [(0.0, 1.15), (1.5, 1.90), (6.4, 1.95), (8.0, 1.05), (8.4, 0.85)],
            t,
            ease="smooth",
        )

    def steer_fn(t: float) -> float:
        return eval_track([(0.0, 0.0), (4.2, 0.0), (6.3, 8.0), (8.4, 5.0)], t, ease="smoother")

    path = integrate_drive_path(fps, dur, speed_fn, steer_fn, start_pose=(0.0, 0.0, -3.6, 0.0))
    poses = [p[0] for p in path]
    cam_poses = smoothed_camera_pose(poses, lag_s=0.32, fps=fps)

    frames: list[FrameState] = []
    for i, (pose, drive_deg, steer_deg) in enumerate(path):
        t = i / fps
        hitch = eval_track([(0.0, 26.0), (0.5, 26.0), (1.8, -8.0), (6.5, -8.0), (7.9, 28.0)], t, ease="smoother")

        local_tgt = eval_track3(
            [
                (0.0, (0.04, 0.56, -1.15)),
                (2.6, (0.02, 0.54, -1.35)),
                (5.4, (-0.02, 0.56, -1.20)),
                (8.4, (0.00, 0.70, -0.15)),
            ],
            t,
            ease="smoother",
        )
        wt = local_to_world_pt(local_tgt, pose)
        ct = local_to_world_pt(local_tgt, cam_poses[i])
        tgt = (lerp(wt[0], ct[0], 0.18), wt[1], lerp(wt[2], ct[2], 0.18))

        az_local = eval_track(
            [(0.0, 134.0), (2.7, 162.0), (5.4, 206.0), (8.4, 224.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 17.0), (2.7, 15.0), (5.4, 19.0), (8.4, 22.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 3.85), (2.7, 3.55), (5.4, 3.95), (8.4, 5.30)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 35.0), (2.7, 33.0), (5.4, 35.0), (8.4, 38.0)],
            t,
            ease="smoother",
        )
        eye = orbit_eye(tgt, az_local + cam_poses[i][3], el, dist)

        frames.append(
            FrameState(
                model_id="fendt_with_kartoffelroder",
                sliders={
                    "steer_deg": steer_deg,
                    "drive_deg": drive_deg,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hitch_deg": hitch,
                    "hood_open_deg": 0.0,
                },
                eye=eye,
                target=tgt,
                fov_deg=fov,
                world_pose=pose,
            )
        )

    return ShotSpec(
        shot_id="05_kartoffelroder",
        model_id="fendt_with_kartoffelroder",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="UTILITY 03 · POTATO DIGGER",
                title="Kartoffelroder",
                subtitle="PTO bevel gearbox · 6-spoke Schleuderrad & slatted Fangkorb",
                accent_hex="#B45309",
                start_s=0.6,
                end_s=4.8,
                fade_s=0.38,
            )
        ],
    )


def build_act6_drehpflug(fps: int) -> ShotSpec:
    """Act 6: Utility 04 — Zweischar-Volldrehpflug. Plow furrow -> brake -> lift -> 180° headland turnover -> return!"""
    dur = 10.4

    def speed_fn(t: float) -> float:
        if t < 2.4:
            return 1.60 * (1.0 - smootherstep(clamp((t - 1.3) / 1.1)))
        if t >= 8.35:
            return 1.50 * smootherstep(clamp((t - 8.35) / 0.75))
        return 0.0

    def steer_fn(t: float) -> float:
        return eval_track([(0.0, 0.0), (8.1, 0.0), (9.2, -18.0), (10.4, -18.0)], t, ease="smoother")

    path = integrate_drive_path(fps, dur, speed_fn, steer_fn, start_pose=(0.0, 0.0, -2.4, 0.0))
    poses = [p[0] for p in path]
    cam_poses = smoothed_camera_pose(poses, lag_s=0.34, fps=fps)

    frames: list[FrameState] = []
    for i, (pose, drive_deg, steer_deg) in enumerate(path):
        t = i / fps
        hitch = eval_track(
            [(0.0, -10.0), (2.45, -10.0), (4.05, 32.0), (6.95, 32.0), (8.25, -10.0)],
            t,
            ease="smoother",
        )
        plow_flip = eval_track(
            [(0.0, 0.0), (4.25, 0.0), (6.75, 180.0), (10.4, 180.0)],
            t,
            ease="smoother",
        )

        # Generous crane framing around rear tractor + suspended 180° turning moldboards
        local_tgt = eval_track3(
            [
                (0.0, (0.04, 0.60, -0.55)),
                (2.6, (0.04, 0.62, -1.25)),
                (4.3, (0.02, 0.72, -1.45)),
                (6.8, (0.00, 0.72, -1.45)),
                (8.4, (0.02, 0.66, -0.45)),
                (10.4, (0.02, 0.68, -0.25)),
            ],
            t,
            ease="smoother",
        )
        wt = local_to_world_pt(local_tgt, pose)
        ct = local_to_world_pt(local_tgt, cam_poses[i])
        tgt = (lerp(wt[0], ct[0], 0.18), wt[1], lerp(wt[2], ct[2], 0.18))

        az_local = eval_track(
            [(0.0, -142.0), (2.6, -148.0), (4.3, -160.0), (6.8, -236.0), (8.6, -222.0), (10.4, -214.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 19.0), (2.6, 18.0), (4.3, 17.0), (6.8, 21.0), (8.6, 22.0), (10.4, 22.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 5.15), (2.6, 4.15), (4.3, 3.85), (6.8, 3.95), (8.6, 5.15), (10.4, 5.40)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 37.0), (4.3, 33.0), (6.8, 33.0), (8.8, 37.0)],
            t,
            ease="smoother",
        )
        eye = orbit_eye(tgt, az_local + cam_poses[i][3], el, dist)

        frames.append(
            FrameState(
                model_id="fendt_with_drehpflug",
                sliders={
                    "steer_deg": steer_deg,
                    "drive_deg": drive_deg,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hitch_deg": hitch,
                    "hood_open_deg": 0.0,
                    "plow_flip_deg": plow_flip,
                },
                eye=eye,
                target=tgt,
                fov_deg=fov,
                world_pose=pose,
            )
        )

    return ShotSpec(
        shot_id="06_drehpflug",
        model_id="fendt_with_drehpflug",
        duration_s=dur,
        frames=frames,
        xfade_s=0.45,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="UTILITY 04 · REVERSIBLE PLOW",
                title="Zweischar-Volldrehpflug",
                subtitle="Worm-gear 3-point lift & full 180° headland turnover",
                accent_hex="#1D4ED8",
                start_s=0.6,
                end_s=5.4,
                fade_s=0.38,
            )
        ],
    )


def build_act7_kipper_finale(fps: int) -> ShotSpec:
    """Act 7: Utility 05 — Einachs-Kipper. Curved firewood haul -> 42° hydraulic dump -> grand collection finale."""
    dur = 11.0

    def speed_fn(t: float) -> float:
        if t < 3.0:
            return 1.85 * (1.0 - smootherstep(clamp((t - 1.8) / 1.2)))
        return 0.0

    def steer_fn(t: float) -> float:
        return eval_track([(0.0, -14.0), (1.6, -11.0), (2.9, 0.0), (11.0, 0.0)], t, ease="smoother")

    path = integrate_drive_path(fps, dur, speed_fn, steer_fn, start_pose=(-1.1, 0.0, -3.5, -22.0))
    poses = [p[0] for p in path]
    cam_poses = smoothed_camera_pose(poses, lag_s=0.36, fps=fps)

    frames: list[FrameState] = []
    for i, (pose, drive_deg, steer_deg) in enumerate(path):
        t = i / fps
        tip = eval_track(
            [(0.0, 0.0), (3.15, 0.0), (5.35, 42.0), (6.35, 42.0), (7.85, 0.0)],
            t,
            ease="smoother",
        )

        local_tgt = eval_track3(
            [
                (0.0, (0.00, 0.72, -0.15)),
                (2.8, (0.00, 0.74, -0.55)),
                (5.2, (0.00, 0.90, -1.25)),
                (6.5, (0.00, 0.88, -1.18)),
                (8.3, (0.00, 0.76, -0.25)),
                (11.0, (0.00, 0.76, -0.25)),
            ],
            t,
            ease="smoother",
        )
        wt = local_to_world_pt(local_tgt, pose)
        ct = local_to_world_pt(local_tgt, cam_poses[i])
        tgt = (lerp(wt[0], ct[0], 0.22), wt[1], lerp(wt[2], ct[2], 0.22))

        az_local = eval_track(
            [(0.0, -40.0), (2.8, -96.0), (5.2, -138.0), (6.5, -154.0), (8.4, -134.0), (11.0, -112.0)],
            t,
            ease="smoother",
        )
        el = eval_track(
            [(0.0, 18.0), (2.8, 20.0), (5.2, 21.0), (6.5, 22.0), (8.4, 24.0), (11.0, 26.0)],
            t,
            ease="smoother",
        )
        dist = eval_track(
            [(0.0, 5.55), (2.8, 4.95), (5.2, 4.45), (6.5, 4.55), (8.4, 5.75), (11.0, 6.20)],
            t,
            ease="smoother",
        )
        fov = eval_track(
            [(0.0, 38.0), (5.2, 35.0), (8.4, 38.0), (11.0, 39.0)],
            t,
            ease="smoother",
        )
        eye = orbit_eye(tgt, az_local + cam_poses[i][3], el, dist)

        frames.append(
            FrameState(
                model_id="fendt_with_kipper",
                sliders={
                    "steer_deg": steer_deg,
                    "drive_deg": drive_deg,
                    "mower_clutch": 0.0,
                    "mower_fold_deg": 65.0,
                    "hood_open_deg": 0.0,
                    "trailer_tip_deg": tip,
                },
                eye=eye,
                target=tgt,
                fov_deg=fov,
                world_pose=pose,
            )
        )

    return ShotSpec(
        shot_id="07_kipper_finale",
        model_id="fendt_with_kipper",
        duration_s=dur,
        frames=frames,
        xfade_s=0.0,
        overlays=[
            OverlaySpec(
                kind="lower_third",
                kicker="UTILITY 05 · TIPPING TRAILER",
                title="Einachs-Kipper",
                subtitle="Firewood load · Telescoping hydraulic ram & gravity tailgate",
                accent_hex="#15803D",
                start_s=0.5,
                end_s=3.9,
                fade_s=0.35,
            ),
            OverlaySpec(
                kind="end_card",
                kicker="LEGO® TECHNIC MOC COLLECTION",
                title="Fendt Dieselross F24",
                subtitle=f"{_collection_total_pieces():,} Pieces · 5 Illustrated Build Manuals · Interactive 3D Viewer",
                footer="lochbrunner.github.io/lego",
                accent_hex="#1B7A3E",
                start_s=7.9,
                end_s=11.0,
                fade_s=0.55,
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Warm Procedural Studio Felt-Piano & Acoustic Soundtrack Synthesizer
# ---------------------------------------------------------------------------

def _midi_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def generate_soundtrack_wav(duration_s: float, out_wav: Path) -> Path:
    """Synthesize a warm, editorial stereo felt-piano + cello-pad soundtrack (pure Python + ffmpeg reverb)."""
    sr = 44100
    n_samples = int(math.ceil((duration_s + 2.0) * sr))
    buf_l = array.array("f", [0.0]) * n_samples
    buf_r = array.array("f", [0.0]) * n_samples

    # Cache synthesized mono note buffers for fast pure-Python rendering (<2s total!)
    piano_cache: dict[tuple[int, int], array.array] = {}
    pad_cache: dict[tuple[int, int], array.array] = {}

    def get_piano_note(midi: int, dur_ms: int) -> array.array:
        key = (midi, dur_ms)
        if key in piano_cache:
            return piano_cache[key]
        f = _midi_hz(midi)
        w1 = 2.0 * math.pi * f / sr
        w2 = w1 * 2.0007
        w3 = w1 * 3.0018
        ns = int(sr * dur_ms / 1000.0)
        atk = max(1, int(sr * 0.011))
        rel = max(1, int(sr * 0.35))
        tau1 = 1.35 * sr
        tau2 = 0.55 * sr
        tau3 = 0.22 * sr
        arr = array.array("f", [0.0]) * ns
        sin = math.sin
        exp = math.exp
        for k in range(ns):
            if k < atk:
                env = 0.5 * (1.0 - math.cos(math.pi * k / atk))
            else:
                env = 1.0
            if k > ns - rel:
                env *= (ns - k) / rel
            d1 = exp(-k / tau1)
            d2 = exp(-k / tau2)
            d3 = exp(-k / tau3)
            # Warm felt-piano harmonic profile (mellow, rich, zero harshness)
            arr[k] = env * (0.78 * d1 * sin(w1 * k) + 0.19 * d2 * sin(w2 * k) + 0.05 * d3 * sin(w3 * k))
        piano_cache[key] = arr
        return arr

    def get_pad_note(midi: int, dur_ms: int) -> array.array:
        key = (midi, dur_ms)
        if key in pad_cache:
            return pad_cache[key]
        f = _midi_hz(midi)
        w1 = 2.0 * math.pi * f / sr
        w1b = 2.0 * math.pi * (f * 1.0022) / sr
        w2 = w1 * 2.0
        ns = int(sr * dur_ms / 1000.0)
        atk = max(1, int(sr * 0.38))
        rel = max(1, int(sr * 0.55))
        arr = array.array("f", [0.0]) * ns
        sin = math.sin
        for k in range(ns):
            if k < atk:
                env = 0.5 * (1.0 - math.cos(math.pi * k / atk))
            elif k > ns - rel:
                env = 0.5 * (1.0 - math.cos(math.pi * (ns - k) / rel))
            else:
                env = 1.0
            arr[k] = env * (0.58 * sin(w1 * k) + 0.34 * sin(w1b * k) + 0.14 * sin(w2 * k))
        pad_cache[key] = arr
        return arr

    def mix_note(arr: array.array, start_s: float, gain: float, pan: float) -> None:
        idx0 = int(start_s * sr)
        if idx0 >= n_samples:
            return
        gl = gain * math.cos((pan + 1.0) * math.pi * 0.25)
        gr = gain * math.sin((pan + 1.0) * math.pi * 0.25)
        end = min(n_samples - idx0, len(arr))
        for k in range(end):
            v = arr[k]
            buf_l[idx0 + k] += v * gl
            buf_r[idx0 + k] += v * gr

    # Warm uplifting D-major pastoral progression (96 BPM -> 1 beat = 0.625s, 1 bar = 2.50s)
    # 8-bar cycle: Dmaj9 -> Aadd9 -> Bm7 -> Gmaj9 -> Dmaj7 -> Em7 -> Gmaj7 -> Asus4/A
    beat = 0.625
    chords = [
        # (bass, pad_mid, arpeggio notes [8 eighth notes])
        (38, [50, 57, 62, 66], [62, 66, 69, 73, 74, 73, 69, 66]),  # Dmaj9
        (45, [52, 57, 61, 64], [61, 64, 69, 71, 73, 71, 69, 64]),  # Aadd9
        (47, [54, 59, 62, 66], [62, 66, 69, 71, 74, 71, 69, 66]),  # Bm7
        (43, [50, 55, 59, 62], [59, 62, 66, 69, 71, 69, 66, 62]),  # Gmaj9
        (38, [50, 57, 61, 66], [62, 66, 69, 74, 78, 74, 69, 66]),  # Dmaj7 lift
        (40, [52, 55, 59, 64], [59, 62, 64, 67, 71, 67, 64, 62]),  # Em7
        (43, [50, 55, 59, 66], [59, 62, 66, 67, 71, 67, 66, 62]),  # Gmaj7
        (45, [52, 57, 62, 64], [61, 64, 67, 69, 73, 69, 64, 61]),  # A7sus4 -> A
    ]
    # Gentle upper melody accents on bars 4..28 during active fieldwork
    melody = [
        (0.0, 78, 1.5), (2.0, 76, 1.0), (3.0, 74, 1.5),
        (4.0, 73, 2.0), (6.5, 74, 1.5),
        (8.0, 74, 1.5), (10.0, 73, 1.0), (11.0, 71, 1.5),
        (12.0, 69, 2.5), (15.0, 71, 1.0),
        (16.0, 78, 1.5), (18.0, 81, 1.5), (20.0, 79, 2.0),
        (22.0, 76, 1.5), (24.0, 74, 2.5), (28.0, 73, 2.5),
    ]

    bar_dur = beat * 4.0
    n_bars = int(math.ceil(duration_s / bar_dur)) + 1

    for bar in range(n_bars):
        t_bar = bar * bar_dur
        if t_bar > duration_s:
            break
        bass_m, pad_notes, arp = chords[bar % len(chords)]

        # Dynamic energy arc: gentle intro -> warm rhythmic fieldwork -> serene finale resolution
        if t_bar < 8.0:
            energy = 0.65 + 0.35 * (t_bar / 8.0)
        elif t_bar > duration_s - 9.0:
            energy = 0.68
        else:
            energy = 1.0

        # Warm cello/pad bass & chord swell
        mix_note(get_pad_note(bass_m, int(bar_dur * 1050)), t_bar, 0.24 * energy, -0.15)
        for j, pm in enumerate(pad_notes[:3]):
            mix_note(get_pad_note(pm, int(bar_dur * 1020)), t_bar + 0.03 * j, 0.085 * energy, -0.35 + 0.35 * j)

        # Felt-piano eighth-note studio arpeggio
        for step_idx, note_m in enumerate(arp):
            # Keep the final 2 bars spacious and resolving on D major
            if t_bar > duration_s - 5.0 and step_idx >= 4:
                continue
            t_note = t_bar + step_idx * (beat * 0.5)
            if t_note > duration_s - 0.8:
                continue
            vel = (0.16 if step_idx % 2 == 0 else 0.115) * energy
            pan = clamp((note_m - 66) / 18.0, -0.65, 0.65)
            mix_note(get_piano_note(note_m, 1450), t_note, vel, pan)

        # Subtle warm bass pulse on beat 3 during driving fieldwork acts
        if 14.0 <= t_bar <= duration_s - 10.0:
            mix_note(get_piano_note(bass_m + 12, 950), t_bar + 2.0 * beat, 0.13, -0.25)

    # Layer lyrical upper felt-piano melody across fieldwork phrases (starting at bar 4 and repeating at bar 16)
    for phrase_start_bar in (4, 16):
        t0 = phrase_start_bar * bar_dur
        for b_off, midi, b_len in melody:
            tn = t0 + b_off * beat
            if tn > duration_s - 4.5:
                continue
            pan = clamp((midi - 72) / 14.0, -0.5, 0.55)
            mix_note(get_piano_note(midi, int(max(1200, b_len * beat * 1150))), tn, 0.145, pan)

    # Warm final resolving Dmaj9 chord at end-card
    t_end_chord = max(0.0, duration_s - 5.2)
    for idx, m in enumerate((38, 50, 57, 62, 66, 74)):
        mix_note(get_piano_note(m, 4500), t_end_chord + idx * 0.055, 0.12, -0.4 + idx * 0.16)

    # Normalize peak to -2 dBFS before subtle ffmpeg studio reverb & warm EQ
    peak = max(1e-6, max(max(abs(v) for v in buf_l), max(abs(v) for v in buf_r)))
    scale = 0.78 * 32767.0 / peak
    pcm = array.array("h", [0]) * (n_samples * 2)
    for i in range(n_samples):
        pcm[i * 2] = int(max(-32767, min(32767, buf_l[i] * scale)))
        pcm[i * 2 + 1] = int(max(-32767, min(32767, buf_r[i] * scale)))

    raw_wav = out_wav.with_suffix(".dry.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    # Apply subtle concert-hall studio warmth & spaciousness via ffmpeg
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(raw_wav),
            "-af", "highpass=f=32,lowpass=f=7600,aecho=0.84:0.86:48|82:0.20|0.12",
            "-ar", "48000", "-ac", "2",
            str(out_wav),
        ],
        check=True,
    )
    raw_wav.unlink(missing_ok=True)
    return out_wav


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------

def build_all_shots(fps: int) -> list[ShotSpec]:
    return [
        build_act1_reveal(fps),
        build_act2_morning_check(fps),
        build_act3_mower(fps),
        build_act4_kreiselheuer(fps),
        build_act5_kartoffelroder(fps),
        build_act6_drehpflug(fps),
        build_act7_kipper_finale(fps),
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description="Render YouTube showcase video for Fendt Dieselross F24 Collection.")
    ap.add_argument("--res", default="1920x1080", help="Output resolution WxH (default: 1920x1080)")
    ap.add_argument("--fps", type=int, default=24, help="Frames per second (default: 24)")
    ap.add_argument("--workers", type=int, default=1, help="Parallel headless WebGPU Chrome workers (default: 1)")
    ap.add_argument("--msaa", type=int, choices=(1, 4), default=1, help="MSAA sample count: 1 (+WGSL FXAA, fast) or 4 (default: 1)")
    ap.add_argument("--render-scale", type=float, default=1.0, help="Internal 3D WebGPU render scale relative to --res (overlays stay native full-res; default: 1.0)")
    ap.add_argument(
        "--cache-dir",
        type=Path,
        default=ROOT / "fendt_dieselross" / "renders" / ".shot_cache",
        help="Per-shot checkpoint cache directory (enables instant resume)",
    )
    ap.add_argument("--no-cache", action="store_true", help="Disable per-shot cache and render fresh")
    ap.add_argument("--cache-only", action="store_true", help="Render selected shots into --cache-dir and skip final stitch")
    ap.add_argument("--chunk-frames", type=int, default=0, help="Split uncached shots longer than N frames into resumable cached chunks (0=off)")
    ap.add_argument("--max-chunks", type=int, default=0, help="Render at most N uncached chunks per invocation (0=all)")
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "fendt_dieselross" / "renders" / "fendt_dieselross_youtube_showcase.mp4",
        help="Output .mp4 path",
    )
    ap.add_argument(
        "--preview-stills",
        type=Path,
        default=None,
        help="Render 4 preview keyframes per act into this folder instead of encoding full video",
    )
    ap.add_argument("--shots", default="", help="Optional comma-separated shot_id subset for preview/debug")
    ap.add_argument("--no-audio", action="store_true", help="Render silent video without soundtrack")
    args = ap.parse_args()

    w_str, h_str = args.res.lower().split("x")
    width, height = int(w_str), int(h_str)

    shots = build_all_shots(args.fps)
    if args.shots.strip():
        wanted = {s.strip() for s in args.shots.split(",") if s.strip()}
        shots = [s for s in shots if s.shot_id in wanted]
    total_dur = sum(s.duration_s for s in shots) - sum(s.xfade_s for s in shots[:-1])

    if args.preview_stills is not None:
        render_showcase_video(
            docs_root=ROOT / "docs",
            models=MODELS,
            shots=shots,
            out_mp4=args.out,
            width=width,
            height=height,
            fps=args.fps,
            workers=1,
            msaa=args.msaa,
            render_scale=args.render_scale,
            preview_stills_dir=args.preview_stills,
        )
        return

    with tempfile.TemporaryDirectory(prefix="fendt_audio_") as td:
        audio_wav = None
        if not args.no_audio and not args.cache_only:
            audio_wav = Path(td) / "soundtrack.wav"
            print(f"Synthesizing warm studio stereo soundtrack ({total_dur:.1f}s)...", flush=True)
            generate_soundtrack_wav(total_dur + 1.5, audio_wav)

        render_showcase_video(
            docs_root=ROOT / "docs",
            models=MODELS,
            shots=shots,
            out_mp4=args.out,
            width=width,
            height=height,
            fps=args.fps,
            workers=args.workers,
            msaa=args.msaa,
            render_scale=args.render_scale,
            cache_dir=None if args.no_cache else args.cache_dir,
            cache_only=args.cache_only,
            chunk_frames=args.chunk_frames,
            max_chunks=args.max_chunks,
            audio_wav=audio_wav,
        )


if __name__ == "__main__":
    main()
