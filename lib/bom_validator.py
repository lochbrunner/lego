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


# Rebrickable part_num -> BrickLink canonical primary Item No (for Wanted List XML <ITEMID>
# and BrickLink catalog links). BrickLink rejects or mis-matches Rebrickable-only / Alternate
# IDs (e.g. 32123b -> 4265c, 61903 -> 62520c01, 6141 -> 4073) during XML upload.
REBRICKABLE_TO_BRICKLINK: dict[str, str] = {
    "32123b": "4265c",     # Technic Bush 1/2 Smooth
    "32123a": "4265c",     # Technic Bush 1/2 Smooth (alt mold)
    "61903": "62520c01",   # Technic, Universal Joint 3L (complete assembly)
    "6141": "4073",        # Plate, Round 1 x 1
    "18575": "32269",      # Technic, Gear 20 Tooth Double Bevel
    "59443": "6538c",      # Technic, Axle Connector 2L Smooth with x Hole + Orientation
    "3062b": "3062",       # Brick, Round 1 x 1
    "3068b": "3068",       # Tile 2 x 2
    "3069b": "3069",       # Tile 1 x 2
    "3070b": "3070",       # Tile 1 x 1
    "3648b": "3648",       # Technic, Gear 24 Tooth with 1 Axle Hole
    "4032a": "4032",       # Plate, Round 2 x 2 with Axle Hole
    "4032b": "4032",       # Plate, Round 2 x 2 with Axle Hole
    "3709b": "3709",       # Technic, Plate 2 x 4 with 3 Holes
}


def rebrickable_to_bricklink_part(part_id: str) -> str:
    """Return the canonical BrickLink primary Item No for a Rebrickable part ID."""
    return REBRICKABLE_TO_BRICKLINK.get(part_id.lower(), part_id)


# Official-LEGO-style small-part spare categories (model-agnostic):
# Pins, bushes, 1L collars, tiny 1x1 plates/tiles/clips/slopes/teeth & 2L axles are
# easily dropped or miscounted and cost pennies; bulky/expensive parts get 0 spares.
SPARE_PINS: frozenset[str] = frozenset({
    "2780", "6558", "42924", "3673", "32556", "4274", "3749", "43093", "89678", "15100", "6628",
})
SPARE_BUSHES_TINY_AXLES: frozenset[str] = frozenset({
    "32123b", "32123a", "3713", "18654", "62462", "32062",
})
SPARE_SYSTEM_1X1: frozenset[str] = frozenset({
    "6141", "4073", "49668", "61252", "15712", "54200", "3024", "3070b", "3070",
    "4081b", "6019", "48729b", "3062b", "85861", "98138", "3005", "6541", "87087",
})


def compute_spare_qty(ldraw_part: str, rebrickable_part: str, qty: int) -> int:
    """Return recommended smart spare quantity for a BOM lot.

    - Technic pins & bushes/2L axles: +10% rounded up (min +1..2)
    - Small 1x1 System parts (lights, clips, slopes, teeth, 1x1 bricks/plates): +1..2
    - Any high-quantity lot (qty >= 10): +5% rounded up (protects against seller hand-count errors)
    - Low-quantity bulky/expensive parts (tires, rims, differentials, U-joints, frames): 0
    """
    if qty <= 0:
        return 0
    ids = {ldraw_part.lower(), rebrickable_part.lower()}
    if ids & SPARE_PINS:
        base_min = 2 if qty >= 6 else 1
        return max(base_min, (qty + 9) // 10)  # +10% rounded up, min +1..2
    if ids & SPARE_BUSHES_TINY_AXLES:
        return max(1, (qty + 9) // 10)  # +10% rounded up, min +1
    if ids & SPARE_SYSTEM_1X1:
        return 2 if qty >= 8 else 1
    if qty >= 10:
        return (qty + 19) // 20  # +5% rounded up on high-quantity lots
    return 0


def apply_smart_spares(lots: list[ValidatedLot]) -> tuple[list[ValidatedLot], dict[tuple[str, int], int]]:
    """Return a copy of lots with smart small-part spares added to qty, plus {(part, rb_color): spare_qty}."""
    spare_map: dict[tuple[str, int], int] = {}
    out: list[ValidatedLot] = []
    for lot in lots:
        sp = compute_spare_qty(lot.ldraw_part, lot.rebrickable_part, lot.qty)
        spare_map[(lot.rebrickable_part, lot.rb_color)] = sp
        out.append(
            ValidatedLot(
                ldraw_part=lot.ldraw_part,
                rebrickable_part=lot.rebrickable_part,
                part_name=lot.part_name,
                ldraw_color=lot.ldraw_color,
                rb_color=lot.rb_color,
                bl_color=lot.bl_color,
                color_label=lot.color_label,
                qty=lot.qty + sp,
                status=lot.status,
                note=lot.note,
                set_count=lot.set_count,
                max_year=lot.max_year,
                element_id=lot.element_id,
                alt_colors=lot.alt_colors,
            )
        )
    return out, spare_map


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

        # Tier 1: exact part ID + mold letter variants + Rebrickable 'M' (Mold) equivalents only.
        # Never mix 'A' (Alternate) here — Alternates include non-equivalent substitutes (e.g. solid 3020 for holed 3709)!
        base_candidates = [part_id]
        if len(part_id) > 2 and part_id[-1].isalpha() and part_id[:-1].isdigit():
            base_candidates.append(part_id[:-1])
        else:
            base_candidates.extend([f"{part_id}b", f"{part_id}a"])

        tier1: list[str] = []
        for c in base_candidates:
            if c not in tier1:
                tier1.append(c)
            rel_rows = conn.execute(
                """
                SELECT child_part_num, parent_part_num
                FROM part_relationships
                WHERE (child_part_num = ? OR parent_part_num = ?)
                  AND rel_type = 'M'
                """,
                (c, c),
            ).fetchall()
            for r in rel_rows:
                for x in (r["child_part_num"], r["parent_part_num"]):
                    if x not in tier1:
                        tier1.append(x)

        # Tier 2: Rebrickable 'A'/'T' alternates — ONLY consulted if Tier 1 has zero availability in this color
        # (e.g., 3941 Round 2x2 Brick in Dark Brown falls back to 92947 Fluted Round 2x2 Brick with Axle Hole).
        tier2: list[str] = []
        for c in tier1:
            rel_rows = conn.execute(
                """
                SELECT child_part_num, parent_part_num
                FROM part_relationships
                WHERE (child_part_num = ? OR parent_part_num = ?)
                  AND rel_type IN ('A', 'T')
                """,
                (c, c),
            ).fetchall()
            for r in rel_rows:
                for x in (r["child_part_num"], r["parent_part_num"]):
                    if x not in tier1 and x not in tier2:
                        tier2.append(x)

        all_candidates = tier1 + tier2

        # Resolve part metadata
        prow = None
        for cand in all_candidates:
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

        def _query_tier(cands: list[str]) -> tuple[list[sqlite3.Row], sqlite3.Row | None]:
            if not cands:
                return [], None
            ph = ",".join("?" for _ in cands)
            srows = conn.execute(
                f"""
                SELECT part_num, set_count, max_year
                FROM part_color_stats
                WHERE part_num IN ({ph}) AND color_id = ?
                ORDER BY set_count DESC
                """,
                (*cands, rb_col),
            ).fetchall()
            erow = conn.execute(
                f"""
                SELECT element_id, part_num
                FROM elements
                WHERE part_num IN ({ph}) AND color_id = ?
                ORDER BY CAST(element_id AS INTEGER) DESC
                LIMIT 1
                """,
                (*cands, rb_col),
            ).fetchone()
            return srows, erow

        stat_rows, el_row = _query_tier(tier1)
        used_tier2 = False
        if not stat_rows and tier2:
            t2_stats, t2_el = _query_tier(tier2)
            if t2_stats or (el_row is None and t2_el is not None):
                stat_rows, el_row = t2_stats, t2_el
                used_tier2 = True

        if not stat_rows and el_row is None:
            ph = ",".join("?" for _ in all_candidates)
            alt_rows = conn.execute(
                f"""
                SELECT c.id, c.name, SUM(s.set_count) AS sets
                FROM part_color_stats s
                JOIN colors c ON c.id = s.color_id
                WHERE s.part_num IN ({ph})
                GROUP BY s.color_id
                ORDER BY sets DESC
                LIMIT 5
                """,
                tuple(all_candidates),
            ).fetchall()
            alts = [
                f"{r['name']} (LDraw {BY_REBRICKABLE[r['id']].ldraw_id if r['id'] in BY_REBRICKABLE else r['id']})"
                for r in alt_rows
            ]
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

        # Pick best active mold within the matched tier:
        # 1) Keep exact part_id if currently produced (max_year >= 2020 and set_count >= 5)
        # 2) Otherwise prefer active molds (max_year >= 2020) by highest set_count, then overall set_count
        if stat_rows:
            exact_active = [
                r for r in stat_rows
                if r["part_num"] == part_id and (r["max_year"] or 0) >= 2020 and r["set_count"] >= 5
            ]
            if exact_active:
                best_part = exact_active[0]["part_num"]
            else:
                ranked = sorted(
                    stat_rows,
                    key=lambda r: (1 if (r["max_year"] or 0) >= 2020 else 0, r["set_count"], r["max_year"] or 0),
                    reverse=True,
                )
                best_part = ranked[0]["part_num"]
        else:
            best_part = el_row["part_num"] if el_row else prow["part_num"]

        # Always fetch the latest official LEGO Element ID belonging specifically to `best_part` first!
        exact_el = conn.execute(
            """
            SELECT element_id FROM elements
            WHERE part_num = ? AND color_id = ?
            ORDER BY CAST(element_id AS INTEGER) DESC
            LIMIT 1
            """,
            (best_part, rb_col),
        ).fetchone()
        el_id = exact_el["element_id"] if exact_el else (el_row["element_id"] if el_row else None)

        # Resolve part name matching best_part when mapped to an alternate/mold
        bprow = conn.execute("SELECT name FROM parts WHERE part_num = ?", (best_part,)).fetchone()
        best_name = bprow["name"] if bprow else prow["name"]

        total_sets = sum(r["set_count"] for r in stat_rows)
        max_yr = max((r["max_year"] for r in stat_rows if r["max_year"] is not None), default=None)

        notes: list[str] = []
        status = "OK"
        if best_part != part_id:
            notes.append(f"mapped→{best_part}" + (" (alt)" if used_tier2 else ""))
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
                part_name=best_name,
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


def export_outputs(
    lots: list[ValidatedLot],
    out_dir: Path,
    stem: str,
    *,
    spare_map: dict[tuple[str, int], int] | None = None,
) -> dict[str, Path]:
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

    # 2. BrickLink Wanted List XML (canonical BrickLink primary Item No + deduplicated by (ITEMID, COLOR))
    bl_xml = out_dir / f"{stem}_bricklink.xml"
    bl_merged: dict[tuple[str, int | None], int] = {}
    for lot in lots:
        bl_id = rebrickable_to_bricklink_part(lot.rebrickable_part)
        bl_key = (bl_id, lot.bl_color)
        bl_merged[bl_key] = bl_merged.get(bl_key, 0) + lot.qty
    inv = ET.Element("INVENTORY")
    for (bl_id, bl_color), qty in bl_merged.items():
        item = ET.SubElement(inv, "ITEM")
        ET.SubElement(item, "ITEMTYPE").text = "P"
        ET.SubElement(item, "ITEMID").text = bl_id
        if bl_color is not None:
            ET.SubElement(item, "COLOR").text = str(bl_color)
        ET.SubElement(item, "MINQTY").text = str(qty)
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
    ]
    if spare_map is not None:
        total_spares = sum(spare_map.get((l.rebrickable_part, l.rb_color), 0) for l in lots)
        exact_qty = total_qty - total_spares
        lines.extend([
            f"- **Exact build pieces:** {exact_qty}",
            f"- **Smart spares:** +{total_spares} (+10% pins/bushes, +1–2 on 1×1 parts, +5% on high-qty ≥10 lots)",
            f"- **Total order pieces:** {total_qty}",
            f"- **Unique lots:** {len(lots)}",
            f"- **Errors (unavailable):** {len(errs)}",
            f"- **Warnings (rare/retired):** {len(warns)}",
            "",
            "| Status | Exact | +Spare | Order | Part | Color | Sets | Last Yr | Element ID | Name | Note |",
            "|---|---:|---:|---:|---|---|---:|---:|---|---|---|",
        ])
        for l in lots:
            sp = spare_map.get((l.rebrickable_part, l.rb_color), 0)
            ex = l.qty - sp
            sp_str = f"+{sp}" if sp else "—"
            lines.append(
                f"| {l.status} | {ex} | {sp_str} | {l.qty} | `{l.rebrickable_part}` | {l.color_label} | "
                f"{l.set_count} | {l.max_year or '-'} | `{l.element_id or '-'}` | "
                f"{l.part_name} | {l.note} |"
            )
    else:
        lines.extend([
            f"- **Total pieces:** {total_qty}",
            f"- **Unique lots:** {len(lots)}",
            f"- **Errors (unavailable):** {len(errs)}",
            f"- **Warnings (rare/retired):** {len(warns)}",
            "",
            "| Status | Qty | Part | Color | Sets | Last Yr | Element ID | Name | Note |",
            "|---|---:|---|---|---:|---:|---|---|---|",
        ])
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
