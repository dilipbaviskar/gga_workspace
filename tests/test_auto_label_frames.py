"""Focused tests for the local heuristic menu-frame labeller."""
import io
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import auto_label_frames as al


def _jpeg(color):
    image = Image.new("RGB", (128, 72), color)
    stream = io.BytesIO()
    image.save(stream, format="JPEG")
    return stream.getvalue()


def test_brief_parser_extracts_explicit_actions():
    any_key = al.parse_brief("Press any key to begin; use arrows to move.")
    assert any_key["needs"] == "key" and any_key["key"] == "any"
    assert any_key["phrase"] == "Press any key"

    click = al.parse_brief("Click PLAY to start.")
    assert click["needs"] == "click" and click["target"] == "PLAY"
    quoted = al.parse_brief('Click "New Game" to begin.')
    assert quoted["target"] == "New Game" and quoted["targets"] == ["new game"]
    assert al.parse_brief("Click the PLAY button.")["target"] == "PLAY"
    assert al.parse_brief("Click PLAY. After defeat click OK.")["targets"] == ["ok", "play"]
    assert al.parse_brief("Click anywhere to continue.")["needs"] == "click_anywhere"
    assert al.parse_brief("Move with the arrow keys.")["needs"] == "unknown"
    first_action = al.parse_brief("Click PLAY. Hover then press Q to build.")
    assert first_action["needs"] == "click" and first_action["target"] == "PLAY"


def test_ocr_merge_keeps_adjacent_words_on_same_line():
    data = {
        "text": ["New", "Game", "noise"],
        "conf": ["90", "85", "20"],
        "page_num": [1, 1, 1], "block_num": [1, 1, 1],
        "par_num": [1, 1, 1], "line_num": [1, 1, 1],
        "left": [10, 52, 200], "top": [20, 20, 60],
        "width": [35, 40, 30], "height": [14, 14, 10],
    }
    merged = al.merge_ocr_words(data)
    assert merged == [{"text": "New Game", "box_px": [10, 20, 92, 34],
                       "confidence": 85.0}]


def test_ocr_reads_synthetic_button_text_when_tesseract_is_installed(tmp_path):
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract executable is not installed")
    image = Image.new("RGB", (500, 140), "white")
    ImageDraw.Draw(image).text((140, 45), "NEW GAME", fill="black")
    path = tmp_path / "synthetic.png"
    image.save(path)
    result = al.ocr_frame(path, {})
    assert result and result["needs"] == "click"
    assert result["label"] == "new game"


def test_transition_requires_persistent_change():
    static = _jpeg("white")
    changed = _jpeg("black")
    animated = _jpeg((254, 254, 254))
    assert not al.transition_detected(static, static, static, 4)
    assert not al.transition_detected(static, animated, animated, 4)
    assert not al.transition_detected(static, changed, static, 4)
    assert al.transition_detected(static, changed, changed, 4)


def test_merge_confidence_conflicts_and_review_frames():
    key = al.merge_evidence(
        {"needs": "key", "key": "any"},
        None, None, {"needs": "key", "key": "any"})
    assert key["confidence"] == "high"
    assert key["key"] == "any"
    key_conflict = al.merge_evidence(
        {"needs": "key", "key": "space"}, None, None,
        {"needs": "key", "key": "enter"})
    assert key_conflict["confidence"] == "review"

    click = al.merge_evidence(
        {"needs": "click", "target": "PLAY"},
        {"needs": "click", "box": [0.4, 0.4, 0.6, 0.6]},
        None, {"needs": "click", "effective_box": [0.4, 0.4, 0.6, 0.6]})
    assert click["confidence"] == "high"
    assert click["box"] == [0.4, 0.4, 0.6, 0.6]

    box_conflict = al.merge_evidence(
        None, {"needs": "click", "label": "PLAY", "box": [0.1, 0.1, 0.2, 0.2]},
        {"needs": "click", "label": "START", "box": [0.7, 0.7, 0.8, 0.8]}, None)
    assert box_conflict["confidence"] == "review"

    unboxed = al.merge_evidence(
        {"needs": "click", "target": "PLAY"}, None, None,
        {"needs": "unknown", "effective_box": None})
    assert unboxed["confidence"] == "review"
    assert "box" in unboxed["review_reason"]

    conflict = al.merge_evidence(
        {"needs": "key", "key": "space"},
        {"needs": "click", "box": [0.4, 0.4, 0.6, 0.6]},
        None, None)
    assert conflict["confidence"] == "review"

    review = al.merge_evidence({"needs": "key", "key": "any"}, None, None, None,
                               review_only=True)
    assert review["confidence"] == "review"


def test_only_rollout_suffixes_get_brief_ocr_review_policy():
    key_result = {"needs": "key", "key": "any", "effective_box": None}
    game_result = {
        "brief": {"needs": "key", "key": "any", "phrase": "Press any key"},
        "dom": None, "ocr_available": False, "oracle": key_result,
    }
    menu = al._frame_sources(
        game_result, Path("tb_roguelike_t0.jpg"),
        {"file": "tb_roguelike_t0.jpg", "kind": "menu"}, set())
    assert menu["confidence"] == "high"
    assert menu["sources"]["oracle"] == key_result

    rollout = al._frame_sources(
        game_result, Path("tb_snake_r0020.jpg"),
        {"file": "tb_snake_r0020.jpg", "kind": "unknown"}, set())
    assert rollout["confidence"] == "review"
    assert rollout["sources"]["oracle"] is None


def test_grid_component_uses_largest_connected_region():
    points = [(0.4, 0.4), (0.45, 0.4), (0.9, 0.9)]
    component = al._largest_component(points, 0.06, 0.06)
    assert set(component) == {(0.4, 0.4), (0.45, 0.4)}
