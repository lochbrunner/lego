#!/usr/bin/env python3
"""Master generator for the v2 Open-Frame 1:11.1 Scale Classic 1950s Fendt Dieselross F24 + Mähbalken.

Usage:
    python3 scripts/build_fendt_dieselross.py
    python3 scripts/build_fendt_dieselross.py --steer 24 --hitch 25 --hood 45 --mower-fold 85
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ldraw_builder import MPDProject
from fendt.bodywork import build_bodywork_submodels
from fendt.chassis import build_chassis_submodels
from fendt.mower import build_mower_submodels

ROOT = Path(__file__).resolve().parent.parent


def build_fendt(
    out_path: Path,
    *,
    steer_deg: float = 0.0,
    hitch_deg: float = 0.0,
    crank_deg: float = 0.0,
    hood_open_deg: float = 0.0,
    mower_fold_deg: float = 0.0,
) -> Path:
    proj = MPDProject(
        name=out_path.stem,
        description="Classic 1950s Fendt Dieselross F24 + Side Mähbalken (1:11 Scale Functional LEGO Model)",
    )
    build_chassis_submodels(proj, steer_deg=steer_deg, hitch_deg=hitch_deg, crank_deg=crank_deg)
    build_mower_submodels(proj, mower_fold_deg=mower_fold_deg)
    build_bodywork_submodels(proj, hood_open_deg=hood_open_deg)
    proj.write(out_path)
    print(f"Wrote {out_path}")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser(description="Generate v2 Fendt Dieselross + Mähbalken LDraw .mpd model.")
    p.add_argument("--out", type=Path, default=ROOT / "models" / "fendt_dieselross.mpd")
    p.add_argument("--steer", type=float, default=0.0, help="Front steering angle in degrees")
    p.add_argument("--hitch", type=float, default=0.0, help="Rear 3-point hitch lift angle in degrees")
    p.add_argument("--crank", type=float, default=0.0, help="Engine crank phase in degrees")
    p.add_argument("--hood", type=float, default=0.0, help="Hood opening angle in degrees")
    p.add_argument("--mower-fold", type=float, default=0.0, help="Mähbalken fold angle (0=down cutting, 85=upright transport)")
    args = p.parse_args()
    build_fendt(
        args.out,
        steer_deg=args.steer,
        hitch_deg=args.hitch,
        crank_deg=args.crank,
        hood_open_deg=args.hood,
        mower_fold_deg=args.mower_fold,
    )


if __name__ == "__main__":
    main()
