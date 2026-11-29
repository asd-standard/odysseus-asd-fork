#!/usr/bin/env python3
"""Generate a text-only ZooUI ``.pzs`` scene from a JSON layout spec.

This is the optional local CLI for the ``create-zooui-pzs-scene-files`` skill.
The Odysseus agent has no shell/Python/file tools on this branch, so it uses
``make_library_file`` with a ``spec`` object instead; this script is for a user
running it directly on the host.

For new text boards, prefer the Markdown ``.board.md`` workflow and
``data/personal_docs/pzs_from_outline.py``. This JSON-spec CLI remains useful for
advanced ``objects`` layouts and for debugging the builder.

The builder itself lives in ``src/pzs_builder.py`` so the CLI and the agent tool
share the exact same coordinate, wrapping, and URL-encoding logic.

Usage:
    python3 make_pzs.py spec.json out.pzs
    python3 make_pzs.py spec.json out.pzs --check
    python3 make_pzs.py spec.json out.pzs --strict --force
    python3 make_pzs.py spec.json -            # write PZS to stdout
    python3 make_pzs.py - out.pzs              # read spec from stdin
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

# Find the Odysseus repo root (the nearest ancestor containing
# src/pzs_builder.py) so the script works from any location in the tree.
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
        "script from inside the Odysseus repository.\n"
    )
    raise SystemExit(2)
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from src.pzs_builder import (  # noqa: E402
        SpecError,
        build_pzs,
        fmt,
        parse_header,
        verify_pzs,
    )
except ModuleNotFoundError as exc:  # pragma: no cover - standalone copy
    sys.stderr.write(
        "error: cannot import src.pzs_builder; run this script from the "
        "Odysseus repository (e.g. `python3 data/skills/.../scripts/make_pzs.py`).\n"
    )
    raise SystemExit(2) from exc


def _print_summary(content: str, warnings: Sequence[str], quiet: bool = False) -> None:
    header, _ = parse_header(content)
    problems, summary = verify_pzs(content)
    if quiet and not problems:
        return
    print(
        f"header: {' '.join(fmt(v) for v in header) if header else '(invalid)'}",
        file=sys.stderr,
    )
    if header:
        camera = f"scene zoom={header[0]:g} origin=({header[1]:g}, {header[2]:g})"
        if len(header) >= 6:
            camera += f" home zoom={header[3]:g} origin=({header[4]:g}, {header[5]:g})"
        print(f"camera: {camera}", file=sys.stderr)
    print(f"objects: {len(summary)}", file=sys.stderr)
    for item in summary:
        label = item["text"].split("\n")[0][:60] or "(no text)"
        print(
            "  [%d] %s screen=(%.0f, %.0f) ~%.0fx%.0f %.2fpt %r"
            % (
                item["line"] - 1,
                item["class"],
                item["screen"][0],
                item["screen"][1],
                item["width"],
                item["height"],
                item["size_pt"],
                label,
            ),
            file=sys.stderr,
        )
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)


def _read_spec(path: str) -> Dict[str, Any]:
    try:
        if path == "-":
            data = json.load(sys.stdin)
        else:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise SpecError(f"cannot read spec {path!r}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SpecError(f"invalid JSON in {path!r}: {exc}") from exc
    if not isinstance(data, dict):
        raise SpecError("top level: expected a JSON object")
    return data


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a text-only ZooUI .pzs scene.")
    parser.add_argument("spec", help="JSON spec path, or - for stdin")
    parser.add_argument(
        "out",
        nargs="?",
        default="-",
        help="Output .pzs path, or - for stdout (default: -)",
    )
    parser.add_argument("--check", action="store_true", help="Validate only; do not write")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output file")
    parser.add_argument("--stdout", action="store_true", help="Write the PZS to stdout")
    parser.add_argument("--quiet", action="store_true", help="Suppress the object summary")
    args = parser.parse_args(argv)

    try:
        spec = _read_spec(args.spec)
        content, warnings = build_pzs(spec)
    except SpecError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    problems, _summary = verify_pzs(content)
    if not args.quiet:
        _print_summary(content, warnings, quiet=False)
    strict_warnings = warnings
    if spec.get("allow_overlap"):
        strict_warnings = [warning for warning in warnings if "overlaps" not in warning]
    if problems or (args.strict and strict_warnings):
        if args.quiet:
            for problem in problems:
                print(f"error: {problem}", file=sys.stderr)
            for warning in strict_warnings:
                print(f"warning: {warning}", file=sys.stderr)
        return 1

    if args.check:
        print(f"OK: {len(content.splitlines()) - 1} object(s); no file written", file=sys.stderr)
        return 0

    if args.stdout or args.out == "-":
        sys.stdout.write(content)
        return 0

    path = Path(args.out)
    if path.exists() and not args.force:
        print(f"error: {path} already exists; use --force to overwrite", file=sys.stderr)
        return 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    except OSError as exc:
        print(f"error: cannot write {path}: {exc}", file=sys.stderr)
        return 1

    if not args.quiet:
        print(f"wrote {path} ({len(content.splitlines()) - 1} object(s))", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
