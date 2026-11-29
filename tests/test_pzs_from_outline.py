"""Tests for the Markdown `.board.md` -> `.pzs` builder."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from src.pzs_builder import (
    SpecError,
    build_markdown_outline,
    parse_markdown_outline,
    verify_pzs,
)


ROOT = Path(__file__).resolve().parents[1]
BOARD = """---
name: test-board.pzs
scene_zoom: 0
origin: 10, 20
home: true
canvas: 1280x720
margin: 80
default_color: d0d0d0
default_size: 20
column_gap: 20
---
# Title {size=56 color=#ffffff}
Subtitle

=== x=45 width=400
## Left {color=#ffd166}
- item one
- item two {size=18 color=#bbbbbb}

=== x=465 width=400
## Right
> caption
Floating {x=900 y=150 size=24 color=#ff0000 align=center}
"""


def test_markdown_outline_header_columns_and_attributes():
    content, warnings, meta = build_markdown_outline(BOARD)
    assert warnings == []
    assert meta["name"] == "test-board.pzs"
    assert content.splitlines()[0] == "0\t10\t20\t0\t10\t20"

    problems, summary = verify_pzs(content)
    assert problems == []
    by_text = {item["text"]: item for item in summary}
    assert by_text["Title"]["screen"] == (80.0, 80.0)
    assert by_text["Title"]["size_pt"] == pytest.approx(56.0)
    assert by_text["Left"]["screen"][0] == pytest.approx(45.0)
    assert by_text["Right"]["screen"][0] == pytest.approx(465.0)
    assert by_text["Floating"]["screen"][0] == pytest.approx(829.8, abs=0.5)
    assert "string:bbbbbb:item%20two" in content


def test_markdown_explicit_zoom_and_position():
    content, warnings, meta = build_markdown_outline(
        "# Title\nExact {x=100 y=300 zoom=1 color=00ff00}\n"
    )
    assert warnings == []
    problems, summary = verify_pzs(content)
    assert problems == []
    exact = next(item for item in summary if item["text"] == "Exact")
    assert exact["screen"] == (100.0, 300.0)
    assert exact["size_pt"] == pytest.approx(48.0)
    assert "string:00ff00:Exact" in content


def test_parse_markdown_outline_reports_source_lines():
    document = parse_markdown_outline(BOARD)
    assert document["front_matter"]["name"] == "test-board.pzs"
    assert document["blocks"][0]["start_line"] == 12
    assert document["blocks"][1]["separator_line"] == 15
    assert document["blocks"][1]["start_line"] == 16
    assert document["blocks"][1]["items"][0]["line"] == 16
    assert document["blocks"][2]["items"][-1]["absolute"] is True


def test_markdown_wrapping_prevents_false_overlaps():
    text = """---
canvas: 1280x720
margin: 45
default_size: 18
---
# Lente storico-biografica sull'insegnante e sulle tradizioni di ricerca
La professionalità non è un catalogo di competenze da possedere, ma un habitus che si costruisce nell'arco della carriera e si osserva come costruzione del sé e sviluppo nel tempo.

=== x=45 width=295
> EN: a long caption that needs to wrap in a narrow column and would be underestimated if the raw text were used for the advance

### Next heading
"""
    document = parse_markdown_outline(text)
    assert document["blocks"][0]["items"][0]["line_count"] > 1
    assert document["blocks"][1]["items"][0]["line_count"] > 1

    _content, warnings, _meta = build_markdown_outline(text)
    assert not any("overlaps" in warning for warning in warnings), warnings


def test_markdown_outline_detects_overlap():
    _content, warnings, _meta = build_markdown_outline(
        "# Title {size=38}\nSubtitle {y=52 size=15}\n"
    )
    assert any("overlaps" in warning for warning in warnings)


def test_markdown_outline_rejects_empty_content():
    with pytest.raises(SpecError, match="empty outline"):
        build_markdown_outline("---\nname: empty.pzs\n---\n")


def test_default_output_name():
    spec = importlib.util.spec_from_file_location(
        "pzs_from_outline_test", ROOT / "data/personal_docs/pzs_from_outline.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert module._default_output("/x/foo.board.md") == "/x/foo.pzs"
    assert module._default_output("/x/foo.md") == "/x/foo.pzs"
    assert module._default_output("/x/foo.txt") == "/x/foo.pzs"


def test_build_cli_writes_default_output(tmp_path):
    board = tmp_path / "demo.board.md"
    board.write_text("# Title\nBody text\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "data/personal_docs/pzs_from_outline.py"),
            str(board),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    output = tmp_path / "demo.pzs"
    assert output.exists()
    assert output.read_text(encoding="utf-8").splitlines()[0].startswith("0\t")
    assert "wrote" in result.stderr


def test_build_cli_rejects_overlap(tmp_path):
    board = tmp_path / "overlap.board.md"
    board.write_text("# Title {size=38}\nSubtitle {y=52 size=15}\n", encoding="utf-8")
    output = tmp_path / "overlap.pzs"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "data/personal_docs/pzs_from_outline.py"),
            str(board),
            "-o",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert not output.exists()
    assert "overlapping text" in result.stderr
