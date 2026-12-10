#!/usr/bin/env python3
"""Merge and validate a single unified ordering BOM across the Fendt Dieselross F24 + all 4 rear implements.

Exports:
  - bom/fendt_complete_collection_bricklink.xml
  - bom/fendt_complete_collection_rebrickable.csv
  - bom/fendt_complete_collection_pab.csv
  - bom/fendt_complete_collection_bom.md
  - docs/bom/* (copies for direct 1-click download on GitHub Pages)
  - docs/data/collection_bom.json (structured data for interactive parts checklist)
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bom_validator import DB_PATH, ValidatedLot, export_outputs, parse_ldraw_bom, validate_bom
from colors import BY_LDRAW

ROOT = Path(__file__).resolve().parent.parent

MODELS = [
    ("tractor", "Fendt Dieselross F24 + Mähbalken", ROOT / "models" / "fendt_dieselross.mpd"),
    ("kreiselheuer", "Kreiselheuer (Rotary Hay Tedder)", ROOT / "models" / "impl_kreiselheuer.mpd"),
    ("kartoffelroder", "Kartoffelroder (Spinner Potato Digger)", ROOT / "models" / "impl_kartoffelroder.mpd"),
    ("drehpflug", "Zweischar-Volldrehpflug (Reversible Plow)", ROOT / "models" / "impl_drehpflug.mpd"),
    ("kipper", "Einachs-Kipper (Tipping Wooden Trailer)", ROOT / "models" / "impl_kipper.mpd"),
]


def hex_for_ldraw(ldraw_col: int) -> str:
    info = BY_LDRAW.get(ldraw_col)
    return f"#{info.hex_rgb}" if info else "#888888"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    combined_counts: Counter[tuple[str, int]] = Counter()
    per_model_lots: dict[str, dict[tuple[str, int], int]] = {}
    model_summaries: list[dict[str, object]] = []

    for key, title, path in MODELS:
        c = parse_ldraw_bom(path)
        lots = validate_bom(c, conn)
        by_rb: dict[tuple[str, int], int] = {}
        for lot in lots:
            rk = (lot.rebrickable_part, lot.rb_color)
            by_rb[rk] = by_rb.get(rk, 0) + lot.qty
        per_model_lots[key] = by_rb
        combined_counts.update(c)
        model_summaries.append(
            {
                "key": key,
                "title": title,
                "pieces": sum(c.values()),
                "unique_lots": len(lots),
                "errors": sum(1 for l in lots if l.status == "ERROR"),
                "warnings": sum(1 for l in lots if l.status == "WARN"),
            }
        )

    raw_lots = validate_bom(combined_counts, conn)
    conn.close()

    # Deduplicate/merge by (rebrickable_part, rb_color) so BrickLink/Rebrickable/PaB never get duplicate rows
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

    merged_lots = sorted(merged_map.values(), key=lambda l: (-l.qty, l.rebrickable_part, l.color_label))
    errors = [l for l in merged_lots if l.status == "ERROR"]
    warns = [l for l in merged_lots if l.status == "WARN"]
    total_qty = sum(l.qty for l in merged_lots)

    bom_dir = ROOT / "bom"
    paths = export_outputs(merged_lots, bom_dir, "fendt_complete_collection")

    # Copy downloadable BOMs into docs/bom/ for GitHub Pages hosting
    docs_bom_dir = ROOT / "docs" / "bom"
    docs_bom_dir.mkdir(parents=True, exist_ok=True)
    for stem in (
        "fendt_complete_collection",
        "fendt_dieselross",
        "impl_kreiselheuer",
        "impl_kartoffelroder",
        "impl_drehpflug",
        "impl_kipper",
    ):
        for suffix in ("_bricklink.xml", "_rebrickable.csv", "_pab.csv", "_bom.md"):
            src = bom_dir / f"{stem}{suffix}"
            if src.exists():
                shutil.copy2(src, docs_bom_dir / src.name)

    # Emit structured JSON for interactive GitHub Pages parts checklist
    docs_data = ROOT / "docs" / "data"
    docs_data.mkdir(parents=True, exist_ok=True)
    json_lots = []
    for lot in merged_lots:
        rk = (lot.rebrickable_part, lot.rb_color)
        breakdown = {k: per_model_lots[k].get(rk, 0) for k, _, _ in MODELS if per_model_lots[k].get(rk, 0) > 0}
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
                "element_id": lot.element_id,
                "set_count": lot.set_count,
                "max_year": lot.max_year,
                "status": lot.status,
                "note": lot.note,
                "models": breakdown,
            }
        )

    payload = {
        "title": "Classic 1950s Fendt Dieselross F24 — Complete 5-Model LEGO Collection",
        "total_pieces": total_qty,
        "unique_lots": len(merged_lots),
        "errors": len(errors),
        "warnings": len(warns),
        "models": model_summaries,
        "lots": json_lots,
    }
    (docs_data / "collection_bom.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"=== UNIFIED COLLECTION BOM ===")
    print(f"Total pieces: {total_qty} | Unique lots: {len(merged_lots)} | OK: {len(merged_lots)-len(errors)-len(warns)} | WARN: {len(warns)} | ERROR: {len(errors)}")
    for k, p in paths.items():
        print(f"  {k:<16}: {p}")
    print(f"  docs_json       : {docs_data / 'collection_bom.json'}")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
