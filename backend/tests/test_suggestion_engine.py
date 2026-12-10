from app.services import suggestion_engine as se


def item(i, cat, color, pattern="solid", desc=""):
    return {"id": i, "category": cat, "primary_color": color, "pattern": pattern, "description": desc}


WARDROBE = [
    item(1, "top", "#F2EFE9", desc="White shirt"),
    item(2, "top", "#E8331F", desc="Red tee"),
    item(3, "bottom", "#202020", desc="Black trousers"),
    item(4, "bottom", "#3B5B77", desc="Jeans"),
    item(5, "shoes", "#141414", desc="Black derbies"),
    item(6, "outerwear", "#2F4F3A", desc="Field jacket"),
]


def test_occasion_profiles():
    assert se.occasion_profile("Job interview") == "work"
    assert se.occasion_profile("wedding") == "formal"
    assert se.occasion_profile("Date night") == "evening"
    assert se.occasion_profile("brunch") == "casual"
    assert se.occasion_profile("") == "casual"


def test_work_prefers_neutral_over_loud_red():
    res, _ = se.generate_suggestions(WARDROBE, "office")
    assert 2 not in res[0]["item_ids"]  # best work outfit avoids the bright red tee


def test_results_are_valid_diverse_and_bounded():
    res, _ = se.generate_suggestions(WARDROBE, "casual")
    assert 1 <= len(res) <= se.MAX_RESULTS
    sets = [frozenset(r["item_ids"]) for r in res]
    assert len(set(sets)) == len(sets)
    valid_ids = {w["id"] for w in WARDROBE}
    for r in res:
        assert set(r["item_ids"]) <= valid_ids and len(r["item_ids"]) >= 2
        assert 0 <= r["match_score"] <= 1 and r["rationale"]


def test_deterministic_for_same_seed_and_varies_across_seeds():
    a = se.generate_suggestions(WARDROBE, "casual", seed=1)[0]
    b = se.generate_suggestions(WARDROBE, "casual", seed=1)[0]
    assert a == b
    shuffled = {tuple(map(tuple, (r["item_ids"] for r in se.generate_suggestions(WARDROBE, "casual", seed=s)[0]))) for s in range(8)}
    assert len(shuffled) > 1


def test_anchor_item_always_included():
    res, _ = se.generate_suggestions(WARDROBE, "casual", anchor_item_id=4)
    assert res and all(4 in r["item_ids"] for r in res)


def test_anchor_that_cannot_anchor_gets_hint():
    wardrobe = WARDROBE + [item(9, "bag", "#8A9B6E")]
    res, hints = se.generate_suggestions(wardrobe, "casual", anchor_item_id=9)
    assert res == [] and hints


def test_two_patterns_penalised():
    plain = [item(1, "top", "#222222"), item(2, "bottom", "#333333")]
    loud = [item(1, "top", "#222222", "plaid"), item(2, "bottom", "#333333", "floral")]
    assert se.generate_suggestions(loud)[0][0]["match_score"] < se.generate_suggestions(plain)[0][0]["match_score"]


def test_dress_works_without_bottoms():
    res, _ = se.generate_suggestions([item(1, "dress", "#6E1F2A"), item(2, "shoes", "#111111")], "evening")
    assert res and set(res[0]["item_ids"]) == {1, 2}


def test_hints_for_missing_categories_and_unclassified():
    _, hints = se.generate_suggestions([item(1, "top", "#111111"), item(2, "unknown", "#222222")])
    text = " ".join(hints).lower()
    assert "bottoms" in text and "category" in text


def test_bad_colors_are_skipped_not_fatal():
    res, _ = se.generate_suggestions([item(1, "top", "garbage"), item(2, "bottom", "#222222"), item(3, "top", "#111111")])
    assert res and all(1 not in r["item_ids"] for r in res)


def test_large_wardrobe_stays_fast():
    import random
    import time

    rng = random.Random(3)
    big = [
        item(i, cat, "#%02X%02X%02X" % (rng.randrange(256), rng.randrange(256), rng.randrange(256)))
        for i, cat in enumerate(["top"] * 40 + ["bottom"] * 40 + ["shoes"] * 30 + ["outerwear"] * 20, start=1)
    ]
    start = time.perf_counter()
    res, _ = se.generate_suggestions(big, "work")
    assert res and time.perf_counter() - start < 5
