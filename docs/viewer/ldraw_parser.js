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

    for (const line of lines) {
      const toks = line.split(/\s+/);
      if (toks[0] === "0" && toks[1] && toks[1].toUpperCase() === "STEP") {
        stepIndex++;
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
        if (rz) rm = mat4Mul(rm, mat4RotZ(rz));
        if (ry) rm = mat4Mul(rm, mat4RotY(ry));
        if (rx) rm = mat4Mul(rm, mat4RotX(rx));
      }
      bindingDeltas.set(b.submodel, { tm, rm });
    }
  }

  function walk(node, parentLDrawMat) {
    let localM = node.baseLocalMat;
    const bind = bindingDeltas.get(node.name);
    if (bind) {
      if (bind.rm) localM = mat4Mul(localM, bind.rm);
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
