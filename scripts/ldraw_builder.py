"""Programmatic LDraw (.ldr / .mpd) CAD library and geometry inspector.

LDraw Coordinate System (in LDU, where 1 LDU = 0.4 mm):
    +X : right
    -Y : UP   (+Y is DOWN!)
    +Z : away (right-handed: X x Y = Z)

Standard LEGO Grid Dimensions:
    1 stud pitch     = 20 LDU = 8.0 mm
    1 plate height   =  8 LDU = 3.2 mm
    1 brick height   = 24 LDU = 9.6 mm  (3 plates)
    1 stud height    =  4 LDU = 1.6 mm  (sits from y = -4 to y = 0 on standard bricks)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable

LDRAW_DIR = Path.home() / "ldraw"

STUD = 20.0
PLATE = 8.0
BRICK = 24.0
LDU_TO_MM = 0.4

Mat3 = tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
]

IDENTITY: Mat3 = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)


def _clean_float(v: float, ndigits: int = 4) -> str:
    r = round(float(v), ndigits)
    if abs(r) < 10 ** (-ndigits):
        r = 0.0
    if r == int(r):
        return str(int(r))
    return f"{r:.{ndigits}f}".rstrip("0").rstrip(".")


def mat_mul(a: Mat3, b: Mat3) -> Mat3:
    return tuple(
        tuple(
            sum(a[i][k] * b[k][j] for k in range(3))
            for j in range(3)
        )
        for i in range(3)
    )  # type: ignore[return-value]


def mat_vec(m: Mat3, v: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def rot_x(deg: float) -> Mat3:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (1.0, 0.0, 0.0),
        (0.0, c, -s),
        (0.0, s, c),
    )


def rot_y(deg: float) -> Mat3:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (c, 0.0, s),
        (0.0, 1.0, 0.0),
        (-s, 0.0, c),
    )


def rot_z(deg: float) -> Mat3:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (c, -s, 0.0),
        (s, c, 0.0),
        (0.0, 0.0, 1.0),
    )


def rot_xyz(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> Mat3:
    """Apply rotations in order X, then Y, then Z (i.e. Rz @ Ry @ Rx)."""
    m = IDENTITY
    if rx:
        m = mat_mul(rot_x(rx), m)
    if ry:
        m = mat_mul(rot_y(ry), m)
    if rz:
        m = mat_mul(rot_z(rz), m)
    return m


# Common cardinal Y-axis (vertical) rotations
ROT_Y0 = IDENTITY
ROT_Y90 = rot_y(90)
ROT_Y180 = rot_y(180)
ROT_Y270 = rot_y(270)

# Verified Technic Liftarm orientations (LDraw default: length along Z, holes along Y)
BEAM_Z_HOLES_Y = IDENTITY
BEAM_Z_HOLES_X = rot_z(90)
BEAM_X_HOLES_Y = rot_y(90)
BEAM_X_HOLES_Z = mat_mul(rot_y(90), rot_z(90))
BEAM_Y_HOLES_X = mat_mul(rot_x(90), rot_z(90))
BEAM_Y_HOLES_Z = rot_x(90)

# Verified Technic Axle / Pin orientations (LDraw default: axis along X)
AXLE_X = IDENTITY
AXLE_Y = rot_z(90)
AXLE_Z = rot_y(90)

# Verified Technic Gear / Wheel / U-joint orientations (LDraw default: axis along Z)
GEAR_Z = IDENTITY
GEAR_X = rot_y(90)
GEAR_NX = rot_y(-90)
GEAR_Y = rot_x(90)


def normalize_part_ref(part: str) -> str:
    p = part.strip().replace("\\", "/")
    if not p.lower().endswith((".dat", ".ldr", ".mpd")):
        p += ".dat"
    return p


@lru_cache(maxsize=8192)
def resolve_ldraw_file(ref: str, ldraw_dir: Path = LDRAW_DIR) -> Path | None:
    """Resolve an LDraw part or primitive reference case-insensitively."""
    norm = ref.strip().replace("\\", "/")
    lower = norm.lower()
    search_roots = [
        ldraw_dir / "parts",
        ldraw_dir / "p",
        ldraw_dir / "parts" / "s",
        ldraw_dir / "p" / "48",
        ldraw_dir / "p" / "8",
    ]
    for root in search_roots:
        for candidate in (root / norm, root / lower):
            if candidate.is_file():
                return candidate
    return None


@dataclass(frozen=True)
class BBox:
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float

    @property
    def size(self) -> tuple[float, float, float]:
        return (self.max_x - self.min_x, self.max_y - self.min_y, self.max_z - self.min_z)

    @property
    def center(self) -> tuple[float, float, float]:
        return (
            0.5 * (self.min_x + self.max_x),
            0.5 * (self.min_y + self.max_y),
            0.5 * (self.min_z + self.max_z),
        )

    def format_summary(self) -> str:
        sx, sy, sz = self.size
        return (
            f"X:[{self.min_x:.1f}, {self.max_x:.1f}] ({sx:.1f} LDU / {sx/STUD:.2f} studs)\n"
            f"Y:[{self.min_y:.1f}, {self.max_y:.1f}] ({sy:.1f} LDU / {sy/PLATE:.2f} plates, -Y is UP)\n"
            f"Z:[{self.min_z:.1f}, {self.max_z:.1f}] ({sz:.1f} LDU / {sz/STUD:.2f} studs)"
        )


def _transform_point(
    m: Mat3,
    t: tuple[float, float, float],
    p: tuple[float, float, float],
) -> tuple[float, float, float]:
    rp = mat_vec(m, p)
    return (rp[0] + t[0], rp[1] + t[1], rp[2] + t[2])


@lru_cache(maxsize=4096)
def ldraw_part_bbox(part_ref: str, ldraw_dir: Path = LDRAW_DIR) -> BBox | None:
    """Compute the exact vertex bounding box (in LDU) of an LDraw .dat file."""
    path = resolve_ldraw_file(normalize_part_ref(part_ref), ldraw_dir)
    if path is None:
        return None
    acc = [float("inf"), float("-inf"), float("inf"), float("-inf"), float("inf"), float("-inf")]
    _accum_bbox(path, ldraw_dir, IDENTITY, (0.0, 0.0, 0.0), 0, acc)
    if acc[0] == float("inf"):
        return None
    return BBox(acc[0], acc[1], acc[2], acc[3], acc[4], acc[5])


def _accum_bbox(
    path: Path,
    ldraw_dir: Path,
    m: Mat3,
    t: tuple[float, float, float],
    depth: int,
    acc: list[float],
) -> None:
    if depth > 14:
        return
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        code = parts[0]
        if code == "1" and len(parts) >= 15:
            x, y, z = float(parts[2]), float(parts[3]), float(parts[4])
            a, b, c, d, e, f, g, h, i = (float(v) for v in parts[5:14])
            sub_ref = " ".join(parts[14:])
            sub_path = resolve_ldraw_file(sub_ref, ldraw_dir)
            if sub_path is None:
                continue
            sm: Mat3 = ((a, b, c), (d, e, f), (g, h, i))
            rx, ry, rz = mat_vec(m, (x, y, z))
            nt = (rx + t[0], ry + t[1], rz + t[2])
            nm = mat_mul(m, sm)
            _accum_bbox(sub_path, ldraw_dir, nm, nt, depth + 1, acc)
        elif code in ("3", "4"):
            n = 3 if code == "3" else 4
            if len(parts) < 2 + 3 * n:
                continue
            vals = [float(v) for v in parts[2 : 2 + 3 * n]]
            for k in range(n):
                vx, vy, vz = mat_vec(m, (vals[3 * k], vals[3 * k + 1], vals[3 * k + 2]))
                vx += t[0]
                vy += t[1]
                vz += t[2]
                if vx < acc[0]:
                    acc[0] = vx
                if vx > acc[1]:
                    acc[1] = vx
                if vy < acc[2]:
                    acc[2] = vy
                if vy > acc[3]:
                    acc[3] = vy
                if vz < acc[4]:
                    acc[4] = vz
                if vz > acc[5]:
                    acc[5] = vz


@dataclass
class Placement:
    part: str
    color: int
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rot: Mat3 = IDENTITY
    comment: str | None = None
    is_submodel: bool = False

    def to_ldraw(self) -> list[str]:
        lines: list[str] = []
        if self.comment:
            lines.append(f"0 // {self.comment}")
        x, y, z = self.pos
        r = self.rot
        nums = [
            _clean_float(x),
            _clean_float(y),
            _clean_float(z),
            _clean_float(r[0][0]),
            _clean_float(r[0][1]),
            _clean_float(r[0][2]),
            _clean_float(r[1][0]),
            _clean_float(r[1][1]),
            _clean_float(r[1][2]),
            _clean_float(r[2][0]),
            _clean_float(r[2][1]),
            _clean_float(r[2][2]),
        ]
        lines.append(f"1 {self.color} {' '.join(nums)} {self.part}")
        return lines


@dataclass
class SubModel:
    name: str
    description: str = ""
    author: str = "Antigravity LEGO CAD"
    items: list[Placement | str] = field(default_factory=list)

    @property
    def filename(self) -> str:
        return self.name if self.name.lower().endswith(".ldr") else f"{self.name}.ldr"

    def comment(self, text: str) -> "SubModel":
        self.items.append(f"0 // {text}")
        return self

    def step(self) -> "SubModel":
        self.items.append("0 STEP")
        return self

    def add(
        self,
        part: str,
        color: int,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: Mat3 = IDENTITY,
        *,
        comment: str | None = None,
        validate: bool = True,
    ) -> "SubModel":
        ref = normalize_part_ref(part)
        if validate and resolve_ldraw_file(ref) is None:
            raise FileNotFoundError(
                f"LDraw part '{ref}' not found in {LDRAW_DIR}. "
                "Use scripts/part_lookup.py to verify part numbers."
            )
        self.items.append(Placement(ref, color, pos, rot, comment=comment, is_submodel=False))
        return self

    def add_grid(
        self,
        part: str,
        color: int,
        stud_x: float = 0.0,
        plate_up: float = 0.0,
        stud_z: float = 0.0,
        rot: Mat3 = IDENTITY,
        *,
        comment: str | None = None,
        validate: bool = True,
    ) -> "SubModel":
        """Place a part using intuitive grid coordinates: stud_x, plate_up (+ is UP), stud_z."""
        return self.add(
            part,
            color,
            pos=(stud_x * STUD, -plate_up * PLATE, stud_z * STUD),
            rot=rot,
            comment=comment,
            validate=validate,
        )

    def add_submodel(
        self,
        sub: "SubModel",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: Mat3 = IDENTITY,
        color: int = 16,
        *,
        comment: str | None = None,
    ) -> "SubModel":
        self.items.append(Placement(sub.filename, color, pos, rot, comment=comment, is_submodel=True))
        return self

    def to_lines(self) -> list[str]:
        lines = [
            f"0 FILE {self.filename}",
            f"0 {self.description or self.name}",
            f"0 Name: {self.filename}",
            f"0 Author: {self.author}",
            "0 !LDRAW_ORG Model",
        ]
        for item in self.items:
            if isinstance(item, str):
                lines.append(item)
            else:
                lines.extend(item.to_ldraw())
        lines.append("0 NOFILE")
        return lines


class MPDProject:
    """Multi-Part Document (.mpd) assembly container."""

    def __init__(self, name: str, description: str = "", author: str = "Antigravity LEGO CAD") -> None:
        self.main = SubModel(name=name, description=description or name, author=author)
        self.submodels: list[SubModel] = []

    def submodel(self, name: str, description: str = "") -> SubModel:
        sub = SubModel(name=name, description=description or name, author=self.main.author)
        self.submodels.append(sub)
        return sub

    def to_text(self) -> str:
        blocks: list[str] = ["\n".join(self.main.to_lines())]
        for sub in self.submodels:
            blocks.append("\n".join(sub.to_lines()))
        return "\n\n".join(blocks) + "\n"

    def write(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.to_text(), encoding="utf-8")
        return out
