"""Deterministic color-theory engine: the "book of color combinations".

Classifies a set of garment colors against classic color-wheel schemes
(monochromatic, analogous, complementary, split-complementary, triadic)
and exposes a curated library of named palettes. Also does dominant-color
extraction straight from pixels (Pillow quantization, fully local, no
network calls or external models) so wardrobe photos can be auto-colored.
Used both to browse the color book directly and to score/validate the
suggestion engine's outfit groupings.
"""

import colorsys
import io
import re
from dataclasses import dataclass

from PIL import Image

NEUTRAL_SAT_THRESHOLD = 0.12
NEUTRAL_LOW_VALUE = 0.12
NEUTRAL_HIGH_VALUE = 0.92

SCHEMES = {
    "monochromatic": {
        "label": "Monochromatic",
        "description": "Different shades, tints, and tones of a single hue. Safe and cohesive.",
        "hue_offsets": [0],
        "tolerance": 15,
    },
    "analogous": {
        "label": "Analogous",
        "description": "Hues that sit next to each other on the color wheel (within ~60 degrees). Calm, harmonious.",
        "hue_offsets": [0, 30, 60],
        "tolerance": 25,
    },
    "complementary": {
        "label": "Complementary",
        "description": "Hues opposite each other on the wheel (180 degrees apart). High contrast, vibrant.",
        "hue_offsets": [0, 180],
        "tolerance": 20,
    },
    "split_complementary": {
        "label": "Split-complementary",
        "description": "A base hue plus the two hues adjacent to its complement. Contrast with less tension.",
        "hue_offsets": [0, 150, 210],
        "tolerance": 20,
    },
    "triadic": {
        "label": "Triadic",
        "description": "Three hues evenly spaced 120 degrees apart. Bold and balanced.",
        "hue_offsets": [0, 120, 240],
        "tolerance": 18,
    },
}

NAMED_PALETTES = [
    {"name": "Navy & Camel", "hexes": ["#1B2A4A", "#C19A6B", "#F5F0E6"], "mood": "classic, polished",
     "best_for": ["work", "smart casual"]},
    {"name": "Monochrome Black", "hexes": ["#0D0D0D", "#3A3A3A", "#8C8C8C", "#FFFFFF"], "mood": "sleek, minimal",
     "best_for": ["evening", "work", "date night"]},
    {"name": "Terracotta & Sage", "hexes": ["#C15A3C", "#8A9B6E", "#EDE3D0"], "mood": "earthy, warm",
     "best_for": ["casual", "brunch"]},
    {"name": "Burgundy & Forest", "hexes": ["#6E1F2A", "#2F4F3A", "#D8C9A3"], "mood": "rich, autumnal",
     "best_for": ["fall", "dinner"]},
    {"name": "Ocean Blues", "hexes": ["#0B3D5C", "#3E8EDE", "#BFDFF0"], "mood": "cool, calm",
     "best_for": ["summer", "casual"]},
    {"name": "Blush & Grey", "hexes": ["#E8C4C4", "#9A9A9A", "#F7F5F2"], "mood": "soft, modern",
     "best_for": ["date night", "spring"]},
    {"name": "Mustard & Denim", "hexes": ["#D9A441", "#3B5B77", "#EDEDED"], "mood": "playful, casual",
     "best_for": ["weekend", "casual"]},
    {"name": "All White", "hexes": ["#FFFFFF", "#F5F1EA", "#E3DFD6"], "mood": "crisp, clean",
     "best_for": ["summer", "resort"]},
]


@dataclass
class HueInfo:
    hex: str
    hue: float
    sat: float
    val: float
    is_neutral: bool


_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def normalize_hex(value: str) -> str:
    """Return '#RRGGBB' (uppercase) or raise ValueError for anything else."""
    match = _HEX_RE.match(value.strip()) if isinstance(value, str) else None
    if not match:
        raise ValueError(f"invalid color {value!r}; expected a hex color like #1B2A4A")
    h = match.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return "#" + h.upper()


def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = normalize_hex(hex_str)[1:]
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def hex_to_hsv(hex_str: str) -> tuple[float, float, float]:
    r, g, b = (c / 255 for c in hex_to_rgb(hex_str))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    return hue * 360, sat, val


def classify_color(hex_str: str) -> HueInfo:
    hue, sat, val = hex_to_hsv(hex_str)
    is_neutral = sat < NEUTRAL_SAT_THRESHOLD or val < NEUTRAL_LOW_VALUE or (
        val > NEUTRAL_HIGH_VALUE and sat < NEUTRAL_SAT_THRESHOLD + 0.05
    )
    return HueInfo(hex=hex_str, hue=hue, sat=sat, val=val, is_neutral=is_neutral)


def _circular_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _score_against_template(hues: list[float], offsets: list[float], tolerance: float) -> float:
    """Best-fit a set of hues against a rotated hue template; return 0..1."""
    if not hues:
        return 0.0
    best = 0.0
    for rotation in range(0, 360, 5):
        template = [(rotation + off) % 360 for off in offsets]
        total_dev = 0.0
        for hue in hues:
            nearest = min(_circular_diff(hue, t) for t in template)
            total_dev += nearest
        avg_dev = total_dev / len(hues)
        score = max(0.0, 1 - avg_dev / (tolerance * 2))
        best = max(best, score)
    return round(best, 3)


def score_combination(hexes: list[str]) -> tuple[str, float, dict[str, float]]:
    """Return (best_scheme_key, best_score, all_scheme_scores) for a list of hex colors."""
    infos = [classify_color(h) for h in hexes]
    chromatic_hues = [i.hue for i in infos if not i.is_neutral]

    if not chromatic_hues:
        return "monochromatic", 0.9, {"monochromatic": 0.9}

    if len(chromatic_hues) == 1:
        return "monochromatic", 1.0, {"monochromatic": 1.0}

    breakdown = {
        key: _score_against_template(chromatic_hues, cfg["hue_offsets"], cfg["tolerance"])
        for key, cfg in SCHEMES.items()
    }
    best_key = max(breakdown, key=breakdown.get)
    return best_key, breakdown[best_key], breakdown


def describe_combination(scheme_key: str, score: float | None = None) -> str:
    label = scheme_key.replace("_", " ")
    article = "an" if label[0] in "aeiou" else "a"
    if score is not None:
        return f"Colors form {article} {label} combination ({score * 100:.0f}% harmony match)."
    return f"Colors form {article} {label} combination."


def list_schemes() -> list[dict]:
    example_sets = {
        "monochromatic": ["#1B2A4A", "#3E5478", "#8FA3C4"],
        "analogous": ["#1B4A2A", "#1B2A4A", "#4A1B3A"],
        "complementary": ["#1B2A4A", "#4A3B1B"],
        "split_complementary": ["#1B2A4A", "#4A2E1B", "#3E1B4A"],
        "triadic": ["#4A1B1B", "#1B4A1B", "#1B1B4A"],
    }
    return [
        {
            "key": key,
            "label": cfg["label"],
            "description": cfg["description"],
            "example_hexes": example_sets[key],
        }
        for key, cfg in SCHEMES.items()
    ]


def extract_dominant_colors_from_bytes(data: bytes, num_colors: int = 2) -> list[str]:
    """Most common colors in an image, via Pillow's median-cut quantizer.

    Only the central region is sampled: garment photos are usually framed with
    the item in the middle and a floor/wall/hanger around the edges, and the
    edges would otherwise win on sheer pixel count.
    """
    with Image.open(io.BytesIO(data)) as src:
        img = src.convert("RGB")
    w, h = img.size
    mx, my = int(w * 0.2), int(h * 0.2)
    if w - 2 * mx >= 8 and h - 2 * my >= 8:
        img = img.crop((mx, my, w - mx, h - my))
    img = img.resize((120, 120))
    quantized = img.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    counts = sorted(quantized.getcolors() or [], key=lambda c: c[0], reverse=True)

    hexes: list[str] = []
    for _, idx in counts:
        offset = idx * 3
        if offset + 2 >= len(palette):
            continue
        r, g, b = palette[offset], palette[offset + 1], palette[offset + 2]
        hexes.append(f"#{r:02X}{g:02X}{b:02X}")
        if len(hexes) >= num_colors:
            break
    return hexes or ["#808080"]


def extract_dominant_colors(image_path: str, num_colors: int = 2) -> list[str]:
    with open(image_path, "rb") as fh:
        return extract_dominant_colors_from_bytes(fh.read(), num_colors)


# Reference colors for turning a hex into a word a person would use.
_NAMED_COLORS: dict[str, str] = {
    "black": "#111111", "charcoal": "#3A3A3A", "grey": "#808080", "silver": "#C0C0C0",
    "white": "#F5F5F0", "cream": "#F2EAD3", "beige": "#D8C8A8", "camel": "#C19A6B",
    "tan": "#B08D57", "brown": "#6B4423", "chocolate": "#3E2616", "navy": "#1B2A4A",
    "blue": "#2E5CB8", "sky blue": "#8FB8E8", "denim": "#3B5B77", "teal": "#1F7A7A",
    "green": "#3A8A3A", "olive": "#6B6B2A", "sage": "#8A9B6E", "forest green": "#2F4F3A",
    "mint": "#A8D8B8", "yellow": "#E8D030", "mustard": "#D9A441", "orange": "#E07020",
    "rust": "#B5602C", "terracotta": "#C15A3C", "red": "#C02020", "burgundy": "#6E1F2A",
    "pink": "#E88AA8", "blush": "#E8C4C4", "purple": "#6B3FA0", "lavender": "#B8A8D8",
}


def color_name(hex_str: str) -> str:
    r, g, b = hex_to_rgb(hex_str)
    best, best_d = "grey", float("inf")
    for name, ref in _NAMED_COLORS.items():
        rr, rg, rb = hex_to_rgb(ref)
        d = (r - rr) ** 2 + (g - rg) ** 2 + (b - rb) ** 2
        if d < best_d:
            best, best_d = name, d
    return best
