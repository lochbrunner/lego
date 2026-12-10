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
  computeExplodeDirections,
  decodeLMSH,
  makeFallbackBoxMesh,
  parseLDrawMPD,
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

const state = {
  engine: null,
  colors: {},
  catalog: { collections: [] },
  catalogFlat: new Map(),
  partCache: new Map(), // partId -> decoded LMSH
  scene: null,
  rigDef: null,
  sliders: {},
  bounds: { min: [-1, 0, -1], max: [1, 1, 1], center: [0, 0.5, 0], radius: 1.2 },
  visiblePieces: 0,
  explode: 0,
  autoSpin: false,
  demoAnim: false,
  demoT: 0,
  buildAnim: false,
  buildAccum: 0,
  takeScreenshot: false,
  dirtyTransforms: true,
  dirtyInstances: true,
  // Orbit camera spherical coordinates around target
  cam: {
    azDeg: -38,
    elDeg: 20,
    dist: 2.8,
    target: [0, 0.5, 0],
    eye: [0, 1, 3],
  },
};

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

function fitCameraToBounds(azDeg = -38, elDeg = 20) {
  state.cam.target = [...state.bounds.center];
  state.cam.azDeg = azDeg;
  state.cam.elDeg = elDeg;
  state.cam.dist = Math.max(state.bounds.radius * 2.85, 0.7);
  updateCameraEye();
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

async function loadMPDText(mpdText, title, rigDef = null, defaultCam = [-38, 20]) {
  showOverlay(`Loading ${title}`, "Parsing LDraw .mpd hierarchy…");
  const parsed = parseLDrawMPD(mpdText);
  applyRigReparenting(parsed, rigDef);
  computeExplodeDirections(parsed);
  overlayMsg.textContent = `Fetching ${parsed.uniqueParts.length} LDraw part meshes…`;
  await ensurePartsLoaded(parsed.uniqueParts);

  state.scene = parsed;
  state.rigDef = rigDef;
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
  state.engine.updateInstances(state.scene.leafParts, state.visiblePieces, state.colors);
  state.dirtyTransforms = false;
  state.dirtyInstances = false;

  fitCameraToBounds(defaultCam[0], defaultCam[1]);
  hudTitle.textContent = title;
  hudStats.textContent = `${state.engine.stats.pieces.toLocaleString()} pieces · ${state.engine.stats.triangles.toLocaleString()} triangles · ${state.engine.stats.drawCalls} instanced batches`;
  hideOverlay();
}

async function loadCatalogModel(modelId) {
  const entry = state.catalogFlat.get(modelId);
  if (!entry) return;
  modelSelect.value = modelId;
  backLink.href = `../${entry.slug}/index.html`;
  backLink.textContent = `← Back to ${entry.slug.replace(/_/g, " ")}`;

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
  let mode = null;
  let lastX = 0, lastY = 0;
  let pinchDist = 0;
  const activePointers = new Map();

  canvas.addEventListener("contextmenu", (e) => e.preventDefault());

  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (activePointers.size === 1) {
      mode = e.button === 2 || e.shiftKey ? "pan" : "orbit";
      lastX = e.clientX; lastY = e.clientY;
    } else if (activePointers.size === 2) {
      const pts = Array.from(activePointers.values());
      pinchDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
      mode = "pinch";
    }
  });

  canvas.addEventListener("pointermove", (e) => {
    if (!activePointers.has(e.pointerId)) return;
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (mode === "pinch" && activePointers.size === 2) {
      const pts = Array.from(activePointers.values());
      const nd = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
      if (pinchDist > 1) {
        state.cam.dist = Math.max(0.25, Math.min(state.bounds.radius * 12, state.cam.dist * (pinchDist / nd)));
        updateCameraEye();
      }
      pinchDist = nd;
      return;
    }

    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX; lastY = e.clientY;

    if (mode === "orbit") {
      state.autoSpin = false;
      document.getElementById("autoSpinBtn").classList.remove("active");
      state.cam.azDeg -= dx * 0.45;
      state.cam.elDeg = Math.max(-80, Math.min(84, state.cam.elDeg + dy * 0.38));
      updateCameraEye();
    } else if (mode === "pan") {
      const panScale = state.cam.dist * 0.0014;
      const az = (state.cam.azDeg * Math.PI) / 180;
      const rightX = Math.cos(az), rightZ = -Math.sin(az);
      state.cam.target[0] -= rightX * dx * panScale;
      state.cam.target[2] -= rightZ * dx * panScale;
      state.cam.target[1] += dy * panScale;
      updateCameraEye();
    }
  });

  const endPtr = (e) => {
    activePointers.delete(e.pointerId);
    if (activePointers.size === 0) mode = null;
  };
  canvas.addEventListener("pointerup", endPtr);
  canvas.addEventListener("pointercancel", endPtr);

  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = Math.exp(e.deltaY * 0.0011);
    state.cam.dist = Math.max(0.25, Math.min(state.bounds.radius * 12, state.cam.dist * factor));
    updateCameraEye();
  }, { passive: false });
}

function setupUIHandlers() {
  modelSelect.addEventListener("change", () => {
    loadCatalogModel(modelSelect.value).catch((err) => showOverlay("Load Error", err.message, true));
  });

  document.getElementById("panelToggleBtn").addEventListener("click", () => {
    document.getElementById("inspectorPanel").classList.toggle("collapsed");
  });

  document.querySelectorAll(".preset-btn[data-cam]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [az, el] = btn.dataset.cam.split(",").map(Number);
      state.autoSpin = false;
      document.getElementById("autoSpinBtn").classList.remove("active");
      fitCameraToBounds(az, el);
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

    if (state.autoSpin) {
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
      state.engine.updateInstances(state.scene.leafParts, state.visiblePieces, state.colors);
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
    const [colorsResp, catResp] = await Promise.all([fetch("colors.json"), fetch("models_catalog.json")]);
    state.colors = await colorsResp.json();
    state.catalog = await catResp.json();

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
