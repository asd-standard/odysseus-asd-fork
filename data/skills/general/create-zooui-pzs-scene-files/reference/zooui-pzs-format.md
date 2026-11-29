# ZooUI PZS Format and Coordinate Reference

Verified against the ZooUI source on 2026-11-28. This is the shared reference
for the `create-zooui-pzs-scene-files` and
`read-and-summarize-pzs-spatial-boards` skills.

> For new boards, prefer the Markdown `.board.md` workflow described in
> `SKILL.md` and the local `data/personal_docs/pzs_from_outline.py` script. This
> reference documents the generated PZS format and the advanced `objects` spec
> form for debugging and precise layouts.

A `.pzs` file is **plain UTF-8 text**, not JSON, XML, or Markdown. ZooUI writes
tab-separated fields; its loader uses `str.split()` and therefore accepts any
whitespace. The format is line-oriented and strict: blank lines, missing
fields, or extra fields make `Scene.load_scene` abort with an exception.

## 1. File structure

### Header (line 1)

```
<scene_zoom> <origin_x> <origin_y>
```

or, when a home point is saved:

```
<scene_zoom> <origin_x> <origin_y> <home_zoom> <home_origin_x> <home_origin_y>
```

| Field | Meaning |
|---|---|
| `scene_zoom` | Scene camera zoom level (float; log2 scale). |
| `origin_x`, `origin_y` | Screen pixel where scene/world `(0, 0)` is drawn. |
| `home_zoom` | Zoom level restored by the Home key. |
| `home_origin_x`, `home_origin_y` | Origin restored by the Home key. |

There is **no viewport-size field**. Saving temporarily switches the viewport to
ZooUI's standard `1280 x 720` size before writing the header, so the camera
values are normalized to that viewport. The viewport dimensions themselves are
never stored.

`load_scene` reads `parts[0..2]` and reads the optional home point when the line
has at least 6 fields. `import_scene` validates that the header has exactly 3 or
6 fields.

### Object records (one per line)

```
<ClassName> <media_id> <object_zoom> <pos_x> <pos_y>
```

Exactly five whitespace-separated fields:

| Field | Meaning |
|---|---|
| `ClassName` | One of the classes in §2. Unknown classes are silently ignored by the loader. |
| `media_id` | URL-encoded media identifier. The loader applies `urllib.parse.unquote` to the whole field before use. |
| `object_zoom` | Media object's own zoom level (float; log2 scale). |
| `pos_x`, `pos_y` | Object position in **scene/world coordinates**, not screen pixels. |

The position is the object's **top-left** corner in world space. It is not a
center.

### Whitespace and failure behaviour

- ZooUI's `save()` writes tabs. Its loader uses `line.split()`, so spaces are
  also accepted when hand-editing.
- A blank line inside the file, a line with fewer than five fields, or a line
  with more than five fields raises `ValueError` and aborts the whole load.
- A trailing newline at EOF is fine.
- Unknown class names are ignored (the loader returns `None` for that line).
- There are no comments. Do not add `#` comment lines.

## 2. Media ID formats

The field is URL-encoded as a whole. On save ZooUI does approximately:

```python
urllib.parse.quote(media_id).replace("%3A", ":")
```

so:

| Character | Encoded as |
|---|---|
| space | `%20` |
| newline | `%0A` |
| `%` | `%25` |
| `#` | `%23` |
| `:` | `%3A`, then converted back to `:` |

`+` is **not** decoded as a space; `urllib.parse.unquote` leaves it as a
literal plus. Use `%20`.

### `StringMediaObject`

```
string:RRGGBB:<text>
```

- `RRGGBB` must be exactly six hex digits. ZooUI slices a fixed six-character
  color field (`media_id[7:13]`), so three-digit shorthand is not supported in
  the file.
- The color slice is `media_id[7:13]`; the text starts at `media_id[14:]`.
- Text may contain newlines after URL decoding. ZooUI splits it on `\n` into
  rendered lines.
- The text is rendered with the font family `Sans Serif`, normal weight, not
  italic.

### `TiledMediaObject`

```
<absolute image path>
```

Supported formats include JPEG, PNG, TIFF, GIF, PPM and PDF (a PDF is converted
to a PPM first). ZooUI also has dynamic providers such as `dynamic:fern`, which
generate procedural tiles without an external file.

Relative paths resolve from ZooUI's process working directory, so use absolute
paths for portability.

### `SVGMediaObject`

```
<absolute .svg path>
```

or, for SVGs that were modified/embedded inside ZooUI:

```
embedded:<URL-encoded SVG source>
```

On load, `embedded:` content is stored in the SVG cache and a normal
`SVGMediaObject` is created from the cache hash. A bare `svg_...` cache hash is
not portable: the loader can resolve it only while the cache entry still exists.
Normal file paths are the safe choice for authored boards.

### Built-in SVG shapes

ZooUI ships single-element SVG templates in `zooui/data/SVG/`:
`square.svg`, `circle.svg`, `up_triangle.svg`, `down_triangle.svg`, the
`*_arrow.svg` set, and the `*_stick.svg` set. The SVG picker applies the chosen
colour and thickness and creates one `SVGMediaObject` per template.

The `.board.md` `@shapes` block mirrors those templates without embedding a
composite diagram. Each shape line is emitted as its own
`SVGMediaObject` with an `embedded:` single-element SVG:

```text
@shapes x=45 y=650 width=1190 height=260
rect x=0 y=0 w=220 h=80 color=#38bdf8 thickness=4
arrow right x=240 y=40 length=140 color=#38bdf8 thickness=4
label x=400 y=40 "Synthesis" size=20 color=#fb923c anchor=middle
@end
```

The resulting PZS contains two `SVGMediaObject` records and one
`StringMediaObject` label, not a composite SVG. The keep-single-element rule is
important: `svgsquareutils`, `svgcircleutils`, `svgtriangleutils`,
`svgarrowutils`, and `svgstickutils` recognize those shapes, and ZooUI’s
Modify SVG dialog can edit each one independently.

### `PdfMediaObject`

```
<absolute .pdf path>:page:<N>
```

`N` is zero-based. ZooUI parses it with `rsplit(":page:", 1)`, so the path may
contain other colons.

### `WidgetMediaObject`

```
widget:<widget type>:...
```

Interactive widgets (for example a terminal). They are created from the media ID
and are not useful for generated text boards.

## 3. Coordinate model

### Screen projection

For a media object at world position `(px, py)`, scene camera `(origin, zc)`,
and object zoom `zo`:

```
screen_x = origin_x + px * 2**zc
screen_y = origin_y + py * 2**zc
scale    = 2**(zc + zo)
```

The scene's `origin` is the screen coordinate of world `(0, 0)`. It can be
negative or far outside the viewport; it is not necessarily `(0, 0)`.

Inverse conversion, used by mouse handling:

```
px = (screen_x - origin_x) * 2**(-zc)
py = (screen_y - origin_y) * 2**(-zc)
```

### Object on-screen size

| Type | On-screen size |
|---|---|
| `StringMediaObject` | Font point size `24 * 2**(zc + zo)`. Width comes from `QFontMetrics`; height is `fontmetrics.height() * number_of_lines`. |
| `TiledMediaObject` | Larger dimension approximately `256 * 2**(zc + zo)` (tile size is 256 by default), aspect ratio preserved. Tiles at `maxtilelevel` are native resolution. |
| `SVGMediaObject` | Intrinsic SVG width/height multiplied by `2**(zc + zo)`. |
| `PdfMediaObject` | Per-page raster is tiled like a `TiledMediaObject`; page dimensions vary. |
| `WidgetMediaObject` | Native Qt widget size. |

String width detail in `StringMediaObject.onscreen_size`:

- Single line: `horizontalAdvance(text + "-")` (one extra dash).
- Multiple lines: `horizontalAdvance(longest_line + "-------")` (seven extra
  dashes), and height is `fontmetrics.height() * line_count`.

At 24 pt (combined scale 1), the reference machine measured a single "Hello" as
`88 x 43` pixels. At 48 pt (combined scale 2) the same string measured
`176 x 87`, confirming that both dimensions scale by `2`.

### Visibility thresholds

`Scene.render` calls `is_size_visible` before drawing. The relevant limits:

| Type | Hidden when |
|---|---|
| Any | Render mode is `Invisible` (object is behind a full-screen opaque object). |
| `StringMediaObject` | `min(w, h) <= min(viewport_w, viewport_h) / 48` or `max(w, h) >= max(viewport_w, viewport_h)`. |
| `TiledMediaObject` | `min(onscreen_size) <= 1`. |
| `SVGMediaObject` | `min(w, h) <= min(viewport_w, viewport_h) / 55` or `max(w, h) >= max(viewport_w, viewport_h) / 0.5`. |

For a 1280 x 720 viewport, strings are hidden below about 15 px of height
(roughly 9 pt) and at 1280 px of width. Keep text lines short: at 24 pt, about
75 characters is a safe maximum. These checks use the **actual runtime
viewport**, not the saved 1280 x 720 canvas, so a larger window shows more.

### Render order

There is no z-index field. `Scene.__sort_objects()` sorts by `onscreen_area`:

- Default `smaller_on_top`: ascending area; rendering iterates in reverse, so
  smaller objects are painted last (on top).
- `larger_on_top`: descending area; larger objects are painted last.

File order does not affect paint order. It only affects the order in which
objects are listed when the scene is saved again (save sorts by area first).

## 4. Load and save behaviour

### Save

`Scene.save(filename)`:

1. Temporarily sets `viewport_size` to the standard `1280 x 720`. This recenters
   and rescales the camera, so the header is normalized to that viewport.
2. Writes the header: `scene_zoom`, `origin_x`, `origin_y`, and optionally home
   zoom/origin.
3. Sorts objects by on-screen area and writes one line per object.
4. Restores the actual viewport size.

`media_id` is URL-encoded as described in §2. Modified SVGs are written as
`embedded:`; unmodified SVGs keep their file path (bare ephemeral cache hashes
are skipped).

### Load

`Scene.load_scene(filename)`:

1. Creates an empty `Scene`.
2. Reads the header and sets `scene.zoomlevel`, `scene.origin`, and
   `scene.home_point` when present.
3. Parses each object line and adds the object.

When the scene is attached to a `QZUI` and the widget is visible, the UI resets
the camera to the saved zoom/origin, starts 5 zoom levels out, and animates back
in. The saved camera is therefore the final framing the user sees.

If the scene is imported into an existing scene (`Scene.import_scene`), the saved
header is discarded. Objects are moved to the current viewport centre, their
relative arrangement is preserved, and the group is scaled to fit the middle 50%
of the viewport. Zoom levels are adjusted by the same scale factor.

## 5. Authoring recipes

### Compact outline mode (preferred for text boards)

The `make_library_file` spec mode accepts a compact outline:

```json
{"header": "# Title\nSubtitle\n\nBody...", "columns": ["## Column 1\n- item", "## Column 2\n- item"]}
```

Markup: `#` title, `##` heading, `###` subheading, `-`/`*` bullet, `>` caption,
plain line body. The server computes column widths, positions, wrapping, and
spacing. Use the object recipes below only for pixel-precise layouts.

### Simplest: screen coordinates equal world coordinates

Write a 3-field header:

```
0\t0\t0
```

Then every object's `pos_x, pos_y` is exactly the screen pixel of its top-left
corner at the initial 1280 x 720 view. Object zoom `0` means:

- text at 24 pt,
- SVG at intrinsic size,
- tiled image at roughly 256 px on its larger side.

This is the default produced by the PZS spec builder (`src/pzs_builder.py`) and
the local `make_pzs.py` CLI.

### Font size from a target point size

```
object_zoom = log2(target_pt / 24) - scene_zoom
```

Examples with `scene_zoom = 0`:

| Target | Object zoom |
|---|---|
| 12 pt | -1.0 |
| 24 pt | 0.0 |
| 32 pt | 0.415 |
| 48 pt | 1.0 |
| 56 pt | 1.222 |

### Image size from a target pixel size

For a tiled image whose larger dimension should be `T` pixels:

```
object_zoom = log2(T / 256) - scene_zoom
```

Use the image's own dimensions when you want native size:

```
object_zoom = log2(max(width, height) / 256) - scene_zoom
```

Tile-level rounding means the displayed size is close to, not always exactly,
the target.

### SVG size from a target pixel size

```
object_zoom = log2(T / max(intrinsic_width, intrinsic_height)) - scene_zoom
```

### Camera and home point

- Set `origin` to the screen position where you want world `(0, 0)` to appear.
- With `scene_zoom = 0` and `origin = (0, 0)`, world and screen coincide.
- Lower `scene_zoom` (for example `-1`) zooms out; positions in world units
  become larger for the same screen layout.
- A 6-field header stores a home camera. Set it equal to the initial camera if
  you want the Home key to return to the starting view.

### Keeping text visible

- Keep the font at 10 pt or larger on screen.
- Keep the estimated width below the viewport width. At 24 pt that is roughly
  75 characters; the viewer also adds up to seven dashes when measuring.
- Split long paragraphs with `\n` or let the builder wrap them.
- Real line height is about 1.8× the point size; multi-line text multiplies it.
- Stack text with `column` blocks, or leave at least `2 * size_pt + 8` vertical
  pixels between blocks. Do not use small manual `y` increments.
- The builder reports overlap warnings with concrete `x`/`y` adjustments.
  Switch to a `column` block or apply the fix before finalizing.
- Remember that the string is hidden, not clipped, when it exceeds the limits.

## 6. Parsing and clustering

For reading existing boards:

1. Read line 1 as the header (3 or 6 numeric fields).
2. For every later non-blank line, split on whitespace and require exactly five
   fields.
3. URL-decode the whole `media_id` field before dispatching on class.
4. `StringMediaObject`: after decoding, `media_id[7:13]` is the color and
   `media_id[14:]` is the text.
5. `PdfMediaObject`: split with `rsplit(":page:", 1)`; the page is zero-based.
6. `SVGMediaObject`: `embedded:` means decoded SVG source; otherwise it is a file
   path.
7. `TiledMediaObject`: decode the path.

### Facts vs heuristics

These are **facts**:

- the record structure, field meanings, encoding, and coordinate transform;
- render order by on-screen area;
- visibility thresholds.

These are **heuristics**, not format rules:

- "notes near a PDF are related to it";
- a fixed distance threshold such as 25,000 scene units;
- "notes sit to the right of their PDF";
- interpreting a circle SVG's stroke color as a status color.

For clustering, Euclidean distance between `(pos_x, pos_y)` points is a
reasonable first approximation. It ignores object size, object zoom, and scene
zoom. Attach each note to its single nearest PDF anchor within the chosen
threshold; the threshold is board-specific and should be tuned or stated
explicitly.

## 7. Verified test corpus

Counts obtained with the reviewed `pzs_parser.py` (`--verify`):

| File | Header fields | Objects | Types |
|---|---|---|---|
| `08-08-26-Saul-Ref-Art.pzs` | 6 | 187 | 149 String, 17 PDF, 15 SVG, 6 Tiled |
| `17-08-26-Saul_Refs-Art.pzs` | 6 | 196 | 158 String, 15 PDF, 18 SVG, 5 Tiled |
| `OrientarsiNeiConflitti.pzs` | 3 | 536 | 534 String, 2 SVG |
| `App-Giuly.pzs` | 3 | 7 | 4 String, 3 Tiled |
| `unabomber.pzs` | 3 | 47 | 46 String, 1 SVG |
| `Ecf4Clim.pzs` | 3 | 74 | 61 String, 5 SVG, 8 Tiled |
| `Iniziative-Formazione` backup | 6 | 11 | 11 String |

All of these pass `pzs_parser.py --verify --strict` with zero warnings and zero
errors. The Saul board contains both 6-field headers and `embedded:` SVGs, so it
is the primary regression fixture.

## 8. Corrections to earlier notes

The following claims appeared in earlier ZooUI/PZS skills and are wrong or
imprecise:

| Earlier claim | Correct statement |
|---|---|
| The header includes "viewport size". | The header is the scene camera: zoom + origin, optionally home zoom/origin. No viewport size is stored. |
| The extra 3 header fields are the viewport. | They are the home point. |
| On-screen scale is `2 ** object_zoom`. | It is `2 ** (scene_zoom + object_zoom)`. |
| `.pzs` files are saved as Markdown. | They are plain text with whitespace-separated records. |
| SVG payloads are always `embedded:`. | Only modified/embedded SVGs use `embedded:`; otherwise the payload is a file path. |
| Zoom is always clamped to -10..12. | That is the default `ZoomManager` range; it is configurable. |
| Only TAB separators are valid. | ZooUI writes tabs, but its loader splits on any whitespace. |
| File paths in media IDs are never encoded. | The whole media ID is URL-encoded on save, including paths. |
| The header can be ignored for all purposes. | It is irrelevant for relative clustering, but essential for rendering or authoring. |
| The Saul board has exactly 12 articles. | It has 17 `PdfMediaObject` anchors; note counts and clustering vary with the threshold and mode. |

## 9. Source references

ZooUI source tree:

- `zooui/objects/scene/scene.py`
  - `Scene.save` (lines 216-287)
  - `_get_processed_media_id` (288-350)
  - `_write_mediaobject_line` (352-381)
  - `_create_mediaobject_from_line` (545-631)
  - `Scene.import_scene` (700-795)
  - `__sort_objects` (964-985)
  - `origin`, `home_point`, `viewport_size` properties (1416-1568)
  - `load_scene` (1647-1697)
- `zooui/objects/mediaobjects/mediaobject.py`
  - `MediaObject.scale` (377-389)
  - `MediaObject.topleft` (391-412)
  - `MediaObject.bottomright` / `onscreen_area` (430-463)
- `zooui/objects/mediaobjects/stringmediaobject.py`
  - `base_pointsize` (160)
  - `is_size_visible` (507-524)
  - `onscreen_size` (590-641)
- `zooui/objects/mediaobjects/tiledmediaobject.py`
  - `default_size` (212)
  - `onscreen_size` (836-883)
- `zooui/objects/mediaobjects/svgmediaobject.py`
  - `is_size_visible` (183-204)
  - `onscreen_size` (206-238)
- `zooui/objects/objectsutils/zoom/zoommanager.py`
  - default zoom range (31-48)
- `zooui/objects/scene/qzui.py`
  - mouse-to-world conversion (1070-1086)
  - scene setter / load animation (1298-1345)
  - home point (224-253)
