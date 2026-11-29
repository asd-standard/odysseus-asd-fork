"""Unit tests for the shared ZooUI PZS builder (``src/pzs_builder.py``).

The builder is pure stdlib and backs both ``make_library_file`` spec mode and
the optional local ``make_pzs.py`` CLI.
"""

import pytest

from src.pzs_builder import SpecError, build_pzs, verify_pzs


def _simple_spec():
    return {
        "scene": {"zoom": 0, "origin": [0, 0], "home": True},
        "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088},
        "objects": [
            {"text": "Hello World", "x": 10, "y": 20, "size_pt": 48},
        ],
    }


def test_build_simple_text_board():
    content, warnings = build_pzs(_simple_spec())
    lines = content.splitlines()
    assert lines[0] == "0\t0\t0\t0\t0\t0"
    assert "StringMediaObject\tstring:ffffff:Hello%20World\t1\t10\t20" in lines
    assert warnings == []

    problems, summary = verify_pzs(content)
    assert problems == []
    assert len(summary) == 1
    assert summary[0]["text"] == "Hello World"
    assert summary[0]["screen"] == (10.0, 20.0)


def test_build_wraps_long_text():
    spec = _simple_spec()
    spec["objects"] = [
        {
            "text": "This is a long line that must wrap several times to fit the tiny width.",
            "x": 0,
            "y": 0,
            "size_pt": 24,
            "wrap_px": 120,
        }
    ]
    content, _warnings = build_pzs(spec)
    assert "%0A" in content
    problems, summary = verify_pzs(content)
    assert problems == []
    assert "\n" in summary[0]["text"]


def test_build_rejects_invalid_color():
    spec = _simple_spec()
    spec["objects"][0]["color"] = "not-a-color"
    with pytest.raises(SpecError, match="invalid color"):
        build_pzs(spec)


def test_build_rejects_non_text_type():
    spec = _simple_spec()
    spec["objects"][0]["type"] = "tiled"
    with pytest.raises(SpecError, match="unsupported type"):
        build_pzs(spec)


def test_build_rejects_empty_text():
    spec = _simple_spec()
    spec["objects"][0]["text"] = "   "
    with pytest.raises(SpecError, match="must not be empty"):
        build_pzs(spec)


def test_verify_detects_blank_line():
    content = "0\t0\t0\nStringMediaObject\tstring:ffffff:x\t0\t1\t2\n\n"
    problems, _summary = verify_pzs(content)
    assert any("blank line" in problem for problem in problems)


def test_verify_detects_wrong_field_count():
    content = "0\t0\t0\nStringMediaObject\tstring:ffffff:x\t0\t1\n"
    problems, _summary = verify_pzs(content)
    assert any("expected 5 fields" in problem for problem in problems)


def test_build_warns_on_tight_vertical_placement():
    spec = {
        "scene": {"zoom": 0, "origin": [0, 0]},
        "objects": [
            {"text": "Title", "x": 0, "y": 0, "size_pt": 38},
            {"text": "Subtitle", "x": 0, "y": 52, "size_pt": 15},
        ],
    }
    _content, warnings = build_pzs(spec)
    assert any("overlaps" in warning for warning in warnings)
    assert any("column block" in warning for warning in warnings)


def test_column_stacking_does_not_warn_on_overlap():
    spec = {
        "scene": {"zoom": 0, "origin": [0, 0]},
        "objects": [
            {
                "type": "column",
                "x": 0,
                "y": 0,
                "spacing_px": 20,
                "items": [
                    {"text": "Title", "size_pt": 38},
                    {"text": "Subtitle", "size_pt": 15},
                ],
            }
        ],
    }
    _content, warnings = build_pzs(spec)
    assert not any("overlaps" in warning for warning in warnings)


def test_column_stacking_handles_multiline_text():
    spec = {
        "scene": {"zoom": 0, "origin": [0, 0]},
        "objects": [
            {
                "type": "column",
                "x": 0,
                "y": 0,
                "spacing_px": 20,
                "items": [
                    {"text": "Line one\nLine two\nLine three", "size_pt": 20},
                    {"text": "Next block", "size_pt": 20},
                ],
            }
        ],
    }
    _content, warnings = build_pzs(spec)
    assert not any("overlaps" in warning for warning in warnings)


def test_build_compact_outline_header_and_columns():
    spec = {
        "scene": {"zoom": 0, "origin": [0, 0], "home": True},
        "canvas": {"width": 1280, "height": 720, "margin": 80},
        "header": "# Compact Board\nSubtitle\n\nIntro paragraph.",
        "columns": ["## Left\n- a\n- b", "## Right\n- c\n- d"],
        "column_gap": 20,
    }
    content, warnings = build_pzs(spec)
    assert warnings == []
    problems, summary = verify_pzs(content)
    assert problems == []

    texts = [item["text"] for item in summary]
    assert "Compact Board" in texts
    assert "Left" in texts and "Right" in texts
    title = next(item for item in summary if item["text"] == "Compact Board")
    left = next(item for item in summary if item["text"] == "Left")
    right = next(item for item in summary if item["text"] == "Right")
    assert title["screen"][1] < left["screen"][1]
    assert left["screen"][0] < right["screen"][0]


def test_build_compact_outline_single_column():
    spec = {"outline": "# Title\nBody text"}
    content, warnings = build_pzs(spec)
    assert warnings == []
    problems, summary = verify_pzs(content)
    assert problems == []
    assert summary[0]["text"] == "Title"
    assert summary[0]["screen"] == (80.0, 80.0)


def test_compact_styles_override():
    spec = {
        "outline": "# Title\nBody",
        "styles": {"body": {"size_pt": 12, "color": "00ff00"}},
    }
    content, warnings = build_pzs(spec)
    assert warnings == []
    problems, summary = verify_pzs(content)
    assert problems == []
    body = next(item for item in summary if item["text"] == "Body")
    assert body["size_pt"] == pytest.approx(12.0)
    assert "string:00ff00:Body" in content


def test_compact_spec_rejects_objects():
    with pytest.raises(SpecError, match="either header/outline/columns or objects"):
        build_pzs({"columns": ["# A"], "objects": []})


def test_compact_spec_rejects_bad_column_widths():
    with pytest.raises(SpecError, match="column_widths"):
        build_pzs({"columns": ["# A", "# B"], "column_widths": [400]})

    with pytest.raises(SpecError, match="exceed the canvas width"):
        build_pzs(
            {
                "columns": ["# A", "# B"],
                "column_widths": [800, 800],
                "column_gap": 20,
            }
        )
