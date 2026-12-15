#!/usr/bin/env python3
"""Reusable headless WebGPU cinematic video renderer for LDraw LEGO models.

Renders YouTube-ready 1080p/720p H.264 showcase videos via native Lavapipe Vulkan WebGPU
in headless Google Chrome, streamed directly as raw RGBA frames into ffmpeg:
  - 100% pure #FFFFFF studio infinity cyclorama (zero cluttered background)
  - High-resolution 2048x2048 5x5 Gaussian-weighted PCF shadow-catching studio floor
    that dynamically tracks moving/rolling vehicles for razor-sharp contact shadows
  - 4x MSAA PBR Cook-Torrance GGX LEGO shading + crisp studio edge lines + translucent glass pass
  - Full closed-loop kinematic rig evaluation + optional per-submodel slider overrides (e.g. engine idle)
  - Optional world-space vehicle pose (tx, ty, tz, yawDeg) for true zero-slip rolling & curving paths
  - Optional progressive brick-by-brick drop-in assembly animation (`buildReveal`)
  - 2x supersampled broadcast-grade minimal title, lower-third chapter, and end-card overlays
  - Parallel multi-worker shot rendering + smooth ffmpeg xfade cross-dissolves + optional audio mix
"""

from __future__ import annotations

import concurrent.futures
import http.server
import json
import math
import os
import socket
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Easing & Spline Math Helpers (for silky cinema camera & mechanism motion)
# ---------------------------------------------------------------------------

def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t: float) -> float:
    t = clamp(t)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def eval_track(keys: list[tuple[float, float]], t: float, ease: str = "smoother") -> float:
    """Evaluate a piecewise-eased scalar keyframe track [(time_s, value), ...]."""
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        t0, v0 = keys[i]
        t1, v1 = keys[i + 1]
        if t <= t1:
            u = (t - t0) / max(1e-9, t1 - t0)
            if ease == "linear":
                w = u
            elif ease == "smooth":
                w = smoothstep(u)
            elif ease == "cubic":
                w = ease_in_out_cubic(u)
            else:
                w = smootherstep(u)
            return v0 + (v1 - v0) * w
    return keys[-1][1]


def eval_track3(
    keys: list[tuple[float, tuple[float, float, float]]],
    t: float,
    ease: str = "smoother",
) -> tuple[float, float, float]:
    """Evaluate a piecewise-eased 3D vector keyframe track."""
    return (
        eval_track([(k[0], k[1][0]) for k in keys], t, ease=ease),
        eval_track([(k[0], k[1][1]) for k in keys], t, ease=ease),
        eval_track([(k[0], k[1][2]) for k in keys], t, ease=ease),
    )


def orbit_eye(
    target: tuple[float, float, float],
    az_deg: float,
    el_deg: float,
    dist: float,
) -> tuple[float, float, float]:
    """Compute camera eye position in WebGPU world space (+X right, +Y up, +Z front)."""
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    return (
        target[0] + math.sin(az) * math.cos(el) * dist,
        target[1] + math.sin(el) * dist,
        target[2] + math.cos(az) * math.cos(el) * dist,
    )


def local_to_world_pt(
    pt: tuple[float, float, float],
    world_pose: tuple[float, float, float, float],
) -> tuple[float, float, float]:
    """Transform a point in model-local world space through vehicle pose (tx, ty, tz, yawDeg)."""
    tx, ty, tz, yaw_deg = world_pose
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    x, y, z = pt
    return (
        tx + x * c + z * s,
        ty + y,
        tz - x * s + z * c,
    )


# ---------------------------------------------------------------------------
# Declarative Video Spec Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ModelAsset:
    id: str
    mpd_url: str   # URL relative to docs/ root, e.g. "/fendt_dieselross/models/fendt_dieselross.mpd"
    rig_url: str   # URL relative to docs/ root, e.g. "/fendt_dieselross/data/rig_tractor.json"


@dataclass(frozen=True)
class OverlaySpec:
    kind: str               # "title", "lower_third", "end_card"
    kicker: str = ""        # small uppercase tag (e.g. "UTILITY 01 · SIDE MOWER")
    title: str = ""         # main headline
    subtitle: str = ""      # secondary spec / caption
    footer: str = ""        # optional URL / footer line (for end_card)
    accent_hex: str = "#1B7A3E"
    start_s: float = 0.5
    end_s: float = 4.5
    fade_s: float = 0.45


@dataclass
class FrameState:
    model_id: str
    sliders: dict[str, float]
    eye: tuple[float, float, float]
    target: tuple[float, float, float]
    fov_deg: float = 38.0
    world_pose: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # tx, ty, tz, yawDeg
    build_reveal: float = 1.0  # 0..1 progressive drop-in brick assembly
    submodel_overrides: dict[str, dict[str, float]] = field(default_factory=dict)
    key_light_dir: tuple[float, float, float] = (0.52, 0.92, 0.58)
    shadow_strength: float = 0.52


@dataclass
class ShotSpec:
    shot_id: str
    model_id: str
    duration_s: float
    frames: list[FrameState]
    overlays: list[OverlaySpec] = field(default_factory=list)
    xfade_s: float = 0.45  # cross-dissolve duration into NEXT shot


# ---------------------------------------------------------------------------
# Broadcast Typography Overlay Renderer (2x Supersampled Pillow)
# ---------------------------------------------------------------------------

def _load_font(bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _hex_rgba(hx: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hx.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def render_overlay_card(spec: OverlaySpec, width: int, height: int) -> tuple[Image.Image, tuple[int, int]]:
    """Pre-render a crisp 2x-supersampled transparent RGBA overlay card & its (x, y) placement."""
    s = 2  # 2x supersampling
    scale = width / 1920.0
    accent = _hex_rgba(spec.accent_hex, 255)

    if spec.kind == "title":
        # Top-left editorial title auto-fitted snugly over open white studio space
        f_kicker = _load_font(True, max(12, int(round(18 * scale * s))))
        f_title = _load_font(True, max(20, int(round(52 * scale * s))))
        f_sub = _load_font(False, max(12, int(round(22 * scale * s))))

        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        w_k = tmp.textbbox((0, 0), spec.kicker.upper(), font=f_kicker)[2]
        w_t = tmp.textbbox((0, 0), spec.title, font=f_title)[2]
        w_s = tmp.textbbox((0, 0), spec.subtitle, font=f_sub)[2] if spec.subtitle else 0
        text_w = max(w_k, w_t, w_s)

        pad_x = int(round(26 * scale * s))
        bar_w = int(round(8 * scale * s))
        cw_s = min(int(round(width * 0.46 * s)), pad_x * 2 + bar_w + int(round(22 * scale * s)) + text_w + int(round(22 * scale * s)))
        ch_s = int(round(196 * scale * s))

        sh_pad = int(round(18 * scale * s))
        full = Image.new("RGBA", (cw_s + sh_pad * 2, ch_s + sh_pad * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(full)
        sd.rounded_rectangle(
            [sh_pad, sh_pad + int(round(5 * scale * s)), sh_pad + cw_s, sh_pad + ch_s + int(round(5 * scale * s))],
            radius=int(round(20 * scale * s)),
            fill=(15, 23, 42, 24),
        )
        full = full.filter(ImageFilter.GaussianBlur(radius=max(2, int(round(9 * scale * s)))))

        d = ImageDraw.Draw(full)
        d.rounded_rectangle(
            [sh_pad, sh_pad, sh_pad + cw_s, sh_pad + ch_s],
            radius=int(round(20 * scale * s)),
            fill=(255, 255, 255, 236),
            outline=(226, 232, 240, 245),
            width=max(2, int(round(2 * scale * s))),
        )
        d.rounded_rectangle(
            [sh_pad + pad_x, sh_pad + int(round(28 * scale * s)), sh_pad + pad_x + bar_w, sh_pad + ch_s - int(round(28 * scale * s))],
            radius=bar_w // 2,
            fill=accent,
        )
        tx = sh_pad + pad_x + bar_w + int(round(22 * scale * s))
        d.text((tx, sh_pad + int(round(26 * scale * s))), spec.kicker.upper(), font=f_kicker, fill=accent)
        d.text((tx, sh_pad + int(round(58 * scale * s))), spec.title, font=f_title, fill=(17, 24, 39, 255))
        d.text((tx, sh_pad + int(round(130 * scale * s))), spec.subtitle, font=f_sub, fill=(75, 85, 99, 255))

        cw = full.width // s
        ch = full.height // s
        out = full.resize((cw, ch), Image.Resampling.LANCZOS)
        return out, (int(round(48 * scale)), int(round(44 * scale)))

    if spec.kind == "lower_third":
        # Sleek minimal lower-left broadcast badge
        f_kicker = _load_font(True, max(11, int(round(17 * scale * s))))
        f_title = _load_font(True, max(16, int(round(34 * scale * s))))
        f_sub = _load_font(False, max(11, int(round(21 * scale * s))))

        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        w_k = tmp.textbbox((0, 0), spec.kicker.upper(), font=f_kicker)[2]
        w_t = tmp.textbbox((0, 0), spec.title, font=f_title)[2]
        w_s = tmp.textbbox((0, 0), spec.subtitle, font=f_sub)[2] if spec.subtitle else 0
        text_w = max(w_k, w_t, w_s)

        pad_x = int(round(24 * scale * s))
        bar_w = int(round(7 * scale * s))
        cw_s = min(int(round(width * 0.62 * s)), pad_x * 2 + bar_w + int(round(22 * scale * s)) + text_w + int(round(24 * scale * s)))
        ch_s = int(round((142 if spec.subtitle else 108) * scale * s))

        # Soft drop-shadow margin
        sh_pad = int(round(16 * scale * s))
        full = Image.new("RGBA", (cw_s + sh_pad * 2, ch_s + sh_pad * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(full)
        sd.rounded_rectangle(
            [sh_pad, sh_pad + int(round(4 * scale * s)), sh_pad + cw_s, sh_pad + ch_s + int(round(4 * scale * s))],
            radius=int(round(18 * scale * s)),
            fill=(15, 23, 42, 26),
        )
        full = full.filter(ImageFilter.GaussianBlur(radius=max(2, int(round(8 * scale * s)))))

        d = ImageDraw.Draw(full)
        d.rounded_rectangle(
            [sh_pad, sh_pad, sh_pad + cw_s, sh_pad + ch_s],
            radius=int(round(18 * scale * s)),
            fill=(255, 255, 255, 236),
            outline=(226, 232, 240, 245),
            width=max(2, int(round(2 * scale * s))),
        )
        d.rounded_rectangle(
            [sh_pad + pad_x, sh_pad + int(round(22 * scale * s)), sh_pad + pad_x + bar_w, sh_pad + ch_s - int(round(22 * scale * s))],
            radius=bar_w // 2,
            fill=accent,
        )
        tx = sh_pad + pad_x + bar_w + int(round(20 * scale * s))
        d.text((tx, sh_pad + int(round(20 * scale * s))), spec.kicker.upper(), font=f_kicker, fill=accent)
        d.text((tx, sh_pad + int(round(46 * scale * s))), spec.title, font=f_title, fill=(17, 24, 39, 255))
        if spec.subtitle:
            d.text((tx, sh_pad + int(round(94 * scale * s))), spec.subtitle, font=f_sub, fill=(75, 85, 99, 255))

        cw = full.width // s
        ch = full.height // s
        out = full.resize((cw, ch), Image.Resampling.LANCZOS)
        return out, (int(round(48 * scale)), height - ch - int(round(42 * scale)))

    # End card: subtle frosted pure-white veil + centered typography
    im = Image.new("RGBA", (width * s, height * s), (255, 255, 255, 212))
    d = ImageDraw.Draw(im)
    f_kicker = _load_font(True, max(12, int(round(22 * scale * s))))
    f_title = _load_font(True, max(24, int(round(72 * scale * s))))
    f_sub = _load_font(False, max(14, int(round(28 * scale * s))))
    f_foot = _load_font(True, max(12, int(round(24 * scale * s))))

    cx = (width * s) // 2
    cy = (height * s) // 2

    def draw_centered(text: str, y: int, font: Any, fill: tuple[int, int, int, int]) -> None:
        if not text:
            return
        bb = d.textbbox((0, 0), text, font=font)
        tw = bb[2] - bb[0]
        d.text((cx - tw // 2, y), text, font=font, fill=fill)

    # Subtle top accent rule
    rule_w = int(round(88 * scale * s))
    rule_h = int(round(6 * scale * s))
    d.rounded_rectangle([cx - rule_w // 2, cy - int(round(145 * scale * s)), cx + rule_w // 2, cy - int(round(145 * scale * s)) + rule_h], radius=rule_h // 2, fill=accent)
    draw_centered(spec.kicker.upper(), cy - int(round(115 * scale * s)), f_kicker, accent)
    draw_centered(spec.title, cy - int(round(68 * scale * s)), f_title, (15, 23, 42, 255))
    draw_centered(spec.subtitle, cy + int(round(34 * scale * s)), f_sub, (71, 85, 105, 255))

    if spec.footer:
        bb = d.textbbox((0, 0), spec.footer, font=f_foot)
        fw = bb[2] - bb[0]
        fh = bb[3] - bb[1]
        px = int(round(34 * scale * s))
        py = int(round(16 * scale * s))
        fy = cy + int(round(108 * scale * s))
        d.rounded_rectangle(
            [cx - fw // 2 - px, fy - py, cx + fw // 2 + px, fy + fh + py + int(round(8 * scale * s))],
            radius=int(round(999 * scale * s)),
            fill=accent,
        )
        draw_centered(spec.footer, fy, f_foot, (255, 255, 255, 255))

    out = im.resize((width, height), Image.Resampling.LANCZOS)
    return out, (0, 0)


def _apply_alpha_scale(img: Image.Image, alpha_mult: float) -> Image.Image:
    if alpha_mult >= 0.999:
        return img
    r, g, b, a = img.split()
    a = a.point(lambda v: int(v * alpha_mult))
    return Image.merge("RGBA", (r, g, b, a))


# ---------------------------------------------------------------------------
# Self-Contained Offscreen WebGPU Cinema Renderer Page
# ---------------------------------------------------------------------------

CINEMA_RENDERER_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>WebGPU Cinema Renderer</title></head>
<body style="margin:0;background:#fff;">
<script type="module">
import {
  parseLDrawMPD,
  applyRigReparenting,
  updateSceneTransforms,
  decodeLMSH,
  mat4Mul,
  mat4Translate,
  mat4RotY,
} from "/viewer/ldraw_parser.js";

const SHADOW_SIZE = 2048;
const INSTANCE_FLOATS = 28;
const INSTANCE_BYTES = INSTANCE_FLOATS * 4;

function hexToLinearRGB(hex) {
  const n = parseInt((hex || "#888888").replace("#", ""), 16);
  const srgb = [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  return srgb.map((c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)));
}

function mat4Perspective(fovYRad, aspect, near, far) {
  const f = 1.0 / Math.tan(fovYRad * 0.5);
  const nf = 1.0 / (near - far);
  return new Float32Array([
    f / aspect, 0, 0, 0,
    0, f, 0, 0,
    0, 0, far * nf, -1,
    0, 0, far * near * nf, 0,
  ]);
}

function mat4Ortho(l, r, b, t, n, f) {
  const lr = 1 / (l - r), bt = 1 / (b - t), nf = 1 / (n - f);
  return new Float32Array([
    -2 * lr, 0, 0, 0,
    0, -2 * bt, 0, 0,
    0, 0, nf, 0,
    (l + r) * lr, (t + b) * bt, n * nf, 1,
  ]);
}

function mat4LookAt(eye, target, up) {
  let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
  let len = Math.hypot(zx, zy, zz) || 1;
  zx /= len; zy /= len; zz /= len;
  let xx = up[1] * zz - up[2] * zy;
  let xy = up[2] * zx - up[0] * zz;
  let xz = up[0] * zy - up[1] * zx;
  len = Math.hypot(xx, xy, xz) || 1;
  xx /= len; xy /= len; xz /= len;
  const yx = zy * xz - zz * xy;
  const yy = zz * xx - zx * xz;
  const yz = zx * xy - zy * xx;
  return new Float32Array([
    xx, yx, zx, 0,
    xy, yy, zy, 0,
    xz, yz, zz, 0,
    -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
    -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
    -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
    1,
  ]);
}

// World-space Y rotation (RH +Y up: +deg turns +Z forward toward +X right)
function mat4WorldPose(tx, ty, tz, yawDeg) {
  const r = (yawDeg * Math.PI) / 180;
  const c = Math.cos(r), s = Math.sin(r);
  return new Float32Array([
    c, 0, -s, 0,
    0, 1,  0, 0,
    s, 0,  c, 0,
    tx, ty, tz, 1,
  ]);
}

const WGSL_SHADOW = /* wgsl */ `
struct Frame {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,
  keyLightDir : vec4<f32>,
  params : vec4<f32>,
  floorParams : vec4<f32>,
};
@group(0) @binding(0) var<uniform> frame : Frame;
struct VIn {
  @location(0) pos : vec3<f32>,
  @location(2) m0 : vec4<f32>, @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>, @location(5) m3 : vec4<f32>,
};
@vertex fn vs_main(v : VIn) -> @builtin(position) vec4<f32> {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  return frame.lightViewProj * (model * vec4<f32>(v.pos, 1.0));
}
`;

const WGSL_PBR = /* wgsl */ `
struct Frame {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,      // xyz = eye, w = exposure
  keyLightDir : vec4<f32>, // xyz = normalized key dir, w = shadowStrength
  params : vec4<f32>,      // x = showShadows, y = floorY, z = shadowRadius, w = pad
  floorParams : vec4<f32>, // xyz = tracked center, w = showFloor
};
@group(0) @binding(0) var<uniform> frame : Frame;
@group(0) @binding(1) var shadowMap : texture_depth_2d;
@group(0) @binding(2) var shadowSampler : sampler_comparison;

struct VIn {
  @location(0) pos : vec3<f32>,
  @location(1) norm : vec3<f32>,
  @location(2) m0 : vec4<f32>, @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>, @location(5) m3 : vec4<f32>,
  @location(6) baseColor : vec4<f32>,
  @location(7) edgeRough : vec4<f32>,
  @location(8) matProps : vec4<f32>,
};
struct VOut {
  @builtin(position) clipPos : vec4<f32>,
  @location(0) worldPos : vec3<f32>,
  @location(1) worldNorm : vec3<f32>,
  @location(2) baseColor : vec4<f32>,
  @location(3) props : vec2<f32>,
  @location(4) shadowCoord : vec3<f32>,
};

@vertex fn vs_main(v : VIn) -> VOut {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let wp = model * vec4<f32>(v.pos, 1.0);
  let rawN = mat3x3<f32>(v.m0.xyz, v.m1.xyz, v.m2.xyz) * v.norm;
  let wn = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);
  let lp = frame.lightViewProj * wp;
  let lndc = lp.xyz / lp.w;
  var out : VOut;
  out.clipPos = frame.viewProj * wp;
  out.worldPos = wp.xyz;
  out.worldNorm = wn;
  out.baseColor = v.baseColor;
  out.props = vec2<f32>(v.edgeRough.w, v.matProps.x);
  out.shadowCoord = vec3<f32>(lndc.x * 0.5 + 0.5, 0.5 - lndc.y * 0.5, lndc.z);
  return out;
}

const PI : f32 = 3.14159265;
fn fres5(ct : f32) -> f32 { let om = clamp(1.0 - ct, 0.0, 1.0); let om2 = om * om; return om2 * om2 * om; }

fn sampleShadowPCF(sc : vec3<f32>, ndotl : f32) -> f32 {
  let inB = sc.x >= 0.0 && sc.x <= 1.0 && sc.y >= 0.0 && sc.y <= 1.0 && sc.z >= 0.0 && sc.z <= 1.0;
  let bias = max(0.0022 * (1.0 - ndotl), 0.0006);
  let z = clamp(sc.z - bias, 0.0, 1.0);
  let s0 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy, vec2<f32>(0.0), vec2<f32>(1.0)), z);
  return select(1.0, s0, inB);
}

fn evalGGX(N : vec3<f32>, V : vec3<f32>, L : vec3<f32>, rad : vec3<f32>, alb : vec3<f32>, rough : f32, metal : f32) -> vec3<f32> {
  let NdotL = max(dot(N, L), 0.0);
  if (NdotL <= 0.0) { return vec3<f32>(0.0); }
  let hv = V + L;
  let H = hv / max(length(hv), 1e-5);
  let NdotV = max(dot(N, V), 0.001);
  let NdotH = max(dot(N, H), 0.0);
  let HdotV = clamp(dot(H, V), 0.0, 1.0);
  let a = max(rough * rough, 0.004);
  let a2 = a * a;
  let denom = NdotH * NdotH * (a2 - 1.0) + 1.0;
  let D = a2 / (PI * denom * denom + 1e-6);
  let k = (rough + 1.0) * (rough + 1.0) / 8.0;
  let G = (NdotV / (NdotV * (1.0 - k) + k)) * (NdotL / (NdotL * (1.0 - k) + k));
  let F0 = mix(vec3<f32>(0.042), alb, metal);
  let F = F0 + (vec3<f32>(1.0) - F0) * fres5(HdotV);
  let spec = (D * G * F) / (4.0 * NdotV * NdotL + 0.001);
  let kD = (vec3<f32>(1.0) - F) * (1.0 - metal);
  return (kD * alb / PI + spec) * rad * NdotL;
}

fn aces(x : vec3<f32>) -> vec3<f32> {
  let cx = max(x, vec3<f32>(0.0));
  return clamp((cx * (2.51 * cx + 0.03)) / (cx * (2.43 * cx + 0.59) + 0.14), vec3<f32>(0.0), vec3<f32>(1.0));
}

@fragment fn fs_main(in : VOut, @builtin(front_facing) isFront : bool) -> @location(0) vec4<f32> {
  let rawN = select(-in.worldNorm, in.worldNorm, isFront);
  let N = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);
  let vVec = frame.camPos.xyz - in.worldPos;
  let V = vVec / max(length(vVec), 1e-5);
  let alb = in.baseColor.rgb;
  let rough = clamp(in.props.x, 0.05, 0.96);
  let metal = clamp(in.props.y, 0.0, 1.0);

  let Lkey = normalize(frame.keyLightDir.xyz);
  let Lfill = normalize(vec3<f32>(-0.78, 0.48, 0.52));
  let Lrim = normalize(vec3<f32>(0.22, 0.70, -0.84));
  let sh = sampleShadowPCF(in.shadowCoord, max(dot(N, Lkey), 0.0));
  let keySh = mix(1.0, sh, frame.keyLightDir.w);

  var col = vec3<f32>(0.0);
  col += evalGGX(N, V, Lkey,  vec3<f32>(2.58, 2.53, 2.44), alb, rough, metal) * keySh;
  col += evalGGX(N, V, Lfill, vec3<f32>(0.88, 0.93, 1.02), alb, rough, metal);
  col += evalGGX(N, V, Lrim,  vec3<f32>(0.82, 0.85, 0.90), alb, rough, metal);

  // Bright pure-white studio cyclorama bounce IBL + glossy top softbox reflection
  let hemi = N.y * 0.5 + 0.5;
  let envDiff = mix(vec3<f32>(0.44, 0.45, 0.47), vec3<f32>(0.76, 0.78, 0.80), hemi);
  let R = reflect(-V, N);
  let envSpec = mix(vec3<f32>(0.42, 0.44, 0.46), vec3<f32>(0.98, 0.99, 1.00), smoothstep(-0.1, 0.55, R.y));
  let F0 = mix(vec3<f32>(0.042), alb, metal);
  let fres = F0 + (vec3<f32>(1.0) - F0) * fres5(clamp(dot(N, V), 0.0, 1.0));
  col += alb * (1.0 - metal) * envDiff * mix(0.78, 1.0, keySh);
  col += envSpec * fres * (1.0 - rough * 0.70) * 0.52;

  let exposed = aces(col * frame.camPos.w);
  let srgb = pow(max(exposed, vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2));
  return vec4<f32>(srgb, in.baseColor.a);
}
`;

const WGSL_EDGE = /* wgsl */ `
struct Frame {
  viewProj : mat4x4<f32>, lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>, keyLightDir : vec4<f32>, params : vec4<f32>, floorParams : vec4<f32>,
};
@group(0) @binding(0) var<uniform> frame : Frame;
struct VIn {
  @location(0) pos : vec3<f32>,
  @location(2) m0 : vec4<f32>, @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>, @location(5) m3 : vec4<f32>,
  @location(7) edgeRough : vec4<f32>,
};
struct VOut { @builtin(position) clipPos : vec4<f32>, @location(0) col : vec3<f32> };
@vertex fn vs_main(v : VIn) -> VOut {
  let wp = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3) * vec4<f32>(v.pos, 1.0);
  let vVec = frame.camPos.xyz - wp.xyz;
  let toCam = vVec / max(length(vVec), 1e-5);
  var out : VOut;
  out.clipPos = frame.viewProj * vec4<f32>(wp.xyz + toCam * 0.0012, 1.0);
  out.col = v.edgeRough.rgb;
  return out;
}
@fragment fn fs_main(in : VOut) -> @location(0) vec4<f32> {
  return vec4<f32>(pow(max(in.col, vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2)), 0.26);
}
`;

// Pure-white shadow-catching studio floor: tight tracked quad + early discard + 3x3 Gaussian PCF
const WGSL_FLOOR = /* wgsl */ `
struct Frame {
  viewProj : mat4x4<f32>, lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>, keyLightDir : vec4<f32>,
  params : vec4<f32>,      // x = showShadows, y = floorY, z = shadowRadius, w = pad
  floorParams : vec4<f32>, // xyz = tracked center, w = showFloor
};
@group(0) @binding(0) var<uniform> frame : Frame;
@group(0) @binding(1) var shadowMap : texture_depth_2d;
@group(0) @binding(2) var shadowSampler : sampler_comparison;

struct VOut {
  @builtin(position) clipPos : vec4<f32>,
  @location(0) worldPos : vec3<f32>,
  @location(1) shadowCoord : vec3<f32>,
};

@vertex fn vs_main(@location(0) quadPos : vec2<f32>) -> VOut {
  let ext = max(frame.params.z * 1.65, 2.8);
  let p = quadPos * ext;
  let wp = vec4<f32>(frame.floorParams.x + p.x, frame.params.y - 0.0008, frame.floorParams.z + p.y, 1.0);
  let lp = frame.lightViewProj * wp;
  let lndc = lp.xyz / lp.w;
  var out : VOut;
  out.clipPos = frame.viewProj * wp;
  out.worldPos = wp.xyz;
  out.shadowCoord = vec3<f32>(lndc.x * 0.5 + 0.5, 0.5 - lndc.y * 0.5, lndc.z);
  return out;
}

@fragment fn fs_main(in : VOut) -> @location(0) vec4<f32> {
  let d = length(in.worldPos.xz - frame.floorParams.xz) / max(frame.params.z * 1.35, 1.5);
  let sc = in.shadowCoord;
  if (d >= 1.20 || sc.x < 0.01 || sc.x > 0.99 || sc.y < 0.01 || sc.y > 0.99 || sc.z < 0.0 || sc.z > 1.0) {
    return vec4<f32>(0.0);
  }
  let z = clamp(sc.z - 0.0016, 0.0, 1.0);
  let t = 2.2 / 2048.0;
  // 3x3 Gaussian-weighted PCF on hardware-bilinear 2048 shadow map (silky soft studio penumbra!)
  let c00 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>(-t, -t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c10 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>(0.0, -t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c20 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>( t, -t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c01 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>(-t, 0.0), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c11 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy, vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c21 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>( t, 0.0), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c02 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>(-t,  t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c12 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>(0.0,  t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let c22 = textureSampleCompareLevel(shadowMap, shadowSampler, clamp(sc.xy + vec2<f32>( t,  t), vec2<f32>(0.0), vec2<f32>(1.0)), z);
  let sh = (c00 + c20 + c02 + c22 + 2.0 * (c10 + c01 + c21 + c12) + 4.0 * c11) * (1.0 / 16.0);
  let radialFade = 1.0 - smoothstep(0.62, 1.18, d);
  let darkness = (1.0 - sh) * radialFade * 0.25;
  return vec4<f32>(0.16, 0.20, 0.26, darkness);
}
`;

// Fast crisp FXAA post-process pass for 1x MSAA mode (short-circuits on pure #FFFFFF studio pixels!)
const WGSL_FXAA = /* wgsl */ `
@group(0) @binding(0) var srcTex : texture_2d<f32>;
@group(0) @binding(1) var srcSamp : sampler;

struct VOut {
  @builtin(position) pos : vec4<f32>,
  @location(0) uv : vec2<f32>,
};
@vertex fn vs_main(@builtin(vertex_index) vi : u32) -> VOut {
  let pts = array<vec2<f32>, 3>(vec2<f32>(-1.0, -1.0), vec2<f32>(3.0, -1.0), vec2<f32>(-1.0, 3.0));
  let p = pts[vi];
  var o : VOut;
  o.pos = vec4<f32>(p, 0.0, 1.0);
  o.uv = vec2<f32>(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
  return o;
}
fn luma(c : vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }

@fragment fn fs_main(in : VOut) -> @location(0) vec4<f32> {
  let dim = vec2<f32>(textureDimensions(srcTex));
  let rcp = vec2<f32>(1.0) / dim;
  let uv = in.uv;
  let rgbM  = textureSampleLevel(srcTex, srcSamp, uv, 0.0).rgb;
  let rgbNW = textureSampleLevel(srcTex, srcSamp, uv + vec2<f32>(-rcp.x, -rcp.y), 0.0).rgb;
  let rgbNE = textureSampleLevel(srcTex, srcSamp, uv + vec2<f32>( rcp.x, -rcp.y), 0.0).rgb;
  let rgbSW = textureSampleLevel(srcTex, srcSamp, uv + vec2<f32>(-rcp.x,  rcp.y), 0.0).rgb;
  let rgbSE = textureSampleLevel(srcTex, srcSamp, uv + vec2<f32>( rcp.x,  rcp.y), 0.0).rgb;

  let lM = luma(rgbM);
  let lNW = luma(rgbNW); let lNE = luma(rgbNE);
  let lSW = luma(rgbSW); let lSE = luma(rgbSE);
  let lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
  let lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
  let lRange = lMax - lMin;
  if (lRange < max(0.0312, lMax * 0.09)) {
    return vec4<f32>(rgbM, 1.0);
  }
  var dir = vec2<f32>(-((lNW + lNE) - (lSW + lSE)), (lNW + lSW) - (lNE + lSE));
  let dirReduce = max((lNW + lNE + lSW + lSE) * 0.03125, 1.0 / 128.0);
  let rcpDirMin = 1.0 / (min(abs(dir.x), abs(dir.y)) + dirReduce);
  dir = clamp(dir * rcpDirMin, vec2<f32>(-6.0), vec2<f32>(6.0)) * rcp;

  let rgbA = 0.5 * (
    textureSampleLevel(srcTex, srcSamp, uv + dir * (1.0 / 3.0 - 0.5), 0.0).rgb +
    textureSampleLevel(srcTex, srcSamp, uv + dir * (2.0 / 3.0 - 0.5), 0.0).rgb
  );
  let rgbB = rgbA * 0.5 + 0.25 * (
    textureSampleLevel(srcTex, srcSamp, uv + dir * -0.5, 0.0).rgb +
    textureSampleLevel(srcTex, srcSamp, uv + dir *  0.5, 0.0).rgb
  );
  let lB = luma(rgbB);
  let outRgb = select(rgbB, rgbA, lB < lMin || lB > lMax);
  return vec4<f32>(outRgb, 1.0);
}
`;

async function runWorker() {
  const params = new URLSearchParams(location.search);
  const workerId = params.get("w") || "0";
  const job = await (await fetch(`/job/${workerId}`)).json();
  const W = job.width, H = job.height;
  const MSAA = job.msaa === 4 ? 4 : 1;

  const adapter =
    (await navigator.gpu.requestAdapter({ powerPreference: "high-performance" })) ||
    (await navigator.gpu.requestAdapter({ forceFallbackAdapter: true }));
  const device = await adapter.requestDevice();

  // Pipelines & render targets
  const sceneTex = device.createTexture({
    size: [W, H],
    format: "rgba8unorm",
    usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_SRC,
  });
  const outTex = MSAA === 1
    ? device.createTexture({
        size: [W, H],
        format: "rgba8unorm",
        usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC,
      })
    : sceneTex;
  const msaaTex = MSAA === 4
    ? device.createTexture({
        size: [W, H],
        sampleCount: 4,
        format: "rgba8unorm",
        usage: GPUTextureUsage.RENDER_ATTACHMENT,
      })
    : null;
  const depthTex = device.createTexture({
    size: [W, H],
    sampleCount: MSAA,
    format: "depth24plus",
    usage: GPUTextureUsage.RENDER_ATTACHMENT,
  });
  const shadowTex = device.createTexture({
    size: [SHADOW_SIZE, SHADOW_SIZE],
    format: "depth32float",
    usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING,
  });
  const shadowView = shadowTex.createView();
  const shadowSampler = device.createSampler({ compare: "less", magFilter: "linear", minFilter: "linear" });

  const uniformBuf = device.createBuffer({ size: 256, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });

  const shadowBGL = device.createBindGroupLayout({
    entries: [{ binding: 0, visibility: GPUShaderStage.VERTEX, buffer: { type: "uniform" } }],
  });
  const frameBGL = device.createBindGroupLayout({
    entries: [
      { binding: 0, visibility: GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT, buffer: { type: "uniform" } },
      { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "depth" } },
      { binding: 2, visibility: GPUShaderStage.FRAGMENT, sampler: { type: "comparison" } },
    ],
  });
  const shadowBG = device.createBindGroup({ layout: shadowBGL, entries: [{ binding: 0, resource: { buffer: uniformBuf } }] });
  const frameBG = device.createBindGroup({
    layout: frameBGL,
    entries: [
      { binding: 0, resource: { buffer: uniformBuf } },
      { binding: 1, resource: shadowView },
      { binding: 2, resource: shadowSampler },
    ],
  });

  const fxaaBGL = device.createBindGroupLayout({
    entries: [
      { binding: 0, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "float" } },
      { binding: 1, visibility: GPUShaderStage.FRAGMENT, sampler: { type: "filtering" } },
    ],
  });
  const fxaaSamp = device.createSampler({ magFilter: "linear", minFilter: "linear" });
  const fxaaBG = device.createBindGroup({
    layout: fxaaBGL,
    entries: [
      { binding: 0, resource: sceneTex.createView() },
      { binding: 1, resource: fxaaSamp },
    ],
  });

  const instLayout = {
    arrayStride: INSTANCE_BYTES,
    stepMode: "instance",
    attributes: [
      { shaderLocation: 2, offset: 0, format: "float32x4" },
      { shaderLocation: 3, offset: 16, format: "float32x4" },
      { shaderLocation: 4, offset: 32, format: "float32x4" },
      { shaderLocation: 5, offset: 48, format: "float32x4" },
      { shaderLocation: 6, offset: 64, format: "float32x4" },
      { shaderLocation: 7, offset: 80, format: "float32x4" },
      { shaderLocation: 8, offset: 96, format: "float32x4" },
    ],
  };
  const vertLayout = {
    arrayStride: 24,
    attributes: [
      { shaderLocation: 0, offset: 0, format: "float32x3" },
      { shaderLocation: 1, offset: 12, format: "float32x3" },
    ],
  };

  const shMod = device.createShaderModule({ code: WGSL_SHADOW });
  const pbrMod = device.createShaderModule({ code: WGSL_PBR });
  const edgeMod = device.createShaderModule({ code: WGSL_EDGE });
  const floorMod = device.createShaderModule({ code: WGSL_FLOOR });
  const fxaaMod = device.createShaderModule({ code: WGSL_FXAA });

  const shadowPipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [shadowBGL] }),
    vertex: { module: shMod, entryPoint: "vs_main", buffers: [vertLayout, instLayout] },
    primitive: { topology: "triangle-list", cullMode: "back" },
    depthStencil: { format: "depth32float", depthWriteEnabled: true, depthCompare: "less", depthBias: 2, depthBiasSlopeScale: 1.5 },
  });

  const opaquePipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [frameBGL] }),
    vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [vertLayout, instLayout] },
    fragment: { module: pbrMod, entryPoint: "fs_main", targets: [{ format: "rgba8unorm" }] },
    primitive: { topology: "triangle-list", cullMode: "back" },
    depthStencil: { format: "depth24plus", depthWriteEnabled: true, depthCompare: "less" },
    multisample: { count: MSAA },
  });

  const transPipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [frameBGL] }),
    vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [vertLayout, instLayout] },
    fragment: {
      module: pbrMod,
      entryPoint: "fs_main",
      targets: [{
        format: "rgba8unorm",
        blend: {
          color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha", operation: "add" },
          alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha", operation: "add" },
        },
      }],
    },
    primitive: { topology: "triangle-list", cullMode: "none" },
    depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less" },
    multisample: { count: MSAA },
  });

  const edgePipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [frameBGL] }),
    vertex: {
      module: edgeMod,
      entryPoint: "vs_main",
      buffers: [{ arrayStride: 12, attributes: [{ shaderLocation: 0, offset: 0, format: "float32x3" }] }, instLayout],
    },
    fragment: {
      module: edgeMod,
      entryPoint: "fs_main",
      targets: [{
        format: "rgba8unorm",
        blend: {
          color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha", operation: "add" },
          alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha", operation: "add" },
        },
      }],
    },
    primitive: { topology: "line-list" },
    depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less-equal" },
    multisample: { count: MSAA },
  });

  const floorPipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [frameBGL] }),
    vertex: {
      module: floorMod,
      entryPoint: "vs_main",
      buffers: [{ arrayStride: 8, attributes: [{ shaderLocation: 0, offset: 0, format: "float32x2" }] }],
    },
    fragment: {
      module: floorMod,
      entryPoint: "fs_main",
      targets: [{
        format: "rgba8unorm",
        blend: {
          color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha", operation: "add" },
          alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha", operation: "add" },
        },
      }],
    },
    primitive: { topology: "triangle-list" },
    depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less-equal" },
    multisample: { count: MSAA },
  });

  const fxaaPipe = device.createRenderPipeline({
    layout: device.createPipelineLayout({ bindGroupLayouts: [fxaaBGL] }),
    vertex: { module: fxaaMod, entryPoint: "vs_main" },
    fragment: { module: fxaaMod, entryPoint: "fs_main", targets: [{ format: "rgba8unorm" }] },
    primitive: { topology: "triangle-list" },
  });

  const floorVBuf = device.createBuffer({ size: 48, usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST });
  device.queue.writeBuffer(floorVBuf, 0, new Float32Array([-1,-1, 1,-1, 1,1, -1,-1, 1,1, -1,1]));

  // Load colors, models, rigs, and all needed binary part meshes ONCE!
  const colors = await (await fetch("/viewer/colors.json")).json();
  const colorCache = new Map();
  for (const [k, c] of Object.entries(colors)) {
    colorCache.set(k, {
      rgb: hexToLinearRGB(c.hex),
      ergb: hexToLinearRGB(c.edge || "#282828"),
      alpha: c.alpha ?? 1.0,
      rough: c.roughness ?? 0.18,
      metal: c.metallic ?? 0.02,
    });
  }
  const fallbackCol = colorCache.get("7") || { rgb: [0.5,0.5,0.5], ergb: [0.1,0.1,0.1], alpha: 1, rough: 0.18, metal: 0.02 };

  const scenes = new Map();
  const partMeshes = new Map();
  const gpuParts = new Map();

  for (const m of job.models) {
    const [mpdTxt, rigDef] = await Promise.all([
      fetch(m.mpd_url).then(r => r.text()),
      m.rig_url ? fetch(m.rig_url).then(r => r.json()) : Promise.resolve(null),
    ]);
    const scene = parseLDrawMPD(mpdTxt);
    if (rigDef) applyRigReparenting(scene, rigDef);
    scenes.set(m.id, { scene, rigDef });
    const unique = [...new Set(scene.leafParts.map(p => p.partId))];
    await Promise.all(unique.map(async id => {
      if (gpuParts.has(id)) return;
      const buf = await (await fetch(`/viewer/parts/${encodeURIComponent(id)}.bin`)).arrayBuffer();
      const dec = decodeLMSH(buf);
      partMeshes.set(id, dec);
      const vbuf = device.createBuffer({ size: Math.max(24, dec.vertices.byteLength), usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST });
      if (dec.vertices.byteLength) device.queue.writeBuffer(vbuf, 0, dec.vertices);
      const idxByteLen = (dec.indices.byteLength + 3) & ~3;
      const ibuf = device.createBuffer({ size: Math.max(4, idxByteLen), usage: GPUBufferUsage.INDEX | GPUBufferUsage.COPY_DST });
      if (dec.indices.byteLength) {
        const padded = new Uint8Array(idxByteLen);
        padded.set(new Uint8Array(dec.indices.buffer, dec.indices.byteOffset, dec.indices.byteLength));
        device.queue.writeBuffer(ibuf, 0, padded);
      }
      let ebuf = null;
      if (dec.edges.byteLength > 0) {
        ebuf = device.createBuffer({ size: dec.edges.byteLength, usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST });
        device.queue.writeBuffer(ebuf, 0, dec.edges);
      }
      gpuParts.set(id, { vbuf, ibuf, ebuf, indexCount: dec.indexCount, indexFormat: dec.indexFormat, edgeVerts: dec.edgeCount * 2 });
    }));
    // Compute exact floor Y at rig default pose once
    const defSliders = {};
    if (rigDef && Array.isArray(rigDef.sliders)) {
      for (const s of rigDef.sliders) defSliders[s.id] = s.default ?? 0;
    }
    const restBounds = updateSceneTransforms(scene, rigDef, defSliders, 0, partMeshes);
    scenes.get(m.id).floorY = restBounds.min[1];
    scenes.get(m.id).restCenter = restBounds.center;
    scenes.get(m.id).restRadius = restBounds.radius;
  }

  // Reusable instance buffers by passTag:partId + persistent readback buffer
  const instPool = new Map();
  function getInstRec(passTag, partId, count) {
    const poolKey = `${passTag}:${partId}`;
    const needBytes = count * INSTANCE_BYTES;
    let rec = instPool.get(poolKey);
    if (!rec || rec.capacity < needBytes) {
      if (rec) rec.buf.destroy();
      const cap = Math.max(needBytes, 256);
      rec = {
        partId,
        gpuPart: gpuParts.get(partId),
        buf: device.createBuffer({ size: cap, usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST }),
        capacity: cap,
        cpu: new Float32Array(cap / 4),
      };
      instPool.set(poolKey, rec);
    }
    rec.count = count;
    return rec;
  }

  const bpr = (W * 4 + 255) & ~255;
  const readBuf = device.createBuffer({ size: bpr * H, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ });
  const packedRgba = new Uint8Array(W * H * 4);

  // Helper to apply optional per-submodel slider overrides (e.g., parked engine idle while wheels stay stopped!)
  function applySceneFrame(entry, fr) {
    const { scene, rigDef } = entry;
    updateSceneTransforms(scene, rigDef, fr.sliders || {}, 0, null);

    // If submodel_overrides present (e.g. engine idling in neutral while parked), re-evaluate those submodels
    if (fr.submodel_overrides && Object.keys(fr.submodel_overrides).length > 0 && rigDef) {
      const saved = new Map();
      for (const p of scene.leafParts) {
        saved.set(p, new Float32Array(p.worldMat));
      }
      // Group overrides by identical slider dict to avoid redundant walks
      const groups = new Map();
      for (const [subName, ov] of Object.entries(fr.submodel_overrides)) {
        const key = JSON.stringify(ov);
        if (!groups.has(key)) groups.set(key, { ov, subs: new Set() });
        groups.get(key).subs.add(subName.toLowerCase());
      }
      for (const { ov, subs } of groups.values()) {
        const merged = Object.assign({}, fr.sliders || {}, ov);
        updateSceneTransforms(scene, rigDef, merged, 0, null);
        for (const p of scene.leafParts) {
          let cur = p.node;
          let matched = false;
          while (cur) {
            if (subs.has((cur.name || "").toLowerCase())) { matched = true; break; }
            cur = cur.parent;
          }
          if (matched) {
            saved.set(p, new Float32Array(p.worldMat));
          }
        }
      }
      for (const p of scene.leafParts) {
        p.worldMat.set(saved.get(p));
      }
    }

    // Apply vehicle world pose (tx, ty, tz, yawDeg) for true zero-slip rolling & steering curves
    const wp = fr.world_pose || [0, 0, 0, 0];
    const hasPose = wp[0] !== 0 || wp[1] !== 0 || wp[2] !== 0 || wp[3] !== 0;
    const poseMat = hasPose ? mat4WorldPose(wp[0], wp[1], wp[2], wp[3]) : null;

    // Optional progressive brick-by-brick drop-in assembly animation (`build_reveal` in 0..1)
    const rev = fr.build_reveal ?? 1.0;
    const totalN = scene.leafParts.length;
    const visCount = rev >= 0.9999 ? totalN : Math.max(1, Math.min(totalN, Math.ceil(rev * totalN)));
    const dropWindow = 42; // newest 42 bricks glide gently down into place

    const opMap = new Map();
    const trMap = new Map();
    const tmpM = new Float32Array(16);

    for (let i = 0; i < visCount; i++) {
      const p = scene.leafParts[i];
      if (!gpuParts.has(p.partId)) continue;
      let mat = p.worldMat;
      if (poseMat) {
        mat4Mul(poseMat, mat, tmpM);
        mat = new Float32Array(tmpM);
      }
      if (rev < 0.9999) {
        const prog = rev * totalN;
        const age = prog - i;
        if (age < dropWindow) {
          const u = Math.max(0, Math.min(1, age / dropWindow));
          const ease = 1 - Math.pow(1 - u, 3);
          const dy = (1 - ease) * 0.42;
          if (mat === p.worldMat) mat = new Float32Array(mat);
          mat[13] += dy;
        }
      }
      const cinfo = colorCache.get(String(p.colorId)) || fallbackCol;
      const target = cinfo.alpha < 0.99 ? trMap : opMap;
      let arr = target.get(p.partId);
      if (!arr) { arr = []; target.set(p.partId, arr); }
      arr.push({ mat, cinfo });
    }

    const buildBatches = (passTag, m) => {
      const list = [];
      for (const [partId, items] of m.entries()) {
        const rec = getInstRec(passTag, partId, items.length);
        const cpu = rec.cpu;
        for (let k = 0; k < items.length; k++) {
          const { mat, cinfo } = items[k];
          const base = k * INSTANCE_FLOATS;
          cpu.set(mat, base);
          cpu[base + 16] = cinfo.rgb[0];
          cpu[base + 17] = cinfo.rgb[1];
          cpu[base + 18] = cinfo.rgb[2];
          cpu[base + 19] = cinfo.alpha;
          cpu[base + 20] = cinfo.ergb[0];
          cpu[base + 21] = cinfo.ergb[1];
          cpu[base + 22] = cinfo.ergb[2];
          cpu[base + 23] = cinfo.rough;
          cpu[base + 24] = cinfo.metal;
          cpu[base + 25] = 0;
          cpu[base + 26] = 0;
          cpu[base + 27] = 0;
        }
        device.queue.writeBuffer(rec.buf, 0, cpu.buffer, 0, items.length * INSTANCE_BYTES);
        list.push(rec);
      }
      return list;
    };

    return { opBatches: buildBatches("op", opMap), trBatches: buildBatches("tr", trMap), poseMat };
  }

  for (let fi = 0; fi < job.frames.length; fi++) {
    const fr = job.frames[fi];
    const entry = scenes.get(fr.model_id);
    const { opBatches, trBatches, poseMat } = applySceneFrame(entry, fr);

    // Track shadow frustum center directly onto moving vehicle center
    const rc = entry.restCenter;
    let cx = rc[0], cy = rc[1], cz = rc[2];
    if (poseMat) {
      cx = poseMat[0]*rc[0] + poseMat[4]*rc[1] + poseMat[8]*rc[2] + poseMat[12];
      cy = poseMat[1]*rc[0] + poseMat[5]*rc[1] + poseMat[9]*rc[2] + poseMat[13];
      cz = poseMat[2]*rc[0] + poseMat[6]*rc[1] + poseMat[10]*rc[2] + poseMat[14];
    }

    const eye = fr.eye;
    const tgt = fr.target;
    const fov = ((fr.fov_deg || 38.0) * Math.PI) / 180.0;
    const camDist = Math.hypot(eye[0]-tgt[0], eye[1]-tgt[1], eye[2]-tgt[2]);
    const near = Math.max(0.04, Math.min(0.18, camDist * 0.10));
    const proj = mat4Perspective(fov, W / H, near, Math.max(45, entry.restRadius * 32));
    const view = mat4LookAt(eye, tgt, [0, 1, 0]);
    const viewProj = mat4Mul(proj, view);

    const kd = fr.key_light_dir || [0.52, 0.92, 0.58];
    const klen = Math.hypot(kd[0], kd[1], kd[2]) || 1;
    const lx = kd[0]/klen, ly = kd[1]/klen, lz = kd[2]/klen;
    const sr = Math.max(entry.restRadius * 1.48, 1.4);
    const lightEye = [cx + lx * sr * 3.0, cy + ly * sr * 3.0, cz + lz * sr * 3.0];
    const lightView = mat4LookAt(lightEye, [cx, cy, cz], [0, 1, 0]);
    const lightProj = mat4Ortho(-sr, sr, -sr, sr, 0.05, sr * 7.0);
    const lightViewProj = mat4Mul(lightProj, lightView);

    const u = new Float32Array(48);
    u.set(viewProj, 0);
    u.set(lightViewProj, 16);
    u.set([eye[0], eye[1], eye[2], 1.10], 32);
    u.set([lx, ly, lz, fr.shadow_strength ?? 0.52], 36);
    u.set([1.0, entry.floorY, sr, 0.0], 40);
    u.set([cx, cy, cz, 1.0], 44);
    device.queue.writeBuffer(uniformBuf, 0, u);

    const enc = device.createCommandEncoder();

    // Pass 1: 2048x2048 Shadow Map
    const sp = enc.beginRenderPass({
      colorAttachments: [],
      depthStencilAttachment: { view: shadowView, depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "store" },
    });
    sp.setPipeline(shadowPipe);
    sp.setBindGroup(0, shadowBG);
    for (const b of opBatches) {
      if (!b.count || !b.gpuPart.indexCount) continue;
      sp.setVertexBuffer(0, b.gpuPart.vbuf);
      sp.setVertexBuffer(1, b.buf);
      sp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
      sp.drawIndexed(b.gpuPart.indexCount, b.count);
    }
    sp.end();

    // Pass 2: Pure White (#FFFFFF) Studio Pass
    const colorAtt = MSAA === 4
      ? {
          view: msaaTex.createView(),
          resolveTarget: sceneTex.createView(),
          clearValue: { r: 1.0, g: 1.0, b: 1.0, a: 1.0 },
          loadOp: "clear",
          storeOp: "discard",
        }
      : {
          view: sceneTex.createView(),
          clearValue: { r: 1.0, g: 1.0, b: 1.0, a: 1.0 },
          loadOp: "clear",
          storeOp: "store",
        };
    const rp = enc.beginRenderPass({
      colorAttachments: [colorAtt],
      depthStencilAttachment: { view: depthTex.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "discard" },
    });

    // Opaque bricks
    rp.setPipeline(opaquePipe);
    rp.setBindGroup(0, frameBG);
    for (const b of opBatches) {
      if (!b.count || !b.gpuPart.indexCount) continue;
      rp.setVertexBuffer(0, b.gpuPart.vbuf);
      rp.setVertexBuffer(1, b.buf);
      rp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
      rp.drawIndexed(b.gpuPart.indexCount, b.count);
    }

    // Crisp LEGO edge lines
    rp.setPipeline(edgePipe);
    rp.setBindGroup(0, frameBG);
    for (const b of opBatches) {
      if (!b.count || !b.gpuPart.ebuf || !b.gpuPart.edgeVerts) continue;
      rp.setVertexBuffer(0, b.gpuPart.ebuf);
      rp.setVertexBuffer(1, b.buf);
      rp.draw(b.gpuPart.edgeVerts, b.count);
    }

    // Pure-white shadow-catching studio floor (only when camera is above floor)
    if (eye[1] > entry.floorY + 0.01) {
      rp.setPipeline(floorPipe);
      rp.setBindGroup(0, frameBG);
      rp.setVertexBuffer(0, floorVBuf);
      rp.draw(6);
    }

    // Translucent glass pass (headlights & taillights)
    if (trBatches.length > 0) {
      rp.setPipeline(transPipe);
      rp.setBindGroup(0, frameBG);
      for (const b of trBatches) {
        if (!b.count || !b.gpuPart.indexCount) continue;
        rp.setVertexBuffer(0, b.gpuPart.vbuf);
        rp.setVertexBuffer(1, b.buf);
        rp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
        rp.drawIndexed(b.gpuPart.indexCount, b.count);
      }
    }

    rp.end();

    // Pass 3: Crisp WGSL FXAA anti-aliasing pass (when MSAA === 1)
    if (MSAA === 1) {
      const fp = enc.beginRenderPass({
        colorAttachments: [{
          view: outTex.createView(),
          loadOp: "load",
          storeOp: "store",
        }],
      });
      fp.setPipeline(fxaaPipe);
      fp.setBindGroup(0, fxaaBG);
      fp.draw(3);
      fp.end();
    }

    enc.copyTextureToBuffer({ texture: outTex }, { buffer: readBuf, bytesPerRow: bpr }, [W, H]);
    device.queue.submit([enc.finish()]);
    await readBuf.mapAsync(GPUMapMode.READ);
    const raw = new Uint8Array(readBuf.getMappedRange());
    if (bpr === W * 4) {
      packedRgba.set(raw);
    } else {
      for (let y = 0; y < H; y++) {
        packedRgba.set(raw.subarray(y * bpr, y * bpr + W * 4), y * W * 4);
      }
    }
    readBuf.unmap();

    await fetch(`/frame/${workerId}/${fi}`, { method: "POST", body: packedRgba });
  }
  await fetch(`/done/${workerId}`, { method: "POST" });
}

runWorker().catch((e) => {
  fetch(`/err/${new URLSearchParams(location.search).get("w") || "0"}?m=${encodeURIComponent(e.stack || String(e))}`, { method: "POST" });
});
</script></body></html>
"""


def _serialize_frame(fr: FrameState) -> dict[str, Any]:
    d: dict[str, Any] = {
        "model_id": fr.model_id,
        "sliders": fr.sliders,
        "eye": list(fr.eye),
        "target": list(fr.target),
        "fov_deg": fr.fov_deg,
        "world_pose": list(fr.world_pose),
        "build_reveal": fr.build_reveal,
        "key_light_dir": list(fr.key_light_dir),
        "shadow_strength": fr.shadow_strength,
    }
    if fr.submodel_overrides:
        d["submodel_overrides"] = fr.submodel_overrides
    return d


def _render_shot_batch(
    *,
    worker_id: int,
    docs_root: Path,
    models: list[ModelAsset],
    shots: list[ShotSpec],
    width: int,
    height: int,
    fps: int,
    out_dir: Path,
    preview_stills: bool = False,
    msaa: int = 1,
    render_width: int | None = None,
    render_height: int | None = None,
) -> dict[str, Path]:
    """Run one headless Chrome Lavapipe WebGPU worker rendering its assigned shots."""
    rw = render_width or width
    rh = render_height or height
    need_upscale = (rw != width) or (rh != height)

    # Pre-render overlay cards at FULL native output resolution (width x height)
    flat_frames: list[dict[str, Any]] = []
    frame_meta: list[tuple[str, int, float, list[tuple[OverlaySpec, Image.Image, tuple[int, int]]]]] = []
    shot_frame_counts: dict[str, int] = {}

    for shot in shots:
        rendered_overlays = [
            (ov, *render_overlay_card(ov, width, height))
            for ov in shot.overlays
        ]
        if preview_stills:
            n = len(shot.frames)
            idxs = sorted({min(n - 1, max(0, int(n * p))) for p in (0.15, 0.42, 0.68, 0.90)})
            shot_frame_counts[shot.shot_id] = len(idxs)
            for idx in idxs:
                flat_frames.append(_serialize_frame(shot.frames[idx]))
                frame_meta.append((shot.shot_id, idx, idx / max(1, fps), rendered_overlays))
        else:
            shot_frame_counts[shot.shot_id] = len(shot.frames)
            for idx, fr in enumerate(shot.frames):
                flat_frames.append(_serialize_frame(fr))
                frame_meta.append((shot.shot_id, idx, idx / max(1, fps), rendered_overlays))

    # Only send models actually referenced by this batch to save load time & RAM
    needed_ids = {s.model_id for s in shots}
    batch_models = [m for m in models if m.id in needed_ids]

    job_payload = json.dumps({
        "width": rw,
        "height": rh,
        "msaa": msaa,
        "models": [{"id": m.id, "mpd_url": m.mpd_url, "rig_url": m.rig_url} for m in batch_models],
        "frames": flat_frames,
    }).encode("utf-8")

    # Open per-shot ffmpeg pipes on demand (atomic .tmp.mp4 -> .mp4 on close)
    ffmpeg_procs: dict[str, tuple[subprocess.Popen[bytes], Path, Path]] = {}
    written_counts: dict[str, int] = {}
    outputs: dict[str, Path] = {}
    done_ev = threading.Event()
    err_msg: list[str] = []
    t_start = time.monotonic()

    def get_ffmpeg(shot_id: str) -> subprocess.Popen[bytes]:
        if shot_id not in ffmpeg_procs:
            final_mp4 = out_dir / f"{shot_id}.mp4"
            tmp_mp4 = out_dir / f"{shot_id}.{os.getpid()}.tmp.mp4"
            proc = subprocess.Popen(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-f", "rawvideo", "-pix_fmt", "rgba",
                    "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "15",
                    "-pix_fmt", "yuv420p",
                    str(tmp_mp4),
                ],
                stdin=subprocess.PIPE,
            )
            ffmpeg_procs[shot_id] = (proc, tmp_mp4, final_mp4)
            written_counts[shot_id] = 0
        return ffmpeg_procs[shot_id][0]

    def close_shot(shot_id: str, success: bool = True) -> None:
        item = ffmpeg_procs.pop(shot_id, None)
        if item:
            proc, tmp_mp4, final_mp4 = item
            assert proc.stdin is not None
            proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                err_msg.append(f"ffmpeg failed for {shot_id} (rc={rc})")
                tmp_mp4.unlink(missing_ok=True)
            elif success and tmp_mp4.exists():
                tmp_mp4.replace(final_mp4)
                outputs[shot_id] = final_mp4
            else:
                tmp_mp4.unlink(missing_ok=True)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, directory=str(docs_root), **kw)

        def log_message(self, *a: Any) -> None:
            pass

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/cinema.html":
                b = CINEMA_RENDERER_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if path == f"/job/{worker_id}":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(job_payload)))
                self.end_headers()
                self.wfile.write(job_payload)
                return
            super().do_GET()

        def do_POST(self) -> None:
            n = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(n) if n else b""
            path = self.path.split("?", 1)[0]
            if path.startswith(f"/frame/{worker_id}/"):
                fi = int(path.rsplit("/", 1)[1])
                shot_id, orig_idx, t_sec, ovs = frame_meta[fi]

                active_ovs = []
                for ov, card, pos in ovs:
                    if ov.start_s <= t_sec <= ov.end_s:
                        fade_in = clamp((t_sec - ov.start_s) / max(1e-3, ov.fade_s))
                        fade_out = clamp((ov.end_s - t_sec) / max(1e-3, ov.fade_s))
                        alpha = smootherstep(min(fade_in, fade_out))
                        if alpha > 0.005:
                            slide_y = int(round((1.0 - ease_out_cubic(fade_in)) * (14 * width / 1920.0))) if ov.kind != "end_card" else 0
                            active_ovs.append((card, (pos[0], pos[1] + slide_y), alpha))

                if preview_stills or active_ovs or need_upscale:
                    im = Image.frombytes("RGBA", (rw, rh), body)
                    if need_upscale:
                        im = im.resize((width, height), Image.Resampling.LANCZOS)
                    for card, pos, alpha in active_ovs:
                        im.alpha_composite(_apply_alpha_scale(card, alpha), dest=pos)
                    if preview_stills:
                        pout = out_dir / f"{shot_id}_f{orig_idx:03d}.png"
                        im.convert("RGB").save(pout, optimize=True)
                        outputs[f"{shot_id}_f{orig_idx:03d}"] = pout
                    else:
                        proc = get_ffmpeg(shot_id)
                        assert proc.stdin is not None
                        proc.stdin.write(im.tobytes())
                        written_counts[shot_id] += 1
                else:
                    proc = get_ffmpeg(shot_id)
                    assert proc.stdin is not None
                    proc.stdin.write(body)
                    written_counts[shot_id] += 1

                if preview_stills and ((fi + 1) % 7 == 0 or fi + 1 == len(flat_frames)):
                    elapsed = time.monotonic() - t_start
                    fps_eff = (fi + 1) / max(0.1, elapsed)
                    print(f"  [preview] {fi + 1}/{len(flat_frames)} stills ({fps_eff:.2f} fps, {elapsed:.1f}s)", flush=True)
                elif not preview_stills and written_counts.get(shot_id, 0) >= shot_frame_counts[shot_id]:
                    close_shot(shot_id, success=True)
                    elapsed = time.monotonic() - t_start
                    print(f"  [worker {worker_id}] Finished shot '{shot_id}' ({shot_frame_counts[shot_id]} frames, elapsed={elapsed:.1f}s)", flush=True)
                elif not preview_stills and (fi + 1) % 30 == 0:
                    elapsed = time.monotonic() - t_start
                    fps_eff = (fi + 1) / max(0.1, elapsed)
                    eta = (len(flat_frames) - (fi + 1)) / max(1e-3, fps_eff)
                    print(f"  [worker {worker_id}] {fi + 1}/{len(flat_frames)} frames ({fps_eff:.2f} fps, ETA {eta:.0f}s, shot={shot_id})", flush=True)

            elif path.startswith(f"/done/{worker_id}"):
                done_ev.set()
            elif path.startswith(f"/err/{worker_id}"):
                err_msg.append(self.path)
                done_ev.set()
            self.send_response(200)
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    chrome = subprocess.run(["which", "google-chrome"], capture_output=True, text=True).stdout.strip() or "chromium"
    env = os.environ.copy()
    lvp = Path("/usr/share/vulkan/icd.d/lvp_icd.json")
    if lvp.exists():
        env["VK_ICD_FILENAMES"] = str(lvp)

    with tempfile.TemporaryDirectory(prefix="lego_vid_chrome_", ignore_cleanup_errors=True) as td:
        proc = subprocess.Popen(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--enable-unsafe-webgpu",
                "--enable-features=Vulkan,VulkanFromANGLE,DefaultANGLEVulkan",
                "--use-gl=angle",
                "--use-angle=vulkan",
                "--use-vulkan=native",
                "--disable-vulkan-surface",
                f"--user-data-dir={td}",
                "--window-size=640,360",
                f"http://127.0.0.1:{port}/cinema.html?w={worker_id}",
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ok = done_ev.wait(timeout=max(900, len(flat_frames) * 15))
            if not ok:
                raise RuntimeError(f"Worker {worker_id} timed out after rendering {len(flat_frames)} frames")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            for sid in list(ffmpeg_procs.keys()):
                close_shot(sid, success=False)
            srv.shutdown()

    if err_msg:
        raise RuntimeError(f"Worker {worker_id} error: {'; '.join(err_msg)}")
    return outputs


def render_showcase_video(
    *,
    docs_root: Path,
    models: list[ModelAsset],
    shots: list[ShotSpec],
    out_mp4: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    workers: int = 1,
    msaa: int = 1,
    render_scale: float = 1.0,
    cache_dir: Path | None = None,
    cache_only: bool = False,
    chunk_frames: int = 0,
    max_chunks: int = 0,
    audio_wav: Path | None = None,
    preview_stills_dir: Path | None = None,
) -> Path:
    """Render all shots via headless WebGPU and stitch with smooth cross-dissolves + optional audio."""
    t0 = time.monotonic()
    rw = max(320, int(round(width * render_scale)) // 2 * 2)
    rh = max(180, int(round(height * render_scale)) // 2 * 2)
    total_frames = sum(len(s.frames) for s in shots)
    total_dur = sum(s.duration_s for s in shots) - sum(s.xfade_s for s in shots[:-1])

    if preview_stills_dir is not None:
        preview_stills_dir.mkdir(parents=True, exist_ok=True)
        print(
            f"Rendering preview keyframes for {len(shots)} shots @ {rw}x{rh} -> {width}x{height} "
            f"(msaa={msaa}{'+FXAA' if msaa == 1 else ''}) -> {preview_stills_dir} ...",
            flush=True,
        )
        _render_shot_batch(
            worker_id=0,
            docs_root=docs_root,
            models=models,
            shots=shots,
            width=width,
            height=height,
            fps=fps,
            out_dir=preview_stills_dir,
            preview_stills=True,
            msaa=msaa,
            render_width=rw,
            render_height=rh,
        )
        print(f"Preview stills done in {time.monotonic() - t0:.1f}s -> {preview_stills_dir}", flush=True)
        return preview_stills_dir

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    own_tmp = None
    if cache_dir is not None:
        work_dir = cache_dir
        work_dir.mkdir(parents=True, exist_ok=True)
    else:
        own_tmp = tempfile.TemporaryDirectory(prefix="lego_video_")
        work_dir = Path(own_tmp.name)

    try:
        # Check cache for already-completed shots (and optionally split long shots into resumable chunks)
        shot_paths: dict[str, Path] = {}
        todo_shots: list[ShotSpec] = []
        split_groups: dict[str, list[Path]] = {}
        for s in shots:
            cached = work_dir / f"{s.shot_id}.mp4"
            if cache_dir is not None and cached.exists() and cached.stat().st_size > 10_000:
                print(f"  [cache] Reusing finished shot '{s.shot_id}' ({cached.stat().st_size // 1024} KB)", flush=True)
                shot_paths[s.shot_id] = cached
                continue
            if cache_dir is not None and chunk_frames > 0 and len(s.frames) > chunk_frames:
                n_chunks = math.ceil(len(s.frames) / chunk_frames)
                chunk_paths: list[Path] = []
                for ci in range(n_chunks):
                    f0 = (len(s.frames) * ci) // n_chunks
                    f1 = (len(s.frames) * (ci + 1)) // n_chunks
                    cid = f"{s.shot_id}__c{ci:02d}"
                    cpath = work_dir / f"{cid}.mp4"
                    chunk_paths.append(cpath)
                    if cpath.exists() and cpath.stat().st_size > 10_000:
                        print(f"  [cache] Reusing chunk '{cid}' ({cpath.stat().st_size // 1024} KB)", flush=True)
                    else:
                        off_s = f0 / float(fps)
                        shifted_ovs = [
                            replace(ov, start_s=ov.start_s - off_s, end_s=ov.end_s - off_s)
                            for ov in s.overlays
                        ]
                        todo_shots.append(
                            ShotSpec(
                                shot_id=cid,
                                model_id=s.model_id,
                                duration_s=(f1 - f0) / float(fps),
                                frames=s.frames[f0:f1],
                                overlays=shifted_ovs,
                                xfade_s=0.0,
                            )
                        )
                split_groups[s.shot_id] = chunk_paths
            else:
                todo_shots.append(s)

        if max_chunks > 0 and len(todo_shots) > max_chunks:
            todo_shots = todo_shots[:max_chunks]

        if todo_shots:
            todo_frames = sum(len(s.frames) for s in todo_shots)
            print(
                f"Rendering {len(todo_shots)} batch item(s) ({todo_frames} frames @ {fps} fps, final ~{total_dur:.1f}s) "
                f"3D={rw}x{rh} -> out={width}x{height} (msaa={msaa}{'+FXAA' if msaa == 1 else ''}, workers={workers})...",
                flush=True,
            )
            n_workers = max(1, min(workers, len(todo_shots)))
            buckets: list[list[ShotSpec]] = [[] for _ in range(n_workers)]
            loads = [0] * n_workers
            for shot in todo_shots:
                bi = loads.index(min(loads))
                buckets[bi].append(shot)
                loads[bi] += len(shot.frames)

            with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
                futs = [
                    pool.submit(
                        _render_shot_batch,
                        worker_id=wi,
                        docs_root=docs_root,
                        models=models,
                        shots=b_shots,
                        width=width,
                        height=height,
                        fps=fps,
                        out_dir=work_dir,
                        preview_stills=False,
                        msaa=msaa,
                        render_width=rw,
                        render_height=rh,
                    )
                    for wi, b_shots in enumerate(buckets)
                    if b_shots
                ]
                for fut in concurrent.futures.as_completed(futs):
                    shot_paths.update(fut.result())

        # Losslessly assemble any split shot whose chunks are all present
        for orig_id, cpaths in split_groups.items():
            if all(p.exists() and p.stat().st_size > 10_000 for p in cpaths):
                list_file = work_dir / f"{orig_id}.concat.txt"
                list_file.write_text(
                    "".join(f"file '{p.resolve()}'\n" for p in cpaths),
                    encoding="utf-8",
                )
                final_shot = work_dir / f"{orig_id}.mp4"
                tmp_shot = work_dir / f"{orig_id}.{os.getpid()}.concat.tmp.mp4"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", str(list_file),
                        "-c", "copy", str(tmp_shot),
                    ],
                    check=True,
                )
                tmp_shot.replace(final_shot)
                list_file.unlink(missing_ok=True)
                for p in cpaths:
                    p.unlink(missing_ok=True)
                shot_paths[orig_id] = final_shot
                print(f"  [concat] Assembled complete shot '{orig_id}' ({final_shot.stat().st_size // 1024} KB)", flush=True)

        if cache_only or any(s.shot_id not in shot_paths for s in shots):
            done_n = sum(1 for s in shots if s.shot_id in shot_paths)
            print(f"Cached {done_n}/{len(shots)} complete shot(s) in {time.monotonic() - t0:.1f}s -> {work_dir}", flush=True)
            return work_dir

        # Stitch shots in story order with silky xfade cross-dissolves + optional stereo AAC audio
        ordered_files = [shot_paths[s.shot_id] for s in shots]
        cmd = ["ffmpeg", "-y", "-loglevel", "warning"]
        for p in ordered_files:
            cmd.extend(["-i", str(p)])
        audio_idx = None
        if audio_wav is not None and audio_wav.exists():
            audio_idx = len(ordered_files)
            cmd.extend(["-i", str(audio_wav)])

        if len(shots) == 1:
            v_label = "[0:v]"
            fc_parts: list[str] = []
        else:
            fc_parts = []
            cur_dur = len(shots[0].frames) / float(fps)
            prev_label = "[0:v]"
            for i in range(1, len(shots)):
                xf = max(0.05, min(shots[i - 1].xfade_s, cur_dur - 0.1))
                offset = max(0.0, cur_dur - xf)
                out_label = f"[v{i}]"
                fc_parts.append(f"{prev_label}[{i}:v]xfade=transition=fade:duration={xf:.3f}:offset={offset:.3f}{out_label}")
                prev_label = out_label
                cur_dur = offset + len(shots[i].frames) / float(fps)
            v_label = prev_label

        # Add gentle pure-white fade-in (0.45s) and fade-out (0.75s) at film ends
        final_dur = sum(len(s.frames) / float(fps) for s in shots) - sum(s.xfade_s for s in shots[:-1])
        fc_parts.append(
            f"{v_label}fade=t=in:st=0:d=0.45:color=white,fade=t=out:st={max(0.0, final_dur - 0.75):.3f}:d=0.75:color=white[vfinal]"
        )

        if audio_idx is not None:
            fc_parts.append(
                f"[{audio_idx}:a]atrim=0:{final_dur:.3f},afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, final_dur - 1.4):.3f}:d=1.4,"
                f"loudnorm=I=-14:TP=-1.5:LRA=9[afinal]"
            )

        cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", "[vfinal]"])
        if audio_idx is not None:
            cmd.extend(["-map", "[afinal]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
        h264_level = "5.1" if (width > 1920 or height > 1080) else "4.1"
        cmd.extend([
            "-c:v", "libx264", "-profile:v", "high", "-level", h264_level,
            "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart",
            str(out_mp4),
        ])

        print(f"Stitching {len(shots)} shots with cross-dissolves -> {out_mp4} ...", flush=True)
        subprocess.run(cmd, check=True)
    finally:
        if own_tmp is not None:
            own_tmp.cleanup()

    dt = time.monotonic() - t0
    mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"YOUTUBE SHOWCASE VIDEO COMPLETE: {out_mp4} ({mb:.2f} MB, {final_dur:.1f}s @ {width}x{height} {fps}fps in {dt:.1f}s)", flush=True)
    return out_mp4
