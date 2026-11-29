#!/usr/bin/env python3
"""Validate a Markdown ``.board.md`` outline without writing a ``.pzs`` file.

This is the local inspector for the board format used by
``pzs_from_outline.py``. It reports front matter, header/columns with source
line numbers, every parsed line and resolved style, ``@shapes`` diagram blocks,
then runs the shared builder to surface layout/overlap warnings.

Usage:
    pzs_board_parser board.board.md
    pzs_board_parser board.board.md --strict
    pzs_board_parser board.board.md --json
    pzs_board_parser board.board.md --pzs > board.pzs
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

_REPO_ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "src" / "pzs_builder.py").is_file()
    ),
    None,
)
if _REPO_ROOT is None:
    sys.stderr.write(
        "error: cannot locate the Odysseus repo (src/pzs_builder.py). Run this "
        "script from inside the repository.\n"
    )
    raise SystemExit(2)
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.pzs_builder import (  # noqa: E402
    SpecError,
    build_pzs,
    parse_markdown_outline,
    verify_pzs,
)


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"cannot read {path!r}: {exc}") from exc


def _format_home(home: Any) -> str:
    if home is True:
        return "same camera"
    if not home:
        return "none"
    if isinstance(home, dict):
        origin = home.get("origin", [0, 0])
        return f"zoom={home.get('zoom', 0):g} origin=({origin[0]:g}, {origin[1]:g})"
    return str(home)


def _format_shapes(item: Dict[str, Any]) -> str:
    shapes = item.get("items", [])
    shape_count = sum(1 for child in shapes if child.get("kind") == "shape")
    label_count = sum(1 for child in shapes if child.get("kind") == "label")
    x = item.get("x")
    y = item.get("y")
    where = []
    if x is not None:
        where.append(f"x={x:g}")
    if y is not None:
        where.append(f"y={y:g}")
    where_text = (" " + " ".join(where)) if where else " (flow)"
    lines = [
        f"  [{item['line']:>4}] @shapes{where_text} "
        f"width={item['width']:g} height={item['height']:g} "
        f"({shape_count} shape(s), {label_count} label(s))"
    ]
    for child in shapes:
        if child.get("kind") == "shape":
            direction = f" {child['direction']}" if child.get("direction") else ""
            lines.append(
                f"        [{child['line']:>4}] SVG {child['name']}{direction} "
                f"{child['width']:g}x{child['height']:g} "
                f"x={child['x']:g} y={child['y']:g} "
                f"color=#{child['color']} thickness={child['thickness']:g}"
            )
        elif child.get("kind") == "label":
            lines.append(
                f"        [{child['line']:>4}] text {child['text']!r} "
                f"size={child['size_pt']:g} color=#{child['color']} "
                f"x={child['x']:g} y={child['y']:g}"
            )
    return "\n".join(lines)


def _format_item(item: Dict[str, Any]) -> str:
    bits = [
        f"[{item['line']:>4}]",
        f"{item['marker']:<4}",
        f"{item['style']:<7}",
        repr(item["text"]),
        f"size={item['size_pt']:g}",
        f"color=#{item['color']}",
        f"wrap={item['wrap_px']:g}",
    ]
    if item.get("absolute"):
        bits.append("absolute")
    if item.get("x") is not None:
        bits.append(f"x={item['x']:g}")
    if item.get("y") is not None:
        bits.append(f"y={item['y']:g}")
    if item.get("line_count", 1) > 1:
        bits.append(f"lines={item['line_count']}")
    if item.get("advance_px") is not None:
        bits.append(f"advance={item['advance_px']:g}")
    if item.get("attrs"):
        raw = ", ".join(f"{key}={value}" for key, value in item["attrs"].items())
        bits.append(f"attrs={{{raw}}}")
    return "  " + " ".join(bits)


def _print_report(
    path: str,
    document: Dict[str, Any],
    warnings: Sequence[str],
    problems: Sequence[str],
    allow_overlap: bool,
    strict: bool,
    strict_warnings: Sequence[str],
    overlap_blocking: bool,
    ok: bool,
) -> None:
    front = document["front_matter"]
    styles = document["styles"]
    body_style = styles["body"]
    settings = document["settings"]
    canvas = document["canvas"]

    print(f"file: {path}")
    if front:
        print("front matter: yes")
        print(f"  name: {document['name']}")
        print(f"  scene_zoom: {document['scene_zoom']:g}")
        origin = document["origin"]
        print(f"  origin: ({origin[0]:g}, {origin[1]:g})")
        print(f"  home: {_format_home(document['home'])}")
        print(
            f"  canvas: {canvas['width']:g}x{canvas['height']:g}, margin={canvas['margin']:g}"
        )
        print(
            f"  body default: size={body_style['size_pt']:g} color=#{body_style['color']}"
        )
        print(
            "  spacing: "
            f"column_gap={settings['column_gap']:g} "
            f"column_spacing={settings['column_spacing']:g} "
            f"stack_spacing={settings['stack_spacing']:g} "
            f"paragraph_gap={settings['paragraph_gap']:g}"
        )
        print(f"  allow_overlap: {'yes' if allow_overlap else 'no'}")
    else:
        print("front matter: none (using defaults)")

    blocks = document["blocks"]
    column_count = sum(1 for block in blocks if block["kind"] == "column")
    print(f"blocks: {len(blocks)} (1 header, {column_count} column(s))")
    for block in blocks:
        items = block.get("items", [])
        last_line = (
            max(item.get("end_line", item["line"]) for item in items) if items else 0
        )
        if block["kind"] == "header":
            if items:
                line_span = f"lines {block['start_line']}..{last_line}"
            else:
                line_span = "empty"
            print(
                f"header: {line_span}, {len(items)} item(s), "
                f"x={block['x']:g} width={block['width']:g}"
            )
        else:
            separator = block["separator_line"]
            if items:
                content_span = f"content lines {block['start_line']}..{last_line}"
            else:
                content_span = "empty"
            print(
                f"column {block['index']}: === line {separator}, {content_span}, "
                f"{len(items)} item(s), x={block['x']:g} y={block['y']:g} "
                f"width={block['width']:g} spacing={block['spacing']:g}"
            )
        for item in items:
            if item.get("kind") == "shapes":
                print(_format_shapes(item))
            else:
                print(_format_item(item))

    print(f"warnings: {len(warnings)}")
    for warning in warnings:
        print(f"  warning: {warning}")
    print(f"problems: {len(problems)}")
    for problem in problems:
        print(f"  error: {problem}")

    if overlap_blocking:
        print(
            "overlap: blocking (fix it, or set allow_overlap: true / pass "
            "--allow-overlap to pzs_from_outline)"
        )
    elif allow_overlap and any("overlaps" in warning for warning in warnings):
        print("overlap: allowed by front matter")
    if strict and strict_warnings:
        print(f"strict: {len(strict_warnings)} warning(s) would fail --strict")

    if ok:
        print(f"ok: outline is valid; build with: pzs_from_outline {path}")
    else:
        print("not ok: fix the errors/warnings above")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a ZooUI Markdown .board.md outline."
    )
    parser.add_argument("input", help="Board outline file, or - for stdin")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat builder warnings as errors (overlap is exempt when allow_overlap is true)",
    )
    parser.add_argument("--json", action="store_true", help="Machine-readable report")
    parser.add_argument(
        "--pzs",
        action="store_true",
        help="Print the generated PZS to stdout (report still goes to stderr)",
    )
    args = parser.parse_args(argv)

    if args.json and args.pzs:
        print("error: use either --json or --pzs, not both", file=sys.stderr)
        return 2

    label = "<stdin>" if args.input == "-" else args.input
    try:
        text = _read_input(args.input)
        document = parse_markdown_outline(text)
        content, warnings = build_pzs(document["spec"])
    except SpecError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    problems, _summary = verify_pzs(content)
    allow_overlap = bool(document["allow_overlap"])
    overlap_warnings = [warning for warning in warnings if "overlaps" in warning]
    overlap_blocking = bool(overlap_warnings) and not allow_overlap
    strict_warnings = list(warnings)
    if allow_overlap:
        strict_warnings = [
            warning for warning in strict_warnings if "overlaps" not in warning
        ]
    strict_fail = bool(args.strict and strict_warnings)
    ok = not problems and not overlap_blocking and not strict_fail

    if args.json:
        print(
            json.dumps(
                {
                    "file": label,
                    "ok": ok,
                    "front_matter": document["front_matter"],
                    "blocks": document["blocks"],
                    "warnings": list(warnings),
                    "problems": list(problems),
                    "allow_overlap": allow_overlap,
                    "name": document["name"],
                    "spec": document["spec"],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.pzs:
        print(
            "\n".join(
                [
                    f"file: {label}",
                    f"warnings: {len(warnings)}  problems: {len(problems)}",
                    *[f"  warning: {warning}" for warning in warnings],
                    *[f"  error: {problem}" for problem in problems],
                    "ok" if ok else "not ok",
                ]
            ),
            file=sys.stderr,
        )
        sys.stdout.write(content)
    else:
        _print_report(
            label,
            document,
            warnings,
            problems,
            allow_overlap,
            args.strict,
            strict_warnings,
            overlap_blocking,
            ok,
        )

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
