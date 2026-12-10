#!/usr/bin/env python3
"""Fast LEGO part, LDraw geometry, and Rebrickable color-availability lookup CLI.

Usage:
    python3 scripts/part_lookup.py search "tractor tire"
    python3 scripts/part_lookup.py search "technic beam 15" --color 288
    python3 scripts/part_lookup.py info 3001
    python3 scripts/part_lookup.py info 32278 --top-colors 20
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from colors import BY_REBRICKABLE, ldraw_to_rebrickable_color
from ldraw_builder import LDRAW_DIR, ldraw_part_bbox, resolve_ldraw_file

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "rebrickable" / "catalog.sqlite"


def get_conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Catalog DB not found at {DB_PATH}. Run: python3 scripts/build_catalog_db.py"
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def find_related_parts(conn: sqlite3.Connection, part_num: str) -> list[str]:
    """Return canonical + mold/alternate related Rebrickable part numbers."""
    seen = [part_num]
    rows = conn.execute(
        """
        SELECT rel_type, child_part_num, parent_part_num
        FROM part_relationships
        WHERE (child_part_num = ? OR parent_part_num = ?)
          AND rel_type IN ('M', 'A', 'T')
        """,
        (part_num, part_num),
    ).fetchall()
    for r in rows:
        for cand in (r["child_part_num"], r["parent_part_num"]):
            if cand not in seen:
                seen.append(cand)
    return seen


def cmd_search(args: argparse.Namespace) -> None:
    conn = get_conn()
    terms = args.query.strip().split()
    where = " AND ".join("p.name LIKE ?" for _ in terms)
    params: list[object] = [f"%{t}%" for t in terms]

    if args.color is not None:
        rb_color = ldraw_to_rebrickable_color(args.color)
        sql = f"""
            SELECT p.part_num, p.name, c.name AS cat,
                   s.set_count, s.max_year
            FROM parts p
            LEFT JOIN part_categories c ON c.id = p.part_cat_id
            JOIN part_color_stats s ON s.part_num = p.part_num AND s.color_id = ?
            WHERE {where}
            ORDER BY s.set_count DESC
            LIMIT ?
        """
        params = [rb_color, *params, args.limit]
    else:
        sql = f"""
            SELECT p.part_num, p.name, c.name AS cat,
                   COALESCE(SUM(s.set_count), 0) AS set_count,
                   MAX(s.max_year) AS max_year
            FROM parts p
            LEFT JOIN part_categories c ON c.id = p.part_cat_id
            LEFT JOIN part_color_stats s ON s.part_num = p.part_num
            WHERE {where}
            GROUP BY p.part_num
            ORDER BY set_count DESC
            LIMIT ?
        """
        params = [*params, args.limit]

    rows = conn.execute(sql, params).fetchall()
    if not rows:
        print("No matching parts found.")
        return

    print(f"{'Part':<12} {'LDraw':<6} {'Sets':>6} {'LastYr':>6}  {'Category':<24} Name")
    print("-" * 96)
    for r in rows:
        pnum = r["part_num"]
        has_dat = "yes" if resolve_ldraw_file(f"{pnum}.dat") else "no"
        yr = str(r["max_year"]) if r["max_year"] else "-"
        cat = (r["cat"] or "")[:24]
        print(f"{pnum:<12} {has_dat:<6} {r['set_count']:>6} {yr:>6}  {cat:<24} {r['name']}")


def cmd_info(args: argparse.Namespace) -> None:
    conn = get_conn()
    pnum = args.part.strip().removesuffix(".dat").removesuffix(".DAT")
    row = conn.execute(
        """
        SELECT p.part_num, p.name, c.name AS cat, p.part_material
        FROM parts p
        LEFT JOIN part_categories c ON c.id = p.part_cat_id
        WHERE p.part_num = ?
        """,
        (pnum,),
    ).fetchone()

    print(f"=== Part: {pnum} ===")
    if row:
        print(f"Name     : {row['name']}")
        print(f"Category : {row['cat']} ({row['part_material']})")
    else:
        print("Rebrickable: not found under exact ID")

    # LDraw geometry inspection
    dat_path = resolve_ldraw_file(f"{pnum}.dat")
    if dat_path:
        print(f"LDraw    : {dat_path}")
        first_line = dat_path.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
        print(f"LDrawDesc: {first_line.lstrip('0').strip()}")
        bb = ldraw_part_bbox(pnum, LDRAW_DIR)
        if bb:
            print("BBox (LDU):")
            for line in bb.format_summary().splitlines():
                print(f"  {line}")
    else:
        print("LDraw    : NOT FOUND in ~/ldraw/parts")

    related = find_related_parts(conn, pnum)
    if len(related) > 1:
        print(f"Molds/Alt: {', '.join(related[1:])}")

    placeholders = ",".join("?" for _ in related)
    color_rows = conn.execute(
        f"""
        SELECT s.color_id, c.name AS color_name,
               SUM(s.set_count) AS sets,
               SUM(s.total_qty) AS qty,
               MIN(s.min_year) AS min_yr,
               MAX(s.max_year) AS max_yr
        FROM part_color_stats s
        JOIN colors c ON c.id = s.color_id
        WHERE s.part_num IN ({placeholders})
        GROUP BY s.color_id
        ORDER BY sets DESC
        LIMIT ?
        """,
        (*related, args.top_colors),
    ).fetchall()

    if color_rows:
        print(f"\nTop Available Colors (across {', '.join(related)}):")
        print(f"  {'LDraw':>5} {'RB':>4} {'BL':>4}  {'Color Name':<24} {'Sets':>6} {'Years':<11} Element ID")
        print("  " + "-" * 78)
        for cr in color_rows:
            rb_id = cr["color_id"]
            cinfo = BY_REBRICKABLE.get(rb_id)
            ld_id = str(cinfo.ldraw_id) if cinfo else str(rb_id)
            bl_id = str(cinfo.bricklink_id) if (cinfo and cinfo.bricklink_id is not None) else "-"
            el_row = conn.execute(
                f"SELECT element_id FROM elements WHERE part_num IN ({placeholders}) AND color_id = ? LIMIT 1",
                (*related, rb_id),
            ).fetchone()
            el_id = el_row["element_id"] if el_row else "-"
            yrs = f"{cr['min_yr'] or '?'}-{cr['max_yr'] or '?'}"
            print(
                f"  {ld_id:>5} {rb_id:>4} {bl_id:>4}  {cr['color_name'][:24]:<24} "
                f"{cr['sets']:>6} {yrs:<11} {el_id}"
            )
    else:
        print("\nNo set inventory color stats found in Rebrickable.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Search LEGO parts & inspect LDraw geometry/colors.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", help="Search parts by keyword")
    p_search.add_argument("query", help="Keywords to match in part name")
    p_search.add_argument("--color", type=int, default=None, help="Filter by LDraw color ID")
    p_search.add_argument("--limit", type=int, default=25, help="Max results")
    p_search.set_defaults(func=cmd_search)

    p_info = sub.add_parser("info", help="Inspect a part's LDraw bounding box and available colors")
    p_info.add_argument("part", help="LDraw / Rebrickable part number (e.g. 3001 or 32278)")
    p_info.add_argument("--top-colors", type=int, default=15, help="Max colors to list")
    p_info.set_defaults(func=cmd_info)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
