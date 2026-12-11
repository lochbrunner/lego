# Functional LEGO Mechanical Machines — LDraw & Blender 5.3 Pipeline

Multi-model repository for designing realistic, functional LEGO Technic & System machines programmatically in LDraw (`.mpd`/`.ldr`), validating real-world Rebrickable part/color availability, verifying physical zero-clash buildability, simulating working mechanisms in Blender 5.3, and publishing illustrated GitHub Pages manuals + A4 PDF instructions + store-ready ordering BOMs.

## Repository Layout

- **`lib/`** — Common reusable pipeline shared across all models:
  - `colors.py` — LDraw ↔ Rebrickable ↔ BrickLink color table (including matte rubber `RUBBER_BLACK = 256`)
  - `ldraw_builder.py` — Programmatic `.mpd`/`.ldr` CAD builder, orientation matrices, and vertex-exact LDraw bounding boxes
  - `part_lookup.py` — CLI to search parts, inspect LDraw dimensions, and check real available colors
  - `build_catalog_db.py` — Builds `data/rebrickable/catalog.sqlite` from Rebrickable CSV dumps
  - `bom_validator.py` — Single-model BOM validator & exporter (BrickLink XML, Pick a Brick CSV, Rebrickable CSV, Markdown)
  - `unified_bom.py` — Multi-model unified BOM merger & interactive checklist JSON generator
  - `validate_buildability.py` — Physical buildability auditor (3D OBB SAT beam clash, connectivity, ground clearance, solid overlap)
  - `validate_connections.py` — Port-level LEGO realism & DRC verifier (stud/pin/axle/clip/U-joint physics, axial retention, frictionless-pin free-spin, mirrored-transform/duplicate checks, ground clearance, PTO continuity, multi-DOF sweeps)
  - `validate_instructions.py` — Model-agnostic instruction verifier (100% part coverage, step & substep connectivity, 2-stage trapped pre-assembly insertion check, bilingual/badge/thumbnail & pure-white render framing audits)
  - `audit_docs.py` — Published docs, bilingual purity, WebGPU viewer catalog & live headless-Chrome A4 print-manual overflow auditor
  - `render_scene.py` — Blender 5.3 studio lighting, ImportLDraw loader, camera framing, and BVH collision check
  - `blender_rig_utils.py` — Shared Blender ZYX kinematic driver, control slider, orbiting camera, and H.264 MP4 helpers
  - `instruction_renderer.py` — Progressive step-by-step Blender 5.3 Cycles instruction renderer
  - `webgpu_exporter.py` — Reusable LDraw-to-WebGPU binary mesh compiler (`LMSH` v1), PBR color table & model catalog publisher
  - `docs_site_builder.py` — Shared GitHub Pages static site, A4-landscape PDF manual, and multi-model hub builder
- **`AGENTS.md`** — General LEGO Technic/System design, instruction-engineering, and verification playbook for building new models cleanly
- **`tools/`** — Native Rust & C++ developer utilities (auto-compiled into `tools/bin/`, gitignored):
  - `lego-check/` — Zero-dependency Rust 6-DOF structural tree-shaker (`shake`, `shake-steps`), port-level DRC verifier (`check --collide`), parallel multi-pose kinematic DOF & LMSH 3D mesh collision sweeper (`sweep --collide`), and cel-shaded PPM software renderer (`inspect`) — sweeps all 148 strict 3D collision poses in ~8s
  - `lego_inspector.cpp` — Fallback C++17 triangle-exact 3D mesh collision checker & CPU cel-shaded software renderer (no Blender required)
- **`data/`** — Shared metadata & catalogs:
  - `ldraw_ports.json` — Shared single-source-of-truth LDraw stud, pin, axle, bar, clip, socket, gear, and anti-stud port table used by `tools/lego-check`
  - `rebrickable/` — Shared local Rebrickable CSV dump & SQLite catalog index (`catalog.sqlite`, gitignored)
- **`docs/`** — GitHub Pages root (deploy from `master` / `/docs`):
  - `index.html` — Auto-generated multi-model Collection Hub
  - `style.css` — Shared responsive stylesheet
  - `viewer/` — Reusable pure native **WebGPU** 3D LDraw visualizer (4× MSAA PBR GGX, 2048×2048 PCF shadows, live kinematic rig sliders, assembly scrubber, exploded view, drag-and-drop `.mpd`/`.ldr`)
  - `<model_slug>/` — Per-model landing page, interactive step viewer, parts checklist, `.mpd` models, downloadable BOMs, and printable PDF
- **`scripts/`** — Automation scripts:
  - `verify_all.py` — Unified local dev & CI verification suite (strict BOM, DRC, 6-DOF tree-shake report, 148-pose parallel Rust 3D mesh collision sweep, instruction/render & headless-Chrome docs audit, 9-panel visual audit contact sheet)
  - `render_on_g2.sh` — Turnkey GCP Spot `g2-standard-4` (1× NVIDIA L4) Blender Cycles OptiX render runner with 3-layer guaranteed immediate VM deletion
- **Model Folders (one dedicated root folder per machine):**
  - **`fendt_dieselross/`** — Classic 1950s Fendt Dieselross F24 + clutched *Mähbalken* & 4 interchangeable rear implements (1,234 pcs, 5 books, 84 steps, EN & DE)
    - `fendt/`, `implements/` — Tractor & implement Python LDraw generators
    - `models/` — Tracked LDraw `.mpd` source models
    - `bom/` — Tracked validated BOMs (individual + unified collection)
    - `sim/` — Local rigged Blender 5.3 `.blend` scenes (gitignored)
    - `renders/` — Local studio renders & 1280×720 HD YouTube showcase `.mp4` (gitignored)

## Adding a New Model (e.g., Cranes or Construction Equipment)

1. Read [`AGENTS.md`](AGENTS.md) for the mechanical, instruction-design, and verification checklist.
2. Create a dedicated folder at repo root (e.g., `tower_crane/` with `models/`, `bom/`, `sim/`, `renders/`).
3. Import shared primitives from `lib/` (`lib.ldraw_builder`, `lib.colors`, `lib.unified_bom`, `lib.instruction_renderer`, `lib.docs_site_builder`, `lib.blender_rig_utils`).
4. Validate with `tools/bin/lego-check` (`check`, `shake`, `sweep --collide`), `lib/validate_instructions.py`, and `lib/audit_docs.py`, then run your model's `build_docs.py` — `lib.docs_site_builder` automatically publishes `docs/<model_slug>/` and adds the model card to `docs/index.html`.

## Coordinate Convention

- LDraw coordinates (in LDU, `1 LDU = 0.4 mm`, `1 stud = 20 LDU`, `1 plate = 8 LDU`, `1 brick = 24 LDU`):
  - `+X`: right
  - `-Y`: up (`+Y` is down)
  - `-Z`: front (maps to Blender `-Y`)

## Local Development & Automated Verification

`scripts/verify_all.py` runs the full physical & kinematic validation loop locally (auto-compiling the zero-dependency Rust verifier `tools/lego-check` on first run, with automatic fallback to Python + `tools/lego_inspector.cpp`) and is enforced automatically on every push/PR via `.github/workflows/verify.yml`:

```bash
# Fast inner-loop check (~8s): rebuild + strict BOM + rest 3D collisions + 6-DOF shake + coverage
python3 scripts/verify_all.py --fast

# Targeted Rust mechanism sweep (<0.5s): check just one model & slider (e.g. Pitman crank or Zapfwelle lift)
tools/bin/lego-check sweep fendt_dieselross/models/fendt_dieselross.mpd --rig docs/fendt_dieselross/data/rig_tractor.json --collide --dof drive_deg
tools/bin/lego-check shake fendt_dieselross/models/fendt_dieselross.mpd --rig docs/fendt_dieselross/data/rig_tractor.json --verbose

# Generate a 9-panel labeled visual audit contact sheet in ~3s (CPU renderer, no Blender needed!)
python3 scripts/verify_all.py --no-build --no-dof --render-sheet audit_sheet.png

# Full pre-push verification (148-pose parallel Rust strict 3D collision sweep + instructions + Chrome docs audit)
python3 scripts/verify_all.py
```

## Quick Commands

```bash
# Search parts & inspect exact LDraw bounding boxes + real available colors
python3 lib/part_lookup.py search "crane"
python3 lib/part_lookup.py info 70695

# Rebuild all 9 Fendt Dieselross + Implement LDraw .mpd models
python3 fendt_dieselross/build.py --all

# Audit physical buildability, 6-DOF structural tree-shaking & port-level realism (Rust + Python)
python3 lib/validate_buildability.py fendt_dieselross/models/*.mpd
tools/bin/lego-check check --collide fendt_dieselross/models/*.mpd
tools/bin/lego-check shake fendt_dieselross/models/fendt_dieselross.mpd --rig docs/fendt_dieselross/data/rig_tractor.json

# Rebuild unified ordering BOM + GitHub Pages site + A4-landscape PDF manual
python3 fendt_dieselross/build_bom.py
python3 fendt_dieselross/build_docs.py

# Embed a YouTube showcase video ID into the Fendt GitHub Pages landing page
python3 fendt_dieselross/build_docs.py --youtube-id <YOUTUBE_ID> --skip-pdf

# Render everything on a Spot GCP g2-standard-4 (1x NVIDIA L4 OptiX GPU) with guaranteed auto-deletion
./scripts/render_on_g2.sh --project <YOUR_GCP_PROJECT> --rebuild-docs
# Or run specific jobs / clean up any stale VMs:
./scripts/render_on_g2.sh --project <YOUR_GCP_PROJECT> --jobs tractor,implements,instructions
./scripts/render_on_g2.sh --project <YOUR_GCP_PROJECT> --cleanup-stale

# Rig & render locally in Blender (automatically uses OptiX/CUDA GPU if present, CPU fallback)
blender --background --python fendt_dieselross/rig_tractor.py
blender --background --python fendt_dieselross/rig_implements.py -- all --samples 64
blender --background --python fendt_dieselross/render_instructions.py
blender --background fendt_dieselross/sim/fendt_dieselross_rigged.blend --python fendt_dieselross/render_video.py

# Preview the GitHub Pages site + live WebGPU 3D viewer locally
python3 -m http.server 8000 --directory docs
# Open http://localhost:8000/ or http://localhost:8000/viewer/index.html?model=fendt_dieselross

# Export any new model's .mpd files for the reusable WebGPU viewer
python3 lib/webgpu_exporter.py --slug <model_slug> <model_slug>/models/*.mpd

# Rebuild shared Rebrickable SQLite catalog after updating CSVs
python3 lib/build_catalog_db.py
```
