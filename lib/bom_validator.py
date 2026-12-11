#!/usr/bin/env python3
"""Extract BOM from LDraw (.ldr/.mpd), validate real-world part/color availability,
and export Markdown, Rebrickable CSV, BrickLink Wanted List XML, and LEGO Pick a Brick CSV.

Usage:
    python3 lib/bom_validator.py fendt_dieselross/models/fendt_dieselross.mpd --out-dir fendt_dieselross/bom
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lib.colors import (
    BY_REBRICKABLE,
    color_name,
    ldraw_to_bricklink_color,
    ldraw_to_rebrickable_color,
)

DB_PATH = ROOT / "data" / "rebrickable" / "catalog.sqlite"


def parse_ldraw_bom(model_path: Path) -> Counter[tuple[str, int]]:
    """Parse an .ldr or .mpd file into a Counter of (part_num, ldraw_color_id)."""
    text = model_path.read_text(encoding="utf-8", errors="ignore")
    subfiles: dict[str, list[str]] = {}
    current_name: str | None = None
    first_name: str | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("0 FILE "):
            name = line[7:].strip().replace("\\", "/").lower()
            current_name = name
            if first_name is None:
                first_name = name
            subfiles.setdefault(name, [])
        elif line.upper() == "0 NOFILE":
            current_name = None
        else:
            if current_name is None:
                current_name = model_path.name.lower()
                if first_name is None:
                    first_name = current_name
                subfiles.setdefault(current_name, [])
            subfiles[current_name].append(line)

    if first_name is None:
        return Counter()

    counts: Counter[tuple[str, int]] = Counter()

    def walk(file_key: str, inherited_color: int, depth: int = 0) -> None:
        if depth > 20:
            return
        for line in subfiles.get(file_key, []):
            parts = line.split()
            if len(parts) < 15 or parts[0] != "1":
                continue
            col = int(parts[1])
            eff_col = inherited_color if col == 16 else col
            ref = " ".join(parts[14:]).replace("\\", "/")
            ref_key = ref.lower()
            if ref_key in subfiles:
                walk(ref_key, eff_col, depth + 1)
            else:
                # External submodel in same folder?
                ext = model_path.parent / ref
                if ext.is_file() and ref_key.endswith((".ldr", ".mpd")):
                    sub_counts = parse_ldraw_bom(ext)
                    for (p, c), q in sub_counts.items():
                        counts[(p, eff_col if c == 16 else c)] += q
                else:
                    part_id = Path(ref).stem.lower()
                    counts[(part_id, eff_col)] += 1

    walk(first_name, 16)

    # Collapse articulated 3L U-joint LDraw subparts (2x 62520 ends + 1x 62519 center -> 1x 61903 complete assembly)
    for col in list({c for p, c in counts if p in ("62520", "62519")}):
        n_ends = counts.get(("62520", col), 0)
        n_ctr = counts.get(("62519", col), 0)
        n_complete = min(n_ends // 2, n_ctr)
        if n_complete > 0:
            counts[("61903", col)] += n_complete
            counts[("62520", col)] -= n_complete * 2
            counts[("62519", col)] -= n_complete
            if counts[("62520", col)] == 0:
                del counts[("62520", col)]
            if counts[("62519", col)] == 0:
                del counts[("62519", col)]

    return counts


@dataclass
class ValidatedLot:
    ldraw_part: str
    rebrickable_part: str
    part_name: str
    ldraw_color: int
    rb_color: int
    bl_color: int | None
    color_label: str
    qty: int
    status: str  # OK | WARN | ERROR
    note: str
    set_count: int
    max_year: int | None
    element_id: str | None
    alt_colors: list[str]


def validate_bom(
    counts: Counter[tuple[str, int]],
    conn: sqlite3.Connection,
    *,
    min_sets_warn: int = 5,
    min_year_warn: int = 2015,
) -> list[ValidatedLot]:
    results: list[ValidatedLot] = []

    for (part_id, ld_col), qty in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        rb_col = ldraw_to_rebrickable_color(ld_col)
        bl_col = ldraw_to_bricklink_color(ld_col)

        # Look up color label from Rebrickable DB or fallback
        crow = conn.execute("SELECT name FROM colors WHERE id = ?", (rb_col,)).fetchone()
        clabel = crow["name"] if crow else color_name(ld_col)

        # Find exact or related mold/alternate Rebrickable part IDs
        candidates = [part_id]
        # Strip common LDraw mold suffix fallback (e.g. 3001a -> 3001) or try adding a/b (e.g. 62821 -> 62821b)
        if len(part_id) > 2 and part_id[-1].isalpha() and part_id[:-1].isdigit():
            candidates.append(part_id[:-1])
        else:
            candidates.extend([f"{part_id}b", f"{part_id}a"])

        expanded: list[str] = []
        for c in candidates:
            if c not in expanded:
                expanded.append(c)
            rel_rows = conn.execute(
                """
                SELECT child_part_num, parent_part_num
                FROM part_relationships
                WHERE (child_part_num = ? OR parent_part_num = ?)
                  AND rel_type IN ('M', 'A', 'T')
                """,
                (c, c),
            ).fetchall()
            for r in rel_rows:
                for x in (r["child_part_num"], r["parent_part_num"]):
                    if x not in expanded:
                        expanded.append(x)

        # Resolve part metadata
        prow = None
        for cand in expanded:
            prow = conn.execute("SELECT part_num, name FROM parts WHERE part_num = ?", (cand,)).fetchone()
            if prow:
                break

        if prow is None:
            results.append(
                ValidatedLot(
                    ldraw_part=part_id,
                    rebrickable_part=part_id,
                    part_name="(Unknown in Rebrickable)",
                    ldraw_color=ld_col,
                    rb_color=rb_col,
                    bl_color=bl_col,
                    color_label=clabel,
                    qty=qty,
                    status="ERROR",
                    note="Part ID not found in Rebrickable catalog",
                    set_count=0,
                    max_year=None,
                    element_id=None,
                    alt_colors=[],
                )
            )
            continue

        # Check availability across exact part & molds/alternates
        placeholders = ",".join("?" for _ in expanded)
        stat_rows = conn.execute(
            f"""
            SELECT part_num, set_count, max_year
            FROM part_color_stats
            WHERE part_num IN ({placeholders}) AND color_id = ?
            ORDER BY set_count DESC
            """,
            (*expanded, rb_col),
        ).fetchall()

        el_row = conn.execute(
            f"""
            SELECT element_id, part_num
            FROM elements
            WHERE part_num IN ({placeholders}) AND color_id = ?
            LIMIT 1
            """,
            (*expanded, rb_col),
        ).fetchone()

        if not stat_rows and el_row is None:
            # Suggest top 4 real available colors
            alt_rows = conn.execute(
                f"""
                SELECT c.id, c.name, SUM(s.set_count) AS sets
                FROM part_color_stats s
                JOIN colors c ON c.id = s.color_id
                WHERE s.part_num IN ({placeholders})
                GROUP BY s.color_id
                ORDER BY sets DESC
                LIMIT 5
                """,
                tuple(expanded),
            ).fetchall()
            alts = [f"{r['name']} (LDraw {BY_REBRICKABLE[r['id']].ldraw_id if r['id'] in BY_REBRICKABLE else r['id']})" for r in alt_rows]
            results.append(
                ValidatedLot(
                    ldraw_part=part_id,
                    rebrickable_part=prow["part_num"],
                    part_name=prow["name"],
                    ldraw_color=ld_col,
                    rb_color=rb_col,
                    bl_color=bl_col,
                    color_label=clabel,
                    qty=qty,
                    status="ERROR",
                    note="Color never produced for this part!",
                    set_count=0,
                    max_year=None,
                    element_id=None,
                    alt_colors=alts,
                )
            )
            continue

        best_part = stat_rows[0]["part_num"] if stat_rows else (el_row["part_num"] if el_row else prow["part_num"])
        total_sets = sum(r["set_count"] for r in stat_rows)
        max_yr = max((r["max_year"] for r in stat_rows if r["max_year"] is not None), default=None)
        el_id = el_row["element_id"] if el_row else None

        notes: list[str] = []
        status = "OK"
        if best_part != part_id:
            notes.append(f"mapped→{best_part}")
        if total_sets < min_sets_warn:
            status = "WARN"
            notes.append(f"rare ({total_sets} sets)")
        if max_yr is not None and max_yr < min_year_warn:
            status = "WARN"
            notes.append(f"old (last {max_yr})")
        if bl_col is None:
            notes.append("no BL color map")

        results.append(
            ValidatedLot(
                ldraw_part=part_id,
                rebrickable_part=best_part,
                part_name=prow["name"],
                ldraw_color=ld_col,
                rb_color=rb_col,
                bl_color=bl_col,
                color_label=clabel,
                qty=qty,
                status=status,
                note="; ".join(notes) if notes else "common",
                set_count=total_sets,
                max_year=max_yr,
                element_id=el_id,
                alt_colors=[],
            )
        )

    return results


def export_outputs(lots: list[ValidatedLot], out_dir: Path, stem: str) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    # 1. Rebrickable CSV
    rb_csv = out_dir / f"{stem}_rebrickable.csv"
    with open(rb_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Part", "Color", "Quantity"])
        for lot in lots:
            w.writerow([lot.rebrickable_part, lot.rb_color, lot.qty])
    paths["rebrickable_csv"] = rb_csv

    # 2. BrickLink Wanted List XML
    bl_xml = out_dir / f"{stem}_bricklink.xml"
    inv = ET.Element("INVENTORY")
    for lot in lots:
        item = ET.SubElement(inv, "ITEM")
        ET.SubElement(item, "ITEMTYPE").text = "P"
        ET.SubElement(item, "ITEMID").text = lot.rebrickable_part
        if lot.bl_color is not None:
            ET.SubElement(item, "COLOR").text = str(lot.bl_color)
        ET.SubElement(item, "MINQTY").text = str(lot.qty)
    ET.indent(inv, space="  ")
    ET.ElementTree(inv).write(bl_xml, encoding="utf-8", xml_declaration=True)
    paths["bricklink_xml"] = bl_xml

    # 3. LEGO Pick a Brick CSV (elements with official LEGO Element IDs)
    pab_csv = out_dir / f"{stem}_pab.csv"
    with open(pab_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["elementId", "quantity"])
        for lot in lots:
            if lot.element_id:
                w.writerow([lot.element_id, lot.qty])
    paths["pab_csv"] = pab_csv

    # 4. Markdown BOM report
    md_path = out_dir / f"{stem}_bom.md"
    total_qty = sum(l.qty for l in lots)
    errs = [l for l in lots if l.status == "ERROR"]
    warns = [l for l in lots if l.status == "WARN"]
    lines = [
        f"# BOM Report: {stem}",
        "",
        f"- **Total pieces:** {total_qty}",
        f"- **Unique lots:** {len(lots)}",
        f"- **Errors (unavailable):** {len(errs)}",
        f"- **Warnings (rare/retired):** {len(warns)}",
        "",
        "| Status | Qty | Part | Color | Sets | Last Yr | Element ID | Name | Note |",
        "|---|---:|---|---|---:|---:|---|---|---|",
    ]
    for l in lots:
        lines.append(
            f"| {l.status} | {l.qty} | `{l.rebrickable_part}` | {l.color_label} | "
            f"{l.set_count} | {l.max_year or '-'} | `{l.element_id or '-'}` | "
            f"{l.part_name} | {l.note} |"
        )
    if errs:
        lines.extend(["", "## Unavailable Part/Color Fixes", ""])
        for e in errs:
            alt_str = ", ".join(e.alt_colors) if e.alt_colors else "none"
            lines.append(f"- `{e.ldraw_part}` in **{e.color_label}**: {e.note}. Suggested colors: {alt_str}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    paths["markdown"] = md_path

    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate LDraw BOM and export store order files.")
    parser.add_argument("model", type=Path, help="Path to .mpd or .ldr model")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory for BOM files")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if any ERROR lots exist")
    args = parser.parse_args()

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Catalog DB missing: {DB_PATH}. Run python3 lib/build_catalog_db.py")

    counts = parse_ldraw_bom(args.model)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    lots = validate_bom(counts, conn)
    conn.close()

    total_qty = sum(l.qty for l in lots)
    errors = [l for l in lots if l.status == "ERROR"]
    warns = [l for l in lots if l.status == "WARN"]

    print(f"=== BOM Validation: {args.model.name} ===")
    print(f"Total pieces: {total_qty} | Unique lots: {len(lots)} | OK: {len(lots)-len(errors)-len(warns)} | WARN: {len(warns)} | ERROR: {len(errors)}\n")
    print(f"{'Stat':<5} {'Qty':>4} {'Part':<10} {'Color':<20} {'Sets':>6} {'Last':>4}  {'ElemID':<9} Name / Note")
    print("-" * 100)
    for l in lots:
        print(
            f"{l.status:<5} {l.qty:>4} {l.rebrickable_part:<10} {l.color_label[:20]:<20} "
            f"{l.set_count:>6} {str(l.max_year or '-'):>4}  {str(l.element_id or '-'):<9} "
            f"{l.part_name[:35]} ({l.note})"
        )
        if l.status == "ERROR" and l.alt_colors:
            print(f"      -> Available colors: {', '.join(l.alt_colors)}")

    if args.out_dir:
        paths = export_outputs(lots, args.out_dir, args.model.stem)
        print("\nExported:")
        for k, p in paths.items():
            print(f"  {k:<16}: {p}")

    if args.strict and errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
