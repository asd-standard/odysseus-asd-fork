---
name: create-zooui-pzs-scene-files
description: Create ZooUI .pzs text-scene files from a compact JSON outline in a chat pzs-outline download fence (or the Library fallback), with correct 3/6-field camera headers, URL-encoded StringMediaObject records, screen-to-world coordinates, and visibility checks.
version: 1.3.0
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

1. This procedure is self-contained. Do **not** call `manage_skills view` for a
   normal board, and do not load the 15 KB reference unless the user needs the
   advanced `objects` form or debugging.
2. Design the content, not the coordinates. Prefer one to three columns. The
   chat download button and server builder handle wrapping and positioning;
   do not compute `x`/`y`.
3. End your response with a `pzs-outline` fence containing the compact JSON
   spec:

   ````markdown
   ```pzs-outline
   {"name": "<slug>.pzs", "spec": {"header": "# Title\nSubtitle\n\nIntro paragraph...", "columns": ["## Column 1\n- item\n- item", "## Column 2\n- item\n- item", "## Column 3\n- item\n- item"], "column_gap": 20}}
   ```
   ````

   The chat renders a **Download .pzs** button. `header` is full-width at the
   top; `columns` are side-by-side with equal widths. Use `outline` instead of
   `header`/`columns` for a single column. Markup: `#` title, `##` heading,
   `###` subheading, `-`/`*` bullet, `>` caption, plain line body. Optional
   `column_widths`, `styles`, and `allow_overlap`.
4. Do **not** call a tool for the normal path. The fence is not
   `make_library_file`; it does not create a Library document.
5. If the Download button reports an overlap or validation error, fix the spec
   (prefer columns) and send a corrected fence.
6. Tell the user: click **Download .pzs**, then open the file in ZooUI →
   File → Open Scene. There is no Library or export step.
7. Only if the user explicitly asks to store the board in the Library, use
   `make_library_file` with the same `spec` and then Library → Export. That is
   the fallback path.
8. Use the advanced `objects` form only for pixel-precise layouts; it is
   token-heavy. See the reference for that form.

## Pitfalls

- Prefer the `pzs-outline` fence. It is one response with no tool round, no
  readback, and no Library/export step.
- The fence content is the compact JSON spec (`name` + `spec`), not the full
  PZS, a Python script, or a tool call.
- Do not call `manage_skills view` or load the 15 KB reference for a normal
  board. Load the reference only for advanced `objects`, custom coordinates, or
  debugging.
- Do not verify by calling `read_library_file` or `make_library_file`; the
  Download button/endpoint validates. Only read back if the user chose the
  Library fallback.
- This spec mode is **text-only**. It emits only `StringMediaObject`; do not use
  it for images, SVG, or PDF unless you deliberately extend the builder.
- The agent has **no shell/Python/filesystem tools** on this branch. Do not
  promise to run `make_pzs.py`, execute Python, or write a filesystem path.
- **Library fallback only** (when the user asks to store the board):
  `make_library_file` creates a SQLite Library document, not a file on disk;
  the user must Export it. It always creates a new document, so delete a
  previous copy with `manage_documents action=delete` or use a new filename.
- Library fallback spec mode requires a filename ending in `.pzs`. Provide
  either `content` or `spec`, never both.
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
  those before finalizing; switch to a `column` block when possible. The
  builder/endpoint rejects overlapping boards unless `spec.allow_overlap` is
  set to `true` for intentional layering.
- There is no z-index. Render order is by on-screen area (`smaller_on_top` by
  default), not by file order.
- The opening animation starts 5 zoom levels out and moves to the saved camera.
  Content outside the saved 1280×720 frame may require panning.
- Font metrics differ slightly by platform. The builder estimates them; confirm
  visually in ZooUI.
- **Library fallback only:** the agent cannot run the structural parser; the
  user can run `data/personal_docs/pzs_parser.py` locally. For the fence path,
  the endpoint validates the file.
- For very large boards or non-ASCII text, recommend the optional local helper
  `scripts/make_pzs.py` rather than hand-writing encoded records.

## Verification

- The response ends with a `pzs-outline` fence containing valid JSON with
  `name` and `spec`.
- The user clicks **Download .pzs** and gets `<name>.pzs` without an error
  toast. If the button reports an overlap or validation error, fix the spec
  (prefer columns) and resend the fence.
- Open the downloaded file in ZooUI. Confirm the text is visible, not clipped,
  and not overlapping. If text is missing, check `size_pt`, the estimated
  width, and `scene.zoom`.
- The builder validates the 3/6-field header and five-field object structure;
  you do not need to read the file back.
- **Library fallback only:** `make_library_file` returns `exit_code: 0` and a
  document id; `list_library_files` / `read_library_file` show the document;
  the user Exports it from the Library.
- The agent cannot run the parser. If deeper validation is needed, ask the user
  to run `python3 data/personal_docs/pzs_parser.py <file>.pzs --verify --strict`
  on the exported file.

## Reference

**Chat download fence (preferred)**

End the response with:

````markdown
```pzs-outline
{"name": "starter-board.pzs", "spec": {"header": "# Title\nSubtitle\n\nIntro paragraph...", "columns": ["## Column 1\n- item\n- item", "## Column 2\n- item\n- item"], "column_gap": 20}}
```
````

The chat renders a **Download .pzs** button. It posts the JSON to
`/api/pzs/build`, which uses the same builder, and the browser downloads the
file. No Library document and no Export step.

**Compact outline spec**

The `spec` inside the fence (and the Library fallback) supports:

- `header`: full-width markdown-ish block at the top.
- `columns`: array of markdown-ish strings, placed side-by-side with equal widths.
- `outline`: single-column shortcut; use instead of `header`/`columns`.
- Markup: `#` title, `##` heading, `###` subheading, `-`/`*` bullet, `>` caption,
  plain line body. Blank lines add a small paragraph gap.
- Optional: `column_gap` (default 20), `column_widths` (one width per column),
  `styles` (override `title`/`h2`/`h3`/`bullet`/`caption`/`body` size/color), and
  `allow_overlap` (default false).
- `scene`/`canvas`/`defaults` are optional; the defaults are a 1280×720 canvas
  with an 80px margin. The builder wraps each line to its column width and
  stacks items with safe spacing.
- Overlapping text boxes are rejected unless `allow_overlap` is true.

**Library fallback**

Only when the user explicitly wants the board in the Library, call
`make_library_file` with the same spec, then have the user Export it:

```make_library_file
{"name": "starter-board.pzs", "spec": {"header": "# Title\nSubtitle", "columns": ["## Column 1\n- item", "## Column 2\n- item"]}}
```

Library → select the document → **Export** → open the file in ZooUI. The
single-document Export preserves the `.pzs` extension.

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

Emit:

````markdown
```pzs-outline
{"name": "starter-board.pzs", "spec": {"outline": "# ZooUI Text Board\nA generated text-only scene"}}
```
````

Click **Download .pzs**. The downloaded file starts with:

```
0	0	0	0	0	0
StringMediaObject	string:ffffff:ZooUI%20Text%20Board	1.22239242134	80	80
StringMediaObject	string:d0d0d0:A%20generated%20text-only%20scene	0	80	201.2
```

`1.22239242134 = log2(56/24)`, so the first string renders at 56pt on screen.
The `outline` form is a single full-width column: the title starts at the
default margin (`80`) and the body is placed at `201.2`, computed from the
title's line height plus stack spacing.

Open the downloaded file in ZooUI. There is no Library or Export step.

**Full reference**

Read `reference/zooui-pzs-format.md` for the complete format, media-ID rules,
coordinate derivation, visibility thresholds, verified test corpus, and source
references.

**See also**

- `read-and-summarize-pzs-spatial-boards` — parse, verify, and summarize existing
  `.pzs` boards.
- `POST /api/pzs/build` — server builder behind the chat **Download .pzs** button.
- `src/pzs_builder.py` — shared builder used by the fence endpoint,
  `make_library_file` fallback, and the optional local CLI.
- `data/personal_docs/pzs_parser.py` — the reviewed structural parser and
  clustering helper for local use.
