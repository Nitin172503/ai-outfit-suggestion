import io

from PIL import Image

from app.services import color_engine


def test_navy_and_camel_are_complementary():
    key, score, _ = color_engine.score_combination(["#1B2A4A", "#4A3B1B"])
    assert key == "complementary"
    assert score > 0.9


def test_single_chromatic_color_is_monochromatic():
    key, score, _ = color_engine.score_combination(["#1B2A4A", "#202020", "#FFFFFF"])
    assert key == "monochromatic"
    assert score == 1.0


def test_all_neutrals_score_well():
    key, score, _ = color_engine.score_combination(["#000000", "#FFFFFF", "#808080"])
    assert score >= 0.9


def test_clashing_colors_score_lower_than_complementary():
    _, clash, _ = color_engine.score_combination(["#FF0000", "#00FF55", "#FFFF00", "#8800FF"])
    _, good, _ = color_engine.score_combination(["#1B2A4A", "#4A3B1B"])
    assert clash < good


def test_describe_combination_article():
    assert "an analogous" in color_engine.describe_combination("analogous")
    assert "a complementary" in color_engine.describe_combination("complementary")


def test_extract_dominant_colors_finds_main_color(tmp_path):
    path = tmp_path / "red.png"
    Image.new("RGB", (80, 80), (200, 20, 20)).save(path)
    top = color_engine.extract_dominant_colors(str(path), 1)[0]
    r, g, b = (int(top[i : i + 2], 16) for i in (1, 3, 5))
    assert r > 150 and g < 60 and b < 60


def test_extract_dominant_colors_from_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (10, 120, 10)).save(buf, "PNG")
    assert color_engine.extract_dominant_colors_from_bytes(buf.getvalue(), 1)
