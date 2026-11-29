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
    with pytest.raises(SpecError, match="text-only"):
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
