#!/usr/bin/env python3
"""Reusable unified multi-model BOM merger, validator, and JSON/CSV/XML exporter."""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.bom_validator import (
    DB_PATH,
    ValidatedLot,
    apply_smart_spares,
    compute_spare_qty,
    export_outputs,
    parse_ldraw_bom,
    validate_bom,
)
from lib.colors import BY_LDRAW


@dataclass(frozen=True)
class ModelBomSpec:
    key: str
    title: str
    mpd_path: Path


def hex_for_ldraw(ldraw_col: int) -> str:
    info = BY_LDRAW.get(ldraw_col)
    return f"#{info.hex_rgb}" if info else "#888888"


def _merge_validated_lots(raw_lots: list[ValidatedLot]) -> list[ValidatedLot]:
    """Deduplicate/merge lots by (rebrickable_part, rb_color) so store uploads never get duplicate rows."""
    merged_map: dict[tuple[str, int], ValidatedLot] = {}
    for lot in raw_lots:
        rk = (lot.rebrickable_part, lot.rb_color)
        if rk not in merged_map:
            merged_map[rk] = lot
        else:
            existing = merged_map[rk]
            merged_map[rk] = ValidatedLot(
                ldraw_part=existing.ldraw_part,
                rebrickable_part=existing.rebrickable_part,
                part_name=existing.part_name,
                ldraw_color=existing.ldraw_color,
                rb_color=existing.rb_color,
                bl_color=existing.bl_color,
                color_label=existing.color_label,
                qty=existing.qty + lot.qty,
                status=existing.status,
                note=existing.note,
                set_count=existing.set_count,
                max_year=existing.max_year,
                element_id=existing.element_id or lot.element_id,
                alt_colors=existing.alt_colors,
            )
    return sorted(merged_map.values(), key=lambda l: (-l.qty, l.rebrickable_part, l.color_label))


def build_unified_bom(
    models: list[ModelBomSpec] | tuple[ModelBomSpec, ...],
    *,
    bom_dir: Path,
    docs_dir: Path,
    collection_stem: str,
    title: str,
    extra_copy_stems: tuple[str, ...] = (),
    extra_export_mpds: tuple[Path, ...] = (),
) -> dict[str, object]:
    """Merge, deduplicate, and validate BOMs across multiple .mpd models.

    Writes:
      - `<bom_dir>/<collection_stem>_{bricklink.xml,rebrickable.csv,pab.csv,bom.md}` (exact build)
      - `<bom_dir>/<collection_stem>_with_spares_{bricklink.xml,rebrickable.csv,pab.csv,bom.md}` (smart small-part spares)
      - Fresh per-model BOMs for every `models` entry and `extra_export_mpds` entry
      - `<docs_dir>/bom/*` (copies for direct download on GitHub Pages)
      - `<docs_dir>/data/collection_bom.json` (interactive checklist data with spare counts)
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    combined_counts: Counter[tuple[str, int]] = Counter()
    per_model_lots: dict[str, dict[tuple[str, int], int]] = {}
    per_model_spares: dict[str, dict[tuple[str, int], int]] = {}
    model_summaries: list[dict[str, object]] = []

    bom_dir.mkdir(parents=True, exist_ok=True)
    exported_stems: list[str] = []

    for spec in models:
        counts = parse_ldraw_bom(spec.mpd_path)
        lots = _merge_validated_lots(validate_bom(counts, conn))
        export_outputs(lots, bom_dir, spec.mpd_path.stem)
        exported_stems.append(spec.mpd_path.stem)

        by_rb: dict[tuple[str, int], int] = {}
        sp_by_rb: dict[tuple[str, int], int] = {}
        for lot in lots:
            rk = (lot.rebrickable_part, lot.rb_color)
            by_rb[rk] = by_rb.get(rk, 0) + lot.qty
            sp_by_rb[rk] = compute_spare_qty(lot.ldraw_part, lot.rebrickable_part, by_rb[rk])
        per_model_lots[spec.key] = by_rb
        per_model_spares[spec.key] = sp_by_rb
        combined_counts.update(counts)
        model_summaries.append(
            {
                "key": spec.key,
                "title": spec.title,
                "pieces": sum(counts.values()),
                "spares": sum(sp_by_rb.values()),
                "unique_lots": len(lots),
                "errors": sum(1 for l in lots if l.status == "ERROR"),
                "warnings": sum(1 for l in lots if l.status == "WARN"),
            }
        )

    # Also regenerate any combined/paired .mpd BOMs (e.g. fendt_with_kipper.mpd) so no stale files remain!
    for extra_mpd in extra_export_mpds:
        if extra_mpd.is_file():
            ecounts = parse_ldraw_bom(extra_mpd)
            elots = _merge_validated_lots(validate_bom(ecounts, conn))
            export_outputs(elots, bom_dir, extra_mpd.stem)

    raw_lots = validate_bom(combined_counts, conn)
    conn.close()

    merged_lots = _merge_validated_lots(raw_lots)
    spares_lots, spare_map = apply_smart_spares(merged_lots)

    errors = [l for l in merged_lots if l.status == "ERROR"]
    warns = [l for l in merged_lots if l.status == "WARN"]
    total_qty = sum(l.qty for l in merged_lots)
    total_spares = sum(spare_map.values())
    spare_lot_count = sum(1 for v in spare_map.values() if v > 0)

    spares_stem = f"{collection_stem}_with_spares"
    export_outputs(merged_lots, bom_dir, collection_stem)
    export_outputs(spares_lots, bom_dir, spares_stem, spare_map=spare_map)

    docs_bom_dir = docs_dir / "bom"
    docs_bom_dir.mkdir(parents=True, exist_ok=True)
    copy_stems = list(dict.fromkeys([collection_stem, spares_stem, *exported_stems, *extra_copy_stems]))
    for stem in copy_stems:
        for suffix in ("_bricklink.xml", "_rebrickable.csv", "_pab.csv", "_bom.md"):
            src = bom_dir / f"{stem}{suffix}"
            if src.exists():
                shutil.copy2(src, docs_bom_dir / src.name)

    docs_data = docs_dir / "data"
    docs_data.mkdir(parents=True, exist_ok=True)
    json_lots = []
    for lot in merged_lots:
        rk = (lot.rebrickable_part, lot.rb_color)
        sp_q = spare_map.get(rk, 0)
        breakdown = {s.key: per_model_lots[s.key].get(rk, 0) for s in models if per_model_lots[s.key].get(rk, 0) > 0}
        sp_breakdown = {s.key: per_model_spares[s.key].get(rk, 0) for s in models if per_model_spares[s.key].get(rk, 0) > 0}
        json_lots.append(
            {
                "part": lot.rebrickable_part,
                "ldraw_part": lot.ldraw_part,
                "name": lot.part_name,
                "color": lot.color_label,
                "rb_color": lot.rb_color,
                "bl_color": lot.bl_color,
                "hex": hex_for_ldraw(lot.ldraw_color),
                "qty": lot.qty,
                "spare_qty": sp_q,
                "order_qty": lot.qty + sp_q,
                "element_id": lot.element_id,
                "set_count": lot.set_count,
                "max_year": lot.max_year,
                "status": lot.status,
                "note": lot.note,
                "models": breakdown,
                "models_spares": sp_breakdown,
            }
        )

    payload: dict[str, object] = {
        "title": title,
        "total_pieces": total_qty,
        "total_spares": total_spares,
        "total_order_pieces": total_qty + total_spares,
        "spare_lots": spare_lot_count,
        "unique_lots": len(merged_lots),
        "errors": len(errors),
        "warnings": len(warns),
        "models": model_summaries,
        "lots": json_lots,
    }
    (docs_data / "collection_bom.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"=== UNIFIED COLLECTION BOM: {collection_stem} ===")
    print(
        f"Total pieces: {total_qty} (+{total_spares} smart small-part spares -> {total_qty + total_spares} pcs across {spare_lot_count} lots) | "
        f"Unique lots: {len(merged_lots)} | OK: {len(merged_lots) - len(errors) - len(warns)} | WARN: {len(warns)} | ERROR: {len(errors)}"
    )
    for m in model_summaries:
        print(f"  - {m['title']}: {m['pieces']} pcs (+{m['spares']} spares, {m['unique_lots']} lots, {m['errors']} errors)")
    print(f"Exported to: {bom_dir}/ and {docs_dir}/")
    return payload
