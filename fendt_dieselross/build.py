#!/usr/bin/env python3
"""Master generator for the v2 Open-Frame 1:11.1 Scale Classic 1950s Fendt Dieselross F24 + Mähbalken.

Usage:
    python3 fendt_dieselross/build.py
    python3 fendt_dieselross/build.py --all
    python3 fendt_dieselross/build.py --steer 24 --hitch 25 --hood 45 --mower-fold 85
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
for p in (str(ROOT), str(MODEL_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from lib.ldraw_builder import MPDProject
from fendt.bodywork import build_bodywork_submodels
from fendt.chassis import build_chassis_submodels
from fendt.mower import build_mower_submodels
from implements import (
    build_drehpflug,
    build_kartoffelroder,
    build_kipper,
    build_kreiselheuer,
)

IMPLEMENT_BUILDERS = {
    "kreiselheuer": build_kreiselheuer,
    "kartoffelroder": build_kartoffelroder,
    "drehpflug": build_drehpflug,
    "kipper": build_kipper,
}


def build_fendt(
    out_path: Path,
    *,
    steer_deg: float = 0.0,
    hitch_deg: float = 0.0,
    crank_deg: float = 0.0,
    hood_open_deg: float = 0.0,
    mower_fold_deg: float = 0.0,
    implement: str = "none",
) -> Path:
    title = "Classic 1950s Fendt Dieselross F24 + Side Mähbalken"
    if implement != "none":
        title += f" + {implement.title()}"
    proj = MPDProject(
        name=out_path.stem,
        description=f"{title} (1:11 Scale Functional LEGO Model)",
    )
    build_chassis_submodels(proj, steer_deg=steer_deg, hitch_deg=hitch_deg, crank_deg=crank_deg)
    build_mower_submodels(proj, mower_fold_deg=mower_fold_deg)
    build_bodywork_submodels(proj, hood_open_deg=hood_open_deg)
    if implement != "none":
        if implement not in IMPLEMENT_BUILDERS:
            raise ValueError(f"Unknown implement: {implement!r}")
        IMPLEMENT_BUILDERS[implement](proj, attach_to_main=True)
    proj.write(out_path)
    print(f"Wrote {out_path}")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser(description="Generate v2 Fendt Dieselross + Mähbalken LDraw .mpd model.")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--steer", type=float, default=0.0, help="Front steering angle in degrees")
    p.add_argument("--hitch", type=float, default=0.0, help="Rear 3-point hitch lift angle in degrees")
    p.add_argument("--crank", type=float, default=0.0, help="Engine crank phase in degrees")
    p.add_argument("--hood", type=float, default=0.0, help="Hood opening angle in degrees")
    p.add_argument("--mower-fold", type=float, default=0.0, help="Mähbalken fold angle (0=down cutting, 85=upright transport)")
    p.add_argument(
        "--implement",
        choices=["none", "kreiselheuer", "kartoffelroder", "drehpflug", "kipper"],
        default="none",
        help="Optional rear 3-point / drawbar implement to couple onto the tractor",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="Regenerate all 9 .mpd models (tractor + 4 standalone implements + 4 coupled tractor+implement models)",
    )
    args = p.parse_args()
    models_dir = MODEL_DIR / "models"
    if args.all:
        build_fendt(models_dir / "fendt_dieselross.mpd")
        for impl_name, builder in IMPLEMENT_BUILDERS.items():
            standalone = MPDProject(
                name=f"impl_{impl_name}",
                description=f"Fendt Dieselross Rear Implement: {impl_name.title()}",
            )
            builder(standalone, attach_to_main=True)
            standalone_out = models_dir / f"impl_{impl_name}.mpd"
            standalone.write(standalone_out)
            print(f"Wrote {standalone_out}")
            build_fendt(models_dir / f"fendt_with_{impl_name}.mpd", implement=impl_name)
        return

    out = args.out
    if out is None:
        fname = "fendt_dieselross.mpd" if args.implement == "none" else f"fendt_with_{args.implement}.mpd"
        out = models_dir / fname
    build_fendt(
        out,
        steer_deg=args.steer,
        hitch_deg=args.hitch,
        crank_deg=args.crank,
        hood_open_deg=args.hood,
        mower_fold_deg=args.mower_fold,
        implement=args.implement,
    )


if __name__ == "__main__":
    main()
