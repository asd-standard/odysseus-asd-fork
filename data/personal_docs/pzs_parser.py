#!/usr/bin/env python3
"""Parser, verifier, and spatial clusterer for ZooUI ``.pzs`` scene files.

The format is plain UTF-8 text, not JSON/XML/Markdown:

    line 1:       3 floats  -> scene_zoom, origin_x, origin_y
                  or 6 floats -> the above plus home_zoom, home_origin_x, home_origin_y
    every later line: <ClassName> <media_id> <object_zoom> <pos_x> <pos_y>

ZooUI writes tab-separated fields, but its loader (``Scene.load_scene`` ->
``_create_mediaobject_from_line``) uses ``str.split()``, so this parser accepts
any whitespace.  The media_id is URL-decoded as a whole, matching the loader.

Object types understood by ZooUI:

    StringMediaObject   string:RRGGBB:<url-encoded text>
    TiledMediaObject    absolute image path, or dynamic:<provider> (e.g. dynamic:fern)
    SVGMediaObject      absolute .svg path, or embedded:<url-encoded svg>
    PdfMediaObject      <absolute path>.pdf:page:<N>   (N is 0-based)
    WidgetMediaObject   widget spec (ignored for content extraction)

Usage:

    python3 pzs_parser.py board.pzs [threshold]
    python3 pzs_parser.py board.pzs --threshold 25000 --mode nearest --json
    python3 pzs_parser.py board.pzs --verify
    python3 pzs_parser.py board.pzs --verify --strict

The clustering step is a heuristic, not part of the file format.  By default a
note/image is attached to the single nearest PDF anchor within ``threshold``
scene units (``--mode nearest``).  ``--mode all`` attaches it to every anchor
within the threshold (the historical attach-all behaviour; results are still
deduplicated per cluster).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

KNOWN_TYPES = {
    "StringMediaObject",
    "TiledMediaObject",
    "SVGMediaObject",
    "PdfMediaObject",
    "WidgetMediaObject",
}

_HEX_RE = re.compile(r"^[0-9a-fA-F]{6}$")
_STROKE_RE = re.compile(r'stroke="(#[0-9a-fA-F]{3,8})"')


def _is_header(fields: List[str]) -> bool:
    """Return True when *fields* is a valid 3- or 6-number PZS header."""
    if len(fields) not in (3, 6):
        return False
    try:
        [float(v) for v in fields]
        return True
    except ValueError:
        return False


def _split_pdf(media_id: str) -> Tuple[str, Optional[int]]:
    """Split ``path.pdf:page:N`` the same way ZooUI's Scene does."""
    path, sep, page = media_id.rpartition(":page:")
    if sep and page.isdigit():
        return path, int(page)
    return media_id, None


def parse(text: str) -> Tuple[Optional[List[float]], List[Dict[str, Any]], List[str], List[str]]:
    """Parse a PZS document.

    Returns:
        (header, objects, warnings, errors)

    ``header`` is the raw 3- or 6-number list, or ``None`` if it was missing or
    malformed.  Errors are structural problems that would make ZooUI's loader
    fail; warnings are things ZooUI would silently ignore or that only affect
    the clustering heuristics.
    """
    header: Optional[List[float]] = None
    objects: List[Dict[str, Any]] = []
    warnings: List[str] = []
    errors: List[str] = []

    lines = text.splitlines()
    if not any(line.strip() for line in lines):
        return None, [], [], ["empty file"]

    expect_header = True
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            if not expect_header:
                warnings.append(f"line {lineno}: blank line (ZooUI's loader would abort)")
            continue

        fields = line.split()

        if expect_header:
            expect_header = False
            if _is_header(fields):
                header = [float(v) for v in fields]
                continue
            errors.append(
                f"line {lineno}: invalid header {fields!r}; expected 3 or 6 numeric fields"
            )
            # Fall through and try to parse the same line as an object so a
            # header-less file still gives useful diagnostics.

        if len(fields) != 5:
            errors.append(
                f"line {lineno}: expected 5 whitespace-separated fields, got {len(fields)}"
            )
            continue

        class_name, raw_media_id, zoom_s, x_s, y_s = fields
        if class_name not in KNOWN_TYPES:
            warnings.append(
                f"line {lineno}: unknown class {class_name!r}; ZooUI ignores this object"
            )
            continue

        try:
            zoom = float(zoom_s)
            x = float(x_s)
            y = float(y_s)
        except ValueError as exc:
            errors.append(f"line {lineno}: non-numeric zoom/position ({exc})")
            continue

        # The loader unquotes the *whole* media_id before dispatching on class.
        media_id = unquote(raw_media_id)
        obj: Dict[str, Any] = {
            "type": class_name,
            "media_id": media_id,
            "zoom": zoom,
            "x": x,
            "y": y,
            "line": lineno,
        }

        if class_name == "StringMediaObject":
            if media_id.startswith("string:") and len(media_id) >= 14 and _HEX_RE.match(media_id[7:13]):
                obj["color"] = media_id[7:13].lower()
                obj["text"] = media_id[14:]
            else:
                obj["color"] = None
                obj["text"] = media_id
                warnings.append(
                    f"line {lineno}: StringMediaObject media_id is not string:RRGGBB:text"
                )
        elif class_name == "SVGMediaObject":
            if media_id.startswith("embedded:"):
                svg = media_id[len("embedded:") :]
                obj["svg"] = svg
                match = _STROKE_RE.search(svg)
                obj["color"] = match.group(1).lower() if match else None
            else:
                obj["path"] = media_id
        elif class_name == "PdfMediaObject":
            path, page = _split_pdf(media_id)
            obj["path"] = path
            if page is None:
                warnings.append(
                    f"line {lineno}: PdfMediaObject media_id lacks a :page:N suffix"
                )
            else:
                obj["page"] = page
        else:
            obj["path"] = media_id

        objects.append(obj)

    if expect_header and not any(line.strip() for line in lines):
        errors.append("missing header")
    elif header is None:
        errors.append("missing or malformed header")

    return header, objects, warnings, errors


def _anchor_path(anchor: Dict[str, Any]) -> str:
    return anchor.get("path") or anchor.get("media_id") or "?"


def _anchor_name(anchor: Dict[str, Any]) -> str:
    return os.path.basename(_anchor_path(anchor))


def _dedupe(items: List[Tuple[float, Dict[str, Any]]], key: str) -> List[Tuple[float, Dict[str, Any]]]:
    """Keep the nearest copy of each distinct text/path within one cluster."""
    best: Dict[str, Tuple[float, Dict[str, Any]]] = {}
    for distance, obj in items:
        value = obj.get(key, "")
        if value not in best or distance < best[value][0]:
            best[value] = (distance, obj)
    return sorted(best.values(), key=lambda pair: pair[0])


def cluster(
    objects: List[Dict[str, Any]],
    threshold: float = 25000.0,
    mode: str = "nearest",
) -> List[Dict[str, Any]]:
    """Group notes/images around PDF anchors by scene-coordinate distance.

    ``mode="nearest"`` attaches each note/image to its single nearest anchor
    within ``threshold`` (default).  ``mode="all"`` attaches it to every anchor
    within ``threshold``, matching the historical parser behaviour (results are
    still deduplicated per cluster).
    """
    if mode not in ("nearest", "all"):
        raise ValueError("mode must be 'nearest' or 'all'")

    anchors = [o for o in objects if o["type"] == "PdfMediaObject"]
    notes = [o for o in objects if o["type"] == "StringMediaObject"]
    images = [o for o in objects if o["type"] == "TiledMediaObject"]

    groups: List[Dict[str, Any]] = [
        {
            "anchor": _anchor_name(a),
            "anchor_path": _anchor_path(a),
            "anchor_obj": a,
            "notes": [],
            "images": [],
        }
        for a in anchors
    ]
    if not anchors:
        return groups

    anchor_index = {id(a): i for i, a in enumerate(anchors)}

    def _attach(items: List[Dict[str, Any]], key: str) -> None:
        if mode == "nearest":
            for item in items:
                nearest: Optional[Dict[str, Any]] = None
                nearest_distance = math.inf
                for anchor in anchors:
                    distance = math.hypot(item["x"] - anchor["x"], item["y"] - anchor["y"])
                    if distance < nearest_distance:
                        nearest = anchor
                        nearest_distance = distance
                if nearest is not None and nearest_distance <= threshold:
                    groups[anchor_index[id(nearest)]][key].append((nearest_distance, item))
        else:
            for anchor in anchors:
                for item in items:
                    distance = math.hypot(item["x"] - anchor["x"], item["y"] - anchor["y"])
                    if distance <= threshold:
                        groups[anchor_index[id(anchor)]][key].append((distance, item))

    _attach(notes, "notes")
    _attach(images, "images")

    for group in groups:
        group["notes"] = _dedupe(group["notes"], "text")
        group["images"] = _dedupe(group["images"], "path")

    return groups


def _header_description(header: Optional[List[float]]) -> Dict[str, Any]:
    if not header:
        return {}
    info: Dict[str, Any] = {
        "scene_zoom": header[0],
        "origin": [header[1], header[2]],
    }
    if len(header) >= 6:
        info["home"] = {
            "zoom": header[3],
            "origin": [header[4], header[5]],
        }
    return info


def _json_groups(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for group in groups:
        out.append(
            {
                "anchor": group["anchor"],
                "anchor_path": group.get("anchor_path", ""),
                "notes": [
                    {"distance": round(distance, 3), "text": obj.get("text", "")}
                    for distance, obj in group["notes"]
                ],
                "images": [
                    {"distance": round(distance, 3), "path": obj.get("path", "")}
                    for distance, obj in group["images"]
                ],
            }
        )
    return out


def _print_human(
    header: Optional[List[float]],
    objects: List[Dict[str, Any]],
    warnings: List[str],
    errors: List[str],
    groups: List[Dict[str, Any]],
    threshold: float,
    mode: str,
) -> None:
    info = _header_description(header)
    print(f"header: {header}")
    if info:
        print(
            "camera: scene_zoom=%s origin=%s%s"
            % (
                info["scene_zoom"],
                tuple(info["origin"]),
                (" home=%s" % (info.get("home"),)) if info.get("home") else "",
            )
        )
    print("counts:", dict(Counter(o["type"] for o in objects)))
    print(f"clustering: mode={mode} threshold={threshold:g}")
    print(f"warnings: {len(warnings)}  errors: {len(errors)}")
    for warning in warnings:
        print(f"  warning: {warning}")
    for error in errors:
        print(f"  error: {error}")

    for group in groups:
        print(f"\n== {group['anchor']}")
        for distance, obj in group["notes"]:
            text = obj.get("text", "").replace("\n", "\n  ")
            print(f"  [{round(distance)}] {text}")
        for distance, obj in group["images"]:
            print(f"  [img {round(distance)}] {os.path.basename(obj.get('path', '?'))}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse, verify, and cluster ZooUI .pzs scene files."
    )
    parser.add_argument("board", help="Path to the .pzs file")
    parser.add_argument(
        "threshold_positional",
        nargs="?",
        type=float,
        help="Legacy positional clustering threshold (scene units)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Clustering threshold in scene units (default: 25000)",
    )
    parser.add_argument(
        "--mode",
        choices=("nearest", "all"),
        default="nearest",
        help="Attach each note/image to the nearest anchor (default) or to all anchors in range",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of human text",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Validate structure only; exit 1 on structural errors",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors in --verify mode",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress the human summary (errors/warnings are still printed)",
    )
    args = parser.parse_args(argv)

    threshold = (
        args.threshold
        if args.threshold is not None
        else (args.threshold_positional if args.threshold_positional is not None else 25000.0)
    )

    try:
        with open(args.board, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        print(f"error: cannot read {args.board}: {exc}", file=sys.stderr)
        return 2

    header, objects, warnings, errors = parse(text)

    if args.verify:
        if args.strict and warnings:
            errors = errors + [f"strict: {w}" for w in warnings]
            warnings = []
        if errors:
            for error in errors:
                print(f"error: {error}", file=sys.stderr)
            for warning in warnings:
                print(f"warning: {warning}", file=sys.stderr)
            return 1
        print(
            f"OK: {args.board} (header={len(header) if header else 0} fields, "
            f"objects={len(objects)}, warnings={len(warnings)})",
            file=sys.stderr,
        )
        return 0

    groups = cluster(objects, threshold=threshold, mode=args.mode)

    if args.json:
        payload = {
            "header": header,
            "camera": _header_description(header),
            "counts": dict(Counter(o["type"] for o in objects)),
            "warnings": warnings,
            "errors": errors,
            "threshold": threshold,
            "mode": args.mode,
            "clusters": _json_groups(groups),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif not args.quiet:
        _print_human(header, objects, warnings, errors, groups, threshold, args.mode)

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
