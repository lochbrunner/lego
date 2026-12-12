#!/usr/bin/env python3
"""Reusable Blender 5.3 progressive step-by-step LEGO building instruction renderer.

Imports each BookSpec's .mpd once into Blender 5.3, progressively unhides each StepSpec's
exact submodel part slices, renders crisp Cycles CPU + OpenImageDenoise PNGs into
`<docs_dir>/img/steps/`, validates per-step parts against Rebrickable, and writes
`<docs_dir>/data/instructions.json`.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

try:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore
except ImportError:  # Allow importing BookSpec/StepSpec outside Blender (e.g. WebGPU manual renderer & CI)
    bpy = None  # type: ignore
    Vector = None  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.bom_validator import DB_PATH, validate_bom
from lib.colors import BY_LDRAW
from lib.validate_buildability import parse_mpd_flattened


@dataclass(frozen=True)
class SubStepSpec:
    """One inline numbered sub-step inside an official-LEGO Baugruppe callout box."""
    slices: tuple[tuple[str, int | None, int | None], ...]
    cam_az: float
    cam_el: float
    arrow_dir: tuple[float, float, float] | None = None
    flip_upside_down: bool = False
    focus_zoom: float = 0.85
    # Start a new independent Baugruppe inside the same step's callout strip (e.g. mirrored Left/Right or 2 distinct modules)
    reset_substeps: bool = False
    # Optional short label pill on this substep card (e.g. "Left" / "Right", "Front" / "Rear")
    label: str = ""
    label_de: str = ""
    # Optional per-Baugruppe multiplier badge (e.g. 4 for "4×" identical logs; applies to the Baugruppe ending/starting here)
    qty: int = 1


@dataclass(frozen=True)
class StepSpec:
    step_id: str
    title: str
    note: str
    # Sequence of (submodel_name, start_idx_or_None, end_idx_or_None) slices
    slices: tuple[tuple[str, int | None, int | None], ...]
    cam_az: float
    cam_el: float
    title_de: str = ""
    note_de: str = ""
    # Official LEGO sub-assembly workflow:
    # - subassembly="front_axle": render ONLY this sub-assembly in isolation while building it
    # - combines=("front_axle",): mount the finished sub-assembly(s) onto the main model in this step
    subassembly: str = ""
    subassembly_label: str = ""
    subassembly_label_de: str = ""
    combines: tuple[str, ...] = ()
    focus_zoom: float = 1.0
    # Optional explicit insertion arrow vector in LDraw coordinates (dx, dy, dz) from floating -> seated
    arrow_dir: tuple[float, float, float] | None = None
    # 1 = compact multi-step slot (2-up / 2x2 per A4 page), 2 = wide showcase slot
    page_span: int = 1
    # Render model rotated 180° upside-down (e.g., building underside of hood roof or trailer floor!)
    flip_upside_down: bool = False
    # Optional badge hint: "flip_down" (turn upside down) or "flip_up" (turn right-side up)
    flip_badge: str = ""
    # Render an isolated zoomed-in inset window showing ONLY the new parts / combined sub-assembly
    show_inset: bool = False
    inset_cam: tuple[float, float] | None = None
    # Optional second camera angle (az, el) for front + rear / underside dual-view clarity
    alt_cam: tuple[float, float] | None = None
    alt_zoom: float = 1.0
    alt_focus_new: bool = False
    alt_ghost_existing: bool = False
    # Inline sub-steps rendered as an official-LEGO Baugruppe callout box (1 -> 2 -> 3) inside this step
    substeps: tuple[SubStepSpec, ...] = ()
    # Optional multiplier badge on the sub-assembly callout box (e.g. 2 for "2×" truly rotationally identical assemblies)
    callout_qty: int = 1
    # Optional zoomed-in connection detail camera (az, el) framing ONLY the new parts + mating holes
    detail_cam: tuple[float, float] | None = None
    detail_zoom: float = 1.0
    # Render existing context parts translucent (X-Ray glass) in detail_cam so recessed interior joints are unmistakable!
    detail_ghost_existing: bool = False
    alt_label: str = ""
    alt_label_de: str = ""


@dataclass(frozen=True)
class BookSpec:
    book_id: str
    book_num: int
    title: str
    subtitle: str
    mpd_path: Path
    hero_img: str
    bom_stem: str
    steps: tuple[StepSpec, ...]
    title_de: str = ""
    subtitle_de: str = ""


def hex_for_ldraw(ldraw_col: int) -> str:
    info = BY_LDRAW.get(ldraw_col)
    return f"#{info.hex_rgb}" if info else "#888888"


def render_book(
    book: BookSpec,
    conn: sqlite3.Connection,
    steps_img_dir: Path,
    *,
    res: str = "960x720",
    samples: int = 32,
) -> dict[str, object]:
    """Import one .mpd into Blender once, progressively unhide each step, render PNGs & return metadata."""
    from lib.render_scene import (
        clear_scene,
        compute_world_bounds,
        configure_render,
        ensure_importldraw_enabled,
        get_lego_meshes,
        make_framed_camera,
        setup_studio,
    )

    print(f"\n================ RENDERING BOOK {book.book_num}: {book.title} ================")
    parsed = parse_mpd_flattened(book.mpd_path)
    by_sub_parsed: dict[str, list] = {}
    for p in parsed:
        by_sub_parsed.setdefault(p.submodel, []).append(p)

    clear_scene()
    ensure_importldraw_enabled()
    before = set(bpy.data.objects)
    bpy.ops.import_scene.importldraw(
        filepath=str(book.mpd_path.resolve()),
        ldrawPath=str(Path.home() / "ldraw"),
        resPrims="Standard",
        smoothParts=True,
        look="normal",
        colourScheme="lgeo",
        addGaps=True,
        gapWidthMM=0.1,
        curvedWalls=True,
        importCameras=False,
        linkParts=True,
        numberNodes=True,
        positionOnGround=True,
        flatten=False,
        submodelCollections=True,
        expandSubmodels=True,
        useUnofficialParts=True,
        useTextures=True,
        packEmbeddedImages=True,
        useLogoStuds=False,
        bevelEdges=True,
        bevelWidth=0.5,
        bakeBevels=True,
        addEnvironment=False,
        positionCamera=False,
    )
    imported = [o for o in bpy.data.objects if o not in before]
    all_meshes = get_lego_meshes(imported)

    def collect_meshes(root_obj: bpy.types.Object) -> list[bpy.types.Object]:
        out: list[bpy.types.Object] = []
        if root_obj.type == "MESH":
            out.append(root_obj)
        for ch in root_obj.children:
            out.extend(collect_meshes(ch))
        return out

    # Map submodel name -> sorted direct part children (both MESH parts and .dat composite Empties like 61903)
    by_sub_objs: dict[str, list[bpy.types.Object]] = {}
    for obj in imported:
        if obj.type == "EMPTY" and obj.name.endswith(".ldr"):
            stem = obj.name[:-4]
            parts_name = stem.split("_", 1)
            sname = parts_name[1] if len(parts_name) == 2 and parts_name[0].isdigit() else stem
            kids = sorted((c for c in obj.children if not c.name.endswith(".ldr")), key=lambda o: o.name)
            if kids:
                by_sub_objs[sname] = kids

    for sname, plist in by_sub_parsed.items():
        bcount = len(by_sub_objs.get(sname, []))
        if bcount != len(plist):
            raise RuntimeError(f"Mismatch in {book.book_id}/{sname}: parsed={len(plist)} vs blender={bcount}")

    full_min, full_max = compute_world_bounds(all_meshes)
    studio_col = setup_studio(full_min, full_max)

    class _Cfg:
        engine = "cycles"

    _Cfg.res = res  # type: ignore[attr-defined]
    _Cfg.samples = samples  # type: ignore[attr-defined]
    configure_render(_Cfg())  # type: ignore[arg-type]

    for m in all_meshes:
        m.hide_render = True
        m.hide_viewport = True

    visible_meshes: list[bpy.types.Object] = []
    steps_meta: list[dict[str, object]] = []
    covered_count = 0

    for idx, step in enumerate(book.steps, start=1):
        step_counts: Counter[tuple[str, int]] = Counter()
        step_new_count = 0

        for sname, s0, s1 in step.slices:
            p_slice = by_sub_parsed[sname][s0:s1]
            o_slice = by_sub_objs[sname][s0:s1]
            assert len(p_slice) == len(o_slice), f"Slice mismatch in {step.step_id}:{sname}"
            for p in p_slice:
                step_counts[(p.part, p.color)] += 1
            for o in o_slice:
                for m in collect_meshes(o):
                    m.hide_render = False
                    m.hide_viewport = False
                    visible_meshes.append(m)
                step_new_count += 1

        covered_count += step_new_count

        cur_min, cur_max = compute_world_bounds(visible_meshes)
        center = (cur_min + cur_max) * 0.5
        half = (cur_max - cur_min) * 0.5
        half = Vector((max(half.x, 0.055), max(half.y, 0.055), max(half.z, 0.045)))
        cam = make_framed_camera(
            f"Cam_{step.step_id}", step.cam_az, step.cam_el, center - half, center + half, studio_col, lens_mm=54.0
        )
        bpy.context.scene.camera = cam

        out_png = steps_img_dir / f"{step.step_id}.png"
        bpy.context.scene.render.filepath = str(out_png.resolve())
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        print(f"  Rendered Step {idx:02d}/{len(book.steps):02d} ({step_new_count:3d} pcs): {out_png.name}")

        lots = validate_bom(step_counts, conn)
        callout_lots = [
            {
                "part": l.rebrickable_part,
                "name": l.part_name,
                "color": l.color_label,
                "hex": hex_for_ldraw(l.ldraw_color),
                "qty": l.qty,
                "element_id": l.element_id,
            }
            for l in sorted(lots, key=lambda x: (-x.qty, x.rebrickable_part, x.color_label))
        ]
        steps_meta.append(
            {
                "step_num": idx,
                "step_id": step.step_id,
                "title": step.title,
                "note": step.note,
                "image": f"img/steps/{step.step_id}.png",
                "pieces_added": step_new_count,
                "pieces_cumulative": covered_count,
                "parts": callout_lots,
            }
        )

    if covered_count != len(parsed):
        raise RuntimeError(f"Book {book.book_id} covered {covered_count} != total {len(parsed)} parts!")

    return {
        "book_id": book.book_id,
        "book_num": book.book_num,
        "title": book.title,
        "subtitle": book.subtitle,
        "hero_img": book.hero_img,
        "bom_stem": book.bom_stem,
        "total_pieces": len(parsed),
        "step_count": len(book.steps),
        "steps": steps_meta,
    }


def render_instruction_books(
    books: tuple[BookSpec, ...] | list[BookSpec],
    *,
    docs_dir: Path,
    project_title: str,
    res: str = "960x720",
    samples: int = 32,
) -> dict[str, object]:
    """Render all books in Blender 5.3 and export `<docs_dir>/data/instructions.json`."""
    steps_img_dir = docs_dir / "img" / "steps"
    steps_img_dir.mkdir(parents=True, exist_ok=True)
    data_dir = docs_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    books_out = [render_book(b, conn, steps_img_dir, res=res, samples=samples) for b in books]
    conn.close()

    total_steps = sum(int(b["step_count"]) for b in books_out)
    total_pcs = sum(int(b["total_pieces"]) for b in books_out)
    payload: dict[str, object] = {
        "project": project_title,
        "total_books": len(books_out),
        "total_steps": total_steps,
        "total_pieces": total_pcs,
        "books": books_out,
    }
    out_json = data_dir / "instructions.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nALL {total_steps} STEP RENDERS COMPLETE ({total_pcs} total pieces verified 100%) -> {out_json}")
    return payload
