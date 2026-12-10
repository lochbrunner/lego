#!/usr/bin/env python3
"""Build a fast SQLite catalog index from Rebrickable CSV downloads.

Usage:
    python3 scripts/build_catalog_db.py
"""

from __future__ import annotations

import csv
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "rebrickable"
DB_PATH = DATA_DIR / "catalog.sqlite"


def build_db() -> None:
    t0 = time.time()
    required = [
        "colors.csv",
        "part_categories.csv",
        "parts.csv",
        "elements.csv",
        "part_relationships.csv",
        "sets.csv",
        "inventories.csv",
        "inventory_parts.csv",
    ]
    missing = [f for f in required if not (DATA_DIR / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing Rebrickable CSVs in {DATA_DIR}: {missing}")

    tmp_db = DB_PATH.with_suffix(".sqlite.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    cur = conn.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;
        PRAGMA temp_store = MEMORY;

        CREATE TABLE colors (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            rgb TEXT,
            is_trans INTEGER,
            num_parts INTEGER,
            num_sets INTEGER,
            y1 INTEGER,
            y2 INTEGER
        );

        CREATE TABLE part_categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );

        CREATE TABLE parts (
            part_num TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            part_cat_id INTEGER,
            part_material TEXT
        );

        CREATE TABLE elements (
            element_id TEXT PRIMARY KEY,
            part_num TEXT NOT NULL,
            color_id INTEGER NOT NULL,
            design_id TEXT
        );

        CREATE TABLE part_relationships (
            rel_type TEXT NOT NULL,
            child_part_num TEXT NOT NULL,
            parent_part_num TEXT NOT NULL
        );

        CREATE TABLE part_color_stats (
            part_num TEXT NOT NULL,
            color_id INTEGER NOT NULL,
            set_count INTEGER NOT NULL,
            total_qty INTEGER NOT NULL,
            min_year INTEGER,
            max_year INTEGER,
            PRIMARY KEY (part_num, color_id)
        );
        """
    )

    def to_int(val: str) -> int | None:
        return int(val) if val and val.strip() != "" else None

    print("Loading colors.csv...")
    with open(DATA_DIR / "colors.csv", newline="", encoding="utf-8") as f:
        cur.executemany(
            "INSERT INTO colors VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                (
                    int(r["id"]),
                    r["name"],
                    r["rgb"],
                    1 if r["is_trans"].lower() == "true" else 0,
                    to_int(r.get("num_parts", "")) or 0,
                    to_int(r.get("num_sets", "")) or 0,
                    to_int(r.get("y1", "")),
                    to_int(r.get("y2", "")),
                )
                for r in csv.DictReader(f)
            ),
        )

    print("Loading part_categories.csv...")
    with open(DATA_DIR / "part_categories.csv", newline="", encoding="utf-8") as f:
        cur.executemany(
            "INSERT INTO part_categories VALUES (?, ?)",
            ((int(r["id"]), r["name"]) for r in csv.DictReader(f)),
        )

    print("Loading parts.csv...")
    with open(DATA_DIR / "parts.csv", newline="", encoding="utf-8") as f:
        cur.executemany(
            "INSERT INTO parts VALUES (?, ?, ?, ?)",
            (
                (r["part_num"], r["name"], to_int(r["part_cat_id"]), r["part_material"])
                for r in csv.DictReader(f)
            ),
        )

    print("Loading elements.csv...")
    with open(DATA_DIR / "elements.csv", newline="", encoding="utf-8") as f:
        cur.executemany(
            "INSERT OR IGNORE INTO elements VALUES (?, ?, ?, ?)",
            (
                (r["element_id"], r["part_num"], int(r["color_id"]), r.get("design_id", ""))
                for r in csv.DictReader(f)
            ),
        )

    print("Loading part_relationships.csv...")
    with open(DATA_DIR / "part_relationships.csv", newline="", encoding="utf-8") as f:
        cur.executemany(
            "INSERT INTO part_relationships VALUES (?, ?, ?)",
            (
                (r["rel_type"], r["child_part_num"], r["parent_part_num"])
                for r in csv.DictReader(f)
            ),
        )

    print("Aggregating part/color availability from sets, inventories & inventory_parts...")
    set_years: dict[str, int] = {}
    with open(DATA_DIR / "sets.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            yr = to_int(r.get("year", ""))
            if yr is not None:
                set_years[r["set_num"]] = yr

    inv_year: dict[str, int | None] = {}
    with open(DATA_DIR / "inventories.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            inv_year[r["id"]] = set_years.get(r["set_num"])

    # Aggregate: (part_num, color_id) -> [set_count, total_qty, min_year, max_year]
    stats: dict[tuple[str, int], list[int | None]] = {}
    with open(DATA_DIR / "inventory_parts.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r.get("is_spare", "").lower() == "true":
                continue
            key = (r["part_num"], int(r["color_id"]))
            qty = int(r["quantity"])
            yr = inv_year.get(r["inventory_id"])
            entry = stats.get(key)
            if entry is None:
                stats[key] = [1, qty, yr, yr]
            else:
                entry[0] += 1  # type: ignore[operator]
                entry[1] += qty  # type: ignore[operator]
                if yr is not None:
                    if entry[2] is None or yr < entry[2]:
                        entry[2] = yr
                    if entry[3] is None or yr > entry[3]:
                        entry[3] = yr

    cur.executemany(
        "INSERT INTO part_color_stats VALUES (?, ?, ?, ?, ?, ?)",
        ((k[0], k[1], v[0], v[1], v[2], v[3]) for k, v in stats.items()),
    )

    print("Creating indexes...")
    cur.executescript(
        """
        CREATE INDEX idx_parts_name ON parts(name COLLATE NOCASE);
        CREATE INDEX idx_elements_part_color ON elements(part_num, color_id);
        CREATE INDEX idx_rel_child ON part_relationships(child_part_num);
        CREATE INDEX idx_rel_parent ON part_relationships(parent_part_num);
        CREATE INDEX idx_stats_part ON part_color_stats(part_num);
        """
    )

    conn.commit()
    conn.close()
    tmp_db.replace(DB_PATH)
    size_mb = DB_PATH.stat().st_size / (1024 * 1024)
    print(f"Built {DB_PATH} ({size_mb:.1f} MB) with {len(stats):,} part-color pairs in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    build_db()
