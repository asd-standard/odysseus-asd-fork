"""Tests for the local `.board.md` inspector CLI."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "data" / "personal_docs" / "pzs_board_parser.py"


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_board_parser_accepts_valid_outline(tmp_path):
    board = tmp_path / "demo.board.md"
    board.write_text(
        "---\nname: demo.pzs\n---\n# Title\nSubtitle\n\n=== x=45 width=400\n## Left\n- item\n",
        encoding="utf-8",
    )
    result = _run(str(board))
    assert result.returncode == 0, result.stderr
    assert "front matter: yes" in result.stdout
    assert "header: lines 4..5" in result.stdout
    assert "column 1: === line 7" in result.stdout
    assert "ok: outline is valid" in result.stdout


def test_board_parser_reports_line_for_bad_directive(tmp_path):
    board = tmp_path / "bad.board.md"
    board.write_text("# Title {size=oops}\n", encoding="utf-8")
    result = _run(str(board))
    assert result.returncode == 1
    assert "error: line 1" in result.stderr
    assert "expected a number" in result.stderr


def test_board_parser_reports_blocking_overlap(tmp_path):
    board = tmp_path / "overlap.board.md"
    board.write_text("# Title {size=38}\nSubtitle {y=52 size=15}\n", encoding="utf-8")
    result = _run(str(board))
    assert result.returncode == 1
    assert "overlap: blocking" in result.stdout
    assert "not ok" in result.stdout


def test_board_parser_json_output(tmp_path):
    board = tmp_path / "demo.board.md"
    board.write_text("# Title\nBody\n", encoding="utf-8")
    result = _run(str(board), "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["ok"] is True
    assert data["name"] == "board.pzs"
    assert data["blocks"][0]["items"][0]["text"] == "Title"
    assert data["spec"]["canvas"]["width"] == 1280.0


def test_board_parser_can_print_generated_pzs(tmp_path):
    board = tmp_path / "demo.board.md"
    board.write_text("# Title\nBody\n", encoding="utf-8")
    result = _run(str(board), "--pzs")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0].startswith("0\t")
    assert "ok" in result.stderr


def test_board_parser_strict_passes_clean_outline(tmp_path):
    board = tmp_path / "demo.board.md"
    board.write_text("# Title\nBody\n", encoding="utf-8")
    result = _run(str(board), "--strict")
    assert result.returncode == 0, result.stderr
