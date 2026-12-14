/**
 * Reusable WebGPU LDraw Model Viewer Application Controller.
 *
 * URL query parameters:
 *   ?model=<id>           Select a catalog model by id (e.g. fendt_dieselross, fendt_with_kipper)
 *   ?mpd=<relative_url>   Load any custom .mpd/.ldr URL directly
 *   ?rig=<relative_url>   Optional kinematic rig JSON URL
 *   ?back=<relative_url>  Back link destination (defaults to model overview or ../index.html)
 */

import {
  applyRigReparenting,
  computeCameraRay,
  computeExplodeDirections,
  decodeLMSH,
  findNearestPartToRay,
  makeFallbackBoxMesh,
  parseLDrawMPD,
  pickLeafPart,
  updateSceneTransforms,
} from "./ldraw_parser.js";
import { WebGPULegoEngine } from "./webgpu_engine.js";

const canvas = document.getElementById("gpuCanvas");
const modelSelect = document.getElementById("modelSelect");
const backLink = document.getElementById("backLink");
const gpuBadge = document.getElementById("gpuBadge");
const fpsBadge = document.getElementById("fpsBadge");
const hudTitle = document.getElementById("hudTitle");
const hudStats = document.getElementById("hudStats");
const overlay = document.getElementById("statusOverlay");
const overlayTitle = document.getElementById("overlayTitle");
const overlayMsg = document.getElementById("overlayMsg");
const overlayActions = document.getElementById("overlayActions");

const rigSection = document.getElementById("rigSection");
const rigSlidersEl = document.getElementById("rigSliders");
const pieceSlider = document.getElementById("pieceSlider");
const pieceSliderVal = document.getElementById("pieceSliderVal");
const explodeSlider = document.getElementById("explodeSlider");
const explodeVal = document.getElementById("explodeVal");

const partCard = document.getElementById("partCard");
const partCardClose = document.getElementById("partCardClose");
const partImg = document.getElementById("partImg");
const partCanvasFallback = document.getElementById("partCanvasFallback");
const partImgSrc = document.getElementById("partImgSrc");
const partNameEl = document.getElementById("partName");
const partSwatchEl = document.getElementById("partSwatch");
const partColorNameEl = document.getElementById("partColorName");
const partIdsEl = document.getElementById("partIds");
const partRoleEl = document.getElementById("partRole");
const partStatsEl = document.getElementById("partStats");
const partHighlightAllBtn = document.getElementById("partHighlightAllBtn");
const partFocusBtn = document.getElementById("partFocusBtn");
const partRbLink = document.getElementById("partRbLink");
const partBlLink = document.getElementById("partBlLink");

const stageEl = document.getElementById("dropTarget");
const inspectorPanel = document.getElementById("inspectorPanel");
const panelToggleBtn = document.getElementById("panelToggleBtn");
const panelCloseBtn = document.getElementById("panelCloseBtn");
const fitViewBtn = document.getElementById("fitViewBtn");
const panelSnapshotBtn = document.getElementById("panelSnapshotBtn");

const state = {
  engine: null,
  colors: {},
  partsCatalog: { byKey: {}, byPart: {} },
  catalog: { collections: [] },
  catalogFlat: new Map(),
  partCache: new Map(), // partId -> decoded LMSH
  scene: null,
  rigDef: null,
  sliders: {},
  bounds: { min: [-1, 0, -1], max: [1, 1, 1], center: [0, 0.5, 0], radius: 1.2 },
  defaultCam: [-38, 20],
  visiblePieces: 0,
  explode: 0,
  selectedPart: null,
  highlightAllSame: false,
  selectedIndices: new Set(),
  imgReqId: 0,
  autoSpin: false,
  demoAnim: false,
  demoT: 0,
  buildAnim: false,
  buildAccum: 0,
  takeScreenshot: false,
  dirtyTransforms: true,
  dirtyInstances: true,
  zoomCache: null,
  camAnim: null,
  camVel: { az: 0, el: 0 },
  // Orbit camera spherical coordinates around target
  cam: {
    azDeg: -38,
    elDeg: 20,
    dist: 2.8,
    target: [0, 0.5, 0],
    eye: [0, 1, 3],
  },
};

function isMobileViewport() {
  return window.matchMedia("(max-width: 760px)").matches;
}

function setInspectorCollapsed(collapsed) {
  inspectorPanel.classList.toggle("collapsed", collapsed);
  stageEl.classList.toggle("panel-collapsed", collapsed);
  panelToggleBtn.setAttribute("aria-expanded", String(!collapsed));
  if (!collapsed && isMobileViewport()) {
    clearSelection();
  }
}

function cancelCamMotion() {
  state.camAnim = null;
  state.camVel.az = 0;
  state.camVel.el = 0;
}

function clampTargetToBounds(target) {
  const maxOffset = Math.max(4.0, state.bounds.radius * 8);
  const ox = target[0] - state.bounds.center[0];
  const oy = target[1] - state.bounds.center[1];
  const oz = target[2] - state.bounds.center[2];
  const olen = Math.hypot(ox, oy, oz);
  if (olen > maxOffset) {
    const s = maxOffset / olen;
    return [
      state.bounds.center[0] + ox * s,
      state.bounds.center[1] + oy * s,
      state.bounds.center[2] + oz * s,
    ];
  }
  return target;
}

function showOverlay(title, msg, isError = false) {
  overlayTitle.textContent = title;
  overlayMsg.innerHTML = msg;
  overlayActions.innerHTML = isError
    ? `<a class="v-btn primary" href="../index.html" style="text-decoration:none;display:inline-block;margin-top:6px;">← Return to Model Hub</a>`
    : "";
  overlay.classList.remove("hidden");
}

function hideOverlay() {
  overlay.classList.add("hidden");
}

function updateCameraEye() {
  const az = (state.cam.azDeg * Math.PI) / 180;
  const el = (Math.max(-82, Math.min(85, state.cam.elDeg)) * Math.PI) / 180;
  // +Z is front, +X is right, +Y is up (matches our LDraw -> World basis!)
  const dx = Math.sin(az) * Math.cos(el);
  const dy = Math.sin(el);
  const dz = Math.cos(az) * Math.cos(el);
  state.cam.eye = [
    state.cam.target[0] + dx * state.cam.dist,
    state.cam.target[1] + dy * state.cam.dist,
    state.cam.target[2] + dz * state.cam.dist,
  ];
}

function computeFitDist() {
  const baseDist = Math.max(state.bounds.radius * 2.85, 0.7);
  const rect = canvas.getBoundingClientRect();
  if (rect.width > 0 && rect.height > 0) {
    const aspect = rect.width / rect.height;
    if (aspect < 1.0) {
      // Portrait smartphones have narrower horizontal FOV; pull back cleanly so full model fits inside margins
      return baseDist / Math.max(0.56, aspect);
    }
  }
  return baseDist;
}

function animateCameraTo(target, dist, azDeg, elDeg, durationMs = 260) {
  state.zoomCache = null;
  state.camVel.az = 0;
  state.camVel.el = 0;
  const clampedEl = Math.max(-80, Math.min(84, elDeg));
  const deltaAz = ((((azDeg - state.cam.azDeg) % 360) + 540) % 360) - 180;
  state.camAnim = {
    startTime: performance.now(),
    duration: durationMs,
    fromTarget: [...state.cam.target],
    toTarget: clampTargetToBounds([...target]),
    fromDist: state.cam.dist,
    toDist: dist,
    fromAz: state.cam.azDeg,
    toAz: state.cam.azDeg + deltaAz,
    fromEl: state.cam.elDeg,
    toEl: clampedEl,
  };
}

function fitCameraToBounds(azDeg = state.defaultCam[0], elDeg = state.defaultCam[1], animate = false) {
  state.zoomCache = null;
  const dist = computeFitDist();
  if (animate) {
    animateCameraTo(state.bounds.center, dist, azDeg, elDeg, 280);
    return;
  }
  cancelCamMotion();
  state.cam.target = [...state.bounds.center];
  state.cam.azDeg = azDeg;
  state.cam.elDeg = elDeg;
  state.cam.dist = dist;
  updateCameraEye();
}

function focusPart(leafPart, animate = true) {
  if (!leafPart) return;
  state.autoSpin = false;
  document.getElementById("autoSpinBtn").classList.remove("active");
  const mesh = state.partCache.get(leafPart.partId);
  const m = leafPart.worldMat;
  let cx = 0, cy = 0, cz = 0;
  if (mesh) {
    cx = (mesh.bboxMin[0] + mesh.bboxMax[0]) * 0.5;
    cy = (mesh.bboxMin[1] + mesh.bboxMax[1]) * 0.5;
    cz = (mesh.bboxMin[2] + mesh.bboxMax[2]) * 0.5;
  }
  const worldCenter = [
    m[0] * cx + m[4] * cy + m[8] * cz + m[12],
    m[1] * cx + m[5] * cy + m[9] * cz + m[13],
    m[2] * cx + m[6] * cy + m[10] * cz + m[14],
  ];
  const rect = canvas.getBoundingClientRect();
  const aspectBoost = rect.width > 0 && rect.height > 0 && rect.width < rect.height ? 1 / Math.max(0.65, rect.width / rect.height) : 1;
  const targetDist = Math.min(state.cam.dist, Math.max(0.55, state.bounds.radius * 0.85 * aspectBoost));
  if (animate) {
    animateCameraTo(worldCenter, targetDist, state.cam.azDeg, state.cam.elDeg, 260);
  } else {
    cancelCamMotion();
    state.cam.target = clampTargetToBounds(worldCenter);
    state.cam.dist = targetDist;
    updateCameraEye();
  }
}

async function ensurePartsLoaded(partIds) {
  const missing = partIds.filter((id) => !state.partCache.has(id));
  if (!missing.length) return;
  let loaded = 0;
  await Promise.all(
    missing.map(async (id) => {
      try {
        const resp = await fetch(`parts/${encodeURIComponent(id)}.bin`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const buf = await resp.arrayBuffer();
        const decoded = decodeLMSH(buf);
        state.partCache.set(id, decoded);
        state.engine.uploadPartMesh(id, decoded);
      } catch (err) {
        console.warn(`Part '${id}' not found in viewer/parts/, using fallback box:`, err.message);
        const fb = makeFallbackBoxMesh();
        state.partCache.set(id, fb);
        state.engine.uploadPartMesh(id, fb);
      }
      loaded++;
      if (missing.length > 10 && loaded % 15 === 0) {
        overlayMsg.textContent = `Loading LDraw binary meshes (${loaded} / ${missing.length})…`;
      }
    })
  );
}

function buildRigUI(rigDef) {
  rigSlidersEl.innerHTML = "";
  state.sliders = {};
  state.demoAnim = false;
  document.getElementById("demoAnimBtn").textContent = "Play Demo";

  if (!rigDef || !Array.isArray(rigDef.sliders) || !rigDef.sliders.length) {
    rigSection.style.display = "none";
    return;
  }
  rigSection.style.display = "";
  for (const s of rigDef.sliders) {
    state.sliders[s.id] = s.default ?? 0;
    const row = document.createElement("div");
    row.className = "slider-row";
    row.innerHTML = `
      <div class="slider-head">
        <span>${s.label}</span>
        <span class="slider-val" id="rv_${s.id}">${state.sliders[s.id]}${s.unit || ""}</span>
      </div>
      <input type="range" id="rs_${s.id}" min="${s.min}" max="${s.max}" step="${s.step ?? 1}" value="${state.sliders[s.id]}">
    `;
    rigSlidersEl.appendChild(row);
    const input = row.querySelector("input");
    const valEl = row.querySelector(".slider-val");
    input.addEventListener("input", () => {
      state.demoAnim = false;
      document.getElementById("demoAnimBtn").textContent = "Play Demo";
      state.sliders[s.id] = parseFloat(input.value);
      valEl.textContent = `${Math.round(state.sliders[s.id])}${s.unit || ""}`;
      state.dirtyTransforms = true;
    });
  }
}

function syncRigSlidersDOM() {
  if (!state.rigDef) return;
  for (const s of state.rigDef.sliders) {
    const inp = document.getElementById(`rs_${s.id}`);
    const val = document.getElementById(`rv_${s.id}`);
    if (inp) inp.value = String(state.sliders[s.id]);
    if (val) val.textContent = `${Math.round(state.sliders[s.id])}${s.unit || ""}`;
  }
}

function renderPartFallbackPreview(canvasEl, mesh, colorHex) {
  const ctx = canvasEl.getContext("2d");
  const W = canvasEl.width, H = canvasEl.height;
  ctx.clearRect(0, 0, W, H);
  if (!mesh || !mesh.indexCount) return;

  const [minX, minY, minZ] = mesh.bboxMin;
  const [maxX, maxY, maxZ] = mesh.bboxMax;
  const cx = (minX + maxX) * 0.5, cy = (minY + maxY) * 0.5, cz = (minZ + maxZ) * 0.5;
  const radius = Math.max(Math.hypot(maxX - minX, maxY - minY, maxZ - minZ) * 0.5, 1);

  // Isometric studio orientation (LDraw +X right, -Y up, -Z front -> view from front-right-top)
  const yaw = 0.68, pitch = 0.48;
  const cyaw = Math.cos(yaw), syaw = Math.sin(yaw);
  const cp = Math.cos(pitch), sp = Math.sin(pitch);
  const scale = (Math.min(W, H) * 0.42) / radius;

  const hex = (colorHex || "#9BA19D").replace("#", "");
  const n = parseInt(hex, 16);
  const br = (n >> 16) & 255, bg = (n >> 8) & 255, bb = n & 255;

  const verts = mesh.vertices;
  const idx = mesh.indices;
  const tris = [];
  for (let k = 0; k < mesh.indexCount; k += 3) {
    const i0 = idx[k] * 6, i1 = idx[k + 1] * 6, i2 = idx[k + 2] * 6;
    let avgZ = 0;
    const pts = new Array(6);
    for (let j = 0; j < 3; j++) {
      const vi = j === 0 ? i0 : j === 1 ? i1 : i2;
      const vx = verts[vi] - cx;
      const vy = -(verts[vi + 1] - cy);
      const vz = -(verts[vi + 2] - cz);
      const rx = vx * cyaw + vz * syaw;
      const rz = -vx * syaw + vz * cyaw;
      const ry = vy * cp - rz * sp;
      const z2 = vy * sp + rz * cp;
      pts[j * 2] = W * 0.5 + rx * scale;
      pts[j * 2 + 1] = H * 0.5 - ry * scale;
      avgZ += z2;
    }
    // Face normal in rotated space for crisp key + fill studio shading
    const nx0 = (verts[i0 + 3] + verts[i1 + 3] + verts[i2 + 3]) / 3;
    const ny0 = -(verts[i0 + 4] + verts[i1 + 4] + verts[i2 + 4]) / 3;
    const nz0 = -(verts[i0 + 5] + verts[i1 + 5] + verts[i2 + 5]) / 3;
    const nrx = nx0 * cyaw + nz0 * syaw;
    const nrz = -nx0 * syaw + nz0 * cyaw;
    const nry = ny0 * cp - nrz * sp;
    const nz2 = ny0 * sp + nrz * cp;
    const nl = Math.hypot(nrx, nry, nz2) || 1;
    const ndl1 = Math.max(0, (nrx * 0.48 + nry * 0.72 + nz2 * 0.50) / nl);
    const ndl2 = Math.max(0, (-nrx * 0.65 + nry * 0.35 + nz2 * 0.67) / nl);
    const shade = Math.min(1.18, 0.36 + ndl1 * 0.68 + ndl2 * 0.24);
    tris.push({ z: avgZ, pts, shade });
  }

  tris.sort((a, b) => a.z - b.z);
  for (const t of tris) {
    const r = Math.min(255, Math.round(br * t.shade));
    const g = Math.min(255, Math.round(bg * t.shade));
    const b = Math.min(255, Math.round(bb * t.shade));
    ctx.fillStyle = `rgb(${r},${g},${b})`;
    ctx.strokeStyle = `rgba(0,0,0,0.08)`;
    ctx.lineWidth = 0.5;
    ctx.beginPath();
    ctx.moveTo(t.pts[0], t.pts[1]);
    ctx.lineTo(t.pts[2], t.pts[3]);
    ctx.lineTo(t.pts[4], t.pts[5]);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
}

function loadPartCatalogImage(meta, partId, colorHex) {
  const reqId = ++state.imgReqId;
  const candidates = [];
  if (meta.element_id) {
    candidates.push({
      url: `https://cdn.rebrickable.com/media/parts/elements/${encodeURIComponent(meta.element_id)}.jpg`,
      src: "Rebrickable",
    });
  }
  if (meta.part && meta.rb_color !== undefined && meta.rb_color !== null) {
    candidates.push({
      url: `https://cdn.rebrickable.com/media/parts/ldraw/${encodeURIComponent(meta.rb_color)}/${encodeURIComponent(meta.part)}.png`,
      src: "Rebrickable",
    });
  }
  const blPartImg = meta.bl_part || meta.part;
  if (blPartImg && meta.bl_color !== undefined && meta.bl_color !== null) {
    candidates.push({
      url: `https://img.bricklink.com/ItemImage/PN/${encodeURIComponent(meta.bl_color)}/${encodeURIComponent(blPartImg)}.png`,
      src: "BrickLink",
    });
  }

  // Always prepare local 3D mesh canvas preview immediately in case external CDN fails or is offline
  renderPartFallbackPreview(partCanvasFallback, state.partCache.get(partId), colorHex);

  let idx = 0;
  const tryNext = () => {
    if (reqId !== state.imgReqId) return;
    if (idx >= candidates.length) {
      partImg.classList.add("hidden");
      partCanvasFallback.classList.remove("hidden");
      partImgSrc.textContent = "3D Preview";
      return;
    }
    const cand = candidates[idx++];
    partImg.onload = () => {
      if (reqId !== state.imgReqId) return;
      partCanvasFallback.classList.add("hidden");
      partImg.classList.remove("hidden");
      partImgSrc.textContent = cand.src;
    };
    partImg.onerror = () => {
      tryNext();
    };
    partImg.src = cand.url;
  };

  if (candidates.length > 0) {
    partImg.classList.add("hidden");
    partCanvasFallback.classList.remove("hidden");
    partImgSrc.textContent = "Loading…";
    tryNext();
  } else {
    partImg.classList.add("hidden");
    partCanvasFallback.classList.remove("hidden");
    partImgSrc.textContent = "3D Preview";
  }
}

function rebuildSelectionSet() {
  state.selectedIndices.clear();
  if (state.selectedPart && state.scene) {
    if (state.highlightAllSame) {
      for (const p of state.scene.leafParts) {
        if (p.partId === state.selectedPart.partId && p.colorId === state.selectedPart.colorId) {
          state.selectedIndices.add(p.index);
        }
      }
    } else {
      state.selectedIndices.add(state.selectedPart.index);
    }
  }
  state.dirtyInstances = true;
}

function clearSelection() {
  if (!state.selectedPart && partCard.classList.contains("hidden")) return;
  state.selectedPart = null;
  state.highlightAllSame = false;
  state.selectedIndices.clear();
  partHighlightAllBtn.classList.remove("active");
  partCard.classList.add("hidden");
  state.dirtyInstances = true;
}

function selectPart(leafPart) {
  if (!leafPart) {
    clearSelection();
    return;
  }
  state.selectedPart = leafPart;
  state.highlightAllSame = false;
  partHighlightAllBtn.classList.remove("active");
  rebuildSelectionSet();

  const key = `${leafPart.partId}:${leafPart.colorId}`;
  const catExact = (state.partsCatalog.byKey && state.partsCatalog.byKey[key]) || null;
  const catPart = (state.partsCatalog.byPart && state.partsCatalog.byPart[leafPart.partId]) || null;
  const cinfo = state.colors[String(leafPart.colorId)] || state.colors["7"] || { name: `Color ${leafPart.colorId}`, hex: "#9BA19D" };

  const meta = {
    part: (catExact && catExact.part) || (catPart && catPart.part) || leafPart.partId,
    ldraw: leafPart.partId,
    name: (catExact && catExact.name) || (catPart && catPart.name) || `LEGO Part ${leafPart.partId}`,
    color: (catExact && catExact.color) || cinfo.name || `LDraw ${leafPart.colorId}`,
    rb_color: catExact ? catExact.rb_color : leafPart.colorId,
    bl_color: catExact ? catExact.bl_color : null,
    element_id: (catExact && catExact.element_id) || "",
    set_count: catExact ? catExact.set_count : null,
    max_year: catExact ? catExact.max_year : null,
  };

  let sameCount = 0;
  for (const p of state.scene.leafParts) {
    if (p.partId === leafPart.partId && p.colorId === leafPart.colorId) sameCount++;
  }

  partNameEl.textContent = meta.name;
  partSwatchEl.style.background = cinfo.hex || "#9BA19D";
  partColorNameEl.textContent = meta.color;

  const pills = [`Part ${meta.part}`];
  if (meta.ldraw !== meta.part) pills.push(`LDraw ${meta.ldraw}`);
  if (meta.element_id) pills.push(`Elem ${meta.element_id}`);
  partIdsEl.innerHTML = pills.map((t) => `<span class="part-pill">${t}</span>`).join("");

  const subName = leafPart.node ? leafPart.node.name : "main";
  partRoleEl.textContent = leafPart.comment ? `${leafPart.comment} · ${subName}` : `Submodel: ${subName}`;

  const statsBits = [
    `<span>In model: <strong>${sameCount}×</strong></span>`,
    `<span>Piece: <strong>#${leafPart.index + 1} / ${state.scene.leafParts.length}</strong></span>`,
  ];
  if (meta.set_count !== null && meta.set_count !== undefined) {
    statsBits.push(`<span>Catalog: <strong>${meta.set_count} sets${meta.max_year ? ` (${meta.max_year})` : ""}</strong></span>`);
  }
  partStatsEl.innerHTML = statsBits.join("");

  partHighlightAllBtn.textContent = sameCount > 1 ? `Highlight All (${sameCount})` : "Highlight All";
  partHighlightAllBtn.disabled = sameCount <= 1;

  partRbLink.href = `https://rebrickable.com/parts/${encodeURIComponent(meta.part)}/`;
  partBlLink.href = `https://www.bricklink.com/v2/catalog/catalogitem.page?P=${encodeURIComponent(meta.bl_part || meta.part)}`;

  loadPartCatalogImage(meta, leafPart.partId, cinfo.hex);
  if (isMobileViewport() && !inspectorPanel.classList.contains("collapsed")) {
    inspectorPanel.classList.add("collapsed");
    stageEl.classList.add("panel-collapsed");
    panelToggleBtn.setAttribute("aria-expanded", "false");
  }
  partCard.classList.remove("hidden");
}

function computeClientRay(clientX, clientY, eye = state.cam.eye, target = state.cam.target) {
  const rect = canvas.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;
  const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
  const ndcY = 1 - ((clientY - rect.top) / rect.height) * 2;
  const aspect = rect.width / rect.height;
  const ray = computeCameraRay(eye, target, ndcX, ndcY, aspect, 40);
  let fx = target[0] - eye[0], fy = target[1] - eye[1], fz = target[2] - eye[2];
  const flen = Math.hypot(fx, fy, fz) || 1;
  fx /= flen; fy /= flen; fz /= flen;
  return { origin: ray.origin, dir: ray.dir, forward: [fx, fy, fz] };
}

/**
 * Resolve a 3D anchor point on the cursor ray defined by:
 *   1. Exact ray-triangle hit on the closest LEGO part directly under the cursor, OR
 *   2. Intersection of the cursor ray with the camera-parallel plane passing through
 *      the nearest LEGO part to the cursor (or orbit target if no parts are in view).
 */
function resolveCursorPlanePoint(clientX, clientY) {
  const ray = computeClientRay(clientX, clientY);
  if (!ray) return null;

  const { origin, dir, forward } = ray;
  const minDepth = Math.max(0.08, state.bounds.radius * 0.06);
  const maxDepth = Math.max(state.bounds.radius * 10, state.cam.dist * 4);

  if (state.scene) {
    const hit = pickLeafPart(state.scene, state.partCache, state.visiblePieces, origin, dir);
    if (hit) {
      const wp = hit.worldPoint;
      const depth =
        (wp[0] - origin[0]) * forward[0] +
        (wp[1] - origin[1]) * forward[1] +
        (wp[2] - origin[2]) * forward[2];
      if (depth > 0.02) {
        return { point: wp, depth, ray, hitPart: hit.part };
      }
    }
  }

  let planeDepth = state.cam.dist;
  if (state.scene) {
    const nearest = findNearestPartToRay(state.scene, state.partCache, state.visiblePieces, origin, dir);
    if (nearest) {
      const np = nearest.worldPoint;
      const d =
        (np[0] - origin[0]) * forward[0] +
        (np[1] - origin[1]) * forward[1] +
        (np[2] - origin[2]) * forward[2];
      if (d > 0.02) planeDepth = d;
    }
  }

  planeDepth = Math.max(minDepth, Math.min(maxDepth, planeDepth));
  const denom = Math.max(0.25, dir[0] * forward[0] + dir[1] * forward[1] + dir[2] * forward[2]);
  const t = planeDepth / denom;
  return {
    point: [origin[0] + dir[0] * t, origin[1] + dir[1] * t, origin[2] + dir[2] * t],
    depth: planeDepth,
    ray,
    hitPart: null,
  };
}

function pickAtClientPos(clientX, clientY) {
  if (!state.scene) return null;
  const ray = computeClientRay(clientX, clientY);
  if (!ray) return null;
  const hit = pickLeafPart(state.scene, state.partCache, state.visiblePieces, ray.origin, ray.dir);
  if (hit) {
    selectPart(hit.part);
    return hit.part;
  }
  clearSelection();
  return null;
}

async function loadMPDText(mpdText, title, rigDef = null, defaultCam = [-38, 20]) {
  clearSelection();
  showOverlay(`Loading ${title}`, "Parsing LDraw .mpd hierarchy…");
  const parsed = parseLDrawMPD(mpdText);
  applyRigReparenting(parsed, rigDef);
  computeExplodeDirections(parsed);
  overlayMsg.textContent = `Fetching ${parsed.uniqueParts.length} LDraw part meshes…`;
  await ensurePartsLoaded(parsed.uniqueParts);

  state.scene = parsed;
  state.rigDef = rigDef;
  state.defaultCam = [...defaultCam];
  buildRigUI(rigDef);

  state.visiblePieces = parsed.leafParts.length;
  state.explode = 0;
  state.buildAnim = false;
  document.getElementById("playBuildBtn").textContent = "Animate Build";
  pieceSlider.min = "1";
  pieceSlider.max = String(Math.max(1, parsed.leafParts.length));
  pieceSlider.value = String(state.visiblePieces);
  pieceSliderVal.textContent = `${state.visiblePieces} / ${parsed.leafParts.length}`;
  explodeSlider.value = "0";
  explodeVal.textContent = "0%";

  state.bounds = updateSceneTransforms(state.scene, state.rigDef, state.sliders, 0, state.partCache);
  state.engine.updateInstances(state.scene.leafParts, state.visiblePieces, state.colors, state.selectedIndices);
  state.dirtyTransforms = false;
  state.dirtyInstances = false;

  fitCameraToBounds(defaultCam[0], defaultCam[1], false);
  hudTitle.textContent = title;
  hudStats.textContent = `${state.engine.stats.pieces.toLocaleString()} pieces · ${state.engine.stats.triangles.toLocaleString()} triangles · ${state.engine.stats.drawCalls} instanced batches`;
  hideOverlay();
}

async function loadCatalogModel(modelId) {
  const entry = state.catalogFlat.get(modelId);
  if (!entry) return;
  modelSelect.value = modelId;
  const backName = entry.slug.replace(/_/g, " ");
  backLink.href = `../${entry.slug}/index.html`;
  backLink.setAttribute("aria-label", `Back to ${backName}`);
  backLink.innerHTML = `← <span class="v-back-label">Back to ${backName}</span>`;

  const url = new URL(location.href);
  url.searchParams.set("model", modelId);
  history.replaceState(null, "", url.toString());

  showOverlay(`Loading ${entry.title}`, `Fetching ${entry.mpd}…`);
  const [mpdResp, rigData] = await Promise.all([
    fetch(entry.mpd),
    entry.rig ? fetch(entry.rig).then((r) => (r.ok ? r.json() : null)).catch(() => null) : Promise.resolve(null),
  ]);
  if (!mpdResp.ok) throw new Error(`Failed to fetch ${entry.mpd} (HTTP ${mpdResp.status})`);
  const mpdText = await mpdResp.text();
  await loadMPDText(mpdText, entry.title, rigData, entry.default_cam || [-38, 20]);
}

function setupPointerControls() {
  let mode = null; // "orbit" | "pan" | "two_finger" | "pinch_release"
  let lastX = 0, lastY = 0, lastMoveTime = 0;
  let downX = 0, downY = 0, downButton = 0, downPointerType = "mouse", movedDist = 0, wasMultiTouch = false;
  let panState = null;
  let pinchState = null; // 2-finger simultaneous anchor-locked pan + zoom
  let pinchFallback = null; // fallback if canvas has no rect/anchor
  let releaseAnchor = null; // twitch-free 2 -> 1 finger release guard
  let orbitVelAz = 0, orbitVelEl = 0, lastOrbitTime = 0;
  let lastTap = null; // double-tap / double-click detector
  const activePointers = new Map();

  const clearCursorClasses = () => {
    canvas.classList.remove("orbiting", "panning");
  };

  const getTwoPointerStats = () => {
    const it = activePointers.values();
    const p0 = it.next().value;
    const p1 = it.next().value;
    return {
      midX: (p0.x + p1.x) * 0.5,
      midY: (p0.y + p1.y) * 0.5,
      sep: Math.hypot(p0.x - p1.x, p0.y - p1.y),
    };
  };

  const beginPanAt = (clientX, clientY) => {
    cancelCamMotion();
    state.autoSpin = false;
    document.getElementById("autoSpinBtn").classList.remove("active");
    state.zoomCache = null;
    const anchor = resolveCursorPlanePoint(clientX, clientY);
    if (!anchor) {
      panState = null;
      return;
    }
    panState = {
      eye0: [...state.cam.eye],
      target0: [...state.cam.target],
      forward0: [...anchor.ray.forward],
      point0: [...anchor.point],
      depth0: anchor.depth,
    };
  };

  /**
   * Lock onto the 3D point directly between the user's two fingers (exact hit on brick
   * or camera-parallel plane through the nearest LEGO part to the midpoint).
   * Throughout the 2-finger gesture, moving the midpoint pans 1:1 on that plane while
   * spreading/pinching zooms smoothly around that exact anchored point simultaneously.
   */
  const beginTwoFingerGesture = () => {
    cancelCamMotion();
    state.autoSpin = false;
    document.getElementById("autoSpinBtn").classList.remove("active");
    state.zoomCache = null;
    orbitVelAz = 0;
    orbitVelEl = 0;
    panState = null;
    releaseAnchor = null;
    wasMultiTouch = true;
    mode = "two_finger";
    clearCursorClasses();

    const { midX, midY, sep } = getTwoPointerStats();
    const anchor = resolveCursorPlanePoint(midX, midY);
    if (anchor) {
      pinchState = {
        anchor: [...anchor.point],
        depth0: anchor.depth,
        forward0: [...anchor.ray.forward],
        sep0: Math.max(sep, 18),
        rawSep0: sep,
      };
      pinchFallback = null;
    } else {
      pinchState = null;
      pinchFallback = { midX, midY, sep: Math.max(sep, 18) };
    }
  };

  const zoomAtClientPos = (clientX, clientY, factor, useCache = true) => {
    cancelCamMotion();
    const now = performance.now();
    let anchorPoint = null;

    if (
      useCache &&
      state.zoomCache &&
      !state.autoSpin &&
      !state.demoAnim &&
      now - state.zoomCache.time < 220 &&
      Math.hypot(clientX - state.zoomCache.x, clientY - state.zoomCache.y) < 4
    ) {
      anchorPoint = state.zoomCache.point;
      state.zoomCache.time = now;
    } else {
      const resolved = resolveCursorPlanePoint(clientX, clientY);
      if (resolved) {
        anchorPoint = resolved.point;
        state.zoomCache = { x: clientX, y: clientY, time: now, point: anchorPoint };
      }
    }

    const minDist = Math.max(0.08, state.bounds.radius * 0.08);
    const maxDist = Math.max(6.0, state.bounds.radius * 12);

    if (!anchorPoint) {
      state.cam.dist = Math.max(minDist, Math.min(maxDist, state.cam.dist * factor));
      updateCameraEye();
      return;
    }

    const eye = state.cam.eye;
    const target = state.cam.target;
    let fx = target[0] - eye[0], fy = target[1] - eye[1], fz = target[2] - eye[2];
    const flen = Math.hypot(fx, fy, fz) || 1;
    fx /= flen; fy /= flen; fz /= flen;

    const dPlane =
      (anchorPoint[0] - eye[0]) * fx +
      (anchorPoint[1] - eye[1]) * fy +
      (anchorPoint[2] - eye[2]) * fz;

    if (dPlane <= 0.02) {
      state.cam.dist = Math.max(minDist, Math.min(maxDist, state.cam.dist * factor));
      updateCameraEye();
      return;
    }

    // Re-parameterize target onto the anchor's depth plane (0px visual jump), then scale
    // camera distance toward anchorPoint so anchorPoint stays 100% locked under the cursor.
    const tx = eye[0] + fx * dPlane;
    const ty = eye[1] + fy * dPlane;
    const tz = eye[2] + fz * dPlane;

    const newDist = Math.max(minDist, Math.min(maxDist, dPlane * factor));
    const ratio = newDist / dPlane;

    const nextTarget = clampTargetToBounds([
      anchorPoint[0] + ratio * (tx - anchorPoint[0]),
      anchorPoint[1] + ratio * (ty - anchorPoint[1]),
      anchorPoint[2] + ratio * (tz - anchorPoint[2]),
    ]);

    state.cam.dist = newDist;
    state.cam.target = nextTarget;
    updateCameraEye();
  };

  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  // Prevent native browser middle-click autoscroll icon on Windows/Linux
  canvas.addEventListener("mousedown", (e) => {
    if (e.button === 1) e.preventDefault();
  });
  canvas.addEventListener("auxclick", (e) => {
    if (e.button === 1) e.preventDefault();
  });
  // Prevent iOS Safari native page pinch-zoom / elastic bounce on the 3D canvas
  for (const evName of ["gesturestart", "gesturechange", "gestureend"]) {
    canvas.addEventListener(evName, (e) => e.preventDefault(), { passive: false });
  }
  canvas.addEventListener("touchstart", (e) => {
    if (e.touches.length >= 2) e.preventDefault();
  }, { passive: false });
  canvas.addEventListener("touchmove", (e) => {
    e.preventDefault();
  }, { passive: false });

  canvas.addEventListener("pointerdown", (e) => {
    if (e.button === 1) e.preventDefault();
    try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY, pointerType: e.pointerType });
    state.zoomCache = null;
    cancelCamMotion();

    if (activePointers.size === 1) {
      const isPan = e.button === 1 || e.button === 2 || e.shiftKey;
      mode = isPan ? "pan" : "orbit";
      lastX = downX = e.clientX;
      lastY = downY = e.clientY;
      lastMoveTime = performance.now();
      downButton = e.button;
      downPointerType = e.pointerType || "mouse";
      movedDist = 0;
      wasMultiTouch = false;
      orbitVelAz = 0;
      orbitVelEl = 0;
      lastOrbitTime = 0;
      pinchState = null;
      pinchFallback = null;
      releaseAnchor = null;
      clearCursorClasses();
      if (isPan) {
        canvas.classList.add("panning");
        beginPanAt(e.clientX, e.clientY);
      } else {
        canvas.classList.add("orbiting");
        panState = null;
      }
    } else if (activePointers.size === 2) {
      beginTwoFingerGesture();
    }
  });

  canvas.addEventListener("pointermove", (e) => {
    if (!activePointers.has(e.pointerId)) return;
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY, pointerType: e.pointerType });

    if (mode === "two_finger" && activePointers.size >= 2) {
      const { midX, midY, sep } = getTwoPointerStats();
      const minDist = Math.max(0.08, state.bounds.radius * 0.08);
      const maxDist = Math.max(6.0, state.bounds.radius * 12);

      if (pinchState) {
        if (pinchState.rawSep0 < 20 && sep >= 20) {
          pinchState.sep0 = sep;
          pinchState.rawSep0 = sep;
        }
        const scale = sep > 10 ? Math.max(0.08, Math.min(12, pinchState.sep0 / sep)) : 1;
        const dNew = Math.max(minDist, Math.min(maxDist, pinchState.depth0 * scale));
        const ray = computeClientRay(midX, midY);
        if (ray) {
          const f = pinchState.forward0;
          const a = pinchState.anchor;
          const denom = Math.max(0.2, ray.dir[0] * f[0] + ray.dir[1] * f[1] + ray.dir[2] * f[2]);
          const t = dNew / denom;
          // Exact closed-form lock: anchor projects to current (midX, midY) at depth dNew
          const eyeX = a[0] - ray.dir[0] * t;
          const eyeY = a[1] - ray.dir[1] * t;
          const eyeZ = a[2] - ray.dir[2] * t;
          const rawTarget = [
            eyeX + f[0] * dNew,
            eyeY + f[1] * dNew,
            eyeZ + f[2] * dNew,
          ];
          state.cam.dist = dNew;
          state.cam.target = clampTargetToBounds(rawTarget);
          updateCameraEye();
        }
      } else if (pinchFallback) {
        const dxMid = midX - pinchFallback.midX;
        const dyMid = midY - pinchFallback.midY;
        if (sep > 10 && pinchFallback.sep > 10) {
          state.cam.dist = Math.max(minDist, Math.min(maxDist, state.cam.dist * (pinchFallback.sep / sep)));
        }
        const panScale = state.cam.dist * 0.0014;
        const az = (state.cam.azDeg * Math.PI) / 180;
        const rightX = Math.cos(az), rightZ = -Math.sin(az);
        state.cam.target = clampTargetToBounds([
          state.cam.target[0] - rightX * dxMid * panScale,
          state.cam.target[1] + dyMid * panScale,
          state.cam.target[2] - rightZ * dxMid * panScale,
        ]);
        updateCameraEye();
        pinchFallback = { midX, midY, sep: Math.max(sep, 10) };
      }
      return;
    }

    if (mode === "pinch_release" && activePointers.size === 1 && releaseAnchor) {
      const now = performance.now();
      const dragFromRelease = Math.hypot(e.clientX - releaseAnchor.x, e.clientY - releaseAnchor.y);
      if (now - releaseAnchor.time < 140 || dragFromRelease < 14) {
        return;
      }
      // User intentionally kept dragging with one remaining finger -> smoothly resume orbit
      mode = "orbit";
      lastX = e.clientX;
      lastY = e.clientY;
      lastMoveTime = now;
      releaseAnchor = null;
      return;
    }

    if (activePointers.size !== 1) return;

    const now = performance.now();
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    const dtSec = Math.max(0.004, Math.min(0.08, (now - lastMoveTime) / 1000));
    lastX = e.clientX;
    lastY = e.clientY;
    lastMoveTime = now;
    movedDist += Math.hypot(dx, dy);

    if (mode === "orbit") {
      state.autoSpin = false;
      document.getElementById("autoSpinBtn").classList.remove("active");
      let azScale = 0.45;
      let elScale = 0.38;
      if (e.pointerType === "touch") {
        const w = Math.max(300, canvas.getBoundingClientRect().width || 390);
        azScale = Math.max(0.46, Math.min(0.66, 220 / w));
        elScale = azScale * 0.82;
      }
      const dAz = -dx * azScale;
      const dEl = dy * elScale;
      state.cam.azDeg += dAz;
      state.cam.elDeg = Math.max(-80, Math.min(84, state.cam.elDeg + dEl));
      updateCameraEye();

      if (e.pointerType === "touch") {
        const instAz = Math.max(-420, Math.min(420, dAz / dtSec));
        const instEl = Math.max(-320, Math.min(320, dEl / dtSec));
        orbitVelAz = orbitVelAz * 0.38 + instAz * 0.62;
        orbitVelEl = orbitVelEl * 0.38 + instEl * 0.62;
        lastOrbitTime = now;
      }
    } else if (mode === "pan") {
      if (panState) {
        const ray = computeClientRay(e.clientX, e.clientY, panState.eye0, panState.target0);
        if (ray) {
          const denom =
            ray.dir[0] * panState.forward0[0] +
            ray.dir[1] * panState.forward0[1] +
            ray.dir[2] * panState.forward0[2];
          if (denom > 0.15) {
            const t = panState.depth0 / denom;
            const p1x = panState.eye0[0] + ray.dir[0] * t;
            const p1y = panState.eye0[1] + ray.dir[1] * t;
            const p1z = panState.eye0[2] + ray.dir[2] * t;
            state.cam.target = clampTargetToBounds([
              panState.target0[0] + (panState.point0[0] - p1x),
              panState.target0[1] + (panState.point0[1] - p1y),
              panState.target0[2] + (panState.point0[2] - p1z),
            ]);
            updateCameraEye();
          }
        }
      } else {
        const panScale = state.cam.dist * 0.0014;
        const az = (state.cam.azDeg * Math.PI) / 180;
        const rightX = Math.cos(az), rightZ = -Math.sin(az);
        state.cam.target = clampTargetToBounds([
          state.cam.target[0] - rightX * dx * panScale,
          state.cam.target[1] + dy * panScale,
          state.cam.target[2] - rightZ * dx * panScale,
        ]);
        updateCameraEye();
      }
    }
  });

  const endPtr = (e) => {
    const isTouch = (e.pointerType || downPointerType) === "touch";
    const tapSlop = isTouch ? 12 : 6;
    const isClick =
      e.type === "pointerup" &&
      !wasMultiTouch &&
      activePointers.size === 1 &&
      downButton === 0 &&
      movedDist < tapSlop &&
      Math.hypot(e.clientX - downX, e.clientY - downY) < tapSlop;

    const wasTouchOrbit =
      e.type === "pointerup" &&
      isTouch &&
      mode === "orbit" &&
      !wasMultiTouch &&
      !isClick;

    activePointers.delete(e.pointerId);

    if (activePointers.size === 1 && mode === "two_finger") {
      // Smooth twitch-free guard while lifting two fingers sequentially
      const rem = activePointers.values().next().value;
      mode = "pinch_release";
      pinchState = null;
      pinchFallback = null;
      releaseAnchor = { x: rem.x, y: rem.y, time: performance.now() };
      return;
    }

    if (activePointers.size === 2 && mode === "two_finger") {
      // Re-anchor cleanly if a 3rd finger was lifted leaving 2 fingers
      beginTwoFingerGesture();
      return;
    }

    if (activePointers.size === 0) {
      if (wasTouchOrbit && performance.now() - lastOrbitTime < 90) {
        if (Math.hypot(orbitVelAz, orbitVelEl) > 12) {
          state.camVel.az = orbitVelAz;
          state.camVel.el = orbitVelEl;
        }
      }
      mode = null;
      panState = null;
      pinchState = null;
      pinchFallback = null;
      releaseAnchor = null;
      orbitVelAz = 0;
      orbitVelEl = 0;
      clearCursorClasses();
    }

    if (isClick) {
      const now = performance.now();
      const maxDblDist = isTouch ? 34 : 14;
      const isDoubleTap =
        lastTap &&
        now - lastTap.time <= 320 &&
        Math.hypot(e.clientX - lastTap.x, e.clientY - lastTap.y) <= maxDblDist;

      const picked = pickAtClientPos(e.clientX, e.clientY);
      if (isDoubleTap) {
        lastTap = null;
        if (picked) {
          focusPart(picked, true);
        } else {
          state.autoSpin = false;
          document.getElementById("autoSpinBtn").classList.remove("active");
          fitCameraToBounds(state.defaultCam[0], state.defaultCam[1], true);
        }
      } else {
        lastTap = { time: now, x: e.clientX, y: e.clientY };
      }
    }
  };
  canvas.addEventListener("pointerup", endPtr);
  canvas.addEventListener("pointercancel", endPtr);

  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    let deltaPx = e.deltaY;
    if (e.deltaMode === 1) deltaPx *= 16;
    else if (e.deltaMode === 2) deltaPx *= 120;
    deltaPx = Math.max(-350, Math.min(350, deltaPx));
    const factor = Math.exp(deltaPx * 0.0011);
    zoomAtClientPos(e.clientX, e.clientY, factor, true);
  }, { passive: false });
}

function setupUIHandlers() {
  modelSelect.addEventListener("change", () => {
    loadCatalogModel(modelSelect.value).catch((err) => showOverlay("Load Error", err.message, true));
  });

  panelToggleBtn.addEventListener("click", () => {
    setInspectorCollapsed(!inspectorPanel.classList.contains("collapsed"));
  });
  if (panelCloseBtn) {
    panelCloseBtn.addEventListener("click", () => setInspectorCollapsed(true));
  }
  if (fitViewBtn) {
    fitViewBtn.addEventListener("click", () => {
      state.autoSpin = false;
      document.getElementById("autoSpinBtn").classList.remove("active");
      fitCameraToBounds(state.defaultCam[0], state.defaultCam[1], true);
    });
  }
  if (panelSnapshotBtn) {
    panelSnapshotBtn.addEventListener("click", () => {
      state.takeScreenshot = true;
    });
  }

  partCardClose.addEventListener("click", clearSelection);
  partHighlightAllBtn.addEventListener("click", () => {
    if (!state.selectedPart) return;
    state.highlightAllSame = !state.highlightAllSame;
    partHighlightAllBtn.classList.toggle("active", state.highlightAllSame);
    rebuildSelectionSet();
  });
  partFocusBtn.addEventListener("click", () => {
    if (!state.selectedPart) return;
    focusPart(state.selectedPart, true);
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") clearSelection();
  });

  document.querySelectorAll(".preset-btn[data-cam]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [az, el] = btn.dataset.cam.split(",").map(Number);
      state.autoSpin = false;
      document.getElementById("autoSpinBtn").classList.remove("active");
      fitCameraToBounds(az, el, true);
      if (isMobileViewport()) setInspectorCollapsed(true);
    });
  });

  const autoSpinBtn = document.getElementById("autoSpinBtn");
  autoSpinBtn.addEventListener("click", () => {
    state.autoSpin = !state.autoSpin;
    autoSpinBtn.classList.toggle("active", state.autoSpin);
  });

  const demoBtn = document.getElementById("demoAnimBtn");
  demoBtn.addEventListener("click", () => {
    state.demoAnim = !state.demoAnim;
    demoBtn.textContent = state.demoAnim ? "Pause Demo" : "Play Demo";
  });

  document.getElementById("resetRigBtn").addEventListener("click", () => {
    state.demoAnim = false;
    demoBtn.textContent = "Play Demo";
    if (state.rigDef) {
      for (const s of state.rigDef.sliders) state.sliders[s.id] = s.default ?? 0;
      syncRigSlidersDOM();
      state.dirtyTransforms = true;
    }
  });

  pieceSlider.addEventListener("input", () => {
    state.buildAnim = false;
    document.getElementById("playBuildBtn").textContent = "Animate Build";
    state.visiblePieces = parseInt(pieceSlider.value, 10);
    pieceSliderVal.textContent = `${state.visiblePieces} / ${state.scene ? state.scene.leafParts.length : 0}`;
    state.dirtyInstances = true;
  });

  explodeSlider.addEventListener("input", () => {
    state.explode = parseFloat(explodeSlider.value) / 100;
    explodeVal.textContent = `${explodeSlider.value}%`;
    state.dirtyTransforms = true;
  });

  const playBuildBtn = document.getElementById("playBuildBtn");
  playBuildBtn.addEventListener("click", () => {
    if (!state.scene) return;
    state.buildAnim = !state.buildAnim;
    if (state.buildAnim && state.visiblePieces >= state.scene.leafParts.length) {
      state.visiblePieces = 1;
    }
    playBuildBtn.textContent = state.buildAnim ? "Pause Build" : "Animate Build";
  });

  document.getElementById("resetAsmBtn").addEventListener("click", () => {
    if (!state.scene) return;
    state.buildAnim = false;
    playBuildBtn.textContent = "Animate Build";
    state.visiblePieces = state.scene.leafParts.length;
    state.explode = 0;
    pieceSlider.value = String(state.visiblePieces);
    pieceSliderVal.textContent = `${state.visiblePieces} / ${state.scene.leafParts.length}`;
    explodeSlider.value = "0";
    explodeVal.textContent = "0%";
    state.dirtyTransforms = true;
  });

  document.getElementById("optShadows").addEventListener("change", (e) => (state.engine.options.shadows = e.target.checked));
  document.getElementById("optEdges").addEventListener("change", (e) => (state.engine.options.edges = e.target.checked));
  document.getElementById("optFloor").addEventListener("change", (e) => (state.engine.options.floor = e.target.checked));
  document.getElementById("optXray").addEventListener("change", (e) => (state.engine.options.xray = e.target.checked));

  const expSlider = document.getElementById("expSlider");
  const expVal = document.getElementById("expVal");
  expSlider.addEventListener("input", () => {
    const v = parseInt(expSlider.value, 10) / 100;
    state.engine.options.exposure = v;
    expVal.textContent = v.toFixed(2);
  });

  document.getElementById("screenshotBtn").addEventListener("click", () => {
    state.takeScreenshot = true;
  });

  // Local .mpd / .ldr file picker & drag-and-drop!
  const handleFile = async (file) => {
    if (!file) return;
    const text = await file.text();
    await loadMPDText(text, `Local File: ${file.name}`, null, [-38, 20]);
  };
  document.getElementById("localFileInput").addEventListener("change", (e) => {
    handleFile(e.target.files[0]).catch((err) => showOverlay("Parse Error", err.message, true));
  });
  const dropTarget = document.getElementById("dropTarget");
  dropTarget.addEventListener("dragover", (e) => e.preventDefault());
  dropTarget.addEventListener("drop", (e) => {
    e.preventDefault();
    const f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) handleFile(f).catch((err) => showOverlay("Parse Error", err.message, true));
  });

  // Swipe down on the mobile Inspector sheet handle bar to close it smoothly
  const sheetBar = inspectorPanel.querySelector(".v-panel-sheet-bar");
  if (sheetBar) {
    let sheetStartY = 0;
    let sheetDragging = false;
    sheetBar.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button")) return;
      sheetStartY = e.clientY;
      sheetDragging = true;
    });
    sheetBar.addEventListener("pointermove", (e) => {
      if (!sheetDragging) return;
      if (e.clientY - sheetStartY > 42) {
        sheetDragging = false;
        setInspectorCollapsed(true);
      }
    });
    const endSheet = () => { sheetDragging = false; };
    sheetBar.addEventListener("pointerup", endSheet);
    sheetBar.addEventListener("pointercancel", endSheet);
  }
}

function evalDemoKeyframe(keyframes, t) {
  if (!keyframes || !keyframes.length) return 0;
  const dur = keyframes[keyframes.length - 1][0] || 1;
  const u = ((t % dur) + dur) % dur;
  for (let i = 0; i < keyframes.length - 1; i++) {
    const [t0, v0] = keyframes[i];
    const [t1, v1] = keyframes[i + 1];
    if (u >= t0 && u <= t1) {
      const f = t1 > t0 ? (u - t0) / (t1 - t0) : 0;
      const smooth = f * f * (3 - 2 * f);
      return v0 + (v1 - v0) * smooth;
    }
  }
  return keyframes[0][1];
}

function startRenderLoop() {
  let prev = performance.now();
  let frames = 0, fpsTimer = prev;

  function tick(now) {
    const dt = Math.min(0.05, (now - prev) / 1000);
    prev = now;

    if (state.camAnim) {
      const a = state.camAnim;
      const u = Math.min(1, (now - a.startTime) / Math.max(1, a.duration));
      const e = 1 - Math.pow(1 - u, 3);
      state.cam.target = [
        a.fromTarget[0] + (a.toTarget[0] - a.fromTarget[0]) * e,
        a.fromTarget[1] + (a.toTarget[1] - a.fromTarget[1]) * e,
        a.fromTarget[2] + (a.toTarget[2] - a.fromTarget[2]) * e,
      ];
      state.cam.dist = a.fromDist + (a.toDist - a.fromDist) * e;
      state.cam.azDeg = a.fromAz + (a.toAz - a.fromAz) * e;
      state.cam.elDeg = a.fromEl + (a.toEl - a.fromEl) * e;
      updateCameraEye();
      if (u >= 1) state.camAnim = null;
    } else if (Math.abs(state.camVel.az) > 0.35 || Math.abs(state.camVel.el) > 0.35) {
      state.cam.azDeg += state.camVel.az * dt;
      state.cam.elDeg = Math.max(-80, Math.min(84, state.cam.elDeg + state.camVel.el * dt));
      const decay = Math.exp(-dt * 8.5);
      state.camVel.az *= decay;
      state.camVel.el *= decay;
      if (Math.abs(state.camVel.az) < 0.35) state.camVel.az = 0;
      if (Math.abs(state.camVel.el) < 0.35) state.camVel.el = 0;
      updateCameraEye();
    } else if (state.autoSpin) {
      state.cam.azDeg = (state.cam.azDeg + dt * 22) % 360;
      updateCameraEye();
    }

    if (state.demoAnim && state.rigDef && state.rigDef.demo) {
      state.demoT += dt;
      for (const s of state.rigDef.sliders) {
        const kf = state.rigDef.demo[s.id];
        if (kf) state.sliders[s.id] = evalDemoKeyframe(kf, state.demoT);
      }
      syncRigSlidersDOM();
      state.dirtyTransforms = true;
    }

    if (state.buildAnim && state.scene) {
      const total = state.scene.leafParts.length;
      state.buildAccum += dt * Math.max(25, total / 7.5);
      if (state.buildAccum >= 1) {
        const step = Math.floor(state.buildAccum);
        state.buildAccum -= step;
        state.visiblePieces = Math.min(total, state.visiblePieces + step);
        pieceSlider.value = String(state.visiblePieces);
        pieceSliderVal.textContent = `${state.visiblePieces} / ${total}`;
        state.dirtyInstances = true;
        if (state.visiblePieces >= total) {
          state.buildAnim = false;
          document.getElementById("playBuildBtn").textContent = "Animate Build";
        }
      }
    }

    if (state.scene && state.dirtyTransforms) {
      updateSceneTransforms(state.scene, state.rigDef, state.sliders, state.explode, null);
      state.dirtyTransforms = false;
      state.dirtyInstances = true;
    }
    if (state.scene && state.dirtyInstances) {
      state.engine.updateInstances(state.scene.leafParts, state.visiblePieces, state.colors, state.selectedIndices);
      hudStats.textContent = `${state.engine.stats.pieces.toLocaleString()} pieces · ${state.engine.stats.triangles.toLocaleString()} triangles · ${state.engine.stats.drawCalls} instanced batches`;
      state.dirtyInstances = false;
    }

    if (state.scene) {
      state.engine.render(state.cam, state.bounds);
    }

    if (state.takeScreenshot) {
      state.takeScreenshot = false;
      const a = document.createElement("a");
      a.download = `${(modelSelect.value || "lego_model")}_webgpu.png`;
      a.href = canvas.toDataURL("image/png");
      a.click();
    }

    frames++;
    if (now - fpsTimer >= 500) {
      const fps = Math.round((frames * 1000) / (now - fpsTimer));
      fpsBadge.textContent = `${fps} FPS`;
      frames = 0;
      fpsTimer = now;
    }

    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

async function boot() {
  // Collapse the Inspector drawer by default on smartphones so 100% of the 3D canvas is open
  setInspectorCollapsed(isMobileViewport());

  try {
    state.engine = new WebGPULegoEngine(canvas);
    await state.engine.init();
    gpuBadge.textContent = `WebGPU · ${state.engine.adapterInfo}`;
    gpuBadge.classList.add("ok");
  } catch (err) {
    gpuBadge.textContent = "WebGPU Unavailable";
    showOverlay(
      "WebGPU Required",
      `${err.message}<br><br>Please open this page in a WebGPU-enabled browser (Chrome 113+, Edge 113+, Safari 26+, or Firefox Nightly with WebGPU enabled) over HTTPS or localhost.`,
      true
    );
    return;
  }

  setupPointerControls();
  setupUIHandlers();

  try {
    const [colorsResp, catResp, partsCatData] = await Promise.all([
      fetch("colors.json"),
      fetch("models_catalog.json"),
      fetch("parts_catalog.json").then((r) => (r.ok ? r.json() : { byKey: {}, byPart: {} })).catch(() => ({ byKey: {}, byPart: {} })),
    ]);
    state.colors = await colorsResp.json();
    state.catalog = await catResp.json();
    state.partsCatalog = partsCatData;

    modelSelect.innerHTML = "";
    let firstId = null;
    for (const col of state.catalog.collections || []) {
      const grp = document.createElement("optgroup");
      grp.label = col.title;
      for (const m of col.models || []) {
        state.catalogFlat.set(m.id, m);
        if (!firstId) firstId = m.id;
        const opt = document.createElement("option");
        opt.value = m.id;
        opt.textContent = `${m.title} (${m.pieces} pcs)`;
        grp.appendChild(opt);
      }
      modelSelect.appendChild(grp);
    }

    const params = new URLSearchParams(location.search);
    const customMpd = params.get("mpd");
    const reqModel = params.get("model");
    if (customMpd) {
      const [mpdResp, rigData] = await Promise.all([
        fetch(customMpd),
        params.get("rig") ? fetch(params.get("rig")).then((r) => (r.ok ? r.json() : null)).catch(() => null) : Promise.resolve(null),
      ]);
      const text = await mpdResp.text();
      await loadMPDText(text, customMpd.split("/").pop(), rigData);
    } else if (reqModel && state.catalogFlat.has(reqModel)) {
      await loadCatalogModel(reqModel);
    } else if (firstId) {
      await loadCatalogModel(firstId);
    } else {
      showOverlay("No Models Found", "Drop any LDraw .mpd/.ldr file onto the viewport to preview it in WebGPU.");
    }
    startRenderLoop();
  } catch (err) {
    showOverlay("Startup Error", err.message, true);
  }
}

boot();
