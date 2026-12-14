#!/usr/bin/env python3
"""Official-LEGO-style pure-white WebGPU building instruction & hero renderer.

Renders every StepSpec in `fendt_dieselross/render_instructions.py` via our native
4x MSAA PBR + LEGO Edge Lines WebGPU renderer in headless Chrome (Lavapipe Vulkan):
  - 100% pure #FFFFFF studio white background
  - Sub-assembly isolation (builds sub-assemblies cleanly on their own, then combines them)
  - Focus highlighting: previously built parts subtly calmed, newly added parts vivid + red LEGO outline
  - Crisp 3D-projected red dotted helper lines & insertion arrowheads
  - Validated per-step part callouts linked to local official catalog thumbnails (`img/parts/*.png`)
  - Full bilingual English + German metadata in `docs/fendt_dieselross/data/instructions.json`
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.bom_validator import DB_PATH, validate_bom
from lib.colors import BY_LDRAW
from lib.part_names_de import is_large_part, part_name_de, part_size_badge
from lib.part_thumbnails import ensure_part_thumbnails
from lib.validate_buildability import parse_mpd_flattened

# Official German LEGO color names for pure German manual & glossary
COLOR_DE: dict[str, str] = {
    "Black": "Schwarz",
    "Blue": "Blau",
    "Green": "Grün",
    "Dark Turquoise": "Dunkeltürkis",
    "Red": "Rot",
    "Dark Pink": "Dunkelrosa",
    "Brown": "Braun",
    "Light Gray": "Hellgrau",
    "Dark Gray": "Dunkelgrau",
    "Light Blue": "Hellblau",
    "Bright Green": "Hellgrün",
    "Light Turquoise": "Helltürkis",
    "Salmon": "Lachs",
    "Pink": "Rosa",
    "Yellow": "Gelb",
    "White": "Weiß",
    "Light Green": "Lindgrün",
    "Light Yellow": "Hellgelb",
    "Tan": "Beige (Tan)",
    "Light Violet": "Hellviolett",
    "Orange": "Orange",
    "Magenta": "Magenta",
    "Lime": "Limette",
    "Dark Tan": "Dunkelbeige",
    "Bright Pink": "Hellrosa",
    "Medium Lavender": "Mittellavendel",
    "Lavender": "Lavendel",
    "Trans-Dark Blue": "Trans-Dunkelblau",
    "Trans-Green": "Trans-Grün",
    "Trans-Bright Green": "Trans-Hellgrün",
    "Trans-Red": "Trans-Rot",
    "Trans-Dark Pink": "Trans-Dunkelrosa",
    "Trans-Neon Orange": "Trans-Neonorange",
    "Trans-Very Lt Blue": "Trans-Sehr-Hellblau",
    "Trans-Black": "Trans-Schwarz",
    "Trans-Medium Blue": "Trans-Mittelblau",
    "Trans-Neon Green": "Trans-Neongrün",
    "Trans-Light Blue": "Trans-Hellblau",
    "Trans-Yellow": "Trans-Gelb",
    "Trans-Clear": "Transparent-Klar",
    "Trans-Purple": "Trans-Violett",
    "Trans-Neon Yellow": "Trans-Neongelb",
    "Trans-Orange": "Trans-Orange",
    "Reddish Brown": "Rotbraun",
    "Light Bluish Gray": "Hellblaugrau",
    "Dark Bluish Gray": "Dunkelblaugrau",
    "Medium Nougat": "Mittel-Nougat",
    "Dark Brown": "Dunkelbraun",
    "Flat Silver": "Silber Metallic",
    "Pearl Gold": "Perlgold",
    "Pearl Dark Gray": "Perldunkelgrau",
    "Chrome Silver": "Chromsilber",
    "Rubber Black": "Gummi Schwarz",
}


def hex_for_ldraw(ldraw_col: int) -> str:
    info = BY_LDRAW.get(ldraw_col)
    return f"#{info.hex_rgb}" if info else "#888888"


def color_de(en_name: str) -> str:
    return COLOR_DE.get(en_name, en_name)


# Minimal self-contained WebGPU instruction renderer HTML page served during headless capture
RENDERER_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Manual Renderer</title></head>
<body style="margin:0;background:#fff;">
<canvas id="c" width="1040" height="780"></canvas>
<script type="module">
import { parseLDrawMPD, updateSceneTransforms, decodeLMSH } from "/viewer/ldraw_parser.js";

const WGSL_SHADOW = `
struct Frame { viewProj: mat4x4<f32>, lightViewProj: mat4x4<f32>, camPos: vec4<f32>, keyLightDir: vec4<f32>, params: vec4<f32> };
@group(0) @binding(0) var<uniform> frame : Frame;
struct VIn { @location(0) pos: vec3<f32>, @location(2) m0: vec4<f32>, @location(3) m1: vec4<f32>, @location(4) m2: vec4<f32>, @location(5) m3: vec4<f32> };
@vertex fn vs_main(v: VIn) -> @builtin(position) vec4<f32> {
  let m = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  return frame.lightViewProj * (m * vec4<f32>(v.pos, 1.0));
}`;

const WGSL_PBR = `
struct Frame { viewProj: mat4x4<f32>, lightViewProj: mat4x4<f32>, camPos: vec4<f32>, keyLightDir: vec4<f32>, params: vec4<f32> };
@group(0) @binding(0) var<uniform> frame : Frame;
@group(0) @binding(1) var shadowMap : texture_depth_2d;
@group(0) @binding(2) var shadowSampler : sampler_comparison;
struct VIn {
  @location(0) pos: vec3<f32>, @location(1) norm: vec3<f32>,
  @location(2) m0: vec4<f32>, @location(3) m1: vec4<f32>, @location(4) m2: vec4<f32>, @location(5) m3: vec4<f32>,
  @location(6) baseColor: vec4<f32>, @location(7) edgeRough: vec4<f32>, @location(8) matProps: vec4<f32>,
};
struct VOut {
  @builtin(position) clipPos: vec4<f32>,
  @location(0) worldPos: vec3<f32>,
  @location(1) worldNorm: vec3<f32>,
  @location(2) baseColor: vec4<f32>,
  @location(3) props: vec3<f32>, // rough, metal, dimFactor
  @location(4) shadowCoord: vec3<f32>,
};
@vertex fn vs_main(v: VIn) -> VOut {
  let m = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let wp = m * vec4<f32>(v.pos, 1.0);
  let rawN = mat3x3<f32>(v.m0.xyz, v.m1.xyz, v.m2.xyz) * v.norm;
  let wn = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);
  let lp = frame.lightViewProj * wp;
  let lndc = lp.xyz / lp.w;
  var out: VOut;
  out.clipPos = frame.viewProj * wp;
  out.worldPos = wp.xyz;
  out.worldNorm = wn;
  out.baseColor = v.baseColor;
  out.props = vec3<f32>(v.edgeRough.w, v.matProps.x, v.matProps.y);
  out.shadowCoord = vec3<f32>(lndc.x * 0.5 + 0.5, 0.5 - lndc.y * 0.5, lndc.z);
  return out;
}
const PI: f32 = 3.14159265;
fn fres5(ct: f32) -> f32 { let om = clamp(1.0 - ct, 0.0, 1.0); let om2 = om * om; return om2 * om2 * om; }
fn sampleShadow(sc: vec3<f32>, ndotl: f32) -> f32 {
  let inB = sc.x >= 0.0 && sc.x <= 1.0 && sc.y >= 0.0 && sc.y <= 1.0 && sc.z >= 0.0 && sc.z <= 1.0;
  let bias = max(0.0020 * (1.0 - ndotl), 0.0005);
  let texel = 1.0 / 2048.0;
  var acc = 0.0;
  for (var dy = -1; dy <= 1; dy++) {
    for (var dx = -1; dx <= 1; dx++) {
      let uv = clamp(sc.xy + vec2<f32>(f32(dx), f32(dy)) * texel * 1.25, vec2<f32>(0.0), vec2<f32>(1.0));
      acc += textureSampleCompareLevel(shadowMap, shadowSampler, uv, clamp(sc.z - bias, 0.0, 1.0));
    }
  }
  return select(1.0, acc / 9.0, inB);
}
fn evalGGX(N: vec3<f32>, V: vec3<f32>, L: vec3<f32>, rad: vec3<f32>, alb: vec3<f32>, rough: f32, metal: f32) -> vec3<f32> {
  let ndl = max(dot(N, L), 0.0);
  if (ndl <= 0.0) { return vec3<f32>(0.0); }
  let hv = V + L;
  let H = hv / max(length(hv), 1e-5);
  let ndv = max(dot(N, V), 0.001);
  let ndh = max(dot(N, H), 0.0);
  let hdv = clamp(dot(H, V), 0.0, 1.0);
  let a = max(rough * rough, 0.005);
  let a2 = a * a;
  let den = ndh * ndh * (a2 - 1.0) + 1.0;
  let D = a2 / (PI * den * den + 1e-6);
  let k = (rough + 1.0) * (rough + 1.0) / 8.0;
  let G = (ndv / (ndv * (1.0 - k) + k)) * (ndl / (ndl * (1.0 - k) + k));
  let F0 = mix(vec3<f32>(0.042), alb, metal);
  let F = F0 + (vec3<f32>(1.0) - F0) * fres5(hdv);
  return ((vec3<f32>(1.0) - F) * (1.0 - metal) * alb / PI + (D * G * F) / (4.0 * ndv * ndl + 0.001)) * rad * ndl;
}
fn aces(x: vec3<f32>) -> vec3<f32> {
  let cx = max(x, vec3<f32>(0.0));
  return clamp((cx * (2.51 * cx + 0.03)) / (cx * (2.43 * cx + 0.59) + 0.14), vec3<f32>(0.0), vec3<f32>(1.0));
}
@fragment fn fs_main(in: VOut, @builtin(front_facing) isFront: bool) -> @location(0) vec4<f32> {
  let rawN = select(-in.worldNorm, in.worldNorm, isFront);
  let N = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);
  let vVec = frame.camPos.xyz - in.worldPos;
  let V = vVec / max(length(vVec), 1e-5);
  let alb = in.baseColor.rgb;
  let rough = clamp(in.props.x, 0.06, 0.95);
  let metal = clamp(in.props.y, 0.0, 1.0);
  let dimFactor = in.props.z; // 0 = active/new part (vivid!), >0 = previously built part (subtly softened)

  let Lkey = normalize(frame.keyLightDir.xyz);
  let Lfill = normalize(vec3<f32>(-0.78, 0.55, 0.45));
  let Lrim = normalize(vec3<f32>(0.25, 0.78, -0.80));
  let isGhost = dimFactor > 1.5;
  let sh = sampleShadow(in.shadowCoord, max(dot(N, Lkey), 0.0));
  let keySh = select(mix(1.0, sh, frame.keyLightDir.w), 1.0, isGhost);

  var col = vec3<f32>(0.0);
  col += evalGGX(N, V, Lkey,  vec3<f32>(2.35, 2.33, 2.28), alb, rough, metal) * keySh;
  col += evalGGX(N, V, Lfill, vec3<f32>(0.95, 0.98, 1.04), alb, rough, metal);
  col += evalGGX(N, V, Lrim,  vec3<f32>(0.72, 0.75, 0.80), alb, rough, metal);

  let hemi = N.y * 0.5 + 0.5;
  let envDiff = mix(vec3<f32>(0.50, 0.51, 0.53), vec3<f32>(0.80, 0.82, 0.85), hemi);
  let R = reflect(-V, N);
  let envSpec = mix(vec3<f32>(0.45, 0.46, 0.48), vec3<f32>(0.96, 0.97, 0.99), smoothstep(-0.15, 0.55, R.y));
  let F0 = mix(vec3<f32>(0.042), alb, metal);
  let fres = F0 + (vec3<f32>(1.0) - F0) * fres5(clamp(dot(N, V), 0.0, 1.0));
  col += alb * (1.0 - metal) * envDiff * mix(0.84, 1.0, keySh);
  col += envSpec * fres * (1.0 - rough * 0.72) * 0.42;

  var srgb = pow(max(aces(col * frame.camPos.w), vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2));
  if (isGhost) {
    // Clean single-surface CAD ghost wash: bright airy pastel (lifted darks so black tires never look heavy) + crisp Fresnel rim
    let luma = dot(srgb, vec3<f32>(0.299, 0.587, 0.114));
    let softCol = mix(srgb, vec3<f32>(luma), 0.52);
    let gammaLift = pow(max(softCol, vec3<f32>(0.0)), vec3<f32>(0.72));
    let lift = mix(gammaLift, vec3<f32>(0.955, 0.962, 0.960), 0.64);
    let ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
    let rim = pow(1.0 - ndv, 2.2);
    srgb = mix(lift, vec3<f32>(0.62, 0.68, 0.66), rim * 0.24);
  } else if (dimFactor > 0.01) {
    // Official-LEGO focus cue: subtly lighten & desaturate previously built bricks so new parts pop immediately
    let luma = dot(srgb, vec3<f32>(0.299, 0.587, 0.114));
    let desat = mix(srgb, vec3<f32>(luma), 0.28 * dimFactor);
    srgb = mix(desat, vec3<f32>(0.95, 0.96, 0.95), 0.22 * dimFactor);
  }
  return vec4<f32>(srgb, in.baseColor.a);
}`;

const WGSL_DEPTH_CAM = `
struct Frame { viewProj: mat4x4<f32>, lightViewProj: mat4x4<f32>, camPos: vec4<f32>, keyLightDir: vec4<f32>, params: vec4<f32> };
@group(0) @binding(0) var<uniform> frame : Frame;
struct VIn { @location(0) pos: vec3<f32>, @location(2) m0: vec4<f32>, @location(3) m1: vec4<f32>, @location(4) m2: vec4<f32>, @location(5) m3: vec4<f32> };
@vertex fn vs_main(v: VIn) -> @builtin(position) vec4<f32> {
  let m = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  return frame.viewProj * (m * vec4<f32>(v.pos, 1.0));
}`;

const WGSL_XRAY_COMPOSITE = `
@group(0) @binding(0) var ghostTex : texture_2d<f32>;
@group(0) @binding(1) var newTex : texture_2d<f32>;
@group(0) @binding(2) var ghostDepth : texture_depth_2d;
@group(0) @binding(3) var newDepth : texture_depth_2d;
@vertex fn vs_main(@builtin(vertex_index) vid: u32) -> @builtin(position) vec4<f32> {
  let x = f32((vid << 1u) & 2u) * 2.0 - 1.0;
  let y = f32(vid & 2u) * 2.0 - 1.0;
  return vec4<f32>(x, y, 0.0, 1.0);
}
fn occAt(coord: vec2<i32>, lim: vec2<i32>) -> f32 {
  let q = clamp(coord, vec2<i32>(0), lim);
  let zG = textureLoad(ghostDepth, q, 0);
  let zN = textureLoad(newDepth, q, 0);
  let gA = textureLoad(ghostTex, q, 0).a;
  let nA = textureLoad(newTex, q, 0).a;
  return select(0.0, 1.0, (zG < zN - 0.00004) && (gA > 0.02) && (nA > 0.02));
}
fn ghostLuma(coord: vec2<i32>, lim: vec2<i32>, fallback: f32) -> f32 {
  let q = clamp(coord, vec2<i32>(0), lim);
  let g = textureLoad(ghostTex, q, 0);
  if (g.a < 0.5) { return fallback; }
  return dot(g.rgb / g.a, vec3<f32>(0.299, 0.587, 0.114));
}
@fragment fn fs_main(@builtin(position) p: vec4<f32>) -> @location(0) vec4<f32> {
  let dims = vec2<i32>(textureDimensions(ghostTex, 0));
  let lim = dims - vec2<i32>(1);
  let c = clamp(vec2<i32>(i32(p.x), i32(p.y)), vec2<i32>(0), lim);
  let sOcc = max(1, dims.x / 1040);
  let sLine = max(1, (dims.x + 520) / 1040);
  let g = textureLoad(ghostTex, c, 0);
  let n = textureLoad(newTex, c, 0);
  // Premultiplied clean single-surface CAD ghost over pure white #FFFFFF
  let bg = g.rgb + vec3<f32>(1.0) * (1.0 - g.a);
  // Premultiplied vivid new parts over CAD ghost background
  let newOverBg = n.rgb + bg * (1.0 - n.a);

  if (g.a > 0.02 && n.a > 0.02) {
    // Resolution-invariant 5-tap smooth occlusion mask (avoids 1px binary stair-step on 1x depth vs 4x MSAA)
    let o0 = occAt(c, lim);
    let oL = occAt(c + vec2<i32>(-sOcc, 0), lim);
    let oR = occAt(c + vec2<i32>( sOcc, 0), lim);
    let oU = occAt(c + vec2<i32>( 0,-sOcc), lim);
    let oD = occAt(c + vec2<i32>( 0, sOcc), lim);
    let occF = o0 * 0.56 + (oL + oR + oU + oD) * 0.11;
    if (occF > 0.01) {
      let gStraight = g.rgb / max(g.a, 0.001);
      // 1. Subtle "behind-glass" treatment so occluded new parts clearly separate from unoccluded front parts
      let nLuma = dot(newOverBg, vec3<f32>(0.299, 0.587, 0.114));
      let nBehind = mix(newOverBg, vec3<f32>(nLuma), 0.15 * occF);
      // 2. Crisp 32% single-surface frosted veil of the frontmost occluding ghost surface only
      let veil = 0.32 * occF * g.a * n.a;
      var col = mix(nBehind, gStraight, veil);
      // 3. Preserve foreground occluder's outer silhouette & crossing CAD edge lines IN FRONT of hidden new parts!
      let bL = occAt(c + vec2<i32>(-sLine, 0), lim);
      let bR = occAt(c + vec2<i32>( sLine, 0), lim);
      let bU = occAt(c + vec2<i32>( 0,-sLine), lim);
      let bD = occAt(c + vec2<i32>( 0, sLine), lim);
      let boundaryEdge = o0 * (1.0 - min(min(bL, bR), min(bU, bD)));
      let cLuma = dot(gStraight, vec3<f32>(0.299, 0.587, 0.114));
      let maxNbrLuma = max(
        max(ghostLuma(c + vec2<i32>(-sLine, 0), lim, cLuma), ghostLuma(c + vec2<i32>(sLine, 0), lim, cLuma)),
        max(ghostLuma(c + vec2<i32>(0, -sLine), lim, cLuma), ghostLuma(c + vec2<i32>(0, sLine), lim, cLuma))
      );
      let creaseEdge = clamp((maxNbrLuma - cLuma) * 4.5, 0.0, 1.0);
      let fgContour = max(boundaryEdge * 0.72, creaseEdge * 0.62);
      col = mix(col, vec3<f32>(0.34, 0.41, 0.39), fgContour * occF * n.a * 0.68);
      return vec4<f32>(col, 1.0);
    }
  }
  return vec4<f32>(newOverBg, 1.0);
}`;

const WGSL_EDGE = `
struct Frame { viewProj: mat4x4<f32>, lightViewProj: mat4x4<f32>, camPos: vec4<f32>, keyLightDir: vec4<f32>, params: vec4<f32> };
@group(0) @binding(0) var<uniform> frame : Frame;
@group(1) @binding(0) var<storage, read> edges : array<f32>;
@group(1) @binding(1) var<storage, read> insts : array<f32>;

struct VOut {
  @builtin(position) clipPos: vec4<f32>,
  @location(0) col: vec3<f32>,
  @location(1) alpha: f32,
  @location(2) across: f32,
  @location(3) widthPx: f32,
};

@vertex fn vs_main(@builtin(vertex_index) vid: u32, @builtin(instance_index) iid: u32) -> VOut {
  var out: VOut;
  let edgeCount = arrayLength(&edges) / 6u;
  if (edgeCount == 0u) {
    out.clipPos = vec4<f32>(2.0, 2.0, 2.0, 1.0);
    out.col = vec3<f32>(0.0);
    out.alpha = 0.0;
    out.across = 0.0;
    out.widthPx = 1.0;
    return out;
  }
  let edgeIdx = iid % edgeCount;
  let instIdx = iid / edgeCount;
  let eb = edgeIdx * 6u;
  let ib = instIdx * 28u;

  let m = mat4x4<f32>(
    vec4<f32>(insts[ib + 0u],  insts[ib + 1u],  insts[ib + 2u],  insts[ib + 3u]),
    vec4<f32>(insts[ib + 4u],  insts[ib + 5u],  insts[ib + 6u],  insts[ib + 7u]),
    vec4<f32>(insts[ib + 8u],  insts[ib + 9u],  insts[ib + 10u], insts[ib + 11u]),
    vec4<f32>(insts[ib + 12u], insts[ib + 13u], insts[ib + 14u], insts[ib + 15u]),
  );
  let pa = vec3<f32>(edges[eb + 0u], edges[eb + 1u], edges[eb + 2u]);
  let pb = vec3<f32>(edges[eb + 3u], edges[eb + 4u], edges[eb + 5u]);

  let wa = (m * vec4<f32>(pa, 1.0)).xyz;
  let wb = (m * vec4<f32>(pb, 1.0)).xyz;
  let va = frame.camPos.xyz - wa;
  let vb = frame.camPos.xyz - wb;
  let toCamA = va / max(length(va), 1e-5);
  let toCamB = vb / max(length(vb), 1e-5);

  let ca = frame.viewProj * vec4<f32>(wa + toCamA * 0.0014, 1.0);
  let cb = frame.viewProj * vec4<f32>(wb + toCamB * 0.0014, 1.0);

  out.col = vec3<f32>(insts[ib + 20u], insts[ib + 21u], insts[ib + 22u]);
  out.alpha = insts[ib + 26u];
  let widthPx = max(1.0, insts[ib + 27u]);
  out.widthPx = widthPx;

  if (ca.w <= 1e-4 || cb.w <= 1e-4) {
    out.clipPos = vec4<f32>(2.0, 2.0, 2.0, 1.0);
    out.alpha = 0.0;
    out.across = 0.0;
    return out;
  }

  let vp = frame.params.xy;
  let sa = (ca.xy / ca.w) * 0.5 * vp;
  let sb = (cb.xy / cb.w) * 0.5 * vp;
  let d = sb - sa;
  let segLen = length(d);
  if (segLen < 0.05) {
    out.clipPos = vec4<f32>(2.0, 2.0, 2.0, 1.0);
    out.alpha = 0.0;
    out.across = 0.0;
    return out;
  }
  let dir = d / segLen;
  let perp = vec2<f32>(-dir.y, dir.x);

  var isEndB = false;
  var side = -1.0;
  if (vid == 1u) { isEndB = false; side =  1.0; }
  else if (vid == 2u) { isEndB = true;  side =  1.0; }
  else if (vid == 3u) { isEndB = false; side = -1.0; }
  else if (vid == 4u) { isEndB = true;  side =  1.0; }
  else if (vid == 5u) { isEndB = true;  side = -1.0; }

  let halfW = widthPx * 0.5 + 0.35;
  let capSign = select(-1.0, 1.0, isEndB);
  let offPx = perp * (side * halfW) + dir * (capSign * halfW * 0.32);
  let offNdc = offPx * (2.0 / vp);
  let baseClip = select(ca, cb, isEndB);
  out.clipPos = vec4<f32>(baseClip.xy + offNdc * baseClip.w, baseClip.z, baseClip.w);
  out.across = side * (halfW / max(widthPx * 0.5, 0.5));
  return out;
}

@fragment fn fs_main(in: VOut) -> @location(0) vec4<f32> {
  let edgeAA = 1.0 - smoothstep(max(0.0, 1.0 - 0.9 / max(in.widthPx, 1.0)), 1.0 + 0.7 / max(in.widthPx, 1.0), abs(in.across));
  let a = in.alpha * edgeAA;
  if (a < 0.005) { discard; }
  return vec4<f32>(pow(max(in.col, vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2)), a);
}`;

function hex2lin(hex) {
  const n = parseInt((hex || "#888888").replace("#", ""), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255].map(c =>
    c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)
  );
}
function mat4Persp(fovY, aspect, near, far) {
  const f = 1 / Math.tan(fovY * 0.5), nf = 1 / (near - far);
  return new Float32Array([f/aspect,0,0,0, 0,f,0,0, 0,0,far*nf,-1, 0,0,far*near*nf,0]);
}
function mat4Ortho(l,r,b,t,n,f) {
  const lr = 1/(l-r), bt = 1/(b-t), nf = 1/(n-f);
  return new Float32Array([-2*lr,0,0,0, 0,-2*bt,0,0, 0,0,nf,0, (l+r)*lr,(t+b)*bt,n*nf,1]);
}
function mat4LookAt(eye, tgt, up) {
  let zx = eye[0]-tgt[0], zy = eye[1]-tgt[1], zz = eye[2]-tgt[2];
  let l = Math.hypot(zx,zy,zz)||1; zx/=l; zy/=l; zz/=l;
  let xx = up[1]*zz-up[2]*zy, xy = up[2]*zx-up[0]*zz, xz = up[0]*zy-up[1]*zx;
  l = Math.hypot(xx,xy,xz)||1; xx/=l; xy/=l; xz/=l;
  const yx = zy*xz-zz*xy, yy = zz*xx-zx*xz, yz = zx*xy-zy*xx;
  return new Float32Array([xx,yx,zx,0, xy,yy,zy,0, xz,yz,zz,0, -(xx*eye[0]+xy*eye[1]+xz*eye[2]), -(yx*eye[0]+yy*eye[1]+yz*eye[2]), -(zx*eye[0]+zy*eye[1]+zz*eye[2]), 1]);
}
function mat4Mul(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++)
    o[c*4+r] = a[r]*b[c*4] + a[4+r]*b[c*4+1] + a[8+r]*b[c*4+2] + a[12+r]*b[c*4+3];
  return o;
}

class ManualRenderer {
  _ensureTargetSize(w, h) {
    if (this.w === w && this.h === h && this.outTex) return;
    for (const tex of [this.msaaTex, this.depthTex, this.outTex, this.ghostOutTex, this.newOutTex, this.ghostDepth1x, this.newDepth1x]) {
      if (tex) tex.destroy();
    }
    this.w = w; this.h = h;
    this.canvas.width = w; this.canvas.height = h;
    const dev = this.device;
    this.msaaTex = dev.createTexture({ size: [w, h], sampleCount: 4, format: this.format, usage: GPUTextureUsage.RENDER_ATTACHMENT });
    this.depthTex = dev.createTexture({ size: [w, h], sampleCount: 4, format: "depth24plus", usage: GPUTextureUsage.RENDER_ATTACHMENT });
    this.outTex = dev.createTexture({ size: [w, h], format: this.format, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC });
    // Dedicated offscreen layers for clean single-surface depth-resolved CAD X-Ray compositing (zero multi-layer glass soup!)
    this.ghostOutTex = dev.createTexture({ size: [w, h], format: this.format, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.newOutTex = dev.createTexture({ size: [w, h], format: this.format, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.ghostDepth1x = dev.createTexture({ size: [w, h], format: "depth32float", usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.newDepth1x = dev.createTexture({ size: [w, h], format: "depth32float", usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.compBG = dev.createBindGroup({ layout: this.compBGL, entries: [
      { binding: 0, resource: this.ghostOutTex.createView() },
      { binding: 1, resource: this.newOutTex.createView() },
      { binding: 2, resource: this.ghostDepth1x.createView() },
      { binding: 3, resource: this.newDepth1x.createView() },
    ]});
  }

  async init(w, h) {
    this.baseW = w; this.baseH = h;
    this.w = 0; this.h = 0;
    this.canvas = document.getElementById("c");
    this.ctx2d = this.canvas.getContext("2d");
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" })
      || await navigator.gpu.requestAdapter({ forceFallbackAdapter: true });
    this.device = await adapter.requestDevice();
    this.format = "rgba8unorm";
    this.uniformBuf = this.device.createBuffer({ size: 256, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
    this.shadowTex = this.device.createTexture({ size: [2048, 2048], format: "depth32float", usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.shadowView = this.shadowTex.createView();
    this.shadowSamp = this.device.createSampler({ compare: "less", magFilter: "linear", minFilter: "linear" });

    const dev = this.device;
    const frameBGL = dev.createBindGroupLayout({ entries: [
      { binding: 0, visibility: GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT, buffer: { type: "uniform" } },
      { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "depth" } },
      { binding: 2, visibility: GPUShaderStage.FRAGMENT, sampler: { type: "comparison" } },
    ]});
    const shadowBGL = dev.createBindGroupLayout({ entries: [
      { binding: 0, visibility: GPUShaderStage.VERTEX, buffer: { type: "uniform" } },
    ]});
    this.edgeDataBGL = dev.createBindGroupLayout({ entries: [
      { binding: 0, visibility: GPUShaderStage.VERTEX, buffer: { type: "read-only-storage" } },
      { binding: 1, visibility: GPUShaderStage.VERTEX, buffer: { type: "read-only-storage" } },
    ]});
    const compBGL = dev.createBindGroupLayout({ entries: [
      { binding: 0, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "float" } },
      { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "float" } },
      { binding: 2, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "depth" } },
      { binding: 3, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "depth" } },
    ]});
    this.compBGL = compBGL;
    this.frameBG = dev.createBindGroup({ layout: frameBGL, entries: [
      { binding: 0, resource: { buffer: this.uniformBuf } },
      { binding: 1, resource: this.shadowView },
      { binding: 2, resource: this.shadowSamp },
    ]});
    this.shadowBG = dev.createBindGroup({ layout: shadowBGL, entries: [{ binding: 0, resource: { buffer: this.uniformBuf } }] });
    this._ensureTargetSize(w, h);

    const instLayout = { arrayStride: 112, stepMode: "instance", attributes: [
      { shaderLocation: 2, offset: 0, format: "float32x4" },
      { shaderLocation: 3, offset: 16, format: "float32x4" },
      { shaderLocation: 4, offset: 32, format: "float32x4" },
      { shaderLocation: 5, offset: 48, format: "float32x4" },
      { shaderLocation: 6, offset: 64, format: "float32x4" },
      { shaderLocation: 7, offset: 80, format: "float32x4" },
      { shaderLocation: 8, offset: 96, format: "float32x4" },
    ]};
    const triLayout = { arrayStride: 24, stepMode: "vertex", attributes: [
      { shaderLocation: 0, offset: 0, format: "float32x3" },
      { shaderLocation: 1, offset: 12, format: "float32x3" },
    ]};
    // Exact Porter-Duff premultiplied-alpha accumulation so transparent lenses & edges composite cleanly onto white OR X-Ray layers
    const blend = {
      color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha", operation: "add" },
      alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha", operation: "add" },
    };
    const mainLayout = dev.createPipelineLayout({ bindGroupLayouts: [frameBGL] });
    const edgeLayout = dev.createPipelineLayout({ bindGroupLayouts: [shadowBGL, this.edgeDataBGL] });
    const pbrMod = dev.createShaderModule({ code: WGSL_PBR });
    const edgeMod = dev.createShaderModule({ code: WGSL_EDGE });
    const depthBuffers = [
      { arrayStride: 24, stepMode: "vertex", attributes: [{ shaderLocation: 0, offset: 0, format: "float32x3" }] },
      { arrayStride: 112, stepMode: "instance", attributes: [
        { shaderLocation: 2, offset: 0, format: "float32x4" }, { shaderLocation: 3, offset: 16, format: "float32x4" },
        { shaderLocation: 4, offset: 32, format: "float32x4" }, { shaderLocation: 5, offset: 48, format: "float32x4" },
      ]},
    ];

    this.shadowPipe = dev.createRenderPipeline({
      layout: dev.createPipelineLayout({ bindGroupLayouts: [shadowBGL] }),
      vertex: { module: dev.createShaderModule({ code: WGSL_SHADOW }), entryPoint: "vs_main", buffers: depthBuffers },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth32float", depthWriteEnabled: true, depthCompare: "less" },
    });
    this.depthCamPipe = dev.createRenderPipeline({
      layout: dev.createPipelineLayout({ bindGroupLayouts: [shadowBGL] }),
      vertex: { module: dev.createShaderModule({ code: WGSL_DEPTH_CAM }), entryPoint: "vs_main", buffers: depthBuffers },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth32float", depthWriteEnabled: true, depthCompare: "less" },
    });
    this.xrayCompPipe = dev.createRenderPipeline({
      layout: dev.createPipelineLayout({ bindGroupLayouts: [compBGL] }),
      vertex: { module: dev.createShaderModule({ code: WGSL_XRAY_COMPOSITE }), entryPoint: "vs_main" },
      fragment: { module: dev.createShaderModule({ code: WGSL_XRAY_COMPOSITE }), entryPoint: "fs_main", targets: [{ format: this.format }] },
      primitive: { topology: "triangle-list" },
    });
    this.opaquePipe = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [triLayout, instLayout] },
      fragment: { module: pbrMod, entryPoint: "fs_main", targets: [{ format: this.format }] },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: true, depthCompare: "less" },
      multisample: { count: 4 },
    });
    this.transPipe = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [triLayout, instLayout] },
      fragment: { module: pbrMod, entryPoint: "fs_main", targets: [{ format: this.format, blend }] },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less" },
      multisample: { count: 4 },
    });
    this.edgePipe = dev.createRenderPipeline({
      layout: edgeLayout,
      vertex: { module: edgeMod, entryPoint: "vs_main" },
      fragment: { module: edgeMod, entryPoint: "fs_main", targets: [{ format: this.format, blend }] },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less-equal" },
      multisample: { count: 4 },
    });

    this.colors = await fetch("/viewer/colors.json").then(r => r.json());
    this.gpuParts = new Map();
    this.partCache = new Map();
    this.scenes = new Map();
  }

  async ensureModel(mpdUrl) {
    if (this.scenes.has(mpdUrl)) return this.scenes.get(mpdUrl);
    const txt = await fetch(mpdUrl).then(r => r.text());
    const scene = parseLDrawMPD(txt);
    const pids = [...new Set(scene.leafParts.map(p => p.partId))].filter(pid => !this.partCache.has(pid));
    await Promise.all(pids.map(async pid => {
      const resp = await fetch(`/viewer/parts/${pid}.bin`);
      if (!resp.ok) return;
      const dec = decodeLMSH(await resp.arrayBuffer());
      this.partCache.set(pid, dec);
      const dev = this.device;
      const vbuf = dev.createBuffer({ size: Math.max(24, dec.vertices.byteLength), usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST });
      if (dec.vertices.byteLength) dev.queue.writeBuffer(vbuf, 0, dec.vertices);
      const idxLen = (dec.indices.byteLength + 3) & ~3;
      const ibuf = dev.createBuffer({ size: Math.max(4, idxLen), usage: GPUBufferUsage.INDEX | GPUBufferUsage.COPY_DST });
      if (dec.indices.byteLength) {
        const pad = new Uint8Array(idxLen);
        pad.set(new Uint8Array(dec.indices.buffer, dec.indices.byteOffset, dec.indices.byteLength));
        dev.queue.writeBuffer(ibuf, 0, pad);
      }
      let ebuf = null;
      if (dec.edges.byteLength > 0) {
        ebuf = dev.createBuffer({ size: dec.edges.byteLength, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST });
        dev.queue.writeBuffer(ebuf, 0, dec.edges);
      }
      this.gpuParts.set(pid, { vbuf, ibuf, ebuf, indexCount: dec.indexCount, indexFormat: dec.indexFormat, edgeCount: dec.edgeCount });
    }));
    updateSceneTransforms(scene, null, {}, 0, this.partCache);
    // Group leafParts by submodel name (matching Python parse_mpd_flattened order!)
    const bySub = new Map();
    for (const p of scene.leafParts) {
      const sn = (p.node ? p.node.name : "main").replace(/\.ldr$/i, "");
      if (!bySub.has(sn)) bySub.set(sn, []);
      bySub.get(sn).push(p);
    }
    const entry = { scene, bySub };
    this.scenes.set(mpdUrl, entry);
    return entry;
  }

  _bboxOf(parts) {
    const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
    for (const p of parts) {
      const mesh = this.partCache.get(p.partId);
      const b0 = mesh ? mesh.bboxMin : [-10,-10,-10], b1 = mesh ? mesh.bboxMax : [10,10,10];
      const m = p.worldMat;
      for (let cx = 0; cx < 2; cx++) for (let cy = 0; cy < 2; cy++) for (let cz = 0; cz < 2; cz++) {
        const x = cx ? b1[0] : b0[0], y = cy ? b1[1] : b0[1], z = cz ? b1[2] : b0[2];
        const wx = m[0]*x + m[4]*y + m[8]*z + m[12];
        const wy = m[1]*x + m[5]*y + m[9]*z + m[13];
        const wz = m[2]*x + m[6]*y + m[10]*z + m[14];
        if (wx < mn[0]) mn[0] = wx; if (wy < mn[1]) mn[1] = wy; if (wz < mn[2]) mn[2] = wz;
        if (wx > mx[0]) mx[0] = wx; if (wy > mx[1]) mx[1] = wy; if (wz > mx[2]) mx[2] = wz;
      }
    }
    const center = [(mn[0]+mx[0])/2, (mn[1]+mx[1])/2, (mn[2]+mx[2])/2];
    const radius = Math.max(0.08, Math.hypot(mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]) * 0.5);
    return { min: mn, max: mx, center, radius };
  }

  async renderStep(req) {
    this._ensureTargetSize(req.width || this.baseW, req.height || this.baseH);
    const { bySub } = await this.ensureModel(req.mpdUrl);
    const collect = (slices) => {
      const arr = [];
      for (const [sn, s0, s1] of slices) {
        const list = bySub.get(sn) || [];
        const a = s0 === null ? 0 : s0;
        const b = s1 === null ? list.length : s1;
        for (let i = a; i < b; i++) if (list[i]) arr.push(list[i]);
      }
      return arr;
    };
    const prevParts = collect(req.prevSlices);
    const newParts = collect(req.newSlices);
    const allVis = [...prevParts, ...newParts];
    const newSet = new Set(newParts);

    // Optional 180° upside-down flip around X (rot_x(180): y -> -y, z -> -z around visBox center, det=+1 preserves normals!)
    const rawVisBox = this._bboxOf(allVis);
    const flip = Boolean(req.flipUpsideDown);
    const flipMat = (m) => {
      if (!flip) return m;
      const out = new Float32Array(m);
      // Left-multiply by T(c) * diag(1, -1, -1) * T(-c)
      out[1] = -out[1]; out[2] = -out[2];
      out[5] = -out[5]; out[6] = -out[6];
      out[9] = -out[9]; out[10] = -out[10];
      out[13] = 2 * rawVisBox.center[1] - out[13];
      out[14] = 2 * rawVisBox.center[2] - out[14];
      return out;
    };
    const matMap = new Map();
    for (const p of allVis) matMap.set(p, flipMat(p.worldMat));
    const bboxOfMapped = (parts) => {
      const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
      for (const p of parts) {
        const mesh = this.partCache.get(p.partId);
        const b0 = mesh ? mesh.bboxMin : [-10,-10,-10], b1 = mesh ? mesh.bboxMax : [10,10,10];
        const m = matMap.get(p) || p.worldMat;
        for (let cx = 0; cx < 2; cx++) for (let cy = 0; cy < 2; cy++) for (let cz = 0; cz < 2; cz++) {
          const x = cx ? b1[0] : b0[0], y = cy ? b1[1] : b0[1], z = cz ? b1[2] : b0[2];
          const wx = m[0]*x + m[4]*y + m[8]*z + m[12];
          const wy = m[1]*x + m[5]*y + m[9]*z + m[13];
          const wz = m[2]*x + m[6]*y + m[10]*z + m[14];
          if (wx < mn[0]) mn[0] = wx; if (wy < mn[1]) mn[1] = wy; if (wz < mn[2]) mn[2] = wz;
          if (wx > mx[0]) mx[0] = wx; if (wy > mx[1]) mx[1] = wy; if (wz > mx[2]) mx[2] = wz;
        }
      }
      const center = [(mn[0]+mx[0])/2, (mn[1]+mx[1])/2, (mn[2]+mx[2])/2];
      const radius = Math.max(0.08, Math.hypot(mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]) * 0.5);
      return { min: mn, max: mx, center, radius };
    };

    const visBox = flip ? bboxOfMapped(allVis) : rawVisBox;
    const newBox = newParts.length ? (flip ? bboxOfMapped(newParts) : this._bboxOf(newParts)) : visBox;

    // Convert Blender-convention cam_az/cam_el (from StepSpec) into our Y-up WebGPU viewer camera
    // In ldrawToWorldMatrix: LDraw (x, y, z) -> WebGPU (x*s, -y*s, -z*s), so Front (-Z LDraw) is +Z world, Left (-X LDraw) is -X world
    const az = ((req.camAz) * Math.PI) / 180;
    const el = ((req.camEl) * Math.PI) / 180;
    const fovY = (30 * Math.PI) / 180;
    const aspect = this.w / this.h;

    const dirX = Math.cos(el) * Math.sin(az);
    const dirY = Math.sin(el);
    const dirZ = Math.cos(el) * Math.cos(az);

    // Camera framing: tightly frame active region while keeping context visible
    const hasPrev = prevParts.length > 0;
    const detailMode = Boolean(req.detailMode && hasPrev && newParts.length > 0);

    // In detailMode, if newParts is a symmetric Left+Right pair (e.g. both headlights, both rotors, both rails),
    // zoom tightly onto the camera-facing side's connection joint instead of framing both sides wide!
    let detailParts = newParts;
    let detailBox = newBox;
    if (detailMode) {
      const lp = newParts.filter(p => (matMap.get(p) || p.worldMat)[12] < -0.02);
      const rp = newParts.filter(p => (matMap.get(p) || p.worldMat)[12] > 0.02);
      const cp = newParts.filter(p => Math.abs((matMap.get(p) || p.worldMat)[12]) <= 0.02);
      if (lp.length >= 2 && rp.length >= 2 && cp.length === 0 && Math.abs(lp.length - rp.length) <= 2) {
        const chosen = dirX <= 0 ? lp : rp;
        detailParts = chosen;
        detailBox = flip ? bboxOfMapped(chosen) : this._bboxOf(chosen);
      }
    }

    const focusBlend = detailMode
      ? 1.0
      : ((hasPrev && req.focusZoom > 1.02) ? Math.min(0.50, (req.focusZoom - 1.0) * 1.65) : 0.0);
    const target = [
      visBox.center[0] * (1 - focusBlend) + detailBox.center[0] * focusBlend,
      visBox.center[1] * (1 - focusBlend) + detailBox.center[1] * focusBlend,
      visBox.center[2] * (1 - focusBlend) + detailBox.center[2] * focusBlend,
    ];
    // Note: 1 stud = 20 LDU = 0.008 m in WebGPU world space! Keep ~2 studs of surrounding context around the joint.
    let fitBox = visBox;
    if (detailMode) {
      const pad = Math.max(0.014, Math.min(0.036, detailBox.radius * 0.22));
      fitBox = {
        min: [detailBox.min[0] - pad, detailBox.min[1] - pad, detailBox.min[2] - pad],
        max: [detailBox.max[0] + pad, detailBox.max[1] + pad, detailBox.max[2] + pad],
        center: detailBox.center,
        radius: detailBox.radius + pad,
      };
    }

    // Build orthonormal camera basis (right, up, fwd=dir) and fit the 8 AABB corners tightly to ~86-90% of frame
    const fwd = [dirX, dirY, dirZ];
    let rx = fwd[2], ry = 0, rz = -fwd[0]; // cross([0,1,0], fwd)
    const rl = Math.hypot(rx, ry, rz) || 1;
    rx /= rl; rz /= rl;
    const ux = fwd[1]*rz - fwd[2]*ry;
    const uy = fwd[2]*rx - fwd[0]*rz;
    const uz = fwd[0]*ry - fwd[1]*rx;

    const tanHalfY = Math.tan(fovY * 0.5);
    const tanHalfX = tanHalfY * aspect;
    const fillTarget = detailMode ? 0.90 : 0.86;
    let reqDist = 0.04;
    for (let cx = 0; cx < 2; cx++) for (let cy = 0; cy < 2; cy++) for (let cz = 0; cz < 2; cz++) {
      const px = (cx ? fitBox.max[0] : fitBox.min[0]) - target[0];
      const py = (cy ? fitBox.max[1] : fitBox.min[1]) - target[1];
      const pz = (cz ? fitBox.max[2] : fitBox.min[2]) - target[2];
      const dxC = Math.abs(px*rx + py*ry + pz*rz);
      const dyC = Math.abs(px*ux + py*uy + pz*uz);
      const dzC = px*fwd[0] + py*fwd[1] + pz*fwd[2]; // positive toward camera
      const dX = dxC / (tanHalfX * fillTarget) + dzC;
      const dY = dyC / (tanHalfY * fillTarget) + dzC;
      if (dX > reqDist) reqDist = dX;
      if (dY > reqDist) reqDist = dY;
    }
    const zf = detailMode ? Math.max(1.05, req.detailZoom || 1.12) : Math.max(0.55, req.focusZoom || 1.0);
    const minDist = detailMode ? 0.065 : 0.14;
    const dist = Math.max(minDist, reqDist / zf);
    const eye = [target[0] + dirX * dist, target[1] + dirY * dist, target[2] + dirZ * dist];

    const near = Math.max(0.005, dist * 0.04);
    const far = Math.max(25, dist * 8.0);
    const proj = mat4Persp(fovY, aspect, near, far);
    const view = mat4LookAt(eye, target, [0, 1, 0]);
    const viewProj = mat4Mul(proj, view);

    // Key light aligned nicely with camera-upper-left for crisp studio modeling (flip light Y slightly when viewing from underneath!)
    const lightY = dirY < -0.15 ? -0.45 : 0.95;
    const kdir = [dirX * 0.45 + 0.52, lightY, dirZ * 0.45 + 0.48];
    const kl = Math.hypot(...kdir) || 1;
    const lx = kdir[0]/kl, ly = kdir[1]/kl, lz = kdir[2]/kl;
    const sr = Math.max(visBox.radius * 1.4, 0.25);
    const lightEye = [visBox.center[0]+lx*sr*3, visBox.center[1]+ly*sr*3, visBox.center[2]+lz*sr*3];
    const lightVP = mat4Mul(mat4Ortho(-sr, sr, -sr, sr, 0.05, sr * 7), mat4LookAt(lightEye, visBox.center, [0, 1, 0]));

    const uiScale = this.w / 1040.0;
    const u = new Float32Array(44);
    u.set(viewProj, 0);
    u.set(lightVP, 16);
    u.set([eye[0], eye[1], eye[2], req.exposure || 1.12], 32);
    u.set([lx, ly, lz, req.ghostExisting ? 0.22 : 0.36], 36); // softer shadow in X-Ray ghost mode
    u.set([this.w, this.h, uiScale, visBox.radius], 40);
    this.device.queue.writeBuffer(this.uniformBuf, 0, u);

    // Build instance buffers grouped by partId (separate opaque, X-Ray ghost context, and regular translucent parts)
    const opG = new Map(), ghostG = new Map(), trG = new Map();
    const highlightRed = hex2lin("#D93829");
    const ghostEdgeCol = hex2lin("#586862");
    const dimMode = (hasPrev && !req.noDim) ? 1.0 : 0.0;
    const ghostExisting = Boolean(req.ghostExisting && hasPrev);
    for (const p of allVis) {
      if (!this.gpuParts.has(p.partId)) continue;
      const cinfo = this.colors[String(p.colorId)] || this.colors["7"] || { hex: "#9BA19D", edge: "#333333", alpha: 1.0, roughness: 0.18, metallic: 0.02 };
      const isNew = newSet.has(p);
      const isGhost = ghostExisting && !isNew;
      const map = isGhost ? ghostG : ((cinfo.alpha ?? 1.0) < 0.99 ? trG : opG);
      if (!map.has(p.partId)) map.set(p.partId, []);
      map.get(p.partId).push({ part: p, cinfo, isNew, isGhost });
    }
    const bufsToDestroy = [];
    const buildBatches = (gmap) => {
      const list = [];
      for (const [pid, items] of gmap.entries()) {
        const cpu = new Float32Array(items.length * 28);
        for (let k = 0; k < items.length; k++) {
          const { part, cinfo, isNew, isGhost } = items[k];
          const b = k * 28;
          cpu.set(matMap.get(part) || part.worldMat, b);
          const rgb = hex2lin(cinfo.hex);
          cpu[b+16] = rgb[0]; cpu[b+17] = rgb[1]; cpu[b+18] = rgb[2];
          cpu[b+19] = isGhost ? 1.0 : (cinfo.alpha ?? 1.0); // Ghost renders OPAQUE single-surface into ghostOutTex (zero glass soup!)
          const isHighlight = isNew && dimMode > 0.5;
          const ergb = isGhost ? ghostEdgeCol : (isHighlight ? highlightRed : hex2lin(cinfo.edge || "#2a2e2b"));
          cpu[b+20] = ergb[0]; cpu[b+21] = ergb[1]; cpu[b+22] = ergb[2]; cpu[b+23] = cinfo.roughness ?? 0.18;
          cpu[b+24] = cinfo.metallic ?? 0.02;
          cpu[b+25] = isGhost ? 2.0 : (isNew ? 0.0 : dimMode); // dimFactor: 2.0 = clean CAD ghost wash
          cpu[b+26] = isGhost ? 0.38 : (isHighlight ? 0.88 : (isNew ? 0.48 : 0.28)); // edge alpha
          // Resolution-scaled screen-space edge width in pixels so high-DPI print renders keep bold, crisp LEGO seams
          cpu[b+27] = (isHighlight ? 1.38 : (isGhost ? 1.05 : (isNew ? 1.12 : 1.02))) * uiScale;
        }
        const buf = this.device.createBuffer({ size: Math.max(256, cpu.byteLength), usage: GPUBufferUsage.VERTEX | GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST });
        this.device.queue.writeBuffer(buf, 0, cpu);
        bufsToDestroy.push(buf);
        const gpuPart = this.gpuParts.get(pid);
        let edgeBG = null;
        if (gpuPart.ebuf && gpuPart.edgeCount > 0) {
          edgeBG = this.device.createBindGroup({
            layout: this.edgeDataBGL,
            entries: [
              { binding: 0, resource: { buffer: gpuPart.ebuf } },
              { binding: 1, resource: { buffer: buf } },
            ],
          });
        }
        list.push({ gpuPart, buf, edgeBG, count: items.length });
      }
      return list;
    };
    const opBatches = buildBatches(opG);
    const ghostBatches = buildBatches(ghostG);
    const trBatches = buildBatches(trG);

    const drawTris = (pass, batches) => {
      for (const b of batches) {
        if (!b.gpuPart.indexCount) continue;
        pass.setVertexBuffer(0, b.gpuPart.vbuf); pass.setVertexBuffer(1, b.buf);
        pass.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
        pass.drawIndexed(b.gpuPart.indexCount, b.count);
      }
    };
    const drawEdges = (pass, batches) => {
      for (const b of batches) {
        if (!b.edgeBG || !b.gpuPart.edgeCount) continue;
        pass.setBindGroup(1, b.edgeBG);
        pass.draw(6, b.gpuPart.edgeCount * b.count);
      }
    };

    const enc = this.device.createCommandEncoder();
    // Pass 1: Shadow map (opaque parts only — ghosted context parts never darken recessed interior new parts!)
    const sp = enc.beginRenderPass({
      colorAttachments: [],
      depthStencilAttachment: { view: this.shadowView, depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "store" },
    });
    sp.setPipeline(this.shadowPipe);
    sp.setBindGroup(0, this.shadowBG);
    drawTris(sp, opBatches);
    sp.end();

    if (ghostBatches.length) {
      // X-RAY MODE: Clean 2-Layer Single-Surface Depth-Resolved CAD Ghost Composite (ZERO overdraw glass soup!)
      // 2a. Depth-only 1x pass for existing ghosted model
      const gdp = enc.beginRenderPass({
        colorAttachments: [],
        depthStencilAttachment: { view: this.ghostDepth1x.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "store" },
      });
      gdp.setPipeline(this.depthCamPipe); gdp.setBindGroup(0, this.shadowBG);
      drawTris(gdp, ghostBatches);
      gdp.end();

      // 2b. Depth-only 1x pass for new parts (opaque + translucent)
      const ndp = enc.beginRenderPass({
        colorAttachments: [],
        depthStencilAttachment: { view: this.newDepth1x.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "store" },
      });
      ndp.setPipeline(this.depthCamPipe); ndp.setBindGroup(0, this.shadowBG);
      drawTris(ndp, opBatches);
      drawTris(ndp, trBatches);
      ndp.end();

      // 2c. 4x MSAA single-surface clean CAD ghost layer -> ghostOutTex (only frontmost shell + visible exterior edges!)
      const gp = enc.beginRenderPass({
        colorAttachments: [{
          view: this.msaaTex.createView(),
          resolveTarget: this.ghostOutTex.createView(),
          clearValue: { r: 0.0, g: 0.0, b: 0.0, a: 0.0 },
          loadOp: "clear", storeOp: "discard",
        }],
        depthStencilAttachment: { view: this.depthTex.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "discard" },
      });
      gp.setPipeline(this.opaquePipe); gp.setBindGroup(0, this.frameBG);
      drawTris(gp, ghostBatches);
      gp.setPipeline(this.edgePipe); gp.setBindGroup(0, this.shadowBG);
      drawEdges(gp, ghostBatches);
      gp.end();

      // 2d. 4x MSAA vivid new parts layer -> newOutTex
      const np = enc.beginRenderPass({
        colorAttachments: [{
          view: this.msaaTex.createView(),
          resolveTarget: this.newOutTex.createView(),
          clearValue: { r: 0.0, g: 0.0, b: 0.0, a: 0.0 },
          loadOp: "clear", storeOp: "discard",
        }],
        depthStencilAttachment: { view: this.depthTex.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "discard" },
      });
      np.setPipeline(this.opaquePipe); np.setBindGroup(0, this.frameBG);
      drawTris(np, opBatches);
      np.setPipeline(this.edgePipe); np.setBindGroup(0, this.shadowBG);
      drawEdges(np, opBatches);
      if (trBatches.length) {
        np.setPipeline(this.transPipe); np.setBindGroup(0, this.frameBG);
        drawTris(np, trBatches);
      }
      np.end();

      // 2e. Full-screen CAD X-Ray composite onto pure #FFFFFF -> outTex
      const cp = enc.beginRenderPass({
        colorAttachments: [{
          view: this.outTex.createView(),
          clearValue: { r: 1.0, g: 1.0, b: 1.0, a: 1.0 },
          loadOp: "clear", storeOp: "store",
        }],
      });
      cp.setPipeline(this.xrayCompPipe); cp.setBindGroup(0, this.compBG);
      cp.draw(3);
      cp.end();
    } else {
      // STANDARD MODE: Single-pass 4x MSAA Pure White (#FFFFFF) Render Pass
      const rp = enc.beginRenderPass({
        colorAttachments: [{
          view: this.msaaTex.createView(),
          resolveTarget: this.outTex.createView(),
          clearValue: { r: 1.0, g: 1.0, b: 1.0, a: 1.0 },
          loadOp: "clear", storeOp: "discard",
        }],
        depthStencilAttachment: { view: this.depthTex.createView(), depthClearValue: 1.0, depthLoadOp: "clear", depthStoreOp: "discard" },
      });
      rp.setPipeline(this.opaquePipe); rp.setBindGroup(0, this.frameBG);
      drawTris(rp, opBatches);
      rp.setPipeline(this.edgePipe); rp.setBindGroup(0, this.shadowBG);
      drawEdges(rp, opBatches);
      if (trBatches.length) {
        rp.setPipeline(this.transPipe); rp.setBindGroup(0, this.frameBG);
        drawTris(rp, trBatches);
      }
      rp.end();
    }

    const bpr = (this.w * 4 + 255) & ~255;
    const readBuf = this.device.createBuffer({ size: bpr * this.h, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ });
    enc.copyTextureToBuffer({ texture: this.outTex }, { buffer: readBuf, bytesPerRow: bpr }, [this.w, this.h]);
    this.device.queue.submit([enc.finish()]);
    await readBuf.mapAsync(GPUMapMode.READ);
    const raw = new Uint8Array(readBuf.getMappedRange());
    const rgba = new Uint8ClampedArray(this.w * this.h * 4);
    for (let y = 0; y < this.h; y++) {
      rgba.set(raw.subarray(y * bpr, y * bpr + this.w * 4), y * this.w * 4);
    }
    readBuf.unmap();
    readBuf.destroy();
    for (const b of bufsToDestroy) b.destroy();

    // Project 3D anchor points for dotted helper arrows into 2D screen coordinates
    const proj2d = (pt) => {
      const cx = viewProj[0]*pt[0] + viewProj[4]*pt[1] + viewProj[8]*pt[2] + viewProj[12];
      const cy = viewProj[1]*pt[0] + viewProj[5]*pt[1] + viewProj[9]*pt[2] + viewProj[13];
      const cw = viewProj[3]*pt[0] + viewProj[7]*pt[1] + viewProj[11]*pt[2] + viewProj[15];
      if (Math.abs(cw) < 1e-6) return null;
      return [(cx / cw * 0.5 + 0.5) * this.w, (0.5 - cy / cw * 0.5) * this.h];
    };

    const arrows = [];
    // Only draw red insertion arrows when arrowDir is explicitly specified (never invent ambiguous default arrows!)
    if (hasPrev && !req.noArrows && req.arrowDir && detailParts.length > 0) {
      // ldrawToWorldMatrix maps LDraw (x, y, z) -> WebGPU (x*s, -y*s, -z*s); flip rotates 180° around X (y -> -y, z -> -z)
      const ad = req.arrowDir;
      const wDirBase = flip ? [ad[0], ad[1], ad[2]] : [ad[0], -ad[1], -ad[2]];
      const dl = Math.hypot(...wDirBase) || 1;
      const bdx = wDirBase[0]/dl, bdy = wDirBase[1]/dl, bdz = wDirBase[2]/dl;

      // Only split into Left/Right symmetric arrows when parts are genuinely disjoint across X (and not already narrowed in detailMode)
      const leftP = detailParts.filter(p => (matMap.get(p) || p.worldMat)[12] < -0.05);
      const rightP = detailParts.filter(p => (matMap.get(p) || p.worldMat)[12] > 0.05);
      const centerP = detailParts.filter(p => Math.abs((matMap.get(p) || p.worldMat)[12]) <= 0.05);
      const isSymmetricSplit = (
        !detailMode &&
        leftP.length >= 1 && rightP.length >= 1 &&
        (centerP.length === 0 || Math.abs(bdx) > 0.7) &&
        Math.abs(leftP.length - rightP.length) <= Math.max(2, detailParts.length * 0.25)
      );
      const clusters = isSymmetricSplit ? [leftP, rightP] : [detailParts];
      const refRadius = detailMode ? detailBox.radius : visBox.radius;
      const minArrowPx = 22 * uiScale;
      const arrowMargin = 28 * uiScale;

      for (const cl of clusters) {
        const cb = flip ? bboxOfMapped(cl) : this._bboxOf(cl);
        const cx = cb.center[0], cy = cb.center[1], cz = cb.center[2];
        let dx = bdx, dy = bdy, dz = bdz;
        // For symmetric X-axis insertions (e.g. left & right wheels/fenders), point INWARD toward chassis center
        if (isSymmetricSplit && Math.abs(dx) > 0.7) {
          dx = cx >= 0 ? -Math.abs(dx) : Math.abs(dx);
        }
        // Start arrowhead right near the cluster's approach surface (opposite of insertion direction d)
        const hx = Math.max(0.01, (cb.max[0] - cb.min[0]) * 0.5);
        const hy = Math.max(0.01, (cb.max[1] - cb.min[1]) * 0.5);
        const hz = Math.max(0.01, (cb.max[2] - cb.min[2]) * 0.5);
        const surfOff = Math.abs(dx)*hx + Math.abs(dy)*hy + Math.abs(dz)*hz;
        const gap = Math.max(0.012, refRadius * 0.032);
        const arrowLen = Math.max(0.075, refRadius * 0.24);
        const head = [cx - dx * (surfOff + gap), cy - dy * (surfOff + gap), cz - dz * (surfOff + gap)];
        const tail = [head[0] - dx * arrowLen, head[1] - dy * arrowLen, head[2] - dz * arrowLen];
        const p0 = proj2d(tail), p1 = proj2d(head);
        if (p0 && p1 && Math.hypot(p1[0]-p0[0], p1[1]-p0[1]) > minArrowPx) {
          const clampX = (v) => Math.max(arrowMargin, Math.min(this.w - arrowMargin, v));
          const clampY = (v) => Math.max(arrowMargin, Math.min(this.h - arrowMargin, v));
          arrows.push({ x0: clampX(p0[0]), y0: clampY(p0[1]), x1: clampX(p1[0]), y1: clampY(p1[1]) });
        }
      }
    }

    // Fast lossless PNG compression inside Chrome C++ avoids multi-megabyte raw RGBA transfers over CDP
    this.ctx2d.putImageData(new ImageData(rgba, this.w, this.h), 0, 0);
    const dataUrl = this.canvas.toDataURL("image/png");
    return { pngB64: dataUrl.slice(dataUrl.indexOf(",") + 1), arrows, visRadius: visBox.radius };
  }
}

window.__renderer = new ManualRenderer();
window.__ready = true;
</script>
</body></html>
"""


def _decode_frame(res: dict[str, Any], width: int, height: int) -> Image.Image:
    """Decode rendered frame (fast PNG data or raw RGBA fallback) into an RGB PIL image."""
    if "pngB64" in res:
        return Image.open(io.BytesIO(base64.b64decode(res["pngB64"]))).convert("RGB")
    return Image.frombytes("RGBA", (width, height), base64.b64decode(res["b64"])).convert("RGB")


def _tight_crop_white(im: Image.Image, pad_frac: float = 0.045, min_aspect: float = 0.72, max_aspect: float = 2.15) -> Image.Image:
    """Trim excess pure-white outer borders so models fill maximum page space with balanced clean margins."""
    gray = im.convert("L")
    mask = gray.point(lambda v: 255 if v < 252 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return im
    x0, y0, x1, y1 = bbox
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    min_pad = max(16, int(round(16.0 * im.width / 1040.0)))
    pad = max(min_pad, int(max(bw, bh) * pad_frac))
    tw, th = bw + 2 * pad, bh + 2 * pad
    # Gently clamp extreme aspect ratios so tiny tall/skinny sub-assemblies still look balanced
    if tw / th > max_aspect:
        th = int(round(tw / max_aspect))
    elif tw / th < min_aspect:
        tw = int(round(th * min_aspect))
    out = Image.new("RGB", (tw, th), (255, 255, 255))
    crop = im.crop((x0, y0, x1, y1))
    out.paste(crop, ((tw - bw) // 2, (th - bh) // 2))
    return out


def _draw_dotted_arrows(im: Image.Image, arrows: list[dict[str, float]]) -> None:
    """Draw crisp resolution-scaled official-LEGO-style crimson dotted helper lines with clean filled arrowheads."""
    if not arrows:
        return
    draw = ImageDraw.Draw(im, "RGBA")
    w, h = im.size
    scale = max(1.0, w / 1040.0)
    pad = 26.0 * scale
    min_dist = 24.0 * scale
    head_len = 16.0 * scale
    head_half_w = 7.5 * scale
    dash = 9.0 * scale
    gap = 7.0 * scale
    halo_w = max(5, int(round(7.0 * scale)))
    line_w = max(2, int(round(3.0 * scale)))
    halo_r = halo_w * 0.5
    line_r = line_w * 0.5

    def _cap(cx: float, cy: float, r: float, fill: tuple[int, int, int, int]) -> None:
        if r >= 1.5:
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)

    for a in arrows:
        x0, y0, x1, y1 = float(a["x0"]), float(a["y0"]), float(a["x1"]), float(a["y1"])
        # Clamp start inside image margins so arrows are never clipped
        x0 = max(pad, min(w - pad, x0))
        y0 = max(pad, min(h - pad, y0))
        x1 = max(pad, min(w - pad, x1))
        y1 = max(pad, min(h - pad, y1))
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist < min_dist:
            continue
        ux, uy = dx / dist, dy / dist
        px, py = -uy, ux

        # Shorten line slightly before arrowhead base
        line_dist = max(0.0, dist - head_len * 0.85)

        # Draw dashed segments with subtle white halo & rounded caps for print-grade clarity
        t = 0.0
        while t < line_dist:
            t_end = min(line_dist, t + dash)
            sx0, sy0 = x0 + ux * t, y0 + uy * t
            sx1, sy1 = x0 + ux * t_end, y0 + uy * t_end
            draw.line([(sx0, sy0), (sx1, sy1)], fill=(255, 255, 255, 220), width=halo_w)
            _cap(sx0, sy0, halo_r, (255, 255, 255, 220))
            _cap(sx1, sy1, halo_r, (255, 255, 255, 220))
            draw.line([(sx0, sy0), (sx1, sy1)], fill=(217, 56, 41, 245), width=line_w)
            _cap(sx0, sy0, line_r, (217, 56, 41, 245))
            _cap(sx1, sy1, line_r, (217, 56, 41, 245))
            t += dash + gap

        # Clean filled arrowhead with white halo
        bx = x1 - ux * head_len
        by = y1 - uy * head_len
        h_tip = 2.5 * scale
        h_back = 2.0 * scale
        h_side = 2.5 * scale
        poly_halo = [
            (x1 + ux * h_tip, y1 + uy * h_tip),
            (bx - ux * h_back + px * (head_half_w + h_side), by - uy * h_back + py * (head_half_w + h_side)),
            (bx - ux * h_back - px * (head_half_w + h_side), by - uy * h_back - py * (head_half_w + h_side)),
        ]
        poly = [
            (x1, y1),
            (bx + px * head_half_w, by + py * head_half_w),
            (bx - px * head_half_w, by - py * head_half_w),
        ]
        draw.polygon(poly_halo, fill=(255, 255, 255, 230))
        draw.polygon(poly, fill=(217, 56, 41, 255))


class _CDPClient:
    def __init__(self, ws_url: str) -> None:
        host_port, path = ws_url.replace("ws://", "").split("/", 1)
        host, port = host_port.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=120)
        self.sock.sendall(
            f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self.buf = buf.split(b"\r\n\r\n", 1)[1]
        self.cid = 0

    def _readn(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("CDP websocket closed")
            self.buf += chunk
        out = self.buf[:n]
        self.buf = self.buf[n:]
        return out

    def eval_async(self, expr: str) -> Any:
        self.cid += 1
        cid = self.cid
        payload = json.dumps({
            "id": cid,
            "method": "Runtime.evaluate",
            "params": {"expression": expr, "awaitPromise": True, "returnByValue": True},
        }).encode()
        mask = b"\x12\x34\x56\x78"
        hdr = bytearray([0x81])
        if len(payload) < 126:
            hdr.append(0x80 | len(payload))
        elif len(payload) < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack("!H", len(payload))
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack("!Q", len(payload))
        hdr += mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(hdr)
        while True:
            b0, b1 = self._readn(2)
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._readn(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._readn(8))[0]
            msg = json.loads(self._readn(ln).decode())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error: {msg['error']}")
                res = msg.get("result", {})
                if "exceptionDetails" in res:
                    raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
                return res.get("result", {}).get("value")

    def close(self) -> None:
        self.sock.close()


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def render_all_instructions_webgpu(
    books: tuple[Any, ...] | list[Any],
    *,
    docs_root: Path,
    model_slug: str,
    project_title: str,
    project_title_de: str = "",
    width: int = 2600,
    height: int = 1950,
    render_heroes: bool = True,
    limit_steps: int | None = None,
    only_details: bool = False,
    only_books: set[str] | None = None,
    only_steps: set[str] | None = None,
    only_heroes: set[str] | None = None,
) -> dict[str, Any]:
    """Render all instruction steps (and optional pure-white hero renders) via headless WebGPU."""
    model_docs = docs_root / model_slug
    steps_img_dir = model_docs / "img" / "steps"
    steps_img_dir.mkdir(parents=True, exist_ok=True)
    hero_img_dir = model_docs / "img" / "hero"
    hero_img_dir.mkdir(parents=True, exist_ok=True)
    data_dir = model_docs / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1. Ensure all 215 official LEGO/Rebrickable part thumbnails are cached locally on pure white
    thumb_manifest = ensure_part_thumbnails(model_docs, docs_root / "viewer" / "parts_catalog.json")

    # 2. Write temporary renderer page inside docs/ (cleaned up on exit)
    renderer_html_path = docs_root / "_manual_renderer_tmp.html"
    renderer_html_path.write_text(RENDERER_HTML, encoding="utf-8")

    # Start local HTTP server serving docs/
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_QuietHandler, directory=str(docs_root)))
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    # Find free CDP port
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        cdp_port = s.getsockname()[1]

    chrome = subprocess.run(["which", "google-chrome"], capture_output=True, text=True).stdout.strip() or "chromium"
    env = os.environ.copy()
    lvp = Path("/usr/share/vulkan/icd.d/lvp_icd.json")
    if lvp.exists():
        env["VK_ICD_FILENAMES"] = str(lvp)

    chrome_proc = subprocess.Popen(
        [
            chrome,
            "--headless=new",
            "--no-sandbox",
            "--enable-unsafe-webgpu",
            "--enable-features=Vulkan,VulkanFromANGLE,DefaultANGLEVulkan",
            "--use-gl=angle",
            "--use-angle=vulkan",
            "--use-vulkan=native",
            "--disable-vulkan-surface",
            f"--window-size={width},{height}",
            f"--remote-debugging-port={cdp_port}",
            f"http://127.0.0.1:{port}/_manual_renderer_tmp.html",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # Wait for CDP tab to be ready
        ws_url = None
        for _ in range(40):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=2).read())
                matches = [t["webSocketDebuggerUrl"] for t in tabs if "_manual_renderer_tmp" in t.get("url", "")]
                if matches:
                    ws_url = matches[0]
                    break
            except Exception:
                pass
            time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Headless Chrome CDP tab failed to start")

        cdp = _CDPClient(ws_url)
        # Wait for ES module to load cleanly (immune to initial navigation context swap)
        for _ in range(60):
            try:
                if cdp.eval_async("Boolean(window.__ready)") is True:
                    break
            except Exception:
                pass
            time.sleep(0.15)
        cdp.eval_async(f"window.__renderer.init({width}, {height}).then(() => true)")

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        books_out: list[dict[str, Any]] = []
        valid_step_files: set[str] = set()
        rendered_total = 0

        for book in books:
            t0 = time.time()
            print(f"\n=== RENDERING BOOK {book.book_num}: {book.title} ({len(book.steps)} steps) ===")
            parsed = parse_mpd_flattened(book.mpd_path)
            by_sub_parsed: dict[str, list] = {}
            for p in parsed:
                by_sub_parsed.setdefault(p.submodel, []).append(p)

            mpd_url = f"/{model_slug}/models/{book.mpd_path.name}"
            main_slices: list[tuple[str, int | None, int | None]] = []
            sub_slices: dict[str, list[tuple[str, int | None, int | None]]] = {}
            steps_meta: list[dict[str, Any]] = []
            raw_covered_count = 0
            bom_covered_count = 0
            sub_step_counter: dict[str, int] = {}

            def _collapse_ujoints(cnt: Counter[tuple[str, int]]) -> None:
                for col in list({c for p, c in cnt if p in ("62520", "62519")}):
                    n_ends = cnt.get(("62520", col), 0)
                    n_ctr = cnt.get(("62519", col), 0)
                    n_complete = min(n_ends // 2, n_ctr)
                    if n_complete > 0:
                        cnt[("61903", col)] += n_complete
                        cnt[("62520", col)] -= n_complete * 2
                        cnt[("62519", col)] -= n_complete
                        if cnt[("62520", col)] == 0:
                            del cnt[("62520", col)]
                        if cnt[("62519", col)] == 0:
                            del cnt[("62519", col)]

            def _format_lots(cnt: Counter[tuple[str, int]]) -> list[dict[str, Any]]:
                if not cnt:
                    return []
                lots = validate_bom(cnt, conn)
                out_lots = []
                for l in sorted(lots, key=lambda x: (-x.qty, x.rebrickable_part, x.color_label)):
                    tkey = f"{l.rebrickable_part}:{l.rb_color}"
                    out_lots.append(
                        {
                            "part": l.rebrickable_part,
                            "name": l.part_name,
                            "name_de": part_name_de(l.rebrickable_part, l.part_name),
                            "color": l.color_label,
                            "color_de": color_de(l.color_label),
                            "rb_color": l.rb_color,
                            "hex": hex_for_ldraw(l.ldraw_color),
                            "qty": l.qty,
                            "element_id": l.element_id,
                            "img": thumb_manifest.get(tkey, ""),
                            "size_badge": part_size_badge(l.rebrickable_part, "en"),
                            "size_badge_de": part_size_badge(l.rebrickable_part, "de"),
                            "large": is_large_part(l.rebrickable_part),
                        }
                    )
                return out_lots

            for idx, step in enumerate(book.steps, start=1):
                subspecs = tuple(getattr(step, "substeps", ()) or ())
                callout_qty = int(getattr(step, "callout_qty", 1) or 1)

                # Tally total parts (for exact book coverage) + separate per-Baugruppe-group vs main parts
                total_step_counts: Counter[tuple[str, int]] = Counter()
                main_only_counts: Counter[tuple[str, int]] = Counter()
                sub_all_counts: Counter[tuple[str, int]] = Counter()
                sub_all_slices: list[tuple[str, int | None, int | None]] = []
                group_records: list[tuple[Counter[tuple[str, int]], int]] = []
                raw_step_count = 0

                cur_grp_counts: Counter[tuple[str, int]] = Counter()
                cur_grp_qty = 1
                for s_i, ss in enumerate(subspecs, start=1):
                    if s_i > 1 and bool(getattr(ss, "reset_substeps", False)):
                        group_records.append((cur_grp_counts, cur_grp_qty))
                        cur_grp_counts = Counter()
                        cur_grp_qty = 1
                    cur_grp_qty = max(cur_grp_qty, int(getattr(ss, "qty", 1) or 1))
                    for sname, s0, s1 in ss.slices:
                        p_slice = by_sub_parsed[sname][s0:s1]
                        for p in p_slice:
                            total_step_counts[(p.part, p.color)] += 1
                            sub_all_counts[(p.part, p.color)] += 1
                            cur_grp_counts[(p.part, p.color)] += 1
                        raw_step_count += len(p_slice)
                        sub_all_slices.append((sname, s0, s1))
                if subspecs:
                    group_records.append((cur_grp_counts, cur_grp_qty))

                for sname, s0, s1 in step.slices:
                    p_slice = by_sub_parsed[sname][s0:s1]
                    for p in p_slice:
                        total_step_counts[(p.part, p.color)] += 1
                        main_only_counts[(p.part, p.color)] += 1
                    raw_step_count += len(p_slice)

                raw_covered_count += raw_step_count
                _collapse_ujoints(total_step_counts)
                _collapse_ujoints(main_only_counts)
                _collapse_ujoints(sub_all_counts)
                for gc, _ in group_records:
                    _collapse_ujoints(gc)

                step_new_count = sum(total_step_counts.values())
                bom_covered_count += step_new_count

                # Subtract extra identical copies covered by Baugruppe qty badges (either step-level callout_qty or per-group qty)
                display_main_counts = Counter(main_only_counts)
                has_group_qty = any(gq > 1 for _, gq in group_records)
                if subspecs and has_group_qty:
                    for gc, gq in group_records:
                        if gq > 1 and gc:
                            extra = Counter({k: v * (gq - 1) for k, v in gc.items()})
                            if all(display_main_counts.get(k, 0) >= v for k, v in extra.items()):
                                display_main_counts -= extra
                elif subspecs and callout_qty > 1 and sub_all_counts:
                    extra = Counter({k: v * (callout_qty - 1) for k, v in sub_all_counts.items()})
                    if all(display_main_counts.get(k, 0) >= v for k, v in extra.items()):
                        display_main_counts -= extra
                elif not subspecs:
                    display_main_counts = total_step_counts

                # Determine what was previously visible vs newly added in THIS step (supports nested sub-assemblies!)
                all_added_slices = list(sub_all_slices) + list(step.slices)
                if step.subassembly:
                    prev_s = list(sub_slices.get(step.subassembly, []))
                    new_s = list(all_added_slices)
                    for cid in step.combines:
                        new_s.extend(sub_slices.pop(cid, []))
                    sub_slices.setdefault(step.subassembly, []).extend(new_s)
                    sub_step_counter[step.subassembly] = sub_step_counter.get(step.subassembly, 0) + 1
                    sub_step_idx = sub_step_counter[step.subassembly]
                else:
                    prev_s = list(main_slices)
                    new_s = list(all_added_slices)
                    for cid in step.combines:
                        new_s.extend(sub_slices.pop(cid, []))
                    main_slices.extend(new_s)
                    sub_step_idx = 0

                out_png = steps_img_dir / f"{step.step_id}.png"
                valid_step_files.add(out_png.name)

                # Decide whether to render an isolated "new part / sub-assembly" inset preview (skip if substeps already show it!)
                want_inset = bool((getattr(step, "show_inset", False) or (step.combines and prev_s)) and not subspecs)
                inset_rel = ""
                if want_inset and new_s:
                    inset_png = steps_img_dir / f"{step.step_id}_inset.png"
                    valid_step_files.add(inset_png.name)
                    inset_rel = f"img/steps/{inset_png.name}"

                alt_cam = getattr(step, "alt_cam", None)
                alt_rel = ""
                if alt_cam is not None:
                    alt_png = steps_img_dir / f"{step.step_id}_alt.png"
                    valid_step_files.add(alt_png.name)
                    alt_rel = f"img/steps/{alt_png.name}"

                detail_cam = getattr(step, "detail_cam", None)
                detail_rel = ""
                if detail_cam is not None and prev_s:
                    detail_png = steps_img_dir / f"{step.step_id}_detail.png"
                    valid_step_files.add(detail_png.name)
                    detail_rel = f"img/steps/{detail_png.name}"

                flip_ud = bool(getattr(step, "flip_upside_down", False))

                book_enabled = (only_books is None or book.book_id in only_books) and (
                    only_steps is None or step.step_id in only_steps
                )

                # Render inline numbered sub-steps (supports single or multiple independent Baugruppen via reset_substeps!)
                substeps_meta: list[dict[str, Any]] = []
                ss_prev_slices: list[tuple[str, int | None, int | None]] = []
                grp_idx = 0
                grp_step = 0
                for s_i, ss in enumerate(subspecs, start=1):
                    is_reset = bool(s_i > 1 and getattr(ss, "reset_substeps", False))
                    if is_reset:
                        ss_prev_slices = []
                        grp_idx += 1
                        grp_step = 1
                    else:
                        grp_step += 1
                    ss_counts: Counter[tuple[str, int]] = Counter()
                    for sname, s0, s1 in ss.slices:
                        for p in by_sub_parsed[sname][s0:s1]:
                            ss_counts[(p.part, p.color)] += 1
                    _collapse_ujoints(ss_counts)
                    ss_png = steps_img_dir / f"{step.step_id}_sub{s_i}.png"
                    valid_step_files.add(ss_png.name)
                    ss_rel = f"img/steps/{ss_png.name}"
                    if book_enabled and (not only_details) and (limit_steps is None or rendered_total < limit_steps):
                        sub_w = max(1040, int(round(width * 0.6)))
                        sub_h = max(780, int(round(height * 0.6)))
                        ss_req = {
                            "mpdUrl": mpd_url,
                            "width": sub_w,
                            "height": sub_h,
                            "prevSlices": [[a, b, c] for a, b, c in ss_prev_slices],
                            "newSlices": [[a, b, c] for a, b, c in ss.slices],
                            "camAz": float(ss.cam_az),
                            "camEl": float(ss.cam_el),
                            "focusZoom": float(ss.focus_zoom),
                            "arrowDir": list(ss.arrow_dir) if ss.arrow_dir else None,
                            "flipUpsideDown": bool(ss.flip_upside_down),
                            "noDim": False,
                            "noArrows": not bool(ss_prev_slices),
                        }
                        ss_res = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(ss_req)})")
                        ss_im = _decode_frame(ss_res, sub_w, sub_h)
                        _draw_dotted_arrows(ss_im, ss_res.get("arrows", []))
                        vr = float(ss_res.get("visRadius", 0.5))
                        ss_pad = 0.14 if vr < 0.08 else (0.09 if vr < 0.14 else 0.06)
                        ss_im = _tight_crop_white(ss_im, pad_frac=ss_pad, min_aspect=0.85, max_aspect=1.85)
                        res_scale = max(1.0, width / 1040.0)
                        ss_im.thumbnail((int(round(560 * res_scale)), int(round(420 * res_scale))), Image.Resampling.LANCZOS)
                        ss_im.save(ss_png, format="PNG", compress_level=6)
                    ss_prev_slices.extend(ss.slices)
                    ss_lbl = str(getattr(ss, "label", "") or "")
                    ss_lbl_de = str(getattr(ss, "label_de", "") or ss_lbl)
                    ss_qty = int(getattr(ss, "qty", 1) or 1)
                    substeps_meta.append(
                        {
                            "sub_num": grp_step,
                            "group_idx": grp_idx,
                            "reset_substeps": is_reset,
                            "label": ss_lbl,
                            "label_de": ss_lbl_de,
                            "qty": ss_qty,
                            "image": ss_rel,
                            "parts": _format_lots(ss_counts),
                        }
                    )

                if book_enabled and (limit_steps is None or rendered_total < limit_steps):
                    pad_f = 0.04
                    res_scale = max(1.0, width / 1040.0)
                    if not only_details:
                        req = {
                            "mpdUrl": mpd_url,
                            "prevSlices": [[a, b, c] for a, b, c in prev_s],
                            "newSlices": [[a, b, c] for a, b, c in new_s],
                            "camAz": float(step.cam_az),
                            "camEl": float(step.cam_el),
                            "focusZoom": float(step.focus_zoom),
                            "arrowDir": list(step.arrow_dir) if step.arrow_dir else None,
                            "flipUpsideDown": flip_ud,
                            "noDim": False,
                            "noArrows": False,
                        }
                        res = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(req)})")
                        im = _decode_frame(res, width, height)
                        _draw_dotted_arrows(im, res.get("arrows", []))
                        vr = float(res.get("visRadius", 0.14))
                        # Avoid over-zooming tiny isolated builds; keep large builds tightly cropped to fill page space!
                        pad_f = 0.16 if (not prev_s and vr < 0.06) else (0.10 if (not prev_s and vr < 0.11) else 0.04)
                        im = _tight_crop_white(im, pad_frac=pad_f)
                        im.save(out_png, format="PNG", compress_level=6)

                        if inset_rel:
                            sub_w = max(1040, int(round(width * 0.6)))
                            sub_h = max(780, int(round(height * 0.6)))
                            ic = getattr(step, "inset_cam", None) or (step.cam_az, step.cam_el)
                            ireq = {
                                "mpdUrl": mpd_url,
                                "width": sub_w,
                                "height": sub_h,
                                "prevSlices": [],
                                "newSlices": [[a, b, c] for a, b, c in new_s],
                                "camAz": float(ic[0]),
                                "camEl": float(ic[1]),
                                "focusZoom": 0.85,
                                "arrowDir": None,
                                "flipUpsideDown": flip_ud,
                                "noDim": True,
                                "noArrows": True,
                            }
                            ires = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(ireq)})")
                            iim = _decode_frame(ires, sub_w, sub_h)
                            iim = _tight_crop_white(iim, pad_frac=0.08, min_aspect=0.85, max_aspect=1.8)
                            iim.thumbnail((int(round(520 * res_scale)), int(round(420 * res_scale))), Image.Resampling.LANCZOS)
                            iim.save(steps_img_dir / f"{step.step_id}_inset.png", format="PNG", compress_level=6)

                        if alt_rel and alt_cam is not None:
                            alt_focus = bool(getattr(step, "alt_focus_new", False))
                            alt_z = float(getattr(step, "alt_zoom", 1.0) or 1.0)
                            alt_ghost = bool(getattr(step, "alt_ghost_existing", False))
                            areq = {
                                "mpdUrl": mpd_url,
                                "prevSlices": [[a, b, c] for a, b, c in prev_s],
                                "newSlices": [[a, b, c] for a, b, c in new_s],
                                "camAz": float(alt_cam[0]),
                                "camEl": float(alt_cam[1]),
                                "focusZoom": float(step.focus_zoom * alt_z) if not alt_focus else float(step.focus_zoom),
                                "detailMode": alt_focus,
                                "detailZoom": alt_z,
                                "ghostExisting": alt_ghost,
                                "arrowDir": list(step.arrow_dir) if step.arrow_dir else None,
                                "flipUpsideDown": flip_ud,
                                "noDim": False,
                                "noArrows": False,
                            }
                            ares = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(areq)})")
                            aim = _decode_frame(ares, width, height)
                            _draw_dotted_arrows(aim, ares.get("arrows", []))
                            aim = _tight_crop_white(aim, pad_frac=0.03 if alt_focus else pad_f)
                            aim.save(steps_img_dir / f"{step.step_id}_alt.png", format="PNG", compress_level=6)

                    if detail_rel and detail_cam is not None:
                        dreq = {
                            "mpdUrl": mpd_url,
                            "prevSlices": [[a, b, c] for a, b, c in prev_s],
                            "newSlices": [[a, b, c] for a, b, c in new_s],
                            "camAz": float(detail_cam[0]),
                            "camEl": float(detail_cam[1]),
                            "detailMode": True,
                            "detailZoom": float(getattr(step, "detail_zoom", 1.0)),
                            "ghostExisting": bool(getattr(step, "detail_ghost_existing", False)),
                            "arrowDir": list(step.arrow_dir) if step.arrow_dir else None,
                            "flipUpsideDown": flip_ud,
                            "noDim": False,
                            "noArrows": False,
                        }
                        dres = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(dreq)})")
                        dim = _decode_frame(dres, width, height)
                        _draw_dotted_arrows(dim, dres.get("arrows", []))
                        dim = _tight_crop_white(dim, pad_frac=0.03)
                        dim.save(steps_img_dir / f"{step.step_id}_detail.png", format="PNG", compress_level=6)

                    rendered_total += 1
                    flags = []
                    if step.subassembly:
                        flags.append(f"SUB:{step.subassembly} #{sub_step_idx}")
                    if subspecs:
                        flags.append(f"CALLOUT:{len(subspecs)}sub" + (f"x{callout_qty}" if callout_qty > 1 else ""))
                    if step.combines:
                        flags.append(f"COMBINE:{','.join(step.combines)}")
                    if flip_ud:
                        flags.append("FLIP180")
                    if inset_rel:
                        flags.append("INSET")
                    if alt_rel:
                        flags.append("DUAL")
                    if detail_rel:
                        flags.append("DETAIL-XRAY" if getattr(step, "detail_ghost_existing", False) else "DETAIL")
                    tag = f" [{' | '.join(flags)}]" if flags else ""
                    print(f"  Step {idx:02d}/{len(book.steps):02d} (+{step_new_count:2d} pcs){tag} -> {out_png.name}")

                callout_lots = _format_lots(display_main_counts)
                steps_meta.append(
                    {
                        "step_num": idx,
                        "step_id": step.step_id,
                        "title": step.title,
                        "title_de": step.title_de or step.title,
                        "note": step.note,
                        "note_de": step.note_de or step.note,
                        "image": f"img/steps/{step.step_id}.png",
                        "inset_image": inset_rel,
                        "alt_image": alt_rel,
                        "detail_image": detail_rel,
                        "alt_label": getattr(step, "alt_label", ""),
                        "alt_label_de": getattr(step, "alt_label_de", ""),
                        "detail_ghost_existing": bool(getattr(step, "detail_ghost_existing", False)),
                        "alt_focus_new": bool(getattr(step, "alt_focus_new", False)),
                        "flip_upside_down": flip_ud,
                        "flip_badge": getattr(step, "flip_badge", ""),
                        "pieces_added": step_new_count,
                        "pieces_cumulative": bom_covered_count,
                        "subassembly": step.subassembly,
                        "subassembly_step": sub_step_idx,
                        "subassembly_label": step.subassembly_label,
                        "subassembly_label_de": step.subassembly_label_de or step.subassembly_label,
                        "combines": list(step.combines),
                        "callout_qty": callout_qty,
                        "substeps": substeps_meta,
                        "page_span": int(step.page_span),
                        "parts": callout_lots,
                    }
                )

            if raw_covered_count != len(parsed):
                raise RuntimeError(f"Book {book.book_id} covered {raw_covered_count} != total {len(parsed)} parts!")

            books_out.append(
                {
                    "book_id": book.book_id,
                    "book_num": book.book_num,
                    "title": book.title,
                    "title_de": book.title_de or book.title,
                    "subtitle": book.subtitle,
                    "subtitle_de": book.subtitle_de or book.subtitle,
                    "hero_img": book.hero_img,
                    "bom_stem": book.bom_stem,
                    "total_pieces": bom_covered_count,
                    "step_count": len(book.steps),
                    "steps": steps_meta,
                }
            )
            print(f"  Book {book.book_num} finished in {time.time() - t0:.1f}s ({bom_covered_count} pcs verified 100%)")

        # Optional: refresh hero renders on pure #FFFFFF white so cover/gallery match updated models & pure white background!
        if render_heroes and limit_steps is None:
            print("\n=== RENDERING PURE-WHITE HERO SHOWCASE IMAGES ===")
            hero_w = max(width, int(round(width * 1.2)))
            hero_h = max(height, int(round(height * 1.2)))
            hero_specs = [
                ("fendt_v2_ref_front_left.png", "fendt_dieselross.mpd", -40.0, 20.0),
                ("fendt_v2_front_right_mower.png", "fendt_dieselross.mpd", 42.0, 22.0),
                ("fendt_v2_rear_open.png", "fendt_dieselross.mpd", 214.0, 22.0),
                ("impl_kreiselheuer_work.png", "impl_kreiselheuer.mpd", 218.0, 24.0),
                ("impl_kartoffelroder_work.png", "impl_kartoffelroder.mpd", 218.0, 22.0),
                ("impl_drehpflug_work.png", "impl_drehpflug.mpd", 220.0, 22.0),
                ("impl_kipper_haul.png", "impl_kipper.mpd", 220.0, 24.0),
                ("impl_kreiselheuer_lifted.png", "fendt_with_kreiselheuer.mpd", 214.0, 22.0),
                ("impl_kartoffelroder_lifted.png", "fendt_with_kartoffelroder.mpd", 214.0, 22.0),
                ("impl_drehpflug_flip.png", "fendt_with_drehpflug.mpd", 216.0, 22.0),
                ("impl_kipper_tipping.png", "fendt_with_kipper.mpd", 218.0, 22.0),
                ("fendt_v2_action_hood_hitch.png", "fendt_with_kipper.mpd", -42.0, 22.0),
            ]
            for fname, mpd_name, az, el in hero_specs:
                if only_heroes is not None and fname not in only_heroes:
                    continue
                mpd_path = model_docs / "models" / mpd_name
                if not mpd_path.exists():
                    continue
                parsed_h = parse_mpd_flattened(mpd_path)
                sub_names = list(dict.fromkeys(p.submodel for p in parsed_h))
                req = {
                    "mpdUrl": f"/{model_slug}/models/{mpd_name}",
                    "width": hero_w,
                    "height": hero_h,
                    "prevSlices": [],
                    "newSlices": [[sn, None, None] for sn in sub_names],
                    "camAz": az,
                    "camEl": el,
                    "focusZoom": 1.0,
                    "arrowDir": None,
                    "flipUpsideDown": False,
                    "noDim": True,
                    "noArrows": True,
                }
                res = cdp.eval_async(f"window.__renderer.renderStep({json.dumps(req)})")
                im = _decode_frame(res, hero_w, hero_h)
                im = _tight_crop_white(im, pad_frac=0.045, min_aspect=1.15, max_aspect=1.65)
                im.save(hero_img_dir / fname, format="PNG", compress_level=6)
                local_renders = ROOT / model_slug / "renders"
                if local_renders.is_dir():
                    im.save(local_renders / fname, format="PNG", compress_level=6)
                print(f"  Hero -> {fname}")

        conn.close()
        cdp.close()

        # Remove stale step PNGs from older step layouts when doing full render
        if limit_steps is None:
            for old_png in steps_img_dir.glob("*.png"):
                if old_png.name not in valid_step_files:
                    old_png.unlink()

        total_steps = sum(int(b["step_count"]) for b in books_out)
        total_pcs = sum(int(b["total_pieces"]) for b in books_out)
        payload: dict[str, Any] = {
            "project": project_title,
            "project_de": project_title_de or project_title,
            "total_books": len(books_out),
            "total_steps": total_steps,
            "total_pieces": total_pcs,
            "books": books_out,
        }
        out_json = data_dir / "instructions.json"
        out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nALL {total_steps} STEP RENDERS COMPLETE ({total_pcs} pcs) -> {out_json}")
        return payload
    finally:
        chrome_proc.terminate()
        try:
            chrome_proc.wait(timeout=5)
        except Exception:
            chrome_proc.kill()
        server.shutdown()
        if renderer_html_path.exists():
            renderer_html_path.unlink()


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "fendt_dieselross"))
    import render_instructions as ri

    only_det = "--only-details" in sys.argv
    pos_args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = int(pos_args[0]) if pos_args else None
    render_all_instructions_webgpu(
        ri.BOOKS,
        docs_root=ROOT / "docs",
        model_slug="fendt_dieselross",
        project_title="Classic 1950s Fendt Dieselross F24 — LEGO Technic & System Collection",
        project_title_de="Klassischer 1950er Fendt Dieselross F24 — LEGO Technic & System Kollektion",
        render_heroes=(limit is None and not only_det),
        limit_steps=limit,
        only_details=only_det,
    )
