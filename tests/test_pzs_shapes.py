"""Tests for `@shapes` blocks and embedded SVGMediaObjects."""

import subprocess
import sys
from pathlib import Path

import pytest

from src.pzs_builder import (
    SpecError,
    build_markdown_outline,
    build_pzs,
    parse_markdown_outline,
    verify_pzs,
)

ROOT = Path(__file__).resolve().parents[1]
PZS_PARSER = ROOT / "data" / "personal_docs" / "pzs_parser.py"
BOARD_PARSER = ROOT / "data" / "personal_docs" / "pzs_board_parser.py"


SHAPES_BOARD = """---
canvas: 1280x720
margin: 45
---
# Diagram board

@shapes x=45 y=500 width=1190 height=200 color=#94a3b8 thickness=4
rect x=0 y=0 w=220 h=80 color=#38bdf8
arrow right x=240 y=40 length=140 color=#38bdf8
circle x=420 y=0 size=100 color=#fb923c
triangle up x=550 y=0 size=80 color=#34d399
stick horizontal x=660 y=40 length=100
label x=900 y=40 "Synthesis" size=20 color=#fb923c anchor=middle
@end
"""


def test_shapes_expand_to_separate_svg_objects():
    content, warnings, _meta = build_markdown_outline(SHAPES_BOARD)
    assert warnings == []
    assert content.count("SVGMediaObject") == 5
    assert "SVGMediaObject\tembedded:" in content
    assert "StringMediaObject\tstring:fb923c:Synthesis" in content

    problems, summary = verify_pzs(content)
    assert problems == []
    svg = [item for item in summary if item["class"] == "SVGMediaObject"]
    labels = [
        item
        for item in summary
        if item["class"] == "StringMediaObject" and item["text"] == "Synthesis"
    ]
    assert len(svg) == 5
    assert len(labels) == 1
    assert {item["shape"] for item in svg} == {
        "rect",
        "arrow",
        "circle",
        "triangle",
        "stick",
    }


def test_shapes_flow_inside_a_column():
    board = """# Title

=== x=45 width=400
## Column
@shapes
rect x=0 y=0 w=100 h=50
label x=0 y=60 "Label"
@end
Text after
"""
    content, warnings, _meta = build_markdown_outline(board)
    assert warnings == []
    _problems, summary = verify_pzs(content)
    rectangle = next(item for item in summary if item["class"] == "SVGMediaObject")
    label = next(item for item in summary if item["text"] == "Label")
    after = next(item for item in summary if item["text"] == "Text after")
    column = next(item for item in summary if item["text"] == "Column")
    assert rectangle["screen"][0] == pytest.approx(45.0)
    assert rectangle["screen"][1] > column["screen"][1]
    assert label["screen"][1] > rectangle["screen"][1]
    assert after["screen"][1] > label["screen"][1]


def test_shape_block_absolute_position_and_analysis():
    document = parse_markdown_outline(SHAPES_BOARD)
    block = document["blocks"][0]
    shape_block = next(item for item in block["items"] if item.get("kind") == "shapes")
    assert shape_block["line"] == 7
    assert shape_block["x"] == 45.0
    assert shape_block["y"] == 500.0
    assert len([item for item in shape_block["items"] if item["kind"] == "shape"]) == 5
    assert len([item for item in shape_block["items"] if item["kind"] == "label"]) == 1
    assert shape_block["items"][0]["line"] == 8


def test_shape_block_errors_include_source_line():
    with pytest.raises(SpecError, match=r"line 2: unknown shape 'blob'"):
        build_markdown_outline("@shapes\nblob 0 0 10\n@end\n")
    with pytest.raises(SpecError, match=r"line 2: unsupported direction 'sideways'"):
        build_markdown_outline("@shapes\narrow sideways 0 0 100\n@end\n")
    with pytest.raises(SpecError, match="missing @end"):
        build_markdown_outline("@shapes\nrect 0 0 10 10\n")


def test_all_arrow_and_stick_directions_build():
    lines = ["@shapes x=20 y=200 width=1200"]
    x = 0
    for direction in (
        "right",
        "left",
        "up",
        "down",
        "upright",
        "upleft",
        "downright",
        "downleft",
    ):
        lines.append(f"arrow {direction} x={x} y=0 length=80")
        x += 120
    for direction in ("horizontal", "vertical", "diagonal"):
        lines.append(f"stick {direction} x={x} y=0 length=80")
        x += 120
    lines.append("@end")
    content, warnings, _meta = build_markdown_outline(
        "# Shapes\n\n" + "\n".join(lines) + "\n"
    )
    assert warnings == []
    problems, summary = verify_pzs(content)
    assert problems == []
    shapes = [item["shape"] for item in summary if item["class"] == "SVGMediaObject"]
    assert shapes.count("arrow") == 8
    assert shapes.count("stick") == 3


def test_pzs_spec_accepts_an_svg_object():
    spec = {
        "objects": [
            {
                "type": "svg",
                "svg": '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"><rect x="0" y="0" width="100" height="50"/></svg>',
                "x": 10,
                "y": 20,
            }
        ]
    }
    content, warnings = build_pzs(spec)
    assert warnings == []
    assert content.count("SVGMediaObject") == 1
    problems, summary = verify_pzs(content)
    assert problems == []
    assert summary[0]["shape"] == "rect"


def test_pzs_parser_reports_svg_boxes_and_no_overlap(tmp_path):
    board = """@shapes x=40 y=40 width=800 height=240
rect x=0 y=0 w=100 h=50
rect x=300 y=0 w=100 h=50
label x=0 y=100 "A"
label x=300 y=100 "B"
@end
"""
    content, warnings, _meta = build_markdown_outline(board)
    assert warnings == []
    pzs = tmp_path / "shapes.pzs"
    pzs.write_text(content, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(PZS_PARSER), str(pzs), "--verbose"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "SVGMediaObject" in result.stdout
    assert "intrinsic=" in result.stdout
    assert "visible=True" in result.stdout
    assert "overlap warnings" not in result.stdout


def test_board_parser_reports_shape_block(tmp_path):
    board = tmp_path / "shapes.board.md"
    board.write_text(SHAPES_BOARD, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(BOARD_PARSER), str(board)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "@shapes x=45 y=500" in result.stdout
    assert "5 shape(s), 1 label(s)" in result.stdout
    assert "SVG rect" in result.stdout
    assert "text 'Synthesis'" in result.stdout
