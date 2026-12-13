# LEGO Technic & System Engineering Playbook (`AGENTS.md`)

Guidance for designing, validating, documenting, and publishing programmatic LDraw LEGO models in this repository. Follow these rules on every new model and refactor to prevent recurring mechanical, assembly-order, instruction-clarity, and rendering defects **before** publishing.

---

## 1. Repository Architecture & Conventions

- **Shared pipeline (`lib/`, `tools/`, `scripts/`):** Keep all shared tooling model-agnostic. Never hardcode model-specific submodel names inside `lib/` — use generic part comment tags (`"loose cargo"`, `"telescoping"`, `"ground tool"`, `"outrigger"`, `"stabilizer"`) and config dataclasses instead.
- **One folder per model at repo root:** Create `<model_slug>/` with `models/` (tracked `.mpd`), `bom/` (tracked ordering files), `build.py`, `build_bom.py`, `render_instructions.py`, `build_docs.py`, and optional Blender rig/render scripts (`sim/` and `renders/` stay gitignored).
- **Published site (`docs/`):** Static GitHub Pages output under `docs/<model_slug>/`, shared WebGPU 3D viewer under `docs/viewer/`, and auto-updated Collection Hub at `docs/index.html` / `docs/index_de.html`.
- **LDraw coordinate system (`1 LDU = 0.4 mm`):**
  - `1 stud = 20 LDU`, `1 plate = 8 LDU`, `1 brick = 24 LDU`
  - `+X` = right, `-Y` = up (`+Y` = down, ground plane `Y = 0`), `-Z` = front.

---

## 2. Mechanical & Structural Design Rules

### 2.1 Never Guess LDraw Part Origins, Axes, or Hole Positions
- **Failure mode:** Placing a Technic frame, slope, angled connector, or clip assuming symmetry or brick-style origin leads to off-grid pins, stud clashes, or inverted geometry.
- **How to avoid:** Before using any unfamiliar part, run `python3 lib/part_lookup.py info <part>` and inspect its LDraw `.dat` bounding box and local axes (e.g., curved/cheese slopes often have their origin at the *bottom* `Y = 0` rather than the top; Technic frames only have perpendicular holes at specific spacings; connector pins/axles have asymmetric segment offsets).
- **How to spot:** `lib/validate_connections.py` checks exact extracted LDraw studs, pin holes, axle holes, clips, and sockets (`PIN_EMPTY_SEGMENT`, `STUD_CLASH`, `CLIP_EMPTY`).

### 2.2 Rigid Mounts, Load-Bearing Trusses & Intentional Pivots (No Unintended Rotation)
- **Failure mode:** Mounting a structural bracket, fender, frame section, or sub-assembly on a single frictionless pin (`3673`, `32556`, `4274`)—or hanging a heavy axle bolster, mower mount, rear fender, drawbar splice, or cowl/hood bridge on a single friction pin, a colinear 2-pin hinge line, narrow 1-stud jumper throats, or thin cantilevered plates—causes the assembly to flop, swivel, twist, or peel off under real operating or gravity loads.
- **How to avoid:**
  - Lock every rigid same-submodel load-bearing joint with **at least 2 non-colinear separated pins** (or double/triple-shear cheek plates across a 3L `6558` pin), an **axle-hole (`+` cross)** (`22961`, `32140`, `32184`), or **multi-stud wide-span clamping** (`>= 3` studs / `>= 40 LDU` peel span).
  - **Do NOT over-engineer or reinforce low-load decorative trim:** Cosmetic details that carry no significant operating force (e.g., fender passenger-seat handrails/grab bars, slender tubular rails, headlights, footplates, exhaust stacks, antennas, small gauges) should keep **authentic, slender proportions** (such as `85861` open-stud bases + slender `30374`/`87994` bars + `11090` bar-holder clips) rather than being bulked up with chunky bricks or shortened solely to satisfy conservative rigidity heuristics. Reserve structural reinforcement strictly for high-force load-bearing joints!
  - **Flush hinged doors & tailgates (avoid 1-stud hinge gaps):** Horizontal-clip bar hinges (`2540` + `61252`) offset the hinged wall outward by a full stud (`20 LDU`), creating unsightly open gaps on trailer tailgates or doors. Whenever a hinged wall should seal flush against its frame (`0 LDU` gap) while still swinging freely, pair an **end-handle plate** (`60478`, bar flush at `Z = +10`) with a **top-clip tile** (`15712`, centered directly over the wall at `Z = +10`) so the wall meets the frame cleanly at `0°` and swings away with positive clearance across the entire opening range.
  - Support load-bearing axles, bolsters, mower hitches, and heavy chassis joints with **pure-Technic double-shear box trusses** (twin vertical L-beams/frames cross-braced with Technic beams and pinned in double/triple shear across both chassis rails) rather than relying on stud pull-out tension or single-pin cantilevers.
  - Never leave a 1L pin segment (`20 LDU`) underfilled by a single half-thickness thin beam (`10 LDU`, e.g., `32017`) where vertical wiggle can occur—double-stack thin beams or fill the full `20 LDU` segment flush.
  - Reserve frictionless pins (`3673`, `32556`, `4274`) strictly for intentional **cross-submodel** kinematic hinges, cranks, rollers, and linkages. Use friction pins (`2780`, `6558`, `89678`) for rigid attachments.
  - Never insert two pins into the same pin-hole cavity (`DOUBLE_PIN_HOLE`).
- **How to spot:**
  - `tools/bin/lego-check shake <model.mpd> --rig <rig.json>` runs a **6-DOF screw-twist structural tree-shaker** that exposes undeclared `Disconnected`, `LooseSlide`, `LooseFreeSpin`, `SwivelRisk`, and `WeakStudTension` clusters—even across non-clamping `GEAR_MESH` or piston-bore links.
  - `tools/bin/lego-check stability <model.mpd> --rig <rig.json>` runs **force-weighted structural stability analysis**, ignoring lightweight decorative parts (handrails, gauges, exhausts, lights) while flagging `PIN_SEGMENT_UNDERFILLED`, `ZERO_FRICTION_SWIVEL`, `SINGLE_PIN_OVERLOAD` / `SINGLE_PIN_LOW_MARGIN` (torque vs LEGO friction-pin holding capacity), `COLINEAR_PIN_HINGE` (all chassis pins on one line with a cantilevered mass), and `STUD_THROAT_PEEL` (narrow stud throat carrying high peel moment).
  - `lib/validate_connections.py` / `lego-check check` also flags same-submodel frictionless-pin bridges as hard `ERROR` (`FRICTIONLESS_PIN_FREE_SPIN`); run with `--strict-rigidity` to surface single-half-pin stud mounts (`SINGLE_HALF_PIN_STUD_MOUNT`) and large single-friction-pin swivel risks (`SINGLE_PIN_SWIVEL_RISK`).

### 2.3 Axial Retention & Enclosed Sliding Guides on Every Shaft, Wheel, Gear, Lever & Reciprocating Blade
- **Failure mode:** A plain Technic axle seated through a round pin hole has zero axial friction—wheels, rotors, gears, and pivoting arms slide straight off the axle in real life. Even with retainers on both ends, leaving a large axial gap (`>= 10 LDU`) between retainers and bearings lets geared shafts, steering pitman axles, columns, and wheelsets walk sideways out of gear mesh or rattle visibly. Likewise, a reciprocating blade, sliding rail, or oscillating bar resting loosely on a flat track will drop straight off when folded upright or tilted.
- **How to avoid:**
  - Never leave a rotating wheel, gear, or arm on an open-ended axle outside its retainers.
  - Use a snapped axle-pin (`3749` / `43093`), sandwich every rotating shaft **flush** between two axle-gripping retainers (`32123b` half-bush, `3713` bush, gear, or axle-locked beam) tightly against its round bearing walls (`<= 5 LDU` axial play), or cap a 3L pin flush inside a `18654` round connector.
  - Enclose every reciprocating or sliding bar/blade inside a **multi-sided smooth track or keeper clasp** (e.g., tiled channel guides or flip-up bar-and-clip keepers) at `>= 2` spaced locations along its travel, maintaining positive smooth air clearance (`>= 2–4 LDU`) across the entire stroke **and** fold/tilt envelope so it glides freely without ever falling off.
  - Tag intentional sliding/telescoping hydraulic rams with `"telescoping"` or `"piston rod"` in the part comment so they are explicitly distinguished from accidental unretained axles.
- **How to spot:** `lib/validate_connections.py` Section 7c (`AXLE_NO_RETENTION`, `AXLE_ONE_SIDED_SLIP`, `AXLE_UNRETAINED_END`), `tools/bin/lego-check stability` (`AXLE_EXCESSIVE_PLAY`), plus full-DOF sweep + visual inspection of gravity retention in folded/tilted poses.

### 2.4 Structural Continuity & Seam Bridging
- **Failure mode:** Adjacent plates or beams placed edge-to-edge without an overlapping spanning plate/beam split cleanly apart under gravity, or upper/lower rails flex without vertical ties at both ends.
- **How to avoid:**
  - Bridge multi-plate decks, hoods, and beds across **both X and Z seams** using overlapping plates, tiles, or Technic beams.
  - Tie upper and lower chassis rails vertically at **both front and rear ends** plus mid-span cross-bracing.
  - Ensure every part attaches via a real mechanical joint (never rest bricks loosely on smooth tiles or hover 1 LDU away from a beam).
- **How to spot:** Real joint graph connectivity (`DISCONNECTED_ISLAND` in `lib/validate_connections.py`) + visual inspection of structural load paths.

### 2.5 Non-90° Assemblies, Universal Joints & Transforms
- **Failure mode:** Tilting a sub-assembly at an arbitrary angle without a real pivot creates impossible LEGO geometry; bending a single U-joint beyond ~21° per side causes binding/visual breakup; negative-scale mirroring creates physically non-existent left-handed parts and inverted normals.
- **How to avoid:**
  - Every non-90° rotated part MUST attach via a real pivot (`3937`/`3938` hinge, bar-in-clip, towball `2736`/`31794`, coaxial pin/axle, or U-joint).
  - For **directional ball-and-socket joints** (e.g., `31794` towball socket + `2736` axle towball), always orient the socket's **open snap-in mouth** (`local +Y` on `31794`, perpendicular to its pin holes) toward the mating towball's stem exit vector (`<= 35°` articulation cone across full DOF travel)—never route a towball stem through a closed dome cap (`180°`) or solid side wall (`90°`). When linking two orthogonal pivots (e.g., a horizontal-axis lever to a vertical-axis steering horn), insert a rigid 90° Technic transition (e.g., twin `15100` couplers) so each socket aligns axially with its own pivot!
  - For universal joints (`61903` or articulated `62519` + `2× 62520`), keep single-side bend `<= 21°` by bisecting the angle symmetrically or using a **dual U-joint + telescoping cardan shaft** whenever shaft-to-shaft distance changes across a degree of freedom.
  - **Never** mirror a part with a negative-determinant rotation matrix (`det < 0`); always use the real left/right LEGO pair (e.g., `41747` / `41748`).
- **How to spot:** `lib/validate_connections.py` and `tools/lego-check` check `ILLEGAL_TILT`, `TOWBALL_SOCKET_ORIENTATION`, `UJOINT_UNBISECTED`, `MIRRORED_TRANSFORM`, and `DUPLICATE_PART`.

### 2.6 Full-DOF Kinematic Clearances & Ground Clearance
- **Failure mode:** Models that look collision-free at rest frequently collide when steering, cranking, folding, lifting, or tipping—or droop too close to the ground (`Y = 0`) underneath axles/steering linkages.
- **How to avoid:**
  - Check steering knuckles/wheels at full left & right lock, reciprocating cranks across a full 360° cycle (every ~30–45°), and hitch/boom/arm linkages across min, mid, and max travel—both individually AND in **combined stress poses**.
  - Maintain undercarriage clearance `>= 40 LDU` (`Y <= -40`) and non-ground-tool axle endpoint clearance `>= 28 LDU` (`Y <= -28`). Tag intentional ground-contacting tools/outriggers/buckets with `"ground tool"` or `"outrigger"`.
- **How to spot:** Always run `lib/validate_connections.py --rig <rig.json> --sweep-dof --collide` (triangle-exact 3D mesh collision via `tools/lego_inspector.cpp`, skipping only verified legal LEGO joints) plus fast visual contact sheets (`scripts/verify_all.py --render-sheet`).

### 2.7 Real-World BOM Hygiene
- **Failure mode:** Designing with nonexistent `(part, color)` combinations or obsolete/ultra-rare elements makes the MOC unbuildable from BrickLink / Pick a Brick.
- **How to avoid:** Check available colors via `lib/part_lookup.py info <part>` *before* choosing colors, and always run `lib/bom_validator.py --strict` (`0` errors; minimize `WARN` rare lots). Remember that articulated U-joint subparts (`2× 62520 + 1× 62519`) automatically collapse into `1× 61903` in BOMs.

---

## 3. Building Instruction & Manual Engineering Rules

### 3.1 Zero Floating Parts in Every Step & Every Inline Sub-Step
- **Failure mode:** Early or mid-manual steps show parts hovering in mid-air because their supporting frame, bracket, or bearing is added in a later step, or a roof/deck is built right-side-up from the bottom layer downward.
- **How to avoid:**
  - Order steps strictly so every part added in a step—and every cumulative piece inside an inline `substep`—attaches immediately via a real LEGO joint to already-placed parts.
  - Postpone sub-assemblies (e.g., shafts, columns, panels) until their mounting bearings/towers are in place.
  - For roofs, hoods, and multi-plate undersides, build **upside-down** (`flip_upside_down=True` with `flip_badge="flip_down"` / `"flip_up"`) starting from the flat roof/base plates first and growing vertically layer-by-layer so every plate stacks naturally onto studs below.
- **How to spot:** `lib/validate_instructions.py` verifies 1 connected component on every single step AND every cumulative inline `substep` (`DISCONNECTED_STEP`, `DISCONNECTED_SUBSTEP`).

### 3.2 Physically Buildable Assembly Order (No Trapped Pre-Assemblies)
- **Failure mode:** A manual tells the builder to pre-assemble a rigid module off to the side that **cannot physically fit** into the already-built frame without disassembling it first. Three classic traps recur:
  1. **Closed-frame shaft trap:** Pre-assembling a shaft with gears, bushes, wheels, or arms on both sides of a bearing wall and trying to insert it into an already-closed box/tower/headstock.
     - *Fix:* Assemble gears/bushes **inside** the frame before closing the second wall, OR slide the bare shaft in from one side and cap the outer retainer bush afterward.
  2. **Opposing-pin Baugruppe trap:** Putting outward-pointing lock pins on opposite sides of a sub-assembly that sits between two closed rails.
     - *Fix:* Keep the outer lock pins out of the `substeps` Baugruppe; seat the module between the rails first and push the lock pins in from the outside in the main step (`st.slices`).
  3. **Already-installed axle trap:** Installing a long cross-axle (with outer bushes) into a chassis before mounting a closed-hole sub-assembly onto that axle.
     - *Fix:* Hold the closed-hole sub-assembly in alignment and slide the cross-axle + outer retainers through chassis and sub-assembly together.
- **How to spot:** Run `python3 lib/validate_instructions.py <render_instructions.py> --check-insertion` (or `--strict-insertion` on new models) which tests 2-stage axis-constrained rigid extraction using exact 3D mesh collision via `tools/lego_inspector`.

### 3.3 Official-LEGO Clarity, Step Granularity, Chirality & Secondary-View Discipline
- **No trivial 1-piece steps:** Never spend a full step adding 1 loose part (unless combining a completed `subassembly`); merge single pieces into an adjacent step (`TRIVIAL_SINGLE_PIECE_STEP`).
- **Chirality check on `callout_qty=2` (`2×`):** Never label left/right **mirrored (enantiomorphic)** modules as `callout_qty=2`! Reserve `2×` strictly for truly SO(3)-congruent (rotationally identical) copies. Whenever a step builds two mirrored L/R modules or two distinct sub-units (or multiple copies of distinct modular cargo types), display both side-by-side in the callout bar using `SubStepSpec(..., reset_substeps=True, label=..., label_de=..., qty=N)`.
- **Build complete side modules & trim in isolation:** Build symmetric multi-step side assemblies (e.g., left and right fenders/pods) and front trim/grilles completely inside their `subassembly=...` before combining onto the main frame rather than scattering small pieces onto an already-crowded model.
- **Never hide new pieces underneath other new pieces (or behind the frame):**
  - Never add structural riser/sub-layer plates and their covering smooth top tiles in the same step—place the visible base/riser plates first, then cover with top tiles in the next step.
  - Rotate individual `substep` cameras (including underside angles `cam_el < 0`) whenever a substep adds parts on the backside or bottom of a sub-unit.
- **Every secondary view (`alt_cam` / `detail_cam`) must earn its space:**
  - Never place a `detail_cam` or `alt_cam` at nearly the same angle as the main `cam`! Always rotate meaningfully (`>= 20–25°` away, or flip to an underside elevation `el < 0` for under-chassis joints) and frame/zoom tightly onto the new assembly (`detail_zoom >= 1.20` or `alt_focus_new=True`) so the majority of the new `Baugruppe` and its connection points are clearly visible.
  - Whenever existing chassis beams, gears, or body panels occlude a recessed interior connection, enable **X-Ray translucency** (`detail_ghost_existing=True` / `alt_ghost_existing=True`) so already-built context renders as a clean **single-surface depth-resolved CAD ghost** (opaque pastel shell + crisp crossing contours over a frosted veil where occluding recessed new parts — never naive `depthWrite: false` multi-layer alpha overdraw).
  - If a secondary view adds no new angle or clarity, **drop it** rather than repeating the main camera.
- **Arrow hygiene:** Only specify `arrow_dir` when a single unambiguous linear insertion axis applies to the step or substep. Never emit arbitrary or ambiguous arrows on multi-axis steps; in zoomed detail views, arrows must point only at the framed connection cluster.
- **Pure-white `#FFFFFF` backgrounds & clean framing:** Render all instruction images on pure white (`RGB >= 250` corners), tune `focus_zoom` so small builds fill the frame generously without touching/clipping any edge.
- **Image-only per-step parts boxes + Glossary at end:** Show clean part thumbnails with quantity (`2×`) and explicit **length/dimension/tooth badges** (`PART_SIZE_BADGE` in `lib/part_names_de.py` — e.g., `4L`, `1×12`, `16T`/`16Z`) on every axle, bar, beam, gear, and long plate/brick/tile. Render long/large parts wider (`LARGE_PARTS`) so builders can count holes and studs directly from the thumbnail. Place full part names, serial/element IDs, and images in an end-of-manual **Parts Glossary**.
- **How to spot:** `lib/validate_instructions.py --docs-dir docs/<slug> --check-renders` verifies exact 100% part coverage, zero 1-piece steps, **exact SO(3) chirality (`MIRRORED_CALLOUT_QTY2`)**, **secondary-view angular/zoom/X-Ray value (`REDUNDANT_SECONDARY_VIEW`)**, `PART_SIZE_BADGE` & `PART_NAME_DE` completeness, thumbnail existence, pure-white corners, framing fill, and zero border clipping.

### 3.4 Pure Bilingual Manuals & Zero Print-Layout Overflows
- **Failure mode:** Mixed EN/DE headings, untranslated glossary names, broken lazy images, or multi-step A4 pages overflowing past the page margin when printed to PDF.
- **How to avoid:**
  - Populate `title_de`, `note_de`, `alt_label_de`, `subassembly_label_de`, and per-group `SubStepSpec.label_de` on every step, add all new part IDs to `lib/part_names_de.py` (`PART_NAME_DE`, `PART_SIZE_BADGE`, `LARGE_PARTS`), and configure all `*_de` fields in `ModelSiteConfig`.
  - Pack compact steps onto shared A4-landscape pages (`page_span=1`, reserving `page_span=2` for wide showcase/dual-view steps) and verify layout in headless Chrome before generating final PDFs.
- **How to spot:** `python3 lib/audit_docs.py docs/<slug>` validates every local HTML/image/PDF link, strict EN/DE language purity, WebGPU viewer catalog coverage, and runs headless Chrome CDP to verify **0 broken DOM images** and **0 A4 page/cell/substep overflows**.

---

## 4. 3D WebGPU Viewer, Rendering & Infrastructure Hygiene

- **Keep all published artifacts in sync:** Whenever any `.mpd` or rig changes, rebuild `.mpd` → strict BOM → sync `docs/<slug>/models/*.mpd` + WebGPU `.bin` meshes + `parts_catalog.json` + `models_catalog.json` (via `build_docs.py --skip-pdf`) **before** rendering step PNGs (`render_instructions.py`), then regenerate final EN/DE HTML + PDFs (`build_docs.py`). Never leave stale `.mpd` copies, `.bin` meshes, or mismatched piece counts in catalogs.
- **Check studio floor & lighting shaders visually:** Whenever modifying viewer lighting, shadows, or studio floor planes, inspect rendered frames with `Studio Floor` enabled to catch shadow-acne bands, depth-bias artifacts, or clipped ground shadows.
- **Strict cloud GPU VM hygiene:** When offloading Blender OptiX renders to GCP Spot GPU instances (`scripts/render_on_g2.sh`), always ensure trap-based auto-deletion runs and verify zero stale VMs remain (`--cleanup-stale`).

---

## 5. Mandatory Verification & Visual Self-Review Loop

Run these checks progressively during development and **always** before committing or pushing:

```bash
# 1. Fast inner-loop during modeling (rebuild + strict BOM + buildability + DRC + rest 3D clashes + 6-DOF tree-shake + stability)
python3 scripts/verify_all.py --fast

# 2. Fast Rust 6-DOF structural tree-shaker, force-weighted stability audit & targeted DOF collision sweep (<0.5s!)
tools/bin/lego-check shake <model>.mpd --rig <rig.json> --verbose
tools/bin/lego-check stability <model>.mpd --rig <rig.json> --verbose
tools/bin/lego-check sweep <model>.mpd --rig <rig.json> --collide --dof <slider_id>
tools/bin/lego-check check <model>.mpd --collide --strict-rigidity --verbose

# 3. Instruction partition, step/substep connectivity, chirality, secondary-view value, trapped pre-assembly & framing audit
python3 lib/validate_instructions.py <model_dir>/render_instructions.py \
    --docs-dir docs/<model_slug> --check-renders --check-insertion

# 4. Published site, bilingual purity, WebGPU catalog & headless-Chrome A4 overflow + visual QA screenshots
python3 lib/audit_docs.py docs/<model_slug> --screenshots /tmp/manual_qa

# 5. Fast CPU 9-panel labeled visual contact sheet (no Blender required!)
python3 scripts/verify_all.py --no-build --no-dof --render-sheet /tmp/audit_sheet.png

# 6. Full pre-push verification (Rust unit tests + 148-pose parallel strict 3D collision sweep + instructions + Chrome docs)
cargo test --manifest-path tools/lego-check/Cargo.toml
python3 scripts/verify_all.py
```

### Mandatory Visual Self-Review Checklist
Automated geometry checks catch structural and collision errors, but **never declare a model or manual finished without visually inspecting** rendered contact sheets (`/tmp/audit_sheet.png`) and sampled A4 manual pages (`/tmp/manual_qa/*.png`):
1. **Assemblability:** Can a real builder assemble each step with fingers in the order shown, or must parts be assembled inside an open frame first (e.g., mounting rear fenders before massive rear tires)?
2. **Visibility & X-Ray Clarity:** Is every single newly added piece clearly visible (never buried beneath top tiles or blocked by chassis beams) in at least one view (main, `substep`, `alt_cam`, or X-Ray `detail_cam`)?
3. **Secondary-View Value & Chirality:** Does every `detail_cam`/`alt_cam` show a genuinely different, zoomed, unobstructed view covering the new assembly and its joints, and are mirrored L/R Baugruppen shown separately rather than labeled `2×`?
4. **Rigidity, Axial Play & Retention:** Does every high-force load-bearing mount use double/triple-shear Technic trusses (zero single-pin swivel, zero colinear hinge peel, zero underfilled thin-beam pins), and does every rotating or reciprocating element stay flush-captured (`<= 5 LDU` axial play) without slipping off or falling out when tilted/folded?
5. **Clarity & Arrow Hygiene:** Are axles, bars, beams, gears, and long plates immediately identifiable via length/size badges and large countable thumbnails, and is every insertion arrow unambiguous?
6. **Framing & Layout:** Are backgrounds pure white, subjects well-framed without clipping, and A4 pages balanced with zero text/card overflow?
7. **Mechanism Realism:** At extreme DOF poses (steering lock, lift, fold, tip, crank rotation), do linkages, U-joints, and clearances look clean and physically plausible?
