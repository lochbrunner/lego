#!/usr/bin/env python3
"""Merge and validate a single unified ordering BOM across the Fendt Dieselross F24 + all 4 rear implements.

Usage:
    python3 fendt_dieselross/build_bom.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.unified_bom import ModelBomSpec, build_unified_bom

MODELS = (
    ModelBomSpec("tractor", "Fendt Dieselross F24 + Mähbalken", MODEL_DIR / "models" / "fendt_dieselross.mpd"),
    ModelBomSpec("kreiselheuer", "Kreiselheuer (Rotary Hay Tedder)", MODEL_DIR / "models" / "impl_kreiselheuer.mpd"),
    ModelBomSpec("kartoffelroder", "Kartoffelroder (Spinner Potato Digger)", MODEL_DIR / "models" / "impl_kartoffelroder.mpd"),
    ModelBomSpec("drehpflug", "Zweischar-Volldrehpflug (Reversible Plow)", MODEL_DIR / "models" / "impl_drehpflug.mpd"),
    ModelBomSpec("kipper", "Einachs-Kipper (Tipping Wooden Trailer)", MODEL_DIR / "models" / "impl_kipper.mpd"),
)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build & validate unified Fendt Dieselross collection BOM.")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if any BOM part/color ERROR is found")
    args = ap.parse_args()

    payload = build_unified_bom(
        MODELS,
        bom_dir=MODEL_DIR / "bom",
        docs_dir=ROOT / "docs" / "fendt_dieselross",
        collection_stem="fendt_complete_collection",
        title="Classic 1950s Fendt Dieselross F24 — Complete 5-Model LEGO Collection",
        extra_copy_stems=(
            "fendt_dieselross",
            "impl_kreiselheuer",
            "impl_kartoffelroder",
            "impl_drehpflug",
            "impl_kipper",
        ),
        extra_export_mpds=(
            MODEL_DIR / "models" / "fendt_with_kreiselheuer.mpd",
            MODEL_DIR / "models" / "fendt_with_kartoffelroder.mpd",
            MODEL_DIR / "models" / "fendt_with_drehpflug.mpd",
            MODEL_DIR / "models" / "fendt_with_kipper.mpd",
        ),
    )
    err_count = int(payload.get("errors", 0))
    if args.strict and err_count > 0:
        print(f"ERROR: Unified BOM validation failed with {err_count} invalid part/color lot(s)!", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
