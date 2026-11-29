#!/usr/bin/env python3
"""Build a ZooUI ``.pzs`` file from a Markdown board outline.

This is the local companion to ``pzs_parser.py``:

    python3 pzs_from_outline.py board.board.md
    python3 pzs_from_outline.py board.board.md -o board.pzs
    python3 pzs_from_outline.py board.board.md --check --strict

The outline format is documented in the ``create-zooui-pzs-scene-files`` skill.
It supports optional YAML-ish front matter, ``===`` column separators, per-line
attributes, ``@shapes`` diagram blocks, and the shared builder in
``src/pzs_builder.py``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

# Locate the Odysseus repo root (nearest ancestor with src/pzs_builder.py).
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
    build_markdown_outline,
    fmt,
    parse_header,
    verify_pzs,
)


def _default_output(input_path: str) -> str:
    if input_path == "-":
        return "board.pzs"
    path = Path(input_path)
    name = path.name
    if name.lower().endswith(".board.md"):
        stem = name[: -len(".board.md")]
    elif name.lower().endswith(".md"):
        stem = name[: -len(".md")]
    else:
        stem = path.stem
    stem = stem.strip(" .") or "board"
    return str(path.with_name(stem + ".pzs"))


def _read_input(path: str) -> str:
    try:
        if path == "-":
            return sys.stdin.read()
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"cannot read {path!r}: {exc}") from exc


def _summary(content: str, warnings: Sequence[str], quiet: bool) -> None:
    if quiet:
        return
    header, _ = parse_header(content)
    problems, objects = verify_pzs(content)
    print(
        f"header: {' '.join(fmt(value) for value in header) if header else '(invalid)'}",
        file=sys.stderr,
    )
    if header:
        camera = f"scene_zoom={header[0]:g} origin=({header[1]:g}, {header[2]:g})"
        if len(header) >= 6:
            camera += (
                f" home_zoom={header[3]:g} home_origin=({header[4]:g}, {header[5]:g})"
            )
        print(f"camera: {camera}", file=sys.stderr)
    print(f"objects: {len(objects)}", file=sys.stderr)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a ZooUI .pzs file from a Markdown board outline."
    )
    parser.add_argument("input", help="Markdown outline file, or - for stdin")
    parser.add_argument(
        "-o",
        "--output",
        help="Output .pzs path (default: input name with .pzs)",
    )
    parser.add_argument(
        "--check", action="store_true", help="Validate only; do not write"
    )
    parser.add_argument(
        "--strict", action="store_true", help="Treat warnings as errors"
    )
    parser.add_argument(
        "--allow-overlap", action="store_true", help="Allow overlapping text"
    )
    parser.add_argument(
        "--force", action="store_true", help="Overwrite an existing output file"
    )
    parser.add_argument("--stdout", action="store_true", help="Write the PZS to stdout")
    parser.add_argument("--quiet", action="store_true", help="Suppress the summary")
    args = parser.parse_args(argv)

    try:
        text = _read_input(args.input)
        content, warnings, meta = build_markdown_outline(text)
    except SpecError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    problems, _objects = verify_pzs(content)
    allow_overlap = bool(args.allow_overlap or meta.get("allow_overlap"))
    overlap_warnings = [warning for warning in warnings if "overlaps" in warning]
    strict_warnings = list(warnings)
    if allow_overlap:
        strict_warnings = [
            warning for warning in strict_warnings if "overlaps" not in warning
        ]

    if not args.quiet:
        _summary(content, warnings, quiet=False)

    if problems:
        if args.quiet:
            for problem in problems:
                print(f"error: {problem}", file=sys.stderr)
        return 1
    if overlap_warnings and not allow_overlap:
        shown = overlap_warnings[:5]
        print(
            "error: generated board has overlapping text; "
            + "; ".join(shown)
            + (
                f" (+{len(overlap_warnings) - len(shown)} more)"
                if len(overlap_warnings) > len(shown)
                else ""
            )
            + ". Use columns/spacing, or pass --allow-overlap / set allow_overlap: true.",
            file=sys.stderr,
        )
        return 1
    if args.strict and strict_warnings:
        if args.quiet:
            for warning in strict_warnings:
                print(f"warning: {warning}", file=sys.stderr)
        return 1

    if args.check:
        print(
            f"OK: {len(content.splitlines()) - 1} object(s); no file written",
            file=sys.stderr,
        )
        return 0

    if args.stdout or args.output == "-":
        sys.stdout.write(content)
        return 0

    output_path = args.output or (
        (meta.get("name") or "board.pzs")
        if args.input == "-"
        else _default_output(args.input)
    )
    path = Path(output_path)
    if path.exists() and not args.force:
        print(
            f"error: {path} already exists; use --force to overwrite", file=sys.stderr
        )
        return 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    except OSError as exc:
        print(f"error: cannot write {path}: {exc}", file=sys.stderr)
        return 1

    if not args.quiet:
        print(
            f"wrote {path} ({len(content.splitlines()) - 1} object(s))", file=sys.stderr
        )
        print(
            f"inspect it with: python3 data/personal_docs/pzs_parser.py {path} --verbose",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
