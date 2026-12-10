"""Authoritative LDraw color constants and mappings to Rebrickable and BrickLink IDs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ColorInfo:
    name: str
    ldraw_id: int
    rebrickable_id: int
    bricklink_id: int | None
    hex_rgb: str
    is_trans: bool = False


# Curated mapping of common modern & classic LEGO colors used in LDraw models.
# LDraw IDs match LDConfig.ldr; Rebrickable IDs match data/rebrickable/colors.csv;
# BrickLink IDs match BrickLink's Wanted List XML <COLOR> codes.
COLOR_TABLE: tuple[ColorInfo, ...] = (
    # Solid Neutrals
    ColorInfo("Black", 0, 0, 11, "05131D"),
    ColorInfo("White", 15, 15, 1, "FFFFFF"),
    ColorInfo("Light Bluish Gray", 71, 71, 86, "A0A5A9"),
    ColorInfo("Dark Bluish Gray", 72, 72, 85, "6C6E68"),
    ColorInfo("Light Gray (Legacy)", 7, 7, 9, "9BA19D"),
    ColorInfo("Dark Gray (Legacy)", 8, 8, 10, "6D6E5C"),
    # Greens (key for Fendt Dieselross & classic farm/industrial machinery)
    ColorInfo("Green", 2, 2, 6, "237841"),
    ColorInfo("Dark Green", 288, 288, 80, "184632"),
    ColorInfo("Bright Green", 10, 10, 36, "4B9F4A"),
    ColorInfo("Sand Green", 378, 378, 48, "A0BCAC"),
    ColorInfo("Olive Green", 330, 326, 155, "9B9A5A"),
    ColorInfo("Lime", 27, 27, 34, "BBE90B"),
    ColorInfo("Medium Green", 74, 74, 37, "73DCA1"),
    # Reds, Yellows & Oranges (wheels, warning accents, cranes)
    ColorInfo("Red", 4, 4, 5, "C91A09"),
    ColorInfo("Dark Red", 320, 320, 59, "720E0F"),
    ColorInfo("Yellow", 14, 14, 3, "F2CD37"),
    ColorInfo("Bright Light Yellow", 226, 226, 103, "FFF03A"),
    ColorInfo("Orange", 25, 25, 4, "FE8A18"),
    ColorInfo("Dark Orange", 484, 484, 68, "A95500"),
    ColorInfo("Bright Light Orange", 191, 191, 110, "F8BB3D"),
    # Blues
    ColorInfo("Blue", 1, 1, 7, "0055BF"),
    ColorInfo("Dark Blue", 272, 272, 63, "0A3463"),
    ColorInfo("Medium Blue", 73, 73, 42, "5A93DB"),
    ColorInfo("Dark Azure", 321, 321, 153, "078BC9"),
    ColorInfo("Medium Azure", 322, 322, 156, "36AEBF"),
    ColorInfo("Sand Blue", 379, 379, 55, "6074A1"),
    ColorInfo("Dark Turquoise", 3, 3, 39, "008F9B"),
    # Browns & Tans (seats, wood beds, leather accents)
    ColorInfo("Tan", 19, 19, 2, "E4CD9E"),
    ColorInfo("Dark Tan", 28, 28, 69, "958A73"),
    ColorInfo("Reddish Brown", 70, 70, 88, "582A12"),
    ColorInfo("Dark Brown", 308, 308, 120, "352100"),
    ColorInfo("Medium Nougat", 84, 84, 150, "AA7D55"),
    ColorInfo("Brown (Legacy)", 6, 6, 8, "583927"),
    # Metallics & Pearls (exhausts, pistons, badges, hydraulics)
    ColorInfo("Flat Silver", 179, 179, 95, "898788"),
    ColorInfo("Flat Silver (Alt LDraw)", 315, 179, 95, "898788"),
    ColorInfo("Pearl Dark Gray", 148, 148, 77, "575857"),
    ColorInfo("Pearl Gold", 297, 297, 115, "AA7F2E"),
    ColorInfo("Metallic Silver", 80, 80, 67, "A5A9B4"),
    ColorInfo("Metallic Gold", 82, 82, 65, "DBAC34"),
    ColorInfo("Chrome Silver", 383, 383, 22, "E0E0E0"),
    # Transparent (headlights, taillights, turn signals, cab glass)
    ColorInfo("Trans-Clear", 47, 47, 12, "FCFCFC", True),
    ColorInfo("Trans-Black / Trans-Brown", 40, 40, 13, "635F52", True),
    ColorInfo("Trans-Red", 36, 36, 17, "C91A09", True),
    ColorInfo("Trans-Orange", 57, 182, 98, "F08F1C", True),
    ColorInfo("Trans-Yellow", 46, 46, 19, "F5CD2F", True),
    ColorInfo("Trans-Light Blue", 41, 41, 15, "AEEFEC", True),
    ColorInfo("Trans-Dark Blue", 33, 33, 14, "0020A0", True),
    ColorInfo("Trans-Green", 34, 34, 20, "84B68D", True),
    ColorInfo("Trans-Bright Green", 35, 35, 108, "D9E4A7", True),
    # Rubber variants (map to base plastic color for ordering if used)
    ColorInfo("Rubber Black", 256, 0, 11, "212121"),
)

BY_LDRAW: dict[int, ColorInfo] = {c.ldraw_id: c for c in COLOR_TABLE}
BY_REBRICKABLE: dict[int, ColorInfo] = {}
for _c in COLOR_TABLE:
    BY_REBRICKABLE.setdefault(_c.rebrickable_id, _c)


class Color:
    """Convenient LDraw color code constants."""

    MAIN = 16  # Inherit parent submodel color
    BLACK = 0
    BLUE = 1
    GREEN = 2
    DARK_TURQUOISE = 3
    RED = 4
    BRIGHT_GREEN = 10
    YELLOW = 14
    WHITE = 15
    TAN = 19
    ORANGE = 25
    LIME = 27
    DARK_TAN = 28
    TRANS_DARK_BLUE = 33
    TRANS_GREEN = 34
    TRANS_BRIGHT_GREEN = 35
    TRANS_RED = 36
    TRANS_BROWN = 40
    TRANS_LIGHT_BLUE = 41
    TRANS_YELLOW = 46
    TRANS_CLEAR = 47
    REDDISH_BROWN = 70
    LIGHT_BLUISH_GRAY = 71
    DARK_BLUISH_GRAY = 72
    MEDIUM_BLUE = 73
    METALLIC_SILVER = 80
    MEDIUM_NOUGAT = 84
    PEARL_DARK_GRAY = 148
    FLAT_SILVER = 179
    TRANS_ORANGE = 57
    BRIGHT_LIGHT_ORANGE = 191
    BRIGHT_LIGHT_YELLOW = 226
    DARK_BLUE = 272
    DARK_GREEN = 288
    PEARL_GOLD = 297
    DARK_BROWN = 308
    DARK_RED = 320
    DARK_AZURE = 321
    MEDIUM_AZURE = 322
    OLIVE_GREEN = 330
    SAND_GREEN = 378
    SAND_BLUE = 379
    DARK_ORANGE = 484
    RUBBER_BLACK = 256


def ldraw_to_rebrickable_color(ldraw_id: int) -> int:
    info = BY_LDRAW.get(ldraw_id)
    return info.rebrickable_id if info else ldraw_id


def ldraw_to_bricklink_color(ldraw_id: int) -> int | None:
    info = BY_LDRAW.get(ldraw_id)
    return info.bricklink_id if info else None


def color_name(ldraw_id: int) -> str:
    info = BY_LDRAW.get(ldraw_id)
    return info.name if info else f"Color {ldraw_id}"
