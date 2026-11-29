---
name: create-zooui-pzs-scene-files
description: Create ZooUI .pzs text-scene files from a JSON layout spec, with correct 3/6-field camera headers, URL-encoded StringMediaObject records, screen-to-world coordinates, and visibility checks.
version: 1.2.0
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

1. Load the full skill with `manage_skills action="view"`. Load
   `reference/zooui-pzs-format.md` only for the advanced object form, custom
   coordinates, or debugging — not for a normal text board.
2. Design the content, not the coordinates. Prefer one to three columns. The
   server stacks, wraps, and positions everything; do not compute `x`/`y`.
3. Create the Library document with the compact outline mode:

   ```make_library_file
   {"name": "<slug>.pzs", "spec": {"header": "# Title\nSubtitle\n\nIntro paragraph...", "columns": ["## Column 1\n- item\n- item", "## Column 2\n- item\n- item", "## Column 3\n- item\n- item"], "column_gap": 20}}
   ```

   `header` is full-width at the top; `columns` are side-by-side with equal
   widths. Use `outline` instead of `header`/`columns` for a single column.
   Markup: `#` title, `##` heading, `###` subheading, `-`/`*` bullet, `>`
   caption, plain line body. Optional `column_widths`, `styles`, and
   `allow_overlap`.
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
8. Use the advanced `objects` form only when the user needs pixel-precise
   placement; it is token-heavy. See the reference for that form.

## Pitfalls

- Prefer the compact `header`/`columns` outline. It is far cheaper in tokens
  than the full object graph and lets the server handle stacking and wrapping.
- Do not load the 15 KB format reference for a normal text board. Load it only
  for the advanced `objects` form, custom coordinates, or debugging.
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

**Compact outline mode (preferred)**

```make_library_file
{"name": "starter-board.pzs", "spec": {"header": "# Title\nSubtitle\n\nIntro paragraph...", "columns": ["## Column 1\n- item\n- item", "## Column 2\n- item\n- item"], "column_gap": 20}}
```

- `header`: full-width markdown-ish block at the top.
- `columns`: array of markdown-ish strings, placed side-by-side with equal widths.
- `outline`: single-column shortcut; use instead of `header`/`columns`.
- Markup: `#` title, `##` heading, `###` subheading, `-`/`*` bullet, `>` caption,
  plain line body. Blank lines add a small paragraph gap.
- Optional: `column_gap` (default 20), `column_widths` (one width per column),
  `styles` (override `title`/`h2`/`h3`/`bullet`/`caption`/`body` size/color), and
  `allow_overlap` (default false).
- `scene`/`canvas`/`defaults` are optional; the defaults are a 1280×720 canvas
  with an 80px margin. The server wraps each line to its column width and
  stacks items with safe spacing.
- Overlapping text boxes are rejected unless `allow_overlap` is true.

**Advanced object mode**

Use `objects` only for pixel-precise layouts. It uses `scene`, `canvas`,
`defaults`, and `objects` with `text`/`column` items (`x`, `y`, `pos`,
`size_pt`, `color`, `wrap_px`, `center_x`/`right_x`, `allow_overlap`). See
`reference/zooui-pzs-format.md`. It is token-heavy; do not use it for a normal
board.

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
output is identical. The bundled `scripts/demo_outline_spec.json` is a compact
header + columns example.

**Worked example**

Spec:

```json
{"name": "starter-board.pzs", "spec": {"outline": "# ZooUI Text Board\nA generated text-only scene"}}
```

Create the Library document:

```make_library_file
{"name": "starter-board.pzs", "spec": {"outline": "# ZooUI Text Board\nA generated text-only scene"}}
```

The stored document content starts with:

```
0	0	0	0	0	0
StringMediaObject	string:ffffff:ZooUI%20Text%20Board	1.22239242134	80	80
StringMediaObject	string:d0d0d0:A%20generated%20text-only%20scene	0	80	201.2
```

`1.22239242134 = log2(56/24)`, so the first string renders at 56pt on screen.
The `outline` form is a single full-width column: the title starts at the
default margin (`80`) and the body is placed at `201.2`, computed from the
title's line height plus stack spacing.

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
