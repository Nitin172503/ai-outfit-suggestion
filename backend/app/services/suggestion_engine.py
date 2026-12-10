"""Occasion-aware outfit suggestions — fully local and deterministic.

Candidates are assembled in stages (base garments, then shoes, then optional
outerwear), keeping only the strongest few at each stage so a large wardrobe
doesn't explode combinatorially. Each candidate is scored on three things:

  * color harmony   — the color-wheel engine in color_engine.py
  * occasion fit    — simple, explainable rules per occasion profile
  * completeness    — a full outfit beats a partial one

A greedy diversity pass then picks results that differ from each other, so the
user doesn't get five near-identical outfits that only swap a jacket.
"""

import random
from dataclasses import dataclass, field

from app.services import color_engine
from app.services.color_engine import classify_color

WEIGHT_HARMONY = 0.55
WEIGHT_FIT = 0.35
WEIGHT_COMPLETE = 0.10

MAX_PER_CATEGORY = 16
BEAM_WIDTH = 30
MAX_RESULTS = 6
MIN_MATCH = 0.30
OVERLAP_PENALTY = 0.12

BASE_CATEGORIES = {"top", "bottom", "dress", "outerwear", "shoes"}

OCCASION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "formal": ("formal", "wedding", "gala", "black tie", "ceremony", "funeral"),
    "work": ("work", "office", "business", "interview", "meeting", "professional", "conference"),
    "evening": ("party", "club", "night", "date", "dinner", "evening", "cocktail", "drinks"),
}

LOUD_PATTERNS = {"graphic", "floral", "plaid", "striped"}


def occasion_profile(text: str) -> str:
    lowered = (text or "").lower()
    for profile, words in OCCASION_KEYWORDS.items():
        if any(w in lowered for w in words):
            return profile
    return "casual"


@dataclass
class Piece:
    id: int
    category: str
    color: str
    pattern: str
    label: str


@dataclass
class Candidate:
    pieces: list[Piece]
    harmony_key: str = ""
    harmony: float = 0.0
    fit: float = 0.0
    complete: float = 0.0
    match: float = 0.0
    reasons: list[str] = field(default_factory=list)

    @property
    def ids(self) -> frozenset[int]:
        return frozenset(p.id for p in self.pieces)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _label(item: dict) -> str:
    desc = (item.get("description") or "").strip()
    return desc or f"{color_engine.color_name(item['primary_color'])} {item['category']}"


def _to_piece(item: dict) -> Piece | None:
    try:
        color = color_engine.normalize_hex(item.get("primary_color") or "")
    except ValueError:
        return None
    return Piece(
        id=item["id"],
        category=item["category"],
        color=color,
        pattern=item.get("pattern") or "solid",
        label=_label({**item, "primary_color": color}),
    )


def _completeness(pieces: list[Piece]) -> float:
    cats = {p.category for p in pieces}
    score = 0.6
    if "shoes" in cats:
        score += 0.3
    if "outerwear" in cats:
        score += 0.1
    return score


def _occasion_fit(profile: str, pieces: list[Piece], harmony_key: str) -> tuple[float, list[str]]:
    infos = [classify_color(p.color) for p in pieces]
    n = len(infos)
    neutral_ratio = sum(i.is_neutral for i in infos) / n
    dark_ratio = sum(i.val < 0.35 for i in infos) / n
    chromatic = [i for i in infos if not i.is_neutral]
    avg_sat = sum(i.sat for i in chromatic) / len(chromatic) if chromatic else 0.0
    patterned = [p for p in pieces if p.pattern != "solid"]
    loud = [p for p in pieces if p.pattern in LOUD_PATTERNS]

    reasons: list[str] = []
    if profile == "work":
        fit = 0.55
        if neutral_ratio >= 0.5:
            fit += 0.25
            reasons.append("A neutral base keeps it work-appropriate.")
        if len(chromatic) <= 1:
            fit += 0.10
        if avg_sat > 0.75:
            fit -= 0.20
            reasons.append("The bright color is bold for an office setting.")
        if loud:
            fit -= 0.15
    elif profile == "formal":
        fit = 0.50
        if neutral_ratio >= 0.66:
            fit += 0.30
            reasons.append("Mostly neutral tones read as formal.")
        if dark_ratio >= 0.33:
            fit += 0.15
            reasons.append("Dark tones add formality.")
        if len(chromatic) > 1:
            fit -= 0.30
            reasons.append("Several colors are busy for a formal event.")
        if loud:
            fit -= 0.25
    elif profile == "evening":
        fit = 0.55
        if dark_ratio >= 0.34:
            fit += 0.20
            reasons.append("Dark tones suit an evening out.")
        if harmony_key in ("complementary", "triadic", "split_complementary"):
            fit += 0.15
            reasons.append("The contrast gives it evening impact.")
        if chromatic:
            fit += 0.10
    else:
        fit = 0.75
        if harmony_key in ("monochromatic", "analogous"):
            fit += 0.10

    if len(patterned) >= 2:
        fit -= 0.15 * (len(patterned) - 1)
        reasons.append("Two patterns together may compete.")
    return _clamp(fit), reasons


def _score(profile: str, pieces: list[Piece]) -> Candidate:
    key, harmony, _ = color_engine.score_combination([p.color for p in pieces])
    fit, reasons = _occasion_fit(profile, pieces, key)
    complete = _completeness(pieces)
    match = WEIGHT_HARMONY * harmony + WEIGHT_FIT * fit + WEIGHT_COMPLETE * complete
    return Candidate(pieces, key, harmony, fit, complete, _clamp(match), reasons)


def _name(pieces: list[Piece]) -> str:
    labels = [p.label for p in pieces]
    name = " + ".join(labels[:3])
    if len(labels) > 3:
        name += f" + {len(labels) - 3} more"
    return name


def _cap(pool: list[Piece], rng: random.Random, keep_id: int | None) -> list[Piece]:
    if len(pool) <= MAX_PER_CATEGORY:
        return pool
    keep = [p for p in pool if p.id == keep_id]
    rest = [p for p in pool if p.id != keep_id]
    rng.shuffle(rest)
    return keep + rest[: MAX_PER_CATEGORY - len(keep)]


def _beam(cands: list[Candidate], width: int, rng: random.Random) -> list[Candidate]:
    cands.sort(key=lambda c: c.match + rng.uniform(-0.02, 0.02), reverse=True)
    return cands[:width]


def _diverse(cands: list[Candidate], rng: random.Random) -> list[Candidate]:
    remaining = sorted(cands, key=lambda c: c.match + rng.uniform(-0.02, 0.02), reverse=True)
    chosen: list[Candidate] = []
    while remaining and len(chosen) < MAX_RESULTS:
        def adjusted(c: Candidate) -> float:
            if not chosen:
                return c.match
            overlap = max(len(c.ids & s.ids) / len(c.ids) for s in chosen)
            return c.match - OVERLAP_PENALTY * overlap

        best = max(remaining, key=adjusted)
        remaining.remove(best)
        if best.match >= MIN_MATCH:
            chosen.append(best)
    return chosen


def generate_suggestions(
    wardrobe_items: list[dict],
    occasion: str = "casual",
    anchor_item_id: int | None = None,
    seed: int | None = None,
) -> tuple[list[dict], list[str]]:
    """Return (suggestions, hints). Items are dicts with id, category,
    primary_color, pattern and description."""
    rng = random.Random(seed if seed is not None else 0)
    profile = occasion_profile(occasion)
    hints: list[str] = []

    unclassified = sum(1 for i in wardrobe_items if i["category"] == "unknown")
    if unclassified:
        hints.append(
            f"{unclassified} item{'s' if unclassified != 1 else ''} still "
            f"need{'s' if unclassified == 1 else ''} a category and {'is' if unclassified == 1 else 'are'} being ignored."
        )

    pieces = [p for p in (_to_piece(i) for i in wardrobe_items if i["category"] in BASE_CATEGORIES) if p]
    by_cat: dict[str, list[Piece]] = {}
    for p in pieces:
        by_cat.setdefault(p.category, []).append(p)

    anchor = next((p for p in pieces if p.id == anchor_item_id), None) if anchor_item_id is not None else None
    if anchor_item_id is not None and anchor is None:
        hints.append("That item can't anchor an outfit — pick a top, bottom, dress, outerwear or shoes.")
        return [], hints

    keep_id = anchor.id if anchor else None
    tops = _cap(by_cat.get("top", []), rng, keep_id)
    dresses = _cap(by_cat.get("dress", []), rng, keep_id)
    bottoms = _cap(by_cat.get("bottom", []), rng, keep_id)
    shoes = _cap(by_cat.get("shoes", []), rng, keep_id)
    outer = _cap(by_cat.get("outerwear", []), rng, keep_id)

    if not tops and not dresses:
        hints.append("Add a top or a dress (and set its category) to start building outfits.")
    elif not bottoms and not dresses:
        hints.append("Add some bottoms to pair with your tops.")
    if (tops or dresses) and not shoes:
        hints.append("No shoes classified yet — outfits below are missing footwear.")

    # Stage 1: base garments.
    bases = [_score(profile, [t, b]) for t in tops for b in bottoms]
    bases += [_score(profile, [d]) for d in dresses]
    bases = [c for c in bases if len(c.pieces) >= 1]
    if anchor and anchor.category in ("top", "bottom", "dress"):
        bases = [c for c in bases if anchor.id in c.ids]
    if anchor and anchor.category in ("shoes", "outerwear") and not bases:
        hints.append("Classify a top and bottom (or a dress) to build around that item.")
    bases = [c for c in bases if len(c.pieces) >= 2 or c.pieces[0].category == "dress"]
    bases = _beam(bases, BEAM_WIDTH, rng)

    # Stage 2: shoes (optional — an outfit without them is still returned).
    staged = list(bases)
    for c in bases:
        for s in shoes:
            staged.append(_score(profile, c.pieces + [s]))
    if anchor and anchor.category == "shoes":
        staged = [c for c in staged if anchor.id in c.ids]
    staged = _beam(staged, BEAM_WIDTH, rng)

    # Stage 3: optional outerwear.
    final = list(staged)
    for c in staged:
        for o in outer:
            final.append(_score(profile, c.pieces + [o]))
    if anchor and anchor.category == "outerwear":
        final = [c for c in final if anchor.id in c.ids]
    final = [c for c in final if len(c.pieces) >= 2]

    chosen = _diverse(final, rng)
    suggestions = [
        {
            "name": _name(c.pieces),
            "item_ids": [p.id for p in c.pieces],
            "color_harmony": c.harmony_key,
            "harmony_score": round(c.harmony, 3),
            "match_score": round(c.match, 3),
            "rationale": " ".join([color_engine.describe_combination(c.harmony_key)] + c.reasons),
        }
        for c in chosen
    ]
    return suggestions, hints
