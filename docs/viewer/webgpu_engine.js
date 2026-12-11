/**
 * Pure native WebGPU (navigator.gpu + WGSL) studio LEGO renderer.
 *
 * Features:
 *   - 4x MSAA antialiased PBR Cook-Torrance GGX lighting (ABS Plastic, Matte Rubber, Metallic Silver, Translucent Glass)
 *   - Real-time 2048x2048 Directional Shadow Map with 3x3 PCF soft shadows (self-shadowing + studio floor)
 *   - GPU-Instanced rendering (one GPU draw call per unique LDraw part)
 *   - Toggleable crisp LEGO Studio Edge Lines (Type-2 LDraw segments with depth bias)
 *   - Separate alpha-blended translucent pass for LEGO Trans-* headlights & taillights
 *   - Zero external CDN dependencies — reusable across every model in the repo!
 */

const SHADOW_SIZE = 2048;
const INSTANCE_STRIDE_FLOATS = 24; // mat4 (16) + colorRGBA (4) + edgeRGB_rough_metal (4) -> wait: 28 floats (112B) for clean color + edge + mat!
const INSTANCE_FLOATS = 28; // 16 modelMat + 4 baseColor(rgba) + 4 edgeColor(rgb, roughness) + 4 material(metallic, pad, pad, pad)
const INSTANCE_BYTES = INSTANCE_FLOATS * 4;

function hexToLinearRGB(hex) {
  const n = parseInt((hex || "#888888").replace("#", ""), 16);
  const srgb = [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  return srgb.map((c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)));
}

function mat4Perspective(fovYRad, aspect, near, far) {
  // WebGPU clip Z is [0, 1]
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
  // WebGPU clip Z is [0, 1]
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

function mat4Mul(a, b) {
  const out = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    for (let r = 0; r < 4; r++) {
      out[c * 4 + r] =
        a[0 * 4 + r] * b[c * 4 + 0] +
        a[1 * 4 + r] * b[c * 4 + 1] +
        a[2 * 4 + r] * b[c * 4 + 2] +
        a[3 * 4 + r] * b[c * 4 + 3];
    }
  }
  return out;
}

const WGSL_SHADOW = /* wgsl */ `
struct FrameUniforms {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,
  keyLightDir : vec4<f32>,
  params : vec4<f32>,
  floorParams : vec4<f32>,
};
@group(0) @binding(0) var<uniform> frame : FrameUniforms;

struct VIn {
  @location(0) pos : vec3<f32>,
  @location(2) m0 : vec4<f32>,
  @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>,
  @location(5) m3 : vec4<f32>,
};

@vertex
fn vs_main(v : VIn) -> @builtin(position) vec4<f32> {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let wp = model * vec4<f32>(v.pos, 1.0);
  return frame.lightViewProj * wp;
}
`;

const WGSL_LEGO_PBR = /* wgsl */ `
struct FrameUniforms {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,      // xyz = eye, w = exposure
  keyLightDir : vec4<f32>, // xyz = normalized to-light dir, w = shadowStrength
  params : vec4<f32>,      // x = showShadows, y = xrayAlpha, z = floorY, w = sceneRadius
  floorParams : vec4<f32>, // xyz = center, w = showFloor
};

@group(0) @binding(0) var<uniform> frame : FrameUniforms;
@group(0) @binding(1) var shadowMap : texture_depth_2d;
@group(0) @binding(2) var shadowSampler : sampler_comparison;

struct VIn {
  @location(0) pos : vec3<f32>,
  @location(1) norm : vec3<f32>,
  @location(2) m0 : vec4<f32>,
  @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>,
  @location(5) m3 : vec4<f32>,
  @location(6) baseColor : vec4<f32>,
  @location(7) edgeRough : vec4<f32>, // rgb = edge, w = roughness
  @location(8) matProps : vec4<f32>,  // x = metallic
};

struct VOut {
  @builtin(position) clipPos : vec4<f32>,
  @location(0) worldPos : vec3<f32>,
  @location(1) worldNorm : vec3<f32>,
  @location(2) baseColor : vec4<f32>,
  @location(3) roughMetalSel : vec3<f32>,
  @location(4) shadowCoord : vec3<f32>,
};

@vertex
fn vs_main(v : VIn) -> VOut {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let wp = model * vec4<f32>(v.pos, 1.0);
  // Uniformly scaled rigid/mirrored LDraw submodels -> upper 3x3 normal transform (renormalized safely in FS)
  let nMat = mat3x3<f32>(v.m0.xyz, v.m1.xyz, v.m2.xyz);
  let rawN = nMat * v.norm;
  let wn = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);

  let lp = frame.lightViewProj * wp;
  let lndc = lp.xyz / lp.w;
  let sc = vec3<f32>(lndc.x * 0.5 + 0.5, 0.5 - lndc.y * 0.5, lndc.z);

  var out : VOut;
  out.clipPos = frame.viewProj * wp;
  out.worldPos = wp.xyz;
  out.worldNorm = wn;
  out.baseColor = v.baseColor;
  out.roughMetalSel = vec3<f32>(v.edgeRough.w, v.matProps.x, v.matProps.y);
  out.shadowCoord = sc;
  return out;
}

const PI : f32 = 3.14159265;

fn fresnelSchlick5(cosTheta : f32) -> f32 {
  let om = clamp(1.0 - cosTheta, 0.0, 1.0);
  let om2 = om * om;
  return om2 * om2 * om;
}

fn sampleShadowPCF(sc : vec3<f32>, ndotl : f32) -> f32 {
  if (frame.params.x < 0.5) { return 1.0; }
  let inBounds = sc.x >= 0.0 && sc.x <= 1.0 && sc.y >= 0.0 && sc.y <= 1.0 && sc.z >= 0.0 && sc.z <= 1.0;
  let bias = max(0.0018 * (1.0 - ndotl), 0.00045);
  let texel = 1.0 / 2048.0;
  var acc = 0.0;
  for (var dy = -1; dy <= 1; dy++) {
    for (var dx = -1; dx <= 1; dx++) {
      let uv = clamp(sc.xy + vec2<f32>(f32(dx), f32(dy)) * texel * 1.35, vec2<f32>(0.0), vec2<f32>(1.0));
      acc += textureSampleCompareLevel(shadowMap, shadowSampler, uv, clamp(sc.z - bias, 0.0, 1.0));
    }
  }
  return select(1.0, acc / 9.0, inBounds);
}

fn evalLightGGX(N : vec3<f32>, V : vec3<f32>, L : vec3<f32>, radiance : vec3<f32>, albedo : vec3<f32>, rough : f32, metal : f32) -> vec3<f32> {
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
  let g1v = NdotV / (NdotV * (1.0 - k) + k);
  let g1l = NdotL / (NdotL * (1.0 - k) + k);
  let G = g1v * g1l;

  let F0 = mix(vec3<f32>(0.042), albedo, metal);
  let F = F0 + (vec3<f32>(1.0) - F0) * fresnelSchlick5(HdotV);

  let spec = (D * G * F) / (4.0 * NdotV * NdotL + 0.001);
  let kD = (vec3<f32>(1.0) - F) * (1.0 - metal);
  return (kD * albedo / PI + spec) * radiance * NdotL;
}

fn acesToneMap(x : vec3<f32>) -> vec3<f32> {
  let cx = max(x, vec3<f32>(0.0));
  let a = 2.51; let b = 0.03; let c = 2.43; let d = 0.59; let e = 0.14;
  return clamp((cx * (a * cx + b)) / (cx * (c * cx + d) + e), vec3<f32>(0.0), vec3<f32>(1.0));
}

@fragment
fn fs_main(in : VOut, @builtin(front_facing) isFront : bool) -> @location(0) vec4<f32> {
  let rawN = select(-in.worldNorm, in.worldNorm, isFront);
  let N = select(vec3<f32>(0.0, 1.0, 0.0), normalize(rawN), dot(rawN, rawN) > 1e-10);
  let vVec = frame.camPos.xyz - in.worldPos;
  let V = vVec / max(length(vVec), 1e-5);
  let albedo = in.baseColor.rgb;
  let rough = clamp(in.roughMetalSel.x, 0.05, 0.96);
  let metal = clamp(in.roughMetalSel.y, 0.0, 1.0);
  let selected = in.roughMetalSel.z;

  // 3-point bright Cycles-inspired studio rig
  let Lkey = normalize(frame.keyLightDir.xyz);
  let Lfill = normalize(vec3<f32>(-0.75, 0.45, 0.55));
  let Lrim = normalize(vec3<f32>(0.25, 0.72, -0.82));

  let sh = sampleShadowPCF(in.shadowCoord, max(dot(N, Lkey), 0.0));
  let keyShadow = mix(1.0, sh, frame.keyLightDir.w);

  var color = vec3<f32>(0.0);
  color += evalLightGGX(N, V, Lkey,  vec3<f32>(2.45, 2.42, 2.34), albedo, rough, metal) * keyShadow;
  color += evalLightGGX(N, V, Lfill, vec3<f32>(0.82, 0.88, 0.98), albedo, rough, metal);
  color += evalLightGGX(N, V, Lrim,  vec3<f32>(0.68, 0.72, 0.78), albedo, rough, metal);

  // Soft studio cyclorama hemisphere IBL + subtle specular reflection cue
  let hemi = N.y * 0.5 + 0.5;
  let envDiff = mix(vec3<f32>(0.38, 0.39, 0.41), vec3<f32>(0.68, 0.70, 0.74), hemi);
  let R = reflect(-V, N);
  let envSpecCol = mix(vec3<f32>(0.36, 0.38, 0.40), vec3<f32>(0.90, 0.93, 0.96), smoothstep(-0.15, 0.55, R.y));
  let F0 = mix(vec3<f32>(0.042), albedo, metal);
  let fres = F0 + (vec3<f32>(1.0) - F0) * fresnelSchlick5(clamp(dot(N, V), 0.0, 1.0));
  color += albedo * (1.0 - metal) * envDiff * mix(0.76, 1.0, keyShadow);
  color += envSpecCol * fres * (1.0 - rough * 0.72) * 0.46;

  if (selected > 0.5) {
    let omSel = clamp(1.0 - max(dot(N, V), 0.0), 0.0, 1.0);
    let selRim = omSel * omSel;
    let selGlow = vec3<f32>(2.6, 1.95, 0.18);
    color = mix(color, selGlow, 0.24 + 0.54 * selRim) + selGlow * 0.12;
  }

  let exposed = acesToneMap(color * frame.camPos.w);
  let srgb = pow(max(exposed, vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2));
  let alpha = select(in.baseColor.a * frame.params.y, 1.0, in.baseColor.a >= 0.99 && frame.params.y >= 0.99);
  return vec4<f32>(srgb, alpha);
}
`;

const WGSL_EDGE = /* wgsl */ `
struct FrameUniforms {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,
  keyLightDir : vec4<f32>,
  params : vec4<f32>,
  floorParams : vec4<f32>,
};
@group(0) @binding(0) var<uniform> frame : FrameUniforms;

struct VIn {
  @location(0) pos : vec3<f32>,
  @location(2) m0 : vec4<f32>,
  @location(3) m1 : vec4<f32>,
  @location(4) m2 : vec4<f32>,
  @location(5) m3 : vec4<f32>,
  @location(7) edgeRough : vec4<f32>,
};
struct VOut {
  @builtin(position) clipPos : vec4<f32>,
  @location(0) col : vec3<f32>,
};

@vertex
fn vs_main(v : VIn) -> VOut {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let wp = model * vec4<f32>(v.pos, 1.0);
  // Nudge edge by 0.0012 world units (~0.3 LDU = 0.12 mm) toward camera: eliminates z-fighting
  // without ever pulling back-face or interior brick edges through opaque surfaces!
  let vVec = frame.camPos.xyz - wp.xyz;
  let toCam = vVec / max(length(vVec), 1e-5);
  let cp = frame.viewProj * vec4<f32>(wp.xyz + toCam * 0.0012, 1.0);
  var out : VOut;
  out.clipPos = cp;
  out.col = v.edgeRough.rgb;
  return out;
}

@fragment
fn fs_main(in : VOut) -> @location(0) vec4<f32> {
  return vec4<f32>(pow(max(in.col, vec3<f32>(0.0)), vec3<f32>(1.0 / 2.2)), 0.34);
}
`;

const WGSL_FLOOR = /* wgsl */ `
struct FrameUniforms {
  viewProj : mat4x4<f32>,
  lightViewProj : mat4x4<f32>,
  camPos : vec4<f32>,
  keyLightDir : vec4<f32>,
  params : vec4<f32>,      // x = showShadows, z = floorY, w = sceneRadius
  floorParams : vec4<f32>, // xyz = center, w = showFloor
};
@group(0) @binding(0) var<uniform> frame : FrameUniforms;
@group(0) @binding(1) var shadowMap : texture_depth_2d;
@group(0) @binding(2) var shadowSampler : sampler_comparison;

struct VOut {
  @builtin(position) clipPos : vec4<f32>,
  @location(0) worldPos : vec3<f32>,
  @location(1) shadowCoord : vec3<f32>,
};

@vertex
fn vs_main(@location(0) quadPos : vec2<f32>) -> VOut {
  let ext = max(frame.params.w * 7.5, 4.0);
  let p = quadPos * ext;
  let wp = vec4<f32>(frame.floorParams.x + p.x, frame.params.z - 0.001, frame.floorParams.z + p.y, 1.0);
  let lp = frame.lightViewProj * wp;
  let lndc = lp.xyz / lp.w;
  var out : VOut;
  out.clipPos = frame.viewProj * wp;
  out.worldPos = wp.xyz;
  out.shadowCoord = vec3<f32>(lndc.x * 0.5 + 0.5, 0.5 - lndc.y * 0.5, lndc.z);
  return out;
}

@fragment
fn fs_main(in : VOut) -> @location(0) vec4<f32> {
  let d = length(in.worldPos.xz - frame.floorParams.xz) / max(frame.params.w * 3.8, 1.0);
  let fade = (1.0 - smoothstep(0.65, 1.85, d)) * step(0.5, frame.floorParams.w);

  var sh = 1.0;
  if (frame.params.x > 0.5) {
    let sc = in.shadowCoord;
    let inB = sc.x >= 0.0 && sc.x <= 1.0 && sc.y >= 0.0 && sc.y <= 1.0 && sc.z >= 0.0 && sc.z <= 1.0;
    let texel = 1.0 / 2048.0;
    var acc = 0.0;
    for (var dy = -1; dy <= 1; dy++) {
      for (var dx = -1; dx <= 1; dx++) {
        let uv = clamp(sc.xy + vec2<f32>(f32(dx), f32(dy)) * texel * 1.8, vec2<f32>(0.0), vec2<f32>(1.0));
        acc += textureSampleCompareLevel(shadowMap, shadowSampler, uv, clamp(sc.z - 0.0012, 0.0, 1.0));
      }
    }
    sh = select(1.0, acc / 9.0, inB);
  }

  // Subtle studio radial floor + soft cast shadow (no discard; alpha=0 outside radius is a clean blend no-op)
  let baseFloor = mix(vec3<f32>(0.855, 0.870, 0.865), vec3<f32>(0.915, 0.925, 0.922), clamp(1.0 - d * 0.5, 0.0, 1.0));
  let shadowed = baseFloor * mix(0.64, 1.0, sh);
  return vec4<f32>(shadowed, fade);
}
`;

export class WebGPULegoEngine {
  constructor(canvas) {
    this.canvas = canvas;
    this.device = null;
    this.context = null;
    this.format = null;
    this.adapterInfo = "WebGPU";
    this.gpuParts = new Map(); // partId -> { vbuf, ibuf, ebuf, indexCount, indexFormat, edgeVerts }
    this.batches = { opaque: [], trans: [] };
    this.stats = { pieces: 0, triangles: 0, drawCalls: 0 };
    this.msaaTex = null;
    this.depthTex = null;
    this.width = 0;
    this.height = 0;

    // Render options
    this.options = {
      shadows: true,
      edges: true,
      floor: true,
      xray: false,
      exposure: 1.08,
    };
  }

  async init() {
    if (!navigator.gpu) {
      throw new Error("WebGPU is not enabled in this browser (navigator.gpu is unavailable).");
    }
    let adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
    if (!adapter) {
      adapter = await navigator.gpu.requestAdapter({ forceFallbackAdapter: true });
    }
    if (!adapter) {
      throw new Error("No compatible WebGPU GPU adapter found.");
    }
    const info = adapter.info || {};
    this.adapterInfo = [info.vendor, info.architecture, info.description].filter(Boolean).join(" · ") || "WebGPU Hardware";

    this.device = await adapter.requestDevice();
    this.device.addEventListener("uncapturederror", (ev) => {
      console.error("[WebGPU uncapturederror]", ev.error?.message || ev.error);
    });
    this.context = this.canvas.getContext("webgpu");
    this.format = navigator.gpu.getPreferredCanvasFormat();
    this.context.configure({
      device: this.device,
      format: this.format,
      alphaMode: "opaque",
    });

    // Uniform buffer: 2 mat4 (128B) + 4 vec4 (64B) = 192 bytes (aligned 256B)
    this.uniformBuf = this.device.createBuffer({
      size: 256,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    });

    // Dedicated unit-quad vertex buffer for the Studio Floor (avoids 0-vertex-buffer pipeline transitions)
    const floorQuad = new Float32Array([
      -1, -1,  1, -1,  1,  1,
      -1, -1,  1,  1, -1,  1,
    ]);
    this.floorVBuf = this.device.createBuffer({
      size: floorQuad.byteLength,
      usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
    });
    this.device.queue.writeBuffer(this.floorVBuf, 0, floorQuad);

    this.shadowTex = this.device.createTexture({
      size: [SHADOW_SIZE, SHADOW_SIZE],
      format: "depth32float",
      usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING,
    });
    this.shadowView = this.shadowTex.createView();
    this.shadowSampler = this.device.createSampler({ compare: "less", magFilter: "linear", minFilter: "linear" });

    this._createPipelines();
    this.resize();
  }

  _createPipelines() {
    const dev = this.device;

    const frameBGL = dev.createBindGroupLayout({
      entries: [
        { binding: 0, visibility: GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT, buffer: { type: "uniform" } },
        { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: "depth" } },
        { binding: 2, visibility: GPUShaderStage.FRAGMENT, sampler: { type: "comparison" } },
      ],
    });
    const shadowBGL = dev.createBindGroupLayout({
      entries: [
        { binding: 0, visibility: GPUShaderStage.VERTEX, buffer: { type: "uniform" } },
      ],
    });

    this.frameBG = dev.createBindGroup({
      layout: frameBGL,
      entries: [
        { binding: 0, resource: { buffer: this.uniformBuf } },
        { binding: 1, resource: this.shadowView },
        { binding: 2, resource: this.shadowSampler },
      ],
    });
    this.shadowBG = dev.createBindGroup({
      layout: shadowBGL,
      entries: [{ binding: 0, resource: { buffer: this.uniformBuf } }],
    });

    const instanceBufferLayout = {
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
    const triVertLayout = {
      arrayStride: 24,
      stepMode: "vertex",
      attributes: [
        { shaderLocation: 0, offset: 0, format: "float32x3" },
        { shaderLocation: 1, offset: 12, format: "float32x3" },
      ],
    };
    const edgeVertLayout = {
      arrayStride: 12,
      stepMode: "vertex",
      attributes: [{ shaderLocation: 0, offset: 0, format: "float32x3" }],
    };
    const floorVertLayout = {
      arrayStride: 8,
      stepMode: "vertex",
      attributes: [{ shaderLocation: 0, offset: 0, format: "float32x2" }],
    };
    const alphaBlendKeepDstAlpha = {
      color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha", operation: "add" },
      alpha: { srcFactor: "zero", dstFactor: "one", operation: "add" },
    };

    // 1. Shadow depth pipeline
    this.shadowPipeline = dev.createRenderPipeline({
      layout: dev.createPipelineLayout({ bindGroupLayouts: [shadowBGL] }),
      vertex: {
        module: dev.createShaderModule({ code: WGSL_SHADOW }),
        entryPoint: "vs_main",
        buffers: [
          { arrayStride: 24, stepMode: "vertex", attributes: [{ shaderLocation: 0, offset: 0, format: "float32x3" }] },
          {
            arrayStride: INSTANCE_BYTES,
            stepMode: "instance",
            attributes: [
              { shaderLocation: 2, offset: 0, format: "float32x4" },
              { shaderLocation: 3, offset: 16, format: "float32x4" },
              { shaderLocation: 4, offset: 32, format: "float32x4" },
              { shaderLocation: 5, offset: 48, format: "float32x4" },
            ],
          },
        ],
      },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth32float", depthWriteEnabled: true, depthCompare: "less" },
    });

    // 2. Opaque PBR LEGO pipeline (4x MSAA)
    const pbrMod = dev.createShaderModule({ code: WGSL_LEGO_PBR });
    const mainLayout = dev.createPipelineLayout({ bindGroupLayouts: [frameBGL] });
    this.opaquePipeline = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [triVertLayout, instanceBufferLayout] },
      fragment: { module: pbrMod, entryPoint: "fs_main", targets: [{ format: this.format }] },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: true, depthCompare: "less" },
      multisample: { count: 4 },
    });

    // 3. Translucent / X-Ray LEGO pipeline (4x MSAA, alpha blend)
    this.transPipeline = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: { module: pbrMod, entryPoint: "vs_main", buffers: [triVertLayout, instanceBufferLayout] },
      fragment: {
        module: pbrMod,
        entryPoint: "fs_main",
        targets: [{ format: this.format, blend: alphaBlendKeepDstAlpha }],
      },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less" },
      multisample: { count: 4 },
    });

    // 4. Crisp LEGO edge-line pipeline
    const edgeMod = dev.createShaderModule({ code: WGSL_EDGE });
    this.edgePipeline = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: {
        module: edgeMod,
        entryPoint: "vs_main",
        buffers: [
          edgeVertLayout,
          {
            arrayStride: INSTANCE_BYTES,
            stepMode: "instance",
            attributes: [
              { shaderLocation: 2, offset: 0, format: "float32x4" },
              { shaderLocation: 3, offset: 16, format: "float32x4" },
              { shaderLocation: 4, offset: 32, format: "float32x4" },
              { shaderLocation: 5, offset: 48, format: "float32x4" },
              { shaderLocation: 7, offset: 80, format: "float32x4" },
            ],
          },
        ],
      },
      fragment: {
        module: edgeMod,
        entryPoint: "fs_main",
        targets: [{ format: this.format, blend: alphaBlendKeepDstAlpha }],
      },
      primitive: { topology: "line-list" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less-equal" },
      multisample: { count: 4 },
    });

    // 5. Studio floor cyclorama pipeline (drawn AFTER opaque geometry with depthWriteEnabled: false)
    const floorMod = dev.createShaderModule({ code: WGSL_FLOOR });
    this.floorPipeline = dev.createRenderPipeline({
      layout: mainLayout,
      vertex: { module: floorMod, entryPoint: "vs_main", buffers: [floorVertLayout] },
      fragment: {
        module: floorMod,
        entryPoint: "fs_main",
        targets: [{ format: this.format, blend: alphaBlendKeepDstAlpha }],
      },
      primitive: { topology: "triangle-list", cullMode: "none" },
      depthStencil: { format: "depth24plus", depthWriteEnabled: false, depthCompare: "less" },
      multisample: { count: 4 },
    });
  }

  resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.floor(this.canvas.clientWidth * dpr));
    const h = Math.max(1, Math.floor(this.canvas.clientHeight * dpr));
    if (w === this.width && h === this.height && this.msaaTex) return;
    this.width = w;
    this.height = h;
    this.canvas.width = w;
    this.canvas.height = h;

    if (this.msaaTex) this.msaaTex.destroy();
    if (this.depthTex) this.depthTex.destroy();

    this.msaaTex = this.device.createTexture({
      size: [w, h],
      sampleCount: 4,
      format: this.format,
      usage: GPUTextureUsage.RENDER_ATTACHMENT,
    });
    this.depthTex = this.device.createTexture({
      size: [w, h],
      sampleCount: 4,
      format: "depth24plus",
      usage: GPUTextureUsage.RENDER_ATTACHMENT,
    });
  }

  uploadPartMesh(partId, decoded) {
    if (this.gpuParts.has(partId)) return;
    const dev = this.device;

    const vbuf = dev.createBuffer({
      size: Math.max(24, decoded.vertices.byteLength),
      usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
    });
    if (decoded.vertices.byteLength) dev.queue.writeBuffer(vbuf, 0, decoded.vertices);

    const idxByteLen = (decoded.indices.byteLength + 3) & ~3;
    const ibuf = dev.createBuffer({
      size: Math.max(4, idxByteLen),
      usage: GPUBufferUsage.INDEX | GPUBufferUsage.COPY_DST,
    });
    if (decoded.indices.byteLength) {
      const padded = new Uint8Array(idxByteLen);
      padded.set(new Uint8Array(decoded.indices.buffer, decoded.indices.byteOffset, decoded.indices.byteLength));
      dev.queue.writeBuffer(ibuf, 0, padded);
    }

    let ebuf = null;
    if (decoded.edges.byteLength > 0) {
      ebuf = dev.createBuffer({
        size: decoded.edges.byteLength,
        usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
      });
      dev.queue.writeBuffer(ebuf, 0, decoded.edges);
    }

    this.gpuParts.set(partId, {
      vbuf,
      ibuf,
      ebuf,
      indexCount: decoded.indexCount,
      indexFormat: decoded.indexFormat,
      edgeVerts: decoded.edgeCount * 2,
    });
  }

  /**
   * Build/update GPU instance buffers for all visible leaf parts (grouped by unique partId).
   */
  updateInstances(leafParts, visibleCount, colorsMap, selectedIndices = null) {
    const opaqueGroups = new Map();
    const transGroups = new Map();

    const limit = Math.min(visibleCount, leafParts.length);
    for (let i = 0; i < limit; i++) {
      const p = leafParts[i];
      if (!this.gpuParts.has(p.partId)) continue;
      const cinfo = colorsMap[String(p.colorId)] || colorsMap["7"] || {
        hex: "#9BA19D", edge: "#333333", alpha: 1.0, roughness: 0.18, metallic: 0.02,
      };
      const targetMap = cinfo.alpha < 0.99 ? transGroups : opaqueGroups;
      let arr = targetMap.get(p.partId);
      if (!arr) { arr = []; targetMap.set(p.partId, arr); }
      arr.push({ part: p, cinfo });
    }

    const rebuildList = (groupsMap, oldList) => {
      const oldByPart = new Map(oldList.map((b) => [b.partId, b]));
      const nextList = [];
      for (const [partId, items] of groupsMap.entries()) {
        const gpuPart = this.gpuParts.get(partId);
        const needBytes = items.length * INSTANCE_BYTES;
        let rec = oldByPart.get(partId);
        if (!rec || rec.capacity < needBytes) {
          if (rec) rec.buf.destroy();
          const cap = Math.max(needBytes, 256);
          rec = {
            partId,
            gpuPart,
            buf: this.device.createBuffer({
              size: cap,
              usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
            }),
            capacity: cap,
            count: 0,
            cpu: new Float32Array(cap / 4),
          };
        }
        rec.count = items.length;
        const cpu = rec.cpu;
        for (let k = 0; k < items.length; k++) {
          const { part, cinfo } = items[k];
          const isSel = selectedIndices ? selectedIndices.has(part.index) : false;
          const base = k * INSTANCE_FLOATS;
          cpu.set(part.worldMat, base);
          const rgb = hexToLinearRGB(cinfo.hex);
          cpu[base + 16] = rgb[0];
          cpu[base + 17] = rgb[1];
          cpu[base + 18] = rgb[2];
          cpu[base + 19] = cinfo.alpha ?? 1.0;

          const ergb = hexToLinearRGB(isSel ? "#FFE44D" : (cinfo.edge || "#282828"));
          cpu[base + 20] = ergb[0];
          cpu[base + 21] = ergb[1];
          cpu[base + 22] = ergb[2];
          cpu[base + 23] = cinfo.roughness ?? 0.18;

          cpu[base + 24] = cinfo.metallic ?? 0.02;
          cpu[base + 25] = isSel ? 1.0 : 0.0;
          cpu[base + 26] = 0;
          cpu[base + 27] = 0;
        }
        this.device.queue.writeBuffer(rec.buf, 0, cpu.buffer, 0, needBytes);
        nextList.push(rec);
        oldByPart.delete(partId);
      }
      for (const unused of oldByPart.values()) unused.buf.destroy();
      return nextList;
    };

    this.batches.opaque = rebuildList(opaqueGroups, this.batches.opaque);
    this.batches.trans = rebuildList(transGroups, this.batches.trans);

    let tris = 0, calls = 0;
    for (const b of [...this.batches.opaque, ...this.batches.trans]) {
      tris += (b.gpuPart.indexCount / 3) * b.count;
      calls += 1;
    }
    this.stats = { pieces: limit, triangles: Math.round(tris), drawCalls: calls };
  }

  render(camera, bounds) {
    this.resize();
    const aspect = this.width / Math.max(1, this.height);
    const camDist = Math.hypot(
      camera.eye[0] - camera.target[0],
      camera.eye[1] - camera.target[1],
      camera.eye[2] - camera.target[2]
    );
    const near = Math.max(0.03, Math.min(Math.max(0.12, bounds.radius * 0.08), camDist * 0.16));
    const proj = mat4Perspective((40 * Math.PI) / 180, aspect, near, Math.max(40, bounds.radius * 35));
    const view = mat4LookAt(camera.eye, camera.target, [0, 1, 0]);
    const viewProj = mat4Mul(proj, view);

    // Directional studio key light orbiting gently relative to scene bounds
    const keyDir = [0.58, 0.92, 0.62];
    const klen = Math.hypot(...keyDir);
    const lx = keyDir[0] / klen, ly = keyDir[1] / klen, lz = keyDir[2] / klen;
    const r = Math.max(bounds.radius * 1.45, 0.5);
    const lightEye = [
      bounds.center[0] + lx * r * 3.0,
      bounds.center[1] + ly * r * 3.0,
      bounds.center[2] + lz * r * 3.0,
    ];
    const lightView = mat4LookAt(lightEye, bounds.center, [0, 1, 0]);
    const lightProj = mat4Ortho(-r, r, -r, r, 0.05, r * 7.0);
    const lightViewProj = mat4Mul(lightProj, lightView);

    const u = new Float32Array(48);
    u.set(viewProj, 0);
    u.set(lightViewProj, 16);
    u.set([camera.eye[0], camera.eye[1], camera.eye[2], this.options.exposure], 32);
    u.set([lx, ly, lz, 0.58], 36);
    u.set([
      this.options.shadows ? 1.0 : 0.0,
      this.options.xray ? 0.38 : 1.0,
      bounds.min[1],
      bounds.radius,
    ], 40);
    u.set([bounds.center[0], bounds.center[1], bounds.center[2], this.options.floor ? 1.0 : 0.0], 44);
    this.device.queue.writeBuffer(this.uniformBuf, 0, u);

    const enc = this.device.createCommandEncoder();

    // Pass 1: Shadow Map
    if (this.options.shadows) {
      const sp = enc.beginRenderPass({
        colorAttachments: [],
        depthStencilAttachment: {
          view: this.shadowView,
          depthClearValue: 1.0,
          depthLoadOp: "clear",
          depthStoreOp: "store",
        },
      });
      sp.setPipeline(this.shadowPipeline);
      sp.setBindGroup(0, this.shadowBG);
      for (const b of this.batches.opaque) {
        if (!b.count || !b.gpuPart.indexCount) continue;
        sp.setVertexBuffer(0, b.gpuPart.vbuf);
        sp.setVertexBuffer(1, b.buf);
        sp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
        sp.drawIndexed(b.gpuPart.indexCount, b.count);
      }
      sp.end();
    }

    // Pass 2: Main 4x MSAA Studio Render Pass
    const swapView = this.context.getCurrentTexture().createView();
    const rp = enc.beginRenderPass({
      colorAttachments: [
        {
          view: this.msaaTex.createView(),
          resolveTarget: swapView,
          clearValue: { r: 0.875, g: 0.892, b: 0.888, a: 1.0 },
          loadOp: "clear",
          storeOp: "discard",
        },
      ],
      depthStencilAttachment: {
        view: this.depthTex.createView(),
        depthClearValue: 1.0,
        depthLoadOp: "clear",
        depthStoreOp: "discard",
      },
    });

    const drawFloor = () => {
      if (!this.options.floor || camera.eye[1] < bounds.min[1] - 0.01) return;
      rp.setPipeline(this.floorPipeline);
      rp.setBindGroup(0, this.frameBG);
      rp.setVertexBuffer(0, this.floorVBuf);
      rp.draw(6);
    };

    // In X-Ray mode all main bricks are translucent, so draw the floor first underneath them;
    // in normal opaque mode draw opaque bricks + edges FIRST so the floor is hardware depth-rejected
    // behind every brick pixel and cannot alter opaque pipeline state.
    if (this.options.xray) {
      drawFloor();
    }

    // 2a. Opaque LEGO bricks/beams/rubber tires (or translucent if X-Ray enabled)
    rp.setPipeline(this.options.xray ? this.transPipeline : this.opaquePipeline);
    rp.setBindGroup(0, this.frameBG);
    for (const b of this.batches.opaque) {
      if (!b.count || !b.gpuPart.indexCount) continue;
      rp.setVertexBuffer(0, b.gpuPart.vbuf);
      rp.setVertexBuffer(1, b.buf);
      rp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
      rp.drawIndexed(b.gpuPart.indexCount, b.count);
    }

    // 2b. Crisp LEGO Edge Lines
    if (this.options.edges) {
      rp.setPipeline(this.edgePipeline);
      rp.setBindGroup(0, this.frameBG);
      for (const b of this.batches.opaque) {
        if (!b.count || !b.gpuPart.ebuf || !b.gpuPart.edgeVerts) continue;
        rp.setVertexBuffer(0, b.gpuPart.ebuf);
        rp.setVertexBuffer(1, b.buf);
        rp.draw(b.gpuPart.edgeVerts, b.count);
      }
    }

    // 2c. Studio floor receiving real-time PCF shadows (depth-tested behind opaque bricks, before translucent bricks)
    if (!this.options.xray) {
      drawFloor();
    }

    // 2d. Translucent LEGO elements (Trans-Clear headlights, Trans-Orange/Red taillights)
    if (this.batches.trans.length > 0) {
      rp.setPipeline(this.transPipeline);
      rp.setBindGroup(0, this.frameBG);
      for (const b of this.batches.trans) {
        if (!b.count || !b.gpuPart.indexCount) continue;
        rp.setVertexBuffer(0, b.gpuPart.vbuf);
        rp.setVertexBuffer(1, b.buf);
        rp.setIndexBuffer(b.gpuPart.ibuf, b.gpuPart.indexFormat);
        rp.drawIndexed(b.gpuPart.indexCount, b.count);
      }
    }

    rp.end();
    this.device.queue.submit([enc.finish()]);
  }
}
