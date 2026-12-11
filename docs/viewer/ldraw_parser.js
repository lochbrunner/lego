/**
 * Pure ES-module LDraw (.mpd / .ldr) parser, LMSH v1 binary mesh decoder,
 * and declarative kinematic rig evaluator (CSP-safe, zero eval, reusable for any model).
 */

export const LDRAW_SCALE = 0.004; // 1 LDU = 0.004 world units (1 stud = 0.08, ~1.8 units long)

export function mat4Identity() {
  const m = new Float32Array(16);
  m[0] = m[5] = m[10] = m[15] = 1;
  return m;
}

/** Column-major 4x4 matrix multiplication: out = a * b */
export function mat4Mul(a, b, out = new Float32Array(16)) {
  const a00 = a[0], a01 = a[1], a02 = a[2], a03 = a[3];
  const a10 = a[4], a11 = a[5], a12 = a[6], a13 = a[7];
  const a20 = a[8], a21 = a[9], a22 = a[10], a23 = a[11];
  const a30 = a[12], a31 = a[13], a32 = a[14], a33 = a[15];

  for (let i = 0; i < 4; i++) {
    const b0 = b[i * 4], b1 = b[i * 4 + 1], b2 = b[i * 4 + 2], b3 = b[i * 4 + 3];
    out[i * 4]     = a00 * b0 + a10 * b1 + a20 * b2 + a30 * b3;
    out[i * 4 + 1] = a01 * b0 + a11 * b1 + a21 * b2 + a31 * b3;
    out[i * 4 + 2] = a02 * b0 + a12 * b1 + a22 * b2 + a32 * b3;
    out[i * 4 + 3] = a03 * b0 + a13 * b1 + a23 * b2 + a33 * b3;
  }
  return out;
}

/** Convert LDraw row-major (x,y,z, a..i) into column-major 4x4 Float32Array. */
export function ldrawToMat4(x, y, z, a, b, c, d, e, f, g, h, ii) {
  return new Float32Array([
    a, d, g, 0,
    b, e, h, 0,
    c, f, ii, 0,
    x, y, z, 1,
  ]);
}

export function mat4RotX(deg) {
  const r = (deg * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]);
}

export function mat4RotY(deg) {
  const r = (deg * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
}

export function mat4RotZ(deg) {
  const r = (deg * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
}

export function mat4Translate(x, y, z) {
  return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
}

/**
 * Right-handed LDraw -> World basis matrix:
 * LDraw (+X right, -Y up, -Z front) -> World (+X right, +Y up, +Z front), det = +s^3 > 0!
 */
export function ldrawToWorldMatrix(scale = LDRAW_SCALE) {
  return new Float32Array([
    scale, 0, 0, 0,
    0, -scale, 0, 0,
    0, 0, -scale, 0,
    0, 0, 0, 1,
  ]);
}

/**
 * Parse an LDraw .mpd or .ldr text file into a scene tree preserving submodel hierarchy and step order.
 */
export function parseLDrawMPD(text) {
  const subfiles = new Map();
  let currentName = null;
  let rootName = null;

  for (const rawLine of text.split(/\r?\n/)) {
    const s = rawLine.trim();
    if (!s) continue;
    const upper = s.toUpperCase();
    if (upper.startsWith("0 FILE ")) {
      currentName = s.slice(7).trim().toLowerCase();
      if (!rootName) rootName = currentName;
      if (!subfiles.has(currentName)) subfiles.set(currentName, []);
      continue;
    }
    if (!currentName) {
      currentName = "__main__.ldr";
      rootName = currentName;
      subfiles.set(currentName, []);
    }
    subfiles.get(currentName).push(s);
  }

  if (!rootName || !subfiles.has(rootName)) {
    throw new Error("Empty or invalid LDraw .mpd/.ldr file.");
  }

  const submodelNodes = [];
  const leafParts = [];
  const uniqueParts = new Set();
  let stepIndex = 0;

  function buildNode(fileKey, parentNode, localMat, inheritedColor, depth) {
    if (depth > 20) return;
    const lines = subfiles.get(fileKey) || [];
    const stem = fileKey.replace(/\.ldr$/i, "").replace(/\.mpd$/i, "");
    const node = {
      name: stem,
      fileKey,
      parent: parentNode,
      baseLocalMat: localMat,
      worldMat: mat4Identity(),
      explodeDir: [0, 0, 0],
      parts: [],
      children: [],
    };
    submodelNodes.push(node);
    if (parentNode) parentNode.children.push(node);

    let pendingComment = "";
    for (const line of lines) {
      if (line.startsWith("0 //")) {
        pendingComment = line.slice(4).trim();
        continue;
      }
      const toks = line.split(/\s+/);
      if (toks[0] === "0" && toks[1] && toks[1].toUpperCase() === "STEP") {
        stepIndex++;
        pendingComment = "";
        continue;
      }
      if (toks[0] !== "1" || toks.length < 15) continue;

      const c = parseInt(toks[1], 10);
      const effColor = c === 16 || Number.isNaN(c) ? inheritedColor : c;
      const x = parseFloat(toks[2]), y = parseFloat(toks[3]), z = parseFloat(toks[4]);
      const a = parseFloat(toks[5]), b = parseFloat(toks[6]), cc = parseFloat(toks[7]);
      const d = parseFloat(toks[8]), e = parseFloat(toks[9]), f = parseFloat(toks[10]);
      const g = parseFloat(toks[11]), h = parseFloat(toks[12]), ii = parseFloat(toks[13]);
      const refRaw = toks.slice(14).join(" ").trim();
      const refLower = refRaw.toLowerCase().replace(/\\/g, "/");
      const m = ldrawToMat4(x, y, z, a, b, cc, d, e, f, g, h, ii);
      const cmt = pendingComment;
      pendingComment = "";

      if (subfiles.has(refLower)) {
        buildNode(refLower, node, m, effColor, depth + 1);
      } else {
        const partId = refLower.replace(/\.dat$/i, "").split("/").pop();
        uniqueParts.add(partId);
        const rec = {
          index: leafParts.length,
          step: stepIndex,
          partId,
          colorId: effColor,
          comment: cmt,
          node,
          localMat: m,
          worldMat: mat4Identity(),
        };
        node.parts.push(rec);
        leafParts.push(rec);
      }
    }
    return node;
  }

  const rootNode = buildNode(rootName, null, mat4Identity(), 7, 0);
  const nodeByName = new Map();
  for (const n of submodelNodes) {
    if (!nodeByName.has(n.name)) nodeByName.set(n.name, []);
    nodeByName.get(n.name).push(n);
  }

  return {
    rootName,
    rootNode,
    submodelNodes,
    nodeByName,
    leafParts,
    uniqueParts: Array.from(uniqueParts).sort(),
    stepCount: stepIndex + 1,
  };
}

/**
 * Evaluate a declarative rig channel term (CSP-safe, no eval):
 * Supports linear scale, sin/cos/one_minus_cos of degrees, constant offset,
 * and optional conditional gate predicates (e.g. clutch engaged AND mower lowered).
 */
function _evalMowerClosedLoop(sliderValues) {
  const drive = sliderValues.drive_deg ?? 0;
  const clutch = sliderValues.mower_clutch ?? 1;
  const fold = sliderValues.mower_fold_deg ?? 0;
  const engaged = clutch >= 0.5 && fold <= 10.0;
  const tDeg = engaged ? drive * 1.4 : Math.max(0, Math.min(90, ((fold - 10) / 55) * 90));
  const t = (tDeg * Math.PI) / 180;
  const Cx = 20 * Math.cos(t);
  const Cy = -94 + 20 * Math.sin(t);
  const a = (-fold * Math.PI) / 180;
  const ca = Math.cos(a), sa = Math.sin(a);
  const Hx = 80, Hy = -34, L = 120;
  const px = Hx + 16 * sa - Cx;
  const py = Hy - 16 * ca - Cy;
  const b = 2 * (px * ca + py * sa);
  const c = px * px + py * py - L * L;
  const s = (-b + Math.sqrt(Math.max(1e-6, b * b - 4 * c))) * 0.5;
  const kx = Hx + 16 * sa + s * ca;
  const ky = Hy - 16 * ca + s * sa;
  const pitDeg = (Math.atan2(ky - Cy, kx - Cx) * 180) / Math.PI;
  const s0 = Math.sqrt(120 * 120 - 44 * 44) - 60; // 51.646652...
  const a0 = (Math.asin(44 / 120) * 180) / Math.PI; // 21.510537...
  return { tDeg, tx: Cx - 20, ty: Cy - -94, pitDeg: pitDeg - a0, knifeDx: s - s0 };
}

function _evalHitch4Bar(hitchDeg) {
  const h = (hitchDeg * Math.PI) / 180;
  const By = -114 - 120 * Math.sin(h);
  const Bz = 80 + 120 * Math.cos(h);
  const Dy = -174, Dz = 120;
  const vy = By - Dy, vz = Bz - Dz;
  const d = Math.hypot(vy, vz);
  const a = (80 * 80 - 60 * 60 + d * d) / (2 * d);
  const b = Math.sqrt(Math.max(0, 80 * 80 - a * a));
  const uy = vy / d, uz = vz / d;
  const c1y = Dy + a * uy - b * uz, c1z = Dz + a * uz + b * uy;
  const c2y = Dy + a * uy + b * uz, c2z = Dz + a * uz - b * uy;
  const Cy = c1y < c2y ? c1y : c2y;
  const Cz = c1y < c2y ? c1z : c2z;
  const topAlpha = (Math.atan2(-(Cy - Dy), Cz - Dz) * 180) / Math.PI;
  const implPhi = (Math.atan2(-(Cz - Bz), -(Cy - By)) * 180) / Math.PI;
  return { topAlpha, implPhi };
}

function _evalPtoCardanPitch(hitchDeg, zFront = 112, zRear = 220) {
  const h = (hitchDeg * Math.PI) / 180;
  const By = -114 - 120 * Math.sin(h);
  const Bz = 80 + 120 * Math.cos(h);
  const { implPhi } = _evalHitch4Bar(hitchDeg);
  const phi = (implPhi * Math.PI) / 180;
  const ry = -134 - -114;
  const rz = zRear - 200;
  const cp = Math.cos(phi), sp = Math.sin(phi);
  const Py = By + ry * cp - rz * sp;
  const Pz = Bz + ry * sp + rz * cp;
  return (Math.atan2(-(Py - -134), Pz - zFront) * 180) / Math.PI;
}

function evalTerm(term, sliderValues) {
  if (Array.isArray(term.gate) && term.gate.length > 0) {
    let active = true;
    for (const g of term.gate) {
      const gv = sliderValues[g.slider] ?? 0;
      if (g.min !== undefined && gv < g.min) active = false;
      if (g.max !== undefined && gv > g.max) active = false;
    }
    if (term.invertGate) active = !active;
    if (!active) return 0;
  }
  if (term.op === "const") {
    return (term.amp ?? 1) + (term.offset ?? 0);
  }
  const v = sliderValues[term.slider] ?? 0;
  const rad = ((v * (term.freq ?? 1) + (term.phase ?? 0)) * Math.PI) / 180;
  switch (term.op || "scale") {
    case "scale":
      return v * (term.k ?? 1) + (term.offset ?? 0);
    case "sin":
      return Math.sin(rad) * (term.amp ?? 1) + (term.offset ?? 0);
    case "cos":
      return Math.cos(rad) * (term.amp ?? 1) + (term.offset ?? 0);
    case "one_minus_cos":
      return (1 - Math.cos(rad)) * (term.amp ?? 1) + (term.offset ?? 0);
    case "conrod_deg": {
      const r = term.r ?? 10, L = term.L ?? 40;
      const px = -r * Math.cos(rad);
      return (Math.asin(Math.max(-0.9999, Math.min(0.9999, -px / L))) * 180) / Math.PI + (term.offset ?? 0);
    }
    case "piston_dy": {
      const r = term.r ?? 10, L = term.L ?? 40;
      const px = -r * Math.cos(rad);
      const py = -r * Math.sin(rad);
      const pRad = ((term.phase ?? 0) * Math.PI) / 180;
      const py0 = -r * Math.sin(pRad);
      return (py - Math.sqrt(Math.max(1e-6, L * L - px * px))) - (py0 - L) + (term.offset ?? 0);
    }
    case "mower_crank_deg":
      return _evalMowerClosedLoop(sliderValues).tDeg;
    case "mower_pitman_tx":
      return _evalMowerClosedLoop(sliderValues).tx;
    case "mower_pitman_ty":
      return _evalMowerClosedLoop(sliderValues).ty;
    case "mower_pitman_deg":
      return _evalMowerClosedLoop(sliderValues).pitDeg;
    case "mower_knife_dx":
      return _evalMowerClosedLoop(sliderValues).knifeDx;
    case "hitch_4bar_top":
      return _evalHitch4Bar(sliderValues[term.slider ?? "hitch_deg"] ?? 0).topAlpha;
    case "hitch_4bar_pitch":
      return _evalHitch4Bar(sliderValues[term.slider ?? "hitch_deg"] ?? 0).implPhi;
    case "pto_cardan_pitch":
      return _evalPtoCardanPitch(sliderValues[term.slider ?? "hitch_deg"] ?? 0, term.zFront ?? 112, term.zRear ?? 220) * (term.k ?? 1);
    case "crank_slider_x": {
      const r = term.r ?? 20, L = term.L ?? 120, dy0 = term.dy0 ?? 44;
      const dy = dy0 - r * Math.sin(rad);
      const dx = Math.sqrt(Math.max(1e-6, L * L - dy * dy));
      const dx0 = Math.sqrt(Math.max(1e-6, L * L - dy0 * dy0));
      return r * Math.cos(rad) + dx - (r + dx0) + (term.offset ?? 0);
    }
    case "crank_slider_deg": {
      const r = term.r ?? 20, L = term.L ?? 120, dy0 = term.dy0 ?? 44;
      const dy = dy0 - r * Math.sin(rad);
      const a = Math.asin(Math.max(-0.9999, Math.min(0.9999, dy / L)));
      const a0 = Math.asin(Math.max(-0.9999, Math.min(0.9999, dy0 / L)));
      return ((a - a0) * 180) / Math.PI + (term.offset ?? 0);
    }
    default:
      return 0;
  }
}

/** Invert a rigid column-major 4x4 affine matrix (orthonormal 3x3 rotation + translation). */
function mat4InvertRigid(m) {
  const r00 = m[0], r01 = m[4], r02 = m[8];
  const r10 = m[1], r11 = m[5], r12 = m[9];
  const r20 = m[2], r21 = m[6], r22 = m[10];
  const tx = m[12], ty = m[13], tz = m[14];
  return new Float32Array([
    r00, r01, r02, 0,
    r10, r11, r12, 0,
    r20, r21, r22, 0,
    -(r00 * tx + r10 * ty + r20 * tz),
    -(r01 * tx + r11 * ty + r21 * tz),
    -(r02 * tx + r12 * ty + r22 * tz),
    1,
  ]);
}

/**
 * Reparent child submodels under parent submodels (preserving exact world rest pose)
 * for hierarchical rigs such as mower knife under folding bar or swinging trailer tailgate under tipping bed.
 */
export function applyRigReparenting(scene, rigDef) {
  if (!rigDef || !Array.isArray(rigDef.reparent)) return;
  updateSceneTransforms(scene, null, {}, 0, null);
  for (const rule of rigDef.reparent) {
    const children = scene.nodeByName.get(rule.child) || [];
    const parents = scene.nodeByName.get(rule.parent) || [];
    if (!children.length || !parents.length) continue;
    const child = children[0];
    const newParent = parents[0];
    if (child.parent === newParent) continue;
    if (child.parent) {
      const idx = child.parent.children.indexOf(child);
      if (idx >= 0) child.parent.children.splice(idx, 1);
    }
    const invP = mat4InvertRigid(newParent.ldrawWorldMat);
    child.baseLocalMat = mat4Mul(invP, child.ldrawWorldMat);
    child.parent = newParent;
    newParent.children.push(child);
  }
}

/**
 * Recompute all submodel and leaf-part world matrices from current rig slider state + explode amount.
 * Returns scene AABB in world coordinates (when computeBounds=true).
 */
export function updateSceneTransforms(scene, rigDef, sliderValues, explodeAmount = 0, partMeshes = null) {
  const basis = ldrawToWorldMatrix(LDRAW_SCALE);

  // Build per-submodel local delta transform from declarative rigDef.bindings
  const bindingDeltas = new Map();
  if (rigDef && Array.isArray(rigDef.bindings)) {
    for (const b of rigDef.bindings) {
      let rx = 0, ry = 0, rz = 0, tx = 0, ty = 0, tz = 0;
      for (const t of b.terms || []) {
        const val = evalTerm(t, sliderValues);
        if (t.axis === "rx") rx += val;
        else if (t.axis === "ry") ry += val;
        else if (t.axis === "rz") rz += val;
        else if (t.axis === "tx") tx += val;
        else if (t.axis === "ty") ty += val;
        else if (t.axis === "tz") tz += val;
      }
      // Split parent-space translation (e.g. parallel 4-bar hitch lift / drag-link shift)
      // from local pivot rotation (e.g. wheel spin / hinge / rotor / turnover) so both compose cleanly!
      let tm = null;
      if (tx || ty || tz) tm = mat4Translate(tx, ty, tz);
      let rm = null;
      if (rx || ry || rz) {
        rm = mat4Identity();
        if (b.rotOrder === "xyz") {
          if (rx) rm = mat4Mul(rm, mat4RotX(rx));
          if (ry) rm = mat4Mul(rm, mat4RotY(ry));
          if (rz) rm = mat4Mul(rm, mat4RotZ(rz));
        } else {
          if (rz) rm = mat4Mul(rm, mat4RotZ(rz));
          if (ry) rm = mat4Mul(rm, mat4RotY(ry));
          if (rx) rm = mat4Mul(rm, mat4RotX(rx));
        }
      }
      bindingDeltas.set(b.submodel, { tm, rm, pivot: Array.isArray(b.pivot) ? b.pivot : null });
    }
  }

  function walk(node, parentLDrawMat) {
    let localM = node.baseLocalMat;
    const bind = bindingDeltas.get(node.name);
    if (bind) {
      if (bind.rm && bind.pivot) {
        const [px, py, pz] = bind.pivot;
        const pivRot = mat4Mul(mat4Translate(px, py, pz), mat4Mul(bind.rm, mat4Translate(-px, -py, -pz)));
        localM = mat4Mul(pivRot, localM);
      } else if (bind.rm) {
        localM = mat4Mul(localM, bind.rm);
      }
      if (bind.tm) localM = mat4Mul(bind.tm, localM);
    }
    if (explodeAmount > 0.0001 && node.parent) {
      const ex = node.explodeDir[0] * explodeAmount * 140;
      const ey = node.explodeDir[1] * explodeAmount * 140;
      const ez = node.explodeDir[2] * explodeAmount * 140;
      localM = mat4Mul(mat4Translate(ex, ey, ez), localM);
    }
    const curLDraw = mat4Mul(parentLDrawMat, localM);
    node.ldrawWorldMat = curLDraw;
    mat4Mul(basis, curLDraw, node.worldMat);

    for (const p of node.parts) {
      const partLDraw = mat4Mul(curLDraw, p.localMat);
      mat4Mul(basis, partLDraw, p.worldMat);
    }
    for (const ch of node.children) {
      walk(ch, curLDraw);
    }
  }

  walk(scene.rootNode, mat4Identity());

  if (!partMeshes) return null;

  // Compute tight world AABB across all parts using their decoded LMSH bboxes
  const minV = [Infinity, Infinity, Infinity];
  const maxV = [-Infinity, -Infinity, -Infinity];
  for (const p of scene.leafParts) {
    const mesh = partMeshes.get(p.partId);
    const bmin = mesh ? mesh.bboxMin : [-10, -10, -10];
    const bmax = mesh ? mesh.bboxMax : [10, 10, 10];
    const m = p.worldMat;
    for (let cx = 0; cx < 2; cx++) {
      const x = cx ? bmax[0] : bmin[0];
      for (let cy = 0; cy < 2; cy++) {
        const y = cy ? bmax[1] : bmin[1];
        for (let cz = 0; cz < 2; cz++) {
          const z = cz ? bmax[2] : bmin[2];
          const wx = m[0] * x + m[4] * y + m[8] * z + m[12];
          const wy = m[1] * x + m[5] * y + m[9] * z + m[13];
          const wz = m[2] * x + m[6] * y + m[10] * z + m[14];
          if (wx < minV[0]) minV[0] = wx;
          if (wy < minV[1]) minV[1] = wy;
          if (wz < minV[2]) minV[2] = wz;
          if (wx > maxV[0]) maxV[0] = wx;
          if (wy > maxV[1]) maxV[1] = wy;
          if (wz > maxV[2]) maxV[2] = wz;
        }
      }
    }
  }

  if (!Number.isFinite(minV[0])) {
    return { min: [-1, 0, -1], max: [1, 1, 1], center: [0, 0.5, 0], radius: 1.5 };
  }
  const center = [(minV[0] + maxV[0]) * 0.5, (minV[1] + maxV[1]) * 0.5, (minV[2] + maxV[2]) * 0.5];
  const dx = maxV[0] - minV[0], dy = maxV[1] - minV[1], dz = maxV[2] - minV[2];
  const radius = Math.max(0.2, Math.sqrt(dx * dx + dy * dy + dz * dz) * 0.5);
  return { min: minV, max: maxV, center, radius };
}

/** Compute clean outward radial explosion direction for each submodel relative to model center. */
export function computeExplodeDirections(scene) {
  updateSceneTransforms(scene, null, {}, 0, null);
  let cx = 0, cy = 0, cz = 0, n = 0;
  for (const node of scene.submodelNodes) {
    if (!node.parent || !node.parts.length) continue;
    cx += node.ldrawWorldMat[12];
    cy += node.ldrawWorldMat[13];
    cz += node.ldrawWorldMat[14];
    n++;
  }
  if (n > 0) { cx /= n; cy /= n; cz /= n; }

  for (const node of scene.submodelNodes) {
    if (!node.parent) continue;
    let vx = node.ldrawWorldMat[12] - cx;
    let vy = node.ldrawWorldMat[13] - cy;
    let vz = node.ldrawWorldMat[14] - cz;
    const len = Math.sqrt(vx * vx + vy * vy + vz * vz);
    if (len > 1.0) {
      node.explodeDir = [vx / len, (vy / len) - 0.15, vz / len];
    } else {
      node.explodeDir = [0, -0.5, 0];
    }
  }
}

/**
 * Decode an LMSH v1 binary part buffer into Float32 GPU-ready vertex/index/edge arrays.
 */
export function decodeLMSH(arrayBuffer) {
  const dv = new DataView(arrayBuffer);
  const magic = dv.getUint32(0, true);
  if (magic !== 0x48534D4C) throw new Error("Invalid LMSH binary header");

  const flags = dv.getUint32(4, true);
  const useU32 = (flags & 1) !== 0;
  const vertexCount = dv.getUint32(8, true);
  const indexCount = dv.getUint32(12, true);
  const edgeCount = dv.getUint32(16, true);
  const paletteCount = dv.getUint32(20, true);

  const minX = dv.getFloat32(24, true), minY = dv.getFloat32(28, true), minZ = dv.getFloat32(32, true);
  const maxX = dv.getFloat32(36, true), maxY = dv.getFloat32(40, true), maxZ = dv.getFloat32(44, true);
  const sx = (maxX - minX) / 65535.0;
  const sy = (maxY - minY) / 65535.0;
  const sz = (maxZ - minZ) / 65535.0;

  let off = 48;
  const palette = new Int32Array(paletteCount);
  for (let i = 0; i < paletteCount; i++) {
    palette[i] = dv.getInt32(off, true);
    off += 4;
  }

  // Interleaved GPU vertex buffer: pos(3*f32) + norm(3*f32) = 6 floats (24 bytes/vert)
  const vertices = new Float32Array(vertexCount * 6);
  for (let i = 0; i < vertexCount; i++) {
    const qx = dv.getUint16(off, true);
    const qy = dv.getUint16(off + 2, true);
    const qz = dv.getUint16(off + 4, true);
    const nx = dv.getInt8(off + 6) / 127.0;
    const ny = dv.getInt8(off + 7) / 127.0;
    const nz = dv.getInt8(off + 8) / 127.0;
    off += 12;

    const vi = i * 6;
    vertices[vi]     = minX + qx * sx;
    vertices[vi + 1] = minY + qy * sy;
    vertices[vi + 2] = minZ + qz * sz;
    vertices[vi + 3] = nx;
    vertices[vi + 4] = ny;
    vertices[vi + 5] = nz;
  }

  let indices;
  if (useU32) {
    indices = new Uint32Array(arrayBuffer, off, indexCount);
    off += indexCount * 4;
  } else {
    indices = new Uint16Array(arrayBuffer, off, indexCount);
    off += indexCount * 2;
    if (indexCount % 2 === 1) off += 2;
  }

  // Edge lines: edgeCount * 2 vertices * 3 floats
  const edges = new Float32Array(edgeCount * 6);
  for (let i = 0; i < edgeCount; i++) {
    const ax = dv.getUint16(off, true), ay = dv.getUint16(off + 2, true), az = dv.getUint16(off + 4, true);
    const bx = dv.getUint16(off + 6, true), by = dv.getUint16(off + 8, true), bz = dv.getUint16(off + 10, true);
    off += 12;
    const ei = i * 6;
    edges[ei]     = minX + ax * sx;
    edges[ei + 1] = minY + ay * sy;
    edges[ei + 2] = minZ + az * sz;
    edges[ei + 3] = minX + bx * sx;
    edges[ei + 4] = minY + by * sy;
    edges[ei + 5] = minZ + bz * sz;
  }

  return {
    vertexCount,
    indexCount,
    edgeCount,
    indexFormat: useU32 ? "uint32" : "uint16",
    palette,
    bboxMin: [minX, minY, minZ],
    bboxMax: [maxX, maxY, maxZ],
    vertices,
    indices,
    edges,
  };
}

/** Fallback simple brick mesh if a drag-and-dropped .mpd references an unpacked LDraw part. */
export function makeFallbackBoxMesh() {
  const s = 9.5;
  const faces = [
    [[ -s,-s, s],[ s,-s, s],[ s, s, s],[-s, s, s], [0,0,1]],
    [[  s,-s,-s],[-s,-s,-s],[-s, s,-s],[ s, s,-s], [0,0,-1]],
    [[ -s,-s,-s],[-s,-s, s],[-s, s, s],[-s, s,-s], [-1,0,0]],
    [[  s,-s, s],[ s,-s,-s],[ s, s,-s],[ s, s, s], [1,0,0]],
    [[ -s, s, s],[ s, s, s],[ s, s,-s],[-s, s,-s], [0,1,0]],
    [[ -s,-s,-s],[ s,-s,-s],[ s,-s, s],[-s,-s, s], [0,-1,0]],
  ];
  const vertices = new Float32Array(24 * 6);
  const indices = new Uint16Array(36);
  let v = 0, k = 0;
  for (const f of faces) {
    const base = v;
    for (let i = 0; i < 4; i++) {
      vertices[v * 6] = f[i][0]; vertices[v * 6 + 1] = f[i][1]; vertices[v * 6 + 2] = f[i][2];
      vertices[v * 6 + 3] = f[4][0]; vertices[v * 6 + 4] = f[4][1]; vertices[v * 6 + 5] = f[4][2];
      v++;
    }
    indices[k++] = base; indices[k++] = base + 1; indices[k++] = base + 2;
    indices[k++] = base; indices[k++] = base + 2; indices[k++] = base + 3;
  }
  return {
    vertexCount: 24,
    indexCount: 36,
    edgeCount: 0,
    indexFormat: "uint16",
    bboxMin: [-s, -s, -s],
    bboxMax: [s, s, s],
    vertices,
    indices,
    edges: new Float32Array(0),
  };
}

/** Invert a general 4x4 column-major affine matrix (rotation/scale/reflection + translation). */
export function mat4InvertAffine(m) {
  const a00 = m[0], a01 = m[4], a02 = m[8],  tx = m[12];
  const a10 = m[1], a11 = m[5], a12 = m[9],  ty = m[13];
  const a20 = m[2], a21 = m[6], a22 = m[10], tz = m[14];

  const c00 = a11 * a22 - a12 * a21;
  const c01 = -(a10 * a22 - a12 * a20);
  const c02 = a10 * a21 - a11 * a20;
  const det = a00 * c00 + a01 * c01 + a02 * c02;
  if (Math.abs(det) < 1e-18) return null;
  const invDet = 1.0 / det;

  const r00 = c00 * invDet;
  const r01 = (a02 * a21 - a01 * a22) * invDet;
  const r02 = (a01 * a12 - a02 * a11) * invDet;
  const r10 = c01 * invDet;
  const r11 = (a00 * a22 - a02 * a20) * invDet;
  const r12 = (a02 * a10 - a00 * a12) * invDet;
  const r20 = c02 * invDet;
  const r21 = (a01 * a20 - a00 * a21) * invDet;
  const r22 = (a00 * a11 - a01 * a10) * invDet;

  return new Float32Array([
    r00, r10, r20, 0,
    r01, r11, r21, 0,
    r02, r12, r22, 0,
    -(r00 * tx + r01 * ty + r02 * tz),
    -(r10 * tx + r11 * ty + r12 * tz),
    -(r20 * tx + r21 * ty + r22 * tz),
    1,
  ]);
}

/**
 * Compute world-space camera ray matching WebGPULegoEngine's exact 40° vertical FOV perspective + LookAt view.
 * ndcX in [-1, 1] (left..right), ndcY in [-1, 1] (bottom..top).
 */
export function computeCameraRay(eye, target, ndcX, ndcY, aspect, fovYDeg = 40) {
  let fx = target[0] - eye[0], fy = target[1] - eye[1], fz = target[2] - eye[2];
  let flen = Math.hypot(fx, fy, fz) || 1;
  fx /= flen; fy /= flen; fz /= flen;

  // right = normalize(cross(forward, up=[0,1,0]))
  let rx = -fz, ry = 0, rz = fx;
  let rlen = Math.hypot(rx, ry, rz) || 1;
  rx /= rlen; ry /= rlen; rz /= rlen;

  // up = cross(right, forward)
  const ux = ry * fz - rz * fy;
  const uy = rz * fx - rx * fz;
  const uz = rx * fy - ry * fx;

  const tanHalf = Math.tan((fovYDeg * Math.PI) / 360);
  const sx = ndcX * tanHalf * aspect;
  const sy = ndcY * tanHalf;
  let dx = fx + rx * sx + ux * sy;
  let dy = fy + ry * sx + uy * sy;
  let dz = fz + rz * sx + uz * sy;
  const dlen = Math.hypot(dx, dy, dz) || 1;
  return {
    origin: [eye[0], eye[1], eye[2]],
    dir: [dx / dlen, dy / dlen, dz / dlen],
  };
}

function rayIntersectsAABB(ox, oy, oz, dx, dy, dz, bmin, bmax, maxT) {
  let tmin = 0.0, tmax = maxT;
  for (let axis = 0; axis < 3; axis++) {
    const o = axis === 0 ? ox : axis === 1 ? oy : oz;
    const d = axis === 0 ? dx : axis === 1 ? dy : dz;
    const mn = bmin[axis], mx = bmax[axis];
    if (Math.abs(d) < 1e-12) {
      if (o < mn || o > mx) return false;
    } else {
      const invD = 1.0 / d;
      let t1 = (mn - o) * invD;
      let t2 = (mx - o) * invD;
      if (t1 > t2) { const tmp = t1; t1 = t2; t2 = tmp; }
      if (t1 > tmin) tmin = t1;
      if (t2 < tmax) tmax = t2;
      if (tmin > tmax) return false;
    }
  }
  return tmax >= 0.0;
}

/**
 * Exact ray-triangle picker across all currently visible leaf parts in world space.
 * Returns { part, t, worldPoint } for the closest hit, or null if background was clicked.
 */
export function pickLeafPart(scene, partCache, visibleCount, rayOrigin, rayDir) {
  if (!scene || !partCache) return null;
  const limit = Math.min(visibleCount, scene.leafParts.length);
  const [wox, woy, woz] = rayOrigin;
  const [wdx, wdy, wdz] = rayDir;

  let bestT = Infinity;
  let bestPart = null;

  for (let i = 0; i < limit; i++) {
    const p = scene.leafParts[i];
    const mesh = partCache.get(p.partId);
    if (!mesh || !mesh.indexCount) continue;

    const inv = mat4InvertAffine(p.worldMat);
    if (!inv) continue;

    // Transform ray into local part LDraw space (t parameter is preserved identically!)
    const ox = inv[0] * wox + inv[4] * woy + inv[8] * woz + inv[12];
    const oy = inv[1] * wox + inv[5] * woy + inv[9] * woz + inv[13];
    const oz = inv[2] * wox + inv[6] * woy + inv[10] * woz + inv[14];
    const dx = inv[0] * wdx + inv[4] * wdy + inv[8] * wdz;
    const dy = inv[1] * wdx + inv[5] * wdy + inv[9] * wdz;
    const dz = inv[2] * wdx + inv[6] * wdy + inv[10] * wdz;

    if (!rayIntersectsAABB(ox, oy, oz, dx, dy, dz, mesh.bboxMin, mesh.bboxMax, bestT)) continue;

    const verts = mesh.vertices;
    const idx = mesh.indices;
    const ic = mesh.indexCount;
    for (let k = 0; k < ic; k += 3) {
      const i0 = idx[k] * 6, i1 = idx[k + 1] * 6, i2 = idx[k + 2] * 6;
      const v0x = verts[i0], v0y = verts[i0 + 1], v0z = verts[i0 + 2];
      const e1x = verts[i1] - v0x, e1y = verts[i1 + 1] - v0y, e1z = verts[i1 + 2] - v0z;
      const e2x = verts[i2] - v0x, e2y = verts[i2 + 1] - v0y, e2z = verts[i2 + 2] - v0z;

      const px = dy * e2z - dz * e2y;
      const py = dz * e2x - dx * e2z;
      const pz = dx * e2y - dy * e2x;
      const det = e1x * px + e1y * py + e1z * pz;
      if (Math.abs(det) < 1e-10) continue;
      const invDet = 1.0 / det;

      const tx = ox - v0x, ty = oy - v0y, tz = oz - v0z;
      const u = (tx * px + ty * py + tz * pz) * invDet;
      if (u < 0.0 || u > 1.0) continue;

      const qx = ty * e1z - tz * e1y;
      const qy = tz * e1x - tx * e1z;
      const qz = tx * e1y - ty * e1x;
      const v = (dx * qx + dy * qy + dz * qz) * invDet;
      if (v < 0.0 || u + v > 1.0) continue;

      const t = (e2x * qx + e2y * qy + e2z * qz) * invDet;
      if (t > 1e-5 && t < bestT) {
        bestT = t;
        bestPart = p;
      }
    }
  }

  if (!bestPart) return null;
  return {
    part: bestPart,
    t: bestT,
    worldPoint: [wox + wdx * bestT, woy + wdy * bestT, woz + wdz * bestT],
  };
}

/**
 * Find the visible LEGO part closest in angular (screen-space) proximity to a camera ray.
 * Returns { part, worldPoint, t, angDist } or null if no parts lie in front of the camera.
 */
export function findNearestPartToRay(scene, partCache, visibleCount, rayOrigin, rayDir) {
  if (!scene || !partCache) return null;
  const limit = Math.min(visibleCount, scene.leafParts.length);
  const [wox, woy, woz] = rayOrigin;
  const [wdx, wdy, wdz] = rayDir;

  let bestScore = Infinity;
  let bestPart = null;
  let bestPoint = null;
  let bestT = 0;

  for (let i = 0; i < limit; i++) {
    const p = scene.leafParts[i];
    const mesh = partCache.get(p.partId);
    const m = p.worldMat;
    let lx = 0, ly = 0, lz = 0;
    if (mesh) {
      lx = (mesh.bboxMin[0] + mesh.bboxMax[0]) * 0.5;
      ly = (mesh.bboxMin[1] + mesh.bboxMax[1]) * 0.5;
      lz = (mesh.bboxMin[2] + mesh.bboxMax[2]) * 0.5;
    }
    const cx = m[0] * lx + m[4] * ly + m[8] * lz + m[12];
    const cy = m[1] * lx + m[5] * ly + m[9] * lz + m[13];
    const cz = m[2] * lx + m[6] * ly + m[10] * lz + m[14];

    const vx = cx - wox, vy = cy - woy, vz = cz - woz;
    const along = vx * wdx + vy * wdy + vz * wdz;
    if (along <= 0.02) continue;

    const px = vx - wdx * along;
    const py = vy - wdy * along;
    const pz = vz - wdz * along;
    const angSq = (px * px + py * py + pz * pz) / (along * along);

    if (angSq < bestScore) {
      bestScore = angSq;
      bestPart = p;
      bestPoint = [cx, cy, cz];
      bestT = along;
    }
  }

  if (!bestPart) return null;
  return {
    part: bestPart,
    worldPoint: bestPoint,
    t: bestT,
    angDist: Math.sqrt(bestScore),
  };
}

