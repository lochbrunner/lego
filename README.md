# LEGO Mechanical Design & Simulation Pipeline

Code-driven LDraw (`.mpd`/`.ldr`) + Blender 5.3 pipeline for designing realistic, functional LEGO machines, validating real-world part/color availability, checking geometry collisions, simulating mechanisms, and exporting store-ready parts lists.

## Directory Layout

- `models/` — LDraw source models (`.mpd` / `.ldr`), tracked in Git
- `scripts/` — CAD generators, part lookup, BOM validator, and Blender render/sim scripts
- `sim/` — Generated Blender 5.3 scenes (`.blend`) for inspection and kinematic/physics simulation
- `renders/` — Studio renders (`.png`) for visual design review
- `bom/` — Validated Bill of Materials reports (`.md`), Rebrickable CSV, BrickLink Wanted List XML, and LEGO Pick a Brick CSV
- `data/rebrickable/` — Local Rebrickable CSV dump & SQLite catalog index (`catalog.sqlite`)

## Coordinate Convention

- LDraw coordinates (in LDU, `1 LDU = 0.4 mm`, `1 stud = 20 LDU`, `1 plate = 8 LDU`, `1 brick = 24 LDU`):
  - `+X`: right
  - `-Y`: up (`+Y` is down)
  - `-Z`: front (maps to Blender `-Y`, framed by `front_3q` camera)

## Quick Commands

```bash
# Search parts & inspect exact LDraw bounding boxes + real available colors
python3 scripts/part_lookup.py search "tractor"
python3 scripts/part_lookup.py info 70695

# Validate BOM and export BrickLink XML / Rebrickable CSV / Pick a Brick CSV
python3 scripts/bom_validator.py models/smoke_test.mpd --out-dir bom --strict

# Import to Blender 5.3, run collision check, save .blend, and render studio views
blender --background --python scripts/render_scene.py -- \
  models/smoke_test.mpd \
  --blend sim/smoke_test.blend \
  --out renders/smoke_test \
  --views front_3q,rear_3q,side,top_3q \
  --samples 64 \
  --check-collisions

# Rebuild Rebrickable SQLite index after refreshing CSVs
python3 scripts/build_catalog_db.py
```
