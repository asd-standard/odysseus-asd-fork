"""Build ZooUI ``.pzs`` text scenes from a JSON layout spec.

This is the single source of truth for the PZS spec mode used by
``make_library_file`` and by the standalone skill helper
``data/skills/general/create-zooui-pzs-scene-files/scripts/make_pzs.py``.

The spec is intentionally screen-space: callers think in pixels at the saved
camera, and this module translates that into ZooUI's world coordinates and
object zoom levels:

    screen_x = origin_x + pos_x * 2**scene_zoom
    screen_y = origin_y + pos_y * 2**scene_zoom
    font_pt  = 24 * 2**(scene_zoom + object_zoom)

Only ``StringMediaObject`` records are emitted.  The module is pure stdlib and
does not import any other Odysseus modules.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

BASE_POINTSIZE = 24.0
VIEWER_WIDTH_PADDING_CHARS = 7  # StringMediaObject measures longest_line + "-------"
# Conservative defaults for stacked text. Measured QFontMetrics.height() is
# about 1.8x the point size; 1.95 leaves room for font/DPI variation and
# multi-line boxes. The overlap check uses even more conservative factors.
DEFAULT_LINE_HEIGHT_FACTOR = 1.95
DEFAULT_SPACING_PX = 20.0
OVERLAP_LINE_FACTOR = 1.95
OVERLAP_CHAR_FACTOR = 0.68

# Compact-outline style palette. `styles` in the spec can override any entry.
COMPACT_STYLES: Dict[str, Dict[str, Any]] = {
    "title": {"size_pt": 56.0, "color": "ffffff"},
    "h2": {"size_pt": 28.0, "color": "ffd166"},
    "h3": {"size_pt": 22.0, "color": "d0d0d0"},
    "bullet": {"size_pt": 18.0, "color": "d0d0d0"},
    "caption": {"size_pt": 16.0, "color": "9a9a9a"},
    "body": {"size_pt": 20.0, "color": "d0d0d0"},
}
COMPACT_KEYS = (
    "header",
    "outline",
    "columns",
    "column_widths",
    "column_gap",
    "column_spacing",
    "stack_spacing",
    "paragraph_gap",
    "styles",
)
KNOWN_CLASSES = {
    "StringMediaObject",
    "TiledMediaObject",
    "SVGMediaObject",
    "PdfMediaObject",
    "WidgetMediaObject",
}
_HEX_RE = re.compile(r"^[0-9a-f]{6}$")


class SpecError(ValueError):
    """A problem with the JSON spec that prevents generating a valid file."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def fmt(value: float) -> str:
    """Format a float as a valid, compact PZS number."""
    text = f"{float(value):.12g}"
    return "0" if text == "-0" else text


def _as_float(value: Any, where: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise SpecError(f"{where}: expected a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise SpecError(f"{where}: expected a finite number, got {value!r}")
    return number


def _as_pair(value: Any, where: str) -> Tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise SpecError(f"{where}: expected [x, y], got {value!r}")
    return _as_float(value[0], f"{where}[0]"), _as_float(value[1], f"{where}[1]")


def _normalize_color(raw: Any, where: str = "color") -> str:
    """Return exactly six lowercase hex digits (#rgb / #rrggbb / rgb / rrggbb)."""
    text = str(raw if raw is not None else "ffffff").strip().lower()
    if text.startswith("#"):
        text = text[1:]
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if not _HEX_RE.match(text):
        raise SpecError(f"{where}: invalid color {raw!r}; expected RRGGBB or RGB")
    return text


def _normalize_text(raw: Any, where: str) -> str:
    if not isinstance(raw, str):
        raise SpecError(f"{where}: expected a string")
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def screen_to_pos(
    x: float, y: float, scene_zoom: float, origin: Tuple[float, float]
) -> Tuple[float, float]:
    scale = math.exp2(scene_zoom)
    return (x - origin[0]) / scale, (y - origin[1]) / scale


def pos_to_screen(
    px: float, py: float, scene_zoom: float, origin: Tuple[float, float]
) -> Tuple[float, float]:
    scale = math.exp2(scene_zoom)
    return origin[0] + px * scale, origin[1] + py * scale


def estimate_width(text: str, size_pt: float, char_factor: float) -> float:
    """Estimate ZooUI's on-screen width.

    ``StringMediaObject.onscreen_size`` adds ``"-------"`` (7 chars) to the
    longest line for multi-line text, but only ``"-"`` (1 char) for a single
    line.  The estimate follows that rule; the wrap budget below deliberately
    reserves the larger padding so wrapping is conservative.
    """
    lines = text.split("\n")
    longest = max((len(line) for line in lines), default=0)
    padding = 7 if len(lines) > 1 else 1
    return (longest + padding) * size_pt * char_factor


def estimate_height(text: str, size_pt: float, line_factor: float) -> float:
    return max(1, len(text.split("\n"))) * size_pt * line_factor


def _wrap_text(
    text: str, size_pt: float, wrap_px: Optional[float], char_factor: float
) -> str:
    """Wrap paragraphs so each line fits ``wrap_px`` in ZooUI's estimate.

    Explicit newlines are preserved.  Runs of spaces collapse to one.  A single
    word longer than the budget is hard-broken.
    """
    if wrap_px is None or wrap_px <= 0 or size_pt <= 0:
        return text
    per_char = size_pt * char_factor
    if per_char <= 0:
        return text
    # Reserve the seven extra dashes ZooUI appends when measuring the longest line.
    max_chars = int(wrap_px / per_char) - VIEWER_WIDTH_PADDING_CHARS
    if max_chars < 1:
        max_chars = 1

    out: List[str] = []
    for paragraph in text.split("\n"):
        if paragraph == "":
            out.append("")
            continue
        line = ""
        for word in paragraph.split(" "):
            candidate = word if not line else f"{line} {word}"
            if len(candidate) <= max_chars:
                line = candidate
                continue
            if line:
                out.append(line)
                line = ""
            while len(word) > max_chars:
                out.append(word[:max_chars])
                word = word[max_chars:]
            line = word
        out.append(line)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Spec normalization
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    color: str
    size_pt: float
    line_factor: float
    char_factor: float
    spacing_px: float
    wrap_px: Optional[float]


@dataclass(frozen=True)
class Context:
    scene_zoom: float
    origin: Tuple[float, float]
    canvas_w: float
    canvas_h: float
    margin: float
    settings: Settings
    warnings: List[str]
    boxes: List[Dict[str, Any]]


def _resolve_settings(spec: Dict[str, Any], canvas_w: float, margin: float) -> Settings:
    raw = spec.get("defaults") or {}
    if not isinstance(raw, dict):
        raise SpecError("defaults: expected an object")

    default_wrap = canvas_w - 2 * margin
    wrap_value = raw.get("wrap_px", default_wrap)
    if wrap_value is False or wrap_value is None:
        wrap_px: Optional[float] = None
    elif isinstance(wrap_value, str) and wrap_value.strip().lower() == "auto":
        wrap_px = default_wrap if default_wrap > 0 else None
    else:
        wrap_px = _as_float(wrap_value, "defaults.wrap_px")
        if wrap_px <= 0:
            wrap_px = None

    size_pt = _as_float(raw.get("size_pt", 24.0), "defaults.size_pt")
    if size_pt <= 0:
        raise SpecError("defaults.size_pt: must be > 0")

    line_factor = _as_float(
        raw.get("line_height_factor", DEFAULT_LINE_HEIGHT_FACTOR),
        "defaults.line_height_factor",
    )
    char_factor = _as_float(
        raw.get("char_width_factor", 0.65), "defaults.char_width_factor"
    )
    spacing_px = _as_float(
        raw.get("spacing_px", DEFAULT_SPACING_PX), "defaults.spacing_px"
    )
    if line_factor <= 0 or char_factor <= 0:
        raise SpecError("defaults.line_height_factor and char_width_factor must be > 0")
    if spacing_px < 0:
        raise SpecError("defaults.spacing_px: must be >= 0")

    return Settings(
        color=_normalize_color(raw.get("color", "ffffff"), "defaults.color"),
        size_pt=size_pt,
        line_factor=line_factor,
        char_factor=char_factor,
        spacing_px=spacing_px,
        wrap_px=wrap_px,
    )


def _scene_camera(spec: Dict[str, Any]) -> Tuple[float, Tuple[float, float], Any]:
    scene = spec.get("scene") or {}
    if not isinstance(scene, dict):
        raise SpecError("scene: expected an object")
    zoom = _as_float(scene.get("zoom", 0.0), "scene.zoom")
    origin = _as_pair(scene.get("origin", [0.0, 0.0]), "scene.origin")
    return zoom, origin, scene.get("home", False)


def _header(scene_zoom: float, origin: Tuple[float, float], home: Any) -> str:
    fields = [fmt(scene_zoom), fmt(origin[0]), fmt(origin[1])]
    if home is not None and home is not False:
        if home is True:
            home_zoom, home_origin = scene_zoom, origin
        elif isinstance(home, dict):
            home_zoom = _as_float(home.get("zoom", scene_zoom), "scene.home.zoom")
            home_origin = _as_pair(
                home.get("origin", list(origin)), "scene.home.origin"
            )
        else:
            raise SpecError("scene.home: expected true, false, or {zoom, origin}")
        fields.extend([fmt(home_zoom), fmt(home_origin[0]), fmt(home_origin[1])])
    return "\t".join(fields)


# ---------------------------------------------------------------------------
# Layout walker
# ---------------------------------------------------------------------------


def _walk(obj: Any, ctx: Context, path: str) -> Tuple[List[str], float]:
    if not isinstance(obj, dict):
        raise SpecError(f"{path}: expected an object")

    kind = obj.get("type", "text")
    if kind == "column":
        return _walk_column(obj, ctx, path)
    if kind != "text":
        raise SpecError(f"{path}: unsupported type {kind!r}; this helper is text-only")

    return _emit_text(obj, ctx, path)


def _walk_column(
    obj: Dict[str, Any], ctx: Context, path: str
) -> Tuple[List[str], float]:
    x = _as_float(obj.get("x", 0.0), f"{path}.x")
    y = _as_float(obj.get("y", 0.0), f"{path}.y")
    spacing = _as_float(
        obj.get("spacing_px", ctx.settings.spacing_px), f"{path}.spacing_px"
    )
    if spacing < 0:
        raise SpecError(f"{path}.spacing_px: must be >= 0")

    items = obj.get("items")
    if not isinstance(items, list) or not items:
        raise SpecError(f"{path}.items: expected a non-empty list")

    lines: List[str] = []
    total = 0.0
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise SpecError(f"{path}.items[{index}]: expected an object")
        child = dict(item)
        child.setdefault("x", x)
        child.setdefault("y", y)
        child.setdefault("color", obj.get("color", ctx.settings.color))
        child.setdefault("size_pt", obj.get("size_pt", ctx.settings.size_pt))
        child.setdefault("wrap_px", obj.get("wrap_px", ctx.settings.wrap_px))

        child_lines, height = _walk(child, ctx, f"{path}.items[{index}]")
        lines.extend(child_lines)

        advance = _as_float(
            child.get("advance_px", height), f"{path}.items[{index}].advance_px"
        )
        if advance < 0:
            raise SpecError(f"{path}.items[{index}].advance_px: must be >= 0")

        total += advance
        if index != len(items) - 1:
            total += spacing
        y += advance + spacing

    return lines, total


def _emit_text(obj: Dict[str, Any], ctx: Context, path: str) -> Tuple[List[str], float]:
    text = _normalize_text(obj.get("text"), f"{path}.text")
    if not text.strip():
        raise SpecError(f"{path}.text: must not be empty")

    color = _normalize_color(obj.get("color", ctx.settings.color), f"{path}.color")
    size_pt = _as_float(obj.get("size_pt", ctx.settings.size_pt), f"{path}.size_pt")
    if size_pt <= 0:
        raise SpecError(f"{path}.size_pt: must be > 0")

    wrap_raw = obj.get("wrap_px", ctx.settings.wrap_px)
    if wrap_raw is False or wrap_raw is None:
        wrap_px: Optional[float] = None
    elif isinstance(wrap_raw, str) and wrap_raw.strip().lower() == "auto":
        wrap_px = ctx.canvas_w - 2 * ctx.margin
    else:
        wrap_px = _as_float(wrap_raw, f"{path}.wrap_px")
        if wrap_px <= 0:
            wrap_px = None

    per_char = size_pt * ctx.settings.char_factor
    if wrap_px is not None and per_char > 0:
        max_chars = int(wrap_px / per_char) - VIEWER_WIDTH_PADDING_CHARS
        if max_chars < 4:
            ctx.warnings.append(
                f"{path}: wrap_px={wrap_px:g} leaves only {max_chars} characters per line"
            )

    text = _wrap_text(text, size_pt, wrap_px, ctx.settings.char_factor)
    estimated_width = estimate_width(text, size_pt, ctx.settings.char_factor)
    estimated_height = estimate_height(text, size_pt, ctx.settings.line_factor)

    # ---- placement -------------------------------------------------------
    if "pos" in obj:
        px, py = _as_pair(obj["pos"], f"{path}.pos")
        screen_x, screen_y = pos_to_screen(px, py, ctx.scene_zoom, ctx.origin)
    else:
        x = _as_float(obj.get("x", 0.0), f"{path}.x")
        y = _as_float(obj.get("y", 0.0), f"{path}.y")

        if "center_x" in obj:
            x = _as_float(obj["center_x"], f"{path}.center_x") - estimated_width / 2
        elif "right_x" in obj:
            x = _as_float(obj["right_x"], f"{path}.right_x") - estimated_width
        elif "width_px" in obj:
            width = _as_float(obj["width_px"], f"{path}.width_px")
            align = str(obj.get("align", "left")).lower()
            if align == "center":
                x += (width - estimated_width) / 2
            elif align == "right":
                x += width - estimated_width
            elif align != "left":
                raise SpecError(f"{path}.align: expected left, center, or right")
        else:
            align = str(obj.get("align", "left")).lower()
            if align not in ("left", "center", "right"):
                raise SpecError(f"{path}.align: expected left, center, or right")
            if align != "left":
                ctx.warnings.append(
                    f"{path}: align={align} without width_px/center_x/right_x; using left edge"
                )

        px, py = screen_to_pos(x, y, ctx.scene_zoom, ctx.origin)
        screen_x, screen_y = x, y

    obj_zoom = math.log2(size_pt / BASE_POINTSIZE) - ctx.scene_zoom

    # ---- warnings --------------------------------------------------------
    if obj_zoom < -10.0 or obj_zoom > 12.0:
        ctx.warnings.append(
            f"{path}: object_zoom={obj_zoom:.3f} is outside the default "
            f"ZoomManager range (-10..12); ZooUI will clamp it"
        )
    if size_pt < 10:
        ctx.warnings.append(
            f"{path}: size_pt={size_pt:g} is below ~10pt; ZooUI may hide the text"
        )
    if estimated_width >= ctx.canvas_w:
        ctx.warnings.append(
            f"{path}: estimated width {estimated_width:.0f}px >= canvas width "
            f"{ctx.canvas_w:.0f}px; ZooUI hides strings this wide"
        )
    elif estimated_width >= ctx.canvas_w * 0.95:
        ctx.warnings.append(
            f"{path}: estimated width {estimated_width:.0f}px is close to the "
            f"{ctx.canvas_w:.0f}px limit"
        )
    if screen_x + estimated_width < 0 or screen_y + estimated_height < 0:
        ctx.warnings.append(
            f"{path}: estimated box ({screen_x:.0f}, {screen_y:.0f}, "
            f"{estimated_width:.0f}x{estimated_height:.0f}) is entirely above/left "
            "of the canvas; panning may be required"
        )

    ctx.boxes.append(
        {
            "path": path,
            "text": text,
            "size_pt": size_pt,
            "screen": (screen_x, screen_y),
        }
    )

    media_id = f"string:{color}:{quote(text, safe='')}"
    line = "\t".join(
        (
            "StringMediaObject",
            media_id,
            fmt(obj_zoom),
            fmt(px),
            fmt(py),
        )
    )
    return [line], estimated_height


def _append_overlap_warnings(ctx: Context) -> None:
    """Append actionable warnings when conservative text boxes overlap.

    The builder cannot know whether an overlap is intentional, so it only
    warns.  The factors are deliberately more conservative than the layout
    defaults to catch near-misses caused by font/DPI variation.
    """
    if len(ctx.boxes) < 2:
        return

    char_factor = max(ctx.settings.char_factor, OVERLAP_CHAR_FACTOR)
    line_factor = max(ctx.settings.line_factor, OVERLAP_LINE_FACTOR)
    boxes: List[Tuple[Dict[str, Any], float, float]] = []
    for item in ctx.boxes:
        boxes.append(
            (
                item,
                estimate_width(item["text"], item["size_pt"], char_factor),
                estimate_height(item["text"], item["size_pt"], line_factor),
            )
        )

    warnings: List[str] = []
    for i in range(len(boxes)):
        a, aw, ah = boxes[i]
        ax, ay = a["screen"]
        for j in range(i + 1, len(boxes)):
            b, bw, bh = boxes[j]
            bx, by = b["screen"]
            overlap_w = min(ax + aw, bx + bw) - max(ax, bx)
            overlap_h = min(ay + ah, by + bh) - max(ay, by)
            if overlap_w <= 0.5 or overlap_h <= 0.5:
                continue

            if by >= ay:
                lower, upper, upper_h = b, a, ah
            else:
                lower, upper, upper_h = a, b, bh
            need_y = (upper["screen"][1] + upper_h + 4) - lower["screen"][1]

            if bx >= ax:
                right, left, left_w = b, a, aw
            else:
                right, left, left_w = a, b, bw
            need_x = (left["screen"][0] + left_w + 8) - right["screen"][0]

            fixes: List[str] = []
            if need_y > 0:
                fixes.append(
                    f"increase y of `{lower['path']}` by at least {math.ceil(need_y)}px"
                )
            if need_x > 0:
                fixes.append(
                    f"increase x of `{right['path']}` by at least {math.ceil(need_x)}px"
                )
            fixes.append("use a column block")
            a_label = a["text"].splitlines()[0][:32]
            b_label = b["text"].splitlines()[0][:32]
            warnings.append(
                f"{b['path']} ({b_label!r}) overlaps {a['path']} ({a_label!r}) "
                f"({overlap_w:.0f}x{overlap_h:.0f}px); " + "; ".join(fixes)
            )
            if len(warnings) >= 10:
                break
        if len(warnings) >= 10:
            break

    if warnings:
        ctx.warnings.extend(warnings)
        if len(warnings) >= 10:
            ctx.warnings.append(
                "overlap check: 10+ overlaps found; use column blocks for stacked text"
            )


# ---------------------------------------------------------------------------
# Compact outline mode
# ---------------------------------------------------------------------------


def _is_compact_spec(spec: Dict[str, Any]) -> bool:
    return any(key in spec for key in ("header", "outline", "columns"))


def _resolve_compact_styles(raw: Any) -> Dict[str, Dict[str, Any]]:
    styles = {name: dict(value) for name, value in COMPACT_STYLES.items()}
    if raw is None:
        return styles
    if not isinstance(raw, dict):
        raise SpecError("styles: expected an object")
    for name, override in raw.items():
        if name not in styles:
            raise SpecError(
                f"styles.{name}: unknown style; expected one of {', '.join(sorted(styles))}"
            )
        if not isinstance(override, dict):
            raise SpecError(f"styles.{name}: expected an object")
        if "size_pt" in override:
            size = _as_float(override["size_pt"], f"styles.{name}.size_pt")
            if size <= 0:
                raise SpecError(f"styles.{name}.size_pt: must be > 0")
            styles[name]["size_pt"] = size
        if "color" in override:
            styles[name]["color"] = _normalize_color(
                override["color"], f"styles.{name}.color"
            )
    return styles


def _parse_outline(
    text: str,
    wrap_px: float,
    styles: Dict[str, Dict[str, Any]],
    line_factor: float,
    paragraph_gap: float,
    char_factor: float,
) -> List[Dict[str, Any]]:
    """Turn markdown-ish lines into column items.

    ``#`` title, ``##`` heading, ``###`` subheading, ``-``/``*`` bullet,
    ``>`` caption, plain line body. Blank lines add a small paragraph gap.
    Text is wrapped here so the header-height estimate and the actual column
    layout agree.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    items: List[Dict[str, Any]] = []
    blank_lines = 0
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            blank_lines += 1
            continue
        if items and blank_lines:
            extra = min(blank_lines, 2) * paragraph_gap
            previous = items[-1]
            previous["_extra_gap"] = previous.get("_extra_gap", 0.0) + extra
        blank_lines = 0

        style_name = "body"
        content = stripped
        if content.startswith("### "):
            style_name, content = "h3", content[4:].strip()
        elif content.startswith("## "):
            style_name, content = "h2", content[3:].strip()
        elif content.startswith("# "):
            style_name, content = "title", content[2:].strip()
        elif content.startswith("- ") or content.startswith("* "):
            style_name, content = "bullet", content[2:].strip()
        elif content.startswith("> "):
            style_name, content = "caption", content[2:].strip()
        if not content:
            raise SpecError("outline: empty text after a markup marker")

        style = styles[style_name]
        wrapped = _wrap_text(content, style["size_pt"], wrap_px, char_factor)
        items.append(
            {
                "text": wrapped,
                "size_pt": style["size_pt"],
                "color": style["color"],
                "wrap_px": wrap_px,
            }
        )

    if not items:
        return items
    # A trailing blank line only adds bottom padding; drop it from the last item.
    items[-1].pop("_extra_gap", None)
    for item in items:
        extra = item.pop("_extra_gap", 0.0)
        if extra:
            height = estimate_height(item["text"], item["size_pt"], line_factor)
            item["advance_px"] = height + extra
    return items


def _stack_height(
    items: List[Dict[str, Any]], spacing: float, line_factor: float
) -> float:
    if not items:
        return 0.0
    total = 0.0
    for index, item in enumerate(items):
        advance = item.get("advance_px")
        if advance is None:
            advance = estimate_height(item["text"], item["size_pt"], line_factor)
        total += _as_float(advance, "advance_px")
        if index != len(items) - 1:
            total += spacing
    return total


def _expand_compact_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    if "objects" in spec:
        raise SpecError(
            "compact spec: use either header/outline/columns or objects, not both"
        )

    canvas = spec.get("canvas") or {}
    if not isinstance(canvas, dict):
        raise SpecError("canvas: expected an object")
    canvas_w = _as_float(canvas.get("width", 1280.0), "canvas.width")
    margin = _as_float(canvas.get("margin", 80.0), "canvas.margin")

    defaults = spec.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise SpecError("defaults: expected an object")
    line_factor = _as_float(
        defaults.get("line_height_factor", DEFAULT_LINE_HEIGHT_FACTOR),
        "defaults.line_height_factor",
    )
    char_factor = _as_float(
        defaults.get("char_width_factor", 0.65), "defaults.char_width_factor"
    )
    if char_factor <= 0:
        raise SpecError("defaults.char_width_factor: must be > 0")

    column_gap = _as_float(spec.get("column_gap", 20.0), "column_gap")
    column_spacing = _as_float(spec.get("column_spacing", 24.0), "column_spacing")
    stack_spacing = _as_float(spec.get("stack_spacing", 12.0), "stack_spacing")
    paragraph_gap = _as_float(spec.get("paragraph_gap", 8.0), "paragraph_gap")
    if min(column_gap, column_spacing, stack_spacing, paragraph_gap) < 0:
        raise SpecError("compact spec: gaps and spacing must be >= 0")

    styles = _resolve_compact_styles(spec.get("styles"))

    header_text = spec.get("header")
    outline_text = spec.get("outline")
    columns = spec.get("columns")
    if outline_text is not None:
        if header_text is not None or columns is not None:
            raise SpecError(
                "compact spec: use either outline or header/columns, not both"
            )
        header_text = outline_text
        columns = []
    if header_text is None and columns is None:
        raise SpecError("compact spec: expected header, outline, or columns")
    if header_text is not None and not isinstance(header_text, str):
        raise SpecError("header: expected a string")
    if columns is None:
        columns = []
    if not isinstance(columns, list):
        raise SpecError("columns: expected a list of strings")
    if any(not isinstance(column, str) for column in columns):
        raise SpecError("columns: each entry must be a string")

    full_width = canvas_w - 2 * margin
    if full_width <= 0:
        raise SpecError("canvas: margin leaves no drawing width")

    header_items = (
        _parse_outline(
            header_text,
            full_width,
            styles,
            line_factor,
            paragraph_gap,
            char_factor,
        )
        if header_text
        else []
    )
    header_height = _stack_height(header_items, stack_spacing, line_factor)
    columns_y = margin + (header_height + column_spacing if header_items else 0.0)

    count = len(columns)
    if count:
        raw_widths = spec.get("column_widths")
        if raw_widths is not None:
            if not isinstance(raw_widths, list) or len(raw_widths) != count:
                raise SpecError("column_widths: expected one width per column")
            widths = [
                _as_float(width, f"column_widths[{i}]")
                for i, width in enumerate(raw_widths)
            ]
            if any(width <= 0 for width in widths):
                raise SpecError("column_widths: each width must be > 0")
        else:
            available = canvas_w - 2 * margin - column_gap * (count - 1)
            if available <= 0:
                raise SpecError("columns: the requested columns do not fit the canvas")
            widths = [available / count] * count
        xs = [margin + sum(widths[:i]) + column_gap * i for i in range(count)]
        if xs[-1] + widths[-1] > canvas_w - margin + 0.5:
            raise SpecError("column_widths + column_gap exceed the canvas width")
    else:
        widths = []
        xs = []

    objects: List[Dict[str, Any]] = []
    if header_items:
        objects.append(
            {
                "type": "column",
                "x": margin,
                "y": margin,
                "spacing_px": stack_spacing,
                "items": header_items,
            }
        )
    for x, width, column_text in zip(xs, widths, columns):
        items = _parse_outline(
            column_text, width, styles, line_factor, paragraph_gap, char_factor
        )
        if not items:
            continue
        objects.append(
            {
                "type": "column",
                "x": x,
                "y": columns_y,
                "spacing_px": stack_spacing,
                "items": items,
            }
        )
    if not objects:
        raise SpecError("compact spec: no text content")

    expanded = dict(spec)
    expanded["objects"] = objects
    for key in COMPACT_KEYS:
        expanded.pop(key, None)
    return expanded


# ---------------------------------------------------------------------------
# Public build / verify
# ---------------------------------------------------------------------------


def build_pzs(spec: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Return ``(pzs_text, warnings)`` from a parsed JSON spec."""
    if not isinstance(spec, dict):
        raise SpecError("top level: expected a JSON object")
    if _is_compact_spec(spec):
        spec = _expand_compact_spec(spec)

    scene_zoom, origin, home = _scene_camera(spec)

    canvas = spec.get("canvas") or {}
    if not isinstance(canvas, dict):
        raise SpecError("canvas: expected an object")
    canvas_w = _as_float(canvas.get("width", 1280.0), "canvas.width")
    canvas_h = _as_float(canvas.get("height", 720.0), "canvas.height")
    margin = _as_float(canvas.get("margin", 80.0), "canvas.margin")
    if canvas_w <= 0 or canvas_h <= 0:
        raise SpecError("canvas.width and canvas.height must be > 0")
    if margin < 0:
        raise SpecError("canvas.margin must be >= 0")

    settings = _resolve_settings(spec, canvas_w, margin)
    ctx = Context(
        scene_zoom=scene_zoom,
        origin=origin,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        margin=margin,
        settings=settings,
        warnings=[],
        boxes=[],
    )
    if scene_zoom < -10.0 or scene_zoom > 12.0:
        ctx.warnings.append(
            f"scene.zoom={scene_zoom:g} is outside the default ZoomManager range "
            f"(-10..12); ZooUI will clamp it"
        )

    objects = spec.get("objects")
    if not isinstance(objects, list):
        raise SpecError("objects: expected a list")

    lines: List[str] = [_header(scene_zoom, origin, home)]
    for index, obj in enumerate(objects):
        obj_lines, _height = _walk(obj, ctx, f"objects[{index}]")
        lines.extend(obj_lines)

    _append_overlap_warnings(ctx)

    if not objects:
        ctx.warnings.append("objects: the scene contains only a camera header")

    return "\n".join(lines) + "\n", ctx.warnings


def _parse_scalar_pair(raw: Any, where: str) -> Tuple[float, float]:
    text = str(raw).strip().strip("[]()")
    parts = [part for part in re.split(r"[,;\s]+", text) if part]
    if len(parts) != 2:
        raise SpecError(f"{where}: expected two values, got {raw!r}")
    return _as_float(parts[0], f"{where}[0]"), _as_float(parts[1], f"{where}[1]")


def _parse_canvas(raw: Any) -> Tuple[float, float]:
    text = str(raw).strip().strip("[]()").lower().replace("×", "x")
    parts = [part for part in re.split(r"[x*,;\s]+", text) if part]
    if len(parts) != 2:
        raise SpecError(f"canvas: expected WIDTHxHEIGHT, got {raw!r}")
    return _as_float(parts[0], "canvas.width"), _as_float(parts[1], "canvas.height")


def _parse_bool(raw: Any, where: str) -> bool:
    text = str(raw).strip().lower()
    if text in ("true", "yes", "1", "on"):
        return True
    if text in ("false", "no", "0", "off", ""):
        return False
    raise SpecError(f"{where}: expected true or false, got {raw!r}")


def _parse_home(raw: Any) -> Any:
    if raw is None or str(raw).strip() == "":
        return False
    text = str(raw).strip()
    if text.lower() in ("true", "yes", "1", "on"):
        return True
    if text.lower() in ("false", "no", "0", "off"):
        return False
    values = [part for part in re.split(r"[,;\s]+", text.strip("[]()")) if part]
    if len(values) != 3:
        raise SpecError("home: expected true/false or zoom,x,y")
    return {
        "zoom": _as_float(values[0], "home.zoom"),
        "origin": [
            _as_float(values[1], "home.origin_x"),
            _as_float(values[2], "home.origin_y"),
        ],
    }


def _parse_front_matter(text: str) -> Tuple[Dict[str, str], str, int]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, 1
    front: Dict[str, str] = {}
    end = None
    for index in range(1, len(lines)):
        stripped = lines[index].strip()
        if stripped == "---":
            end = index
            break
        if not stripped or stripped.startswith("#"):
            continue
        key, sep, value = stripped.partition(":")
        if not sep:
            raise SpecError(f"front matter line {index + 1}: expected key: value")
        front[key.strip().lower()] = value.strip()
    if end is None:
        raise SpecError("front matter: missing closing ---")
    return front, "\n".join(lines[end + 1 :]), end + 2


def _parse_attrs(raw: str) -> Dict[str, str]:
    text = raw.strip()
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1].strip()
    attrs: Dict[str, str] = {}
    for token in text.split():
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        key = key.strip().lower()
        value = value.strip().strip("\"'")
        if key:
            attrs[key] = value
    return attrs


def _split_line_attrs(raw_line: str) -> Tuple[str, Dict[str, str]]:
    line = raw_line.rstrip()
    if not line.endswith("}"):
        return line, {}
    open_index = line.rfind("{")
    if open_index <= 0:
        return line, {}
    return line[:open_index].rstrip(), _parse_attrs(line[open_index + 1 : -1])


def _parse_markdown_items(
    lines: List[str],
    width: float,
    styles: Dict[str, Dict[str, Any]],
    scene_zoom: float,
    line_factor: float,
    paragraph_gap: float,
    char_factor: float = 0.65,
    start_line: int = 1,
    collect: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    blank_lines = 0
    for offset, raw_line in enumerate(lines):
        lineno = start_line + offset
        stripped = raw_line.strip()
        if not stripped:
            blank_lines += 1
            continue
        content, attrs = _split_line_attrs(stripped)
        if not content:
            raise SpecError(f"line {lineno}: empty text after attributes")
        if items and blank_lines:
            previous = items[-1]
            previous["_extra_gap"] = (
                previous.get("_extra_gap", 0.0) + min(blank_lines, 2) * paragraph_gap
            )
        blank_lines = 0

        style_name = "body"
        marker = "body"
        text = content
        for prefix, name, marker_name in (
            ("### ", "h3", "###"),
            ("## ", "h2", "##"),
            ("# ", "title", "#"),
            ("- ", "bullet", "-"),
            ("* ", "bullet", "*"),
            ("> ", "caption", ">"),
        ):
            if text.startswith(prefix):
                style_name = name
                marker = marker_name
                text = text[len(prefix) :].strip()
                break
        if not text:
            raise SpecError(f"line {lineno}: empty text after a markup marker")

        style = styles[style_name]
        size_pt = style["size_pt"]
        color = style["color"]
        if "zoom" in attrs:
            zoom = _as_float(attrs["zoom"], f"line {lineno} zoom for {text!r}")
            size_pt = BASE_POINTSIZE * math.exp2(scene_zoom + zoom)
        elif "size" in attrs:
            size_pt = _as_float(attrs["size"], f"line {lineno} size for {text!r}")
        if size_pt <= 0:
            raise SpecError(f"line {lineno}: size must be > 0")
        if "color" in attrs:
            color = _normalize_color(
                attrs["color"], f"line {lineno} color for {text!r}"
            )
        wrap_px = (
            _as_float(attrs["width"], f"line {lineno} width for {text!r}")
            if "width" in attrs
            else width
        )
        if wrap_px <= 0:
            raise SpecError(f"line {lineno}: width must be > 0")

        wrapped_text = _wrap_text(text, size_pt, wrap_px, char_factor)
        item: Dict[str, Any] = {
            "text": wrapped_text,
            "size_pt": size_pt,
            "color": color,
            "wrap_px": wrap_px,
        }
        if "x" in attrs and "y" in attrs:
            x = _as_float(attrs["x"], f"line {lineno} x for {text!r}")
            y = _as_float(attrs["y"], f"line {lineno} y for {text!r}")
            align = attrs.get("align", "left").lower()
            if align == "center":
                item["center_x"] = x
            elif align == "right":
                item["right_x"] = x
            elif align == "left":
                item["x"] = x
            else:
                raise SpecError(f"line {lineno}: align must be left, center, or right")
            item["y"] = y
            item["_absolute"] = True
        else:
            if "x" in attrs:
                x = _as_float(attrs["x"], f"line {lineno} x for {text!r}")
                align = attrs.get("align", "left").lower()
                if align == "center":
                    item["center_x"] = x
                elif align == "right":
                    item["right_x"] = x
                elif align == "left":
                    item["x"] = x
                else:
                    raise SpecError(
                        f"line {lineno}: align must be left, center, or right"
                    )
            elif "align" in attrs:
                raise SpecError(f"line {lineno}: align requires x on the line")
            if "y" in attrs:
                item["y"] = _as_float(attrs["y"], f"line {lineno} y for {text!r}")
        if "advance" in attrs:
            item["advance_px"] = _as_float(
                attrs["advance"], f"line {lineno} advance for {text!r}"
            )
        if collect is not None:
            collect.append(
                {
                    "line": lineno,
                    "marker": marker,
                    "style": style_name,
                    "text": text,
                    "line_count": wrapped_text.count("\n") + 1,
                    "attrs": dict(attrs),
                    "size_pt": size_pt,
                    "color": color,
                    "wrap_px": wrap_px,
                    "absolute": bool(item.get("_absolute")),
                    "x": item.get("x", item.get("center_x", item.get("right_x"))),
                    "y": item.get("y"),
                    "advance_px": item.get("advance_px"),
                }
            )
        items.append(item)

    if not items:
        return items
    items[-1].pop("_extra_gap", None)
    for item in items:
        extra = item.pop("_extra_gap", 0.0)
        if extra:
            base = item.get("advance_px")
            if base is None:
                base = estimate_height(item["text"], item["size_pt"], line_factor)
            item["advance_px"] = _as_float(base, "advance") + extra
    return items


def _split_markdown_blocks(body: str, body_start_line: int) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    current_lines: List[str] = []
    current_attrs: Dict[str, str] = {}
    current_start = body_start_line
    separator_line: Optional[int] = None
    for offset, line in enumerate(body.splitlines()):
        lineno = body_start_line + offset
        stripped = line.strip()
        if stripped.startswith("==="):
            blocks.append(
                {
                    "kind": "header" if not blocks else "column",
                    "lines": current_lines,
                    "attrs": current_attrs,
                    "start_line": current_start,
                    "separator_line": separator_line,
                }
            )
            current_lines = []
            current_attrs = _parse_attrs(stripped[3:].strip())
            current_start = lineno + 1
            separator_line = lineno
        else:
            current_lines.append(line)
    blocks.append(
        {
            "kind": "header" if not blocks else "column",
            "lines": current_lines,
            "attrs": current_attrs,
            "start_line": current_start,
            "separator_line": separator_line,
        }
    )
    return blocks


def parse_markdown_outline(text: str) -> Dict[str, Any]:
    """Parse the Markdown board format into a spec plus inspectable metadata.

    Returns a dictionary with ``front_matter``, ``blocks`` (header/columns with
    source line numbers and parsed items), the expanded ``spec``, and the
    resolved settings. It does not generate PZS output; use
    ``build_markdown_outline`` for that.
    """
    front, body, body_start_line = _parse_front_matter(text)
    scene_zoom = _as_float(
        front.get("scene_zoom", front.get("zoom", 0.0)), "scene_zoom"
    )
    origin = _parse_scalar_pair(front.get("origin", "0,0"), "origin")
    canvas_w, canvas_h = _parse_canvas(front.get("canvas", "1280x720"))
    margin = _as_float(front.get("margin", 80.0), "margin")
    if margin < 0 or canvas_w <= 2 * margin or canvas_h <= 2 * margin:
        raise SpecError("canvas: margin leaves no drawing area")
    line_factor = _as_float(
        front.get("line_height_factor", DEFAULT_LINE_HEIGHT_FACTOR),
        "line_height_factor",
    )
    char_factor = _as_float(front.get("char_width_factor", 0.65), "char_width_factor")
    if line_factor <= 0 or char_factor <= 0:
        raise SpecError("line_height_factor and char_width_factor must be > 0")
    column_gap = _as_float(front.get("column_gap", 20.0), "column_gap")
    column_spacing = _as_float(front.get("column_spacing", 24.0), "column_spacing")
    stack_spacing = _as_float(front.get("stack_spacing", 12.0), "stack_spacing")
    paragraph_gap = _as_float(front.get("paragraph_gap", 8.0), "paragraph_gap")
    if min(column_gap, column_spacing, stack_spacing, paragraph_gap) < 0:
        raise SpecError("gaps and spacing must be >= 0")
    allow_overlap = _parse_bool(front.get("allow_overlap", "false"), "allow_overlap")
    home = _parse_home(front.get("home"))
    name = str(front.get("name") or "board.pzs").strip() or "board.pzs"
    if not name.lower().endswith(".pzs"):
        name += ".pzs"

    styles = {style_name: dict(style) for style_name, style in COMPACT_STYLES.items()}
    if "default_size" in front:
        styles["body"]["size_pt"] = _as_float(front["default_size"], "default_size")
    if "default_color" in front:
        styles["body"]["color"] = _normalize_color(
            front["default_color"], "default_color"
        )
    if styles["body"]["size_pt"] <= 0:
        raise SpecError("default_size must be > 0")

    blocks = _split_markdown_blocks(body, body_start_line)
    header_block = blocks[0]
    column_blocks = blocks[1:]
    full_width = canvas_w - 2 * margin

    header_analysis: List[Dict[str, Any]] = []
    header_items = _parse_markdown_items(
        header_block["lines"],
        full_width,
        styles,
        scene_zoom,
        line_factor,
        paragraph_gap,
        char_factor=char_factor,
        start_line=header_block["start_line"],
        collect=header_analysis,
    )
    header_flow: List[Dict[str, Any]] = []
    header_absolute: List[Dict[str, Any]] = []
    for item in header_items:
        if item.pop("_absolute", False):
            header_absolute.append(item)
        else:
            header_flow.append(item)
    header_height = _stack_height(header_flow, stack_spacing, line_factor)
    columns_y = margin + (header_height + column_spacing if header_flow else 0.0)

    analysis_blocks: List[Dict[str, Any]] = [
        {
            "kind": "header",
            "start_line": header_block["start_line"],
            "separator_line": header_block["separator_line"],
            "attrs": header_block["attrs"],
            "x": margin,
            "y": margin,
            "width": full_width,
            "spacing": stack_spacing,
            "items": header_analysis,
        }
    ]

    objects: List[Dict[str, Any]] = []
    if header_flow:
        objects.append(
            {
                "type": "column",
                "x": margin,
                "y": margin,
                "spacing_px": stack_spacing,
                "items": header_flow,
            }
        )
    objects.extend(header_absolute)

    count = len(column_blocks)
    if count:
        available = canvas_w - 2 * margin - column_gap * (count - 1)
        if available <= 0:
            raise SpecError("columns: do not fit the canvas")
        default_width = available / count
        widths = [
            _as_float(
                block["attrs"].get("width", default_width), f"column {index + 1} width"
            )
            for index, block in enumerate(column_blocks)
        ]
        if any(width <= 0 for width in widths):
            raise SpecError("column width must be > 0")
        x_cursor = margin
        for index, block in enumerate(column_blocks):
            attrs = block["attrs"]
            x = _as_float(attrs.get("x", x_cursor), f"column {index + 1} x")
            y = _as_float(attrs.get("y", columns_y), f"column {index + 1} y")
            spacing = _as_float(
                attrs.get("spacing", stack_spacing), f"column {index + 1} spacing"
            )
            gap_after = _as_float(
                attrs.get("gap", column_gap), f"column {index + 1} gap"
            )
            analysis_items: List[Dict[str, Any]] = []
            items = _parse_markdown_items(
                block["lines"],
                widths[index],
                styles,
                scene_zoom,
                line_factor,
                paragraph_gap,
                char_factor=char_factor,
                start_line=block["start_line"],
                collect=analysis_items,
            )
            flow: List[Dict[str, Any]] = []
            absolute: List[Dict[str, Any]] = []
            for item in items:
                if item.pop("_absolute", False):
                    absolute.append(item)
                else:
                    flow.append(item)
            if flow:
                objects.append(
                    {
                        "type": "column",
                        "x": x,
                        "y": y,
                        "spacing_px": spacing,
                        "items": flow,
                    }
                )
            objects.extend(absolute)
            analysis_blocks.append(
                {
                    "kind": "column",
                    "index": index + 1,
                    "start_line": block["start_line"],
                    "separator_line": block["separator_line"],
                    "attrs": attrs,
                    "x": x,
                    "y": y,
                    "width": widths[index],
                    "spacing": spacing,
                    "gap": gap_after,
                    "items": analysis_items,
                }
            )
            x_cursor = x + widths[index] + gap_after

    if not objects:
        raise SpecError("empty outline: no text content")

    spec = {
        "scene": {
            "zoom": scene_zoom,
            "origin": [origin[0], origin[1]],
            "home": home,
        },
        "canvas": {"width": canvas_w, "height": canvas_h, "margin": margin},
        "defaults": {
            "line_height_factor": line_factor,
            "char_width_factor": char_factor,
        },
        "allow_overlap": allow_overlap,
        "objects": objects,
    }
    return {
        "front_matter": front,
        "body_start_line": body_start_line,
        "blocks": analysis_blocks,
        "spec": spec,
        "name": name,
        "allow_overlap": allow_overlap,
        "styles": styles,
        "scene_zoom": scene_zoom,
        "origin": [origin[0], origin[1]],
        "home": home,
        "canvas": {"width": canvas_w, "height": canvas_h, "margin": margin},
        "settings": {
            "column_gap": column_gap,
            "column_spacing": column_spacing,
            "stack_spacing": stack_spacing,
            "paragraph_gap": paragraph_gap,
            "line_height_factor": line_factor,
            "char_width_factor": char_factor,
        },
    }


def build_markdown_outline(text: str) -> Tuple[str, List[str], Dict[str, Any]]:
    """Build a PZS scene from the Markdown board format.

    Returns ``(pzs_text, warnings, metadata)`` where metadata contains the
    suggested filename, the ``allow_overlap`` flag, the expanded spec, and the
    parsed document metadata.
    """
    document = parse_markdown_outline(text)
    content, warnings = build_pzs(document["spec"])
    return (
        content,
        warnings,
        {
            "name": document["name"],
            "allow_overlap": document["allow_overlap"],
            "spec": document["spec"],
            "document": document,
        },
    )


def parse_header(content: str) -> Tuple[Optional[List[float]], List[str]]:
    """Parse and validate the first PZS header line."""
    problems: List[str] = []
    lines = content.splitlines()
    if not lines:
        return None, ["empty file"]
    header = lines[0].split()
    if len(header) not in (3, 6):
        problems.append(f"header: expected 3 or 6 fields, got {len(header)}")
        return None, problems
    try:
        values = [float(v) for v in header]
    except ValueError:
        problems.append(f"header: non-numeric field in {header!r}")
        return None, problems
    return values, problems


def verify_pzs(content: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Parse *content* like ZooUI's loader and return (problems, object_summary)."""
    problems: List[str] = []
    summary: List[Dict[str, Any]] = []

    header, header_problems = parse_header(content)
    problems.extend(header_problems)

    lines = content.splitlines()
    if not lines:
        return problems, summary

    if not content.endswith("\n"):
        problems.append("file: missing trailing newline")
    if any(not line.strip() for line in lines):
        problems.append("file: blank line present; ZooUI's loader would abort")

    scene_zoom = header[0] if header else 0.0
    origin = (header[1], header[2]) if header else (0.0, 0.0)

    for lineno, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 5:
            problems.append(f"line {lineno}: expected 5 fields, got {len(fields)}")
            continue
        class_name, media_id, zoom_s, px_s, py_s = fields
        if class_name not in KNOWN_CLASSES:
            problems.append(f"line {lineno}: unknown class {class_name!r}")
            continue
        try:
            obj_zoom = float(zoom_s)
            px = float(px_s)
            py = float(py_s)
        except ValueError:
            problems.append(f"line {lineno}: non-numeric zoom/position")
            continue

        text = ""
        if class_name == "StringMediaObject":
            if not media_id.startswith("string:") or len(media_id) < 14:
                problems.append(f"line {lineno}: malformed StringMediaObject media_id")
            else:
                color = media_id[7:13]
                if not _HEX_RE.match(color.lower()):
                    problems.append(f"line {lineno}: invalid color {color!r}")
                text = unquote(media_id[14:])

        size_pt = BASE_POINTSIZE * math.exp2(scene_zoom + obj_zoom)
        screen_x, screen_y = pos_to_screen(px, py, scene_zoom, origin)
        summary.append(
            {
                "line": lineno,
                "class": class_name,
                "text": text,
                "zoom": obj_zoom,
                "size_pt": size_pt,
                "screen": (screen_x, screen_y),
                "width": estimate_width(text, size_pt, 0.65) if text else 0.0,
                "height": estimate_height(text, size_pt, 1.85) if text else 0.0,
            }
        )

    return problems, summary
