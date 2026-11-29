"""Tests for the verbose layout report in ``pzs_parser.py``."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data" / "personal_docs"))

import pzs_parser  # noqa: E402


TIGHT_BOARD = "\n".join(
    (
        "0\t0\t0",
        "StringMediaObject\tstring:ffffff:Title\t0.662965012722\t80\t80",
        "StringMediaObject\tstring:ffffff:Subtitle\t-0.678071905113\t80\t52",
        "",
    )
)


def test_layout_items_and_overlaps_detect_tight_text():
    header, objects, warnings, errors = pzs_parser.parse(TIGHT_BOARD)
    assert errors == []
    assert header is not None
    items = pzs_parser._layout_items(header, objects, 1280.0, 720.0)
    assert len(items) == 2
    assert items[0]["box"] is not None
    assert items[0]["size_pt"] == pytest.approx(38.0, rel=1e-6)

    overlaps = pzs_parser._layout_overlaps(items)
    assert len(overlaps) == 1
    assert overlaps[0]["height"] > 0


def test_verbose_report_contains_screen_and_overlap(capsys):
    header, objects, warnings, errors = pzs_parser.parse(TIGHT_BOARD)
    pzs_parser._print_layout_report(header, objects, warnings, errors, 1280.0, 720.0)
    output = capsys.readouterr().out
    assert "screen=" in output
    assert "overlap warnings" in output
    assert "increase y of objects[" in output
