---
name: create-zooui-pzs-scene-files
description: Create ZooUI .pzs text-scene files from a JSON layout spec, with correct 3/6-field camera headers, URL-encoded StringMediaObject records, screen-to-world coordinates, and visibility checks.
version: 1.1.0
category: general
tags: [zooui, pzs, scene-authoring, coordinates, text-board]
status: published
confidence: 0.9
source: taught
owner: admin
created: "2026-11-28T17:01:32Z"
---

## When to Use

Use when the user asks you to create, generate, author, design, or fix a ZooUI
scene/board/spatial canvas saved as a `.pzs` file, especially a text-only board,
zoomable notes, or a mind-map-like layout that the user will open with ZooUI
(File → Open Scene). For reading, parsing, verifying, or summarizing an existing
`.pzs`, use `read-and-summarize-pzs-spatial-boards` instead.

## Procedure

1. Load the full skill and the canonical format reference:
   `manage_skills` with `action="view"` and `name="create-zooui-pzs-scene-files"`;
   then `manage_skills` with `action="view_ref"`,
   `name="create-zooui-pzs-scene-files"`, `path="reference/zooui-pzs-format.md"`.
2. Design on a 1280×720 black canvas. Use 56pt title, 28–32pt headings, 20–24pt
   body, 16–18pt captions. Use light text (`ffffff`, `d0d0d0`, `ffd166`,
   `9fd67a`). Keep lines under about 75 characters at 24pt; let the server-side
   wrapper handle longer paragraphs.
3. Create the board as a Library document with the server-side PZS spec mode:

   ```make_library_file
   {"name": "<slug>.pzs", "spec": {"scene": {"zoom": 0, "origin": [0, 0], "home": true}, "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088}, "objects": [{"type": "column", "x": 80, "y": 60, "spacing_px": 20, "items": [{"text": "Title", "size_pt": 56}, {"text": "Body text", "size_pt": 24, "color": "d0d0d0"}]}]}}
   ```

   `x`/`y` are screen pixels of the text top-left at `scene.zoom=0` and
   `origin=[0,0]`. The server generates the PZS text — world coordinates,
   wrapping, and URL encoding — so do not hand-encode the media IDs. Prefer
   `column` blocks for stacked text; if you use explicit `y` values, leave at
   least `2 * size_pt + 8` pixels between blocks and account for multi-line
   text. Overlapping boxes are rejected by default; if the tool reports an
   overlap, switch to a column or apply the suggested `x`/`y` fix.
4. Omit `folder` so the document lands in Unfiled without an approval card. Use
   a folder only if the user asks; creating outside Unfiled triggers a human
   approval.
5. Verify the document:
   `list_library_files`, then `read_library_file name="<slug>.pzs"`. Check that
   the header has 3 or 6 numeric fields and every object line has exactly five
   whitespace-separated fields.
6. Tell the user how to get the file: Library → select `<slug>.pzs` → **Export**
   → open the downloaded file with ZooUI → File → Open Scene. The exported file
   keeps the `.pzs` extension. If an older build produces `<slug>.pzs.txt`, use
   the multi-select/zip Export or rename it.
7. Do not claim to have written a filesystem path, run Python, or run
   `make_pzs.py`. The Odysseus agent has no shell/Python/filesystem tools on
   this branch.
8. For very large or non-ASCII boards, you may point the user at the optional
   local helper `scripts/make_pzs.py` to run on the host; the server-side spec
   mode is the primary path.

## Pitfalls

- This spec mode is **text-only**. It emits only `StringMediaObject`; do not use
  it for images, SVG, or PDF unless you deliberately extend the builder.
- The agent has **no shell/Python/filesystem tools** on this branch. Do not
  promise to run `make_pzs.py`, execute Python, or write a filesystem path.
- `make_library_file` creates a SQLite Library document, not a file on disk. The
  user must Export it from the Library to get a real `.pzs`.
- `make_library_file` always creates a new document. If you regenerate a board
  with the same name, delete the previous copy with
  `manage_documents action=delete`, or use a new filename.
- Spec mode requires a filename ending in `.pzs`. Provide either `content` or
  `spec`, never both.
- Single-document Export preserves an existing `.pzs` extension after the export
  fix. On an older build it may append `.txt`; use multi-select/zip Export or
  rename it.
- If you hand-edit a PZS, encode spaces as `%20`, newlines as `%0A`, and `%` as
  `%25`; `+` is a literal plus, not a space.
- The header is **camera state**, not viewport size. Three fields are
  `scene_zoom, origin_x, origin_y`; six fields add the home point
  `home_zoom, home_origin_x, home_origin_y`.
- The on-screen font size is `24 * 2**(scene_zoom + object_zoom)`. Object zoom
  alone is not the scale.
- ZooUI hides strings that are too wide or too tall for the viewport. At
  1280×720, keep the estimated width under 1280px and the font above ~10pt.
- Do not stack text with manual `y` increments smaller than `~2 * size_pt + 8`.
  Real line height is about 1.8× the point size, and multi-line text multiplies
  it. Use `column` blocks instead of hand-computed `y` values.
- The builder reports overlap warnings with concrete `x`/`y` adjustments. Fix
  those before finalizing; switch to a `column` block when possible. The tool
  rejects overlapping boards unless `spec.allow_overlap` is set to `true` for
  intentional layering.
- There is no z-index. Render order is by on-screen area (`smaller_on_top` by
  default), not by file order.
- The opening animation starts 5 zoom levels out and moves to the saved camera.
  Content outside the saved 1280×720 frame may require panning.
- Font metrics differ slightly by platform. The builder estimates them; confirm
  visually in ZooUI.
- The agent cannot run the structural parser. Verify with `read_library_file`
  and manual inspection; the user can run `data/personal_docs/pzs_parser.py`
  locally if needed.
- For very large boards or non-ASCII text, recommend the optional local helper
  `scripts/make_pzs.py` rather than hand-writing encoded records.

## Verification

- `make_library_file` returns `exit_code: 0` and a document id.
- `list_library_files` shows `<slug>.pzs`, and
  `read_library_file name="<slug>.pzs"` returns the generated text.
- The header has 3 or 6 numeric fields; every object line has exactly 5
  whitespace-separated fields.
- The tool output has no overlap warnings. If it does, apply the suggested
  `x`/`y` adjustment or switch to a `column` block, then regenerate.
- Each `StringMediaObject` media ID starts with `string:`, has six hex color
  digits, and URL-decodes to readable text.
- The user exports the document from the Library and opens it in ZooUI. Confirm
  the text is visible, not clipped, and not overlapping. If text is missing,
  check `size_pt`, the estimated width, and `scene.zoom`.
- The agent cannot run the parser. If deeper validation is needed, ask the user
  to run `python3 data/personal_docs/pzs_parser.py <file>.pzs --verify --strict`
  on the exported file.

## Reference

**Coordinate model**

A `.pzs` file stores world coordinates and a camera. The relationship is:

```
screen_x = origin_x + pos_x * 2**scene_zoom
screen_y = origin_y + pos_y * 2**scene_zoom
font_pt  = 24 * 2**(scene_zoom + object_zoom)
```

With `scene.zoom = 0` and `scene.origin = [0, 0]`, screen pixels and raw PZS
positions are identical. That is the recommended authoring mode. The builder
converts screen `x`/`y` into world `pos` values internally, so the camera can be
changed later without rewriting the layout.

When ZooUI itself saves a scene, it normalizes the header's camera to its
standard 1280×720 viewport. The viewport size itself is not stored. When the
scene is opened, ZooUI applies the saved camera and animates into it from 5
zoom levels out.

**Text-only PZS format**

```
<scene_zoom>\t<origin_x>\t<origin_y>[\t<home_zoom>\t<home_origin_x>\t<home_origin_y>]
StringMediaObject\tstring:RRGGBB:<URL-encoded text>\t<object_zoom>\t<pos_x>\t<pos_y>
```

- Fields are whitespace-separated; ZooUI writes tabs.
- No blank lines, no comments. A blank line or an extra/fewer field aborts the
  load.
- `RRGGBB` must be exactly six hex digits.
- The text may contain newlines after URL decoding; `%0A` becomes a rendered
  line break.
- `pos` is the top-left corner in world coordinates.

**Server-side spec mode**

The primary path is the `make_library_file` spec mode. The server imports the
same builder as the optional local CLI, so coordinates, wrapping, and encoding
are exact.

```make_library_file
{"name": "starter-board.pzs", "spec": {"scene": {"zoom": 0, "origin": [0, 0], "home": true}, "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088}, "objects": [{"type": "column", "x": 80, "y": 60, "spacing_px": 20, "items": [{"text": "Title", "size_pt": 56}, {"text": "Body", "size_pt": 24, "color": "d0d0d0"}]}]}}
```

Spec schema:

```json
{
  "scene": {"zoom": 0, "origin": [0, 0], "home": true},
  "canvas": {"width": 1280, "height": 720, "margin": 80},
  "defaults": {
    "color": "ffffff",
    "size_pt": 24,
    "wrap_px": 1088,
    "spacing_px": 20
  },
  "objects": [
    {
      "type": "column",
      "x": 80,
      "y": 60,
      "spacing_px": 20,
      "items": [
        {"text": "Title", "size_pt": 56},
        {"text": "Body text", "size_pt": 24, "color": "d0d0d0"},
        {"text": "First item", "size_pt": 18, "color": "bbbbbb"},
        {"text": "Second item", "size_pt": 18, "color": "bbbbbb"}
      ]
    }
  ]
}
```

- `x`, `y`: screen pixels of the text top-left at the saved camera.
- `pos`: optional `[world_x, world_y]` escape hatch; bypasses the screen→world
  conversion.
- `size_pt`: target on-screen font point size. The builder computes object zoom.
- `color`: `RGB` or `RRGGBB`, with or without `#`.
- `wrap_px`: optional per-object wrap width in screen pixels. Defaults to
  `canvas.width - 2*margin`; use `false` to disable wrapping.
- `center_x` / `right_x`: optional alignment anchors; they use estimated font
  metrics. Use left-aligned `x` when exact placement matters.
- `column`: layout-only. Items stack vertically with `spacing_px`; each item may
  override `x`, `y`, `size_pt`, `color`, `wrap_px`, or `advance_px`.
- `allow_overlap`: default `false`. Overlapping text boxes are rejected; set it
  to `true` only for intentional layered text.

**Optional local helper (host-only)**

The agent cannot run this on the current branch. The user can run it from the
repo when they want a real file directly or need to debug a spec:

```bash
python3 data/skills/general/create-zooui-pzs-scene-files/scripts/make_pzs.py \
  spec.json out.pzs --strict --force
python3 data/skills/general/create-zooui-pzs-scene-files/scripts/make_pzs.py \
  spec.json out.pzs --check
```

The CLI and the server import the same builder (`src/pzs_builder.py`), so the
output is identical.

**Worked example**

Spec:

```json
{
  "scene": {"zoom": 0, "origin": [0, 0], "home": true},
  "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088},
  "objects": [
    {
      "type": "column",
      "x": 80,
      "y": 60,
      "spacing_px": 20,
      "items": [
        {"text": "ZooUI Text Board", "size_pt": 56},
        {"text": "A generated text-only scene", "size_pt": 24, "color": "9fd67a"}
      ]
    }
  ]
}
```

Create the Library document:

```make_library_file
{"name": "starter-board.pzs", "spec": {"scene": {"zoom": 0, "origin": [0, 0], "home": true}, "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088}, "objects": [{"type": "column", "x": 80, "y": 60, "spacing_px": 20, "items": [{"text": "ZooUI Text Board", "size_pt": 56}, {"text": "A generated text-only scene", "size_pt": 24, "color": "9fd67a"}]}]}}
```

The stored document content starts with:

```
0	0	0	0	0	0
StringMediaObject	string:ffffff:ZooUI%20Text%20Board	1.22239242134	80	60
StringMediaObject	string:9fd67a:A%20generated%20text-only%20scene	0	80	189.2
```

`1.22239242134 = log2(56/24)`, so the first string renders at 56pt on screen.
The column places the subtitle at `189.2`, computed from the title's line height
plus `spacing_px`, so the two cannot overlap.

Verify with `read_library_file name="starter-board.pzs"`, then Export it from
the Library and open the downloaded file in ZooUI.

**Full reference**

Read `reference/zooui-pzs-format.md` for the complete format, media-ID rules,
coordinate derivation, visibility thresholds, verified test corpus, and source
references.

**See also**

- `read-and-summarize-pzs-spatial-boards` — parse, verify, and summarize existing
  `.pzs` boards.
- `src/pzs_builder.py` — shared builder used by `make_library_file` spec mode and
  the optional local CLI.
- `data/personal_docs/pzs_parser.py` — the reviewed structural parser and
  clustering helper for local use.
