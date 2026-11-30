---
name: create-zooui-pzs-scene-files
description: Create a Markdown `.board.md` outline in the Library and preview it in the built-in PzsWebVisualizer. The local pzs_board_parser/pzs_from_outline CLIs remain available for offline validation and conversion. Covers front matter, `===` columns, per-line spatial/style directives, `@shapes` diagrams made of separate SVGMediaObjects, and camera settings.
version: 2.2.0
category: general
tags: [zooui, pzs, scene-authoring, markdown, coordinates, text-board]
status: published
confidence: 0.9
source: taught
owner: admin
created: "2026-11-28T17:01:32Z"
---

## When to Use

Use when the user asks you to create, generate, author, design, or fix a ZooUI
scene/board/spatial canvas saved as a `.pzs` file, especially a text board,
text-plus-shapes diagram, zoomable notes, or a mind-map-like layout that the user will open with ZooUI
(File → Open Scene).

For reading, parsing, verifying, or summarizing an existing `.pzs`, use
`read-and-summarize-pzs-spatial-boards` instead.

## Primary workflow: one Markdown file, one tool call

The agent writes **one** `<slug>.board.md` document and stops. The user exports
it and runs a local script that converts it to `<slug>.pzs` using the same shared
builder as the server. This avoids the old chat-fence/endpoint round trips and
keeps the agent's token cost to a single `make_library_file` call.

1. Load the full skill with `manage_skills action="view"`. Do **not** load the
   15 KB format reference for a normal text board.
2. Design the content, not the coordinates. Prefer one to three columns. The
   local builder stacks, wraps, and positions everything; do not compute world
   coordinates by hand.
3. Create exactly one Library document:

   ```make_library_file
   {"name": "<slug>.board.md", "content": "---\nname: <slug>.pzs\n---\n# Title\nSubtitle\n\n=== x=45 width=400\n## Column 1\n- item\n- item\n\n=== x=465 width=400\n## Column 2\n- item\n"}
   ```

   - `content` is the whole Markdown outline. Use `\n` escapes so the tool
     receives valid JSON; do not paste literal newlines inside the JSON string.
   - Do **not** use `spec` for this workflow. `spec` is only the optional
     Library-stored fallback described below.
   - Omit `folder` so the document lands in Unfiled without an approval card.
     Use a folder only if the user asks; creating outside Unfiled triggers a
     human approval.
   - Use a lower-case slug: `<slug>.board.md`.

4. **Stop after the call.** Do not read the document back, delete/recreate it,
   or make follow-up tool calls to "verify" it. Tell the user:

   > Open `<slug>.board.md` from the Library and click **Preview scene**. The
   > scene viewer compiles it in-app; no download or local script is required.
   > Edits made in the viewer can be saved back to the Library with **Save**
   > (`Ctrl+S`): a board source keeps its Markdown and writes/updates a sibling
   > `<slug>.pzs`. For offline use, `pzs_from_outline <slug>.board.md` still
   > builds `<slug>.pzs` (install the CLIs once with
   > `data/personal_docs/install_cli.sh`).

   The agent cannot run Python or touch the filesystem on this branch. Do not
   claim it did.

5. If the user comes back with script output, fix the Markdown and create a
   revised file (`<slug>-v2.board.md`) in one call. Do not loop over the same
   document.

## Board Markdown format

The intermediate file is Markdown-like, but it is **not** rendered as normal
Markdown. The local builder reads it as a compact layout script.

### Optional front matter

The first line must be exactly `---` and the closing line exactly `---`:

```markdown
---
name: starter-board.pzs
scene_zoom: 0
origin: 0, 0
home: true
canvas: 1280x720
margin: 80
default_color: d0d0d0
default_size: 20
column_gap: 20
column_spacing: 24
stack_spacing: 12
paragraph_gap: 8
allow_overlap: false
---
```

| Key | Meaning | Default |
|---|---|---|
| `name` | Suggested output name (the CLI's `-o` / input name wins) | `board.pzs` |
| `scene_zoom` | Saved camera zoom (log2 scale) | `0` |
| `origin` | Camera origin `x, y` in world units | `0, 0` |
| `home` | `true` (same camera), `false`, or `zoom, x, y` | `false` |
| `canvas` | Reference viewport `WIDTHxHEIGHT` | `1280x720` |
| `margin` | Left/right/top content margin | `80` |
| `default_color` | Body text hex colour (6 hex digits) | `d0d0d0` |
| `default_size` | Body text size in points | `20` |
| `column_gap` | Space between equal-width columns | `20` |
| `column_spacing` | Space between the header and the columns | `24` |
| `stack_spacing` | Space between stacked lines in a block | `12` |
| `paragraph_gap` | Extra gap for a blank line | `8` |
| `allow_overlap` | Allow intentional overlapping text | `false` |

`x` and `y` in the body are **screen coordinates** in the saved 1280×720
reference frame (top-left is `0,0`). `origin` shifts the world coordinate system;
it does not move the rendered text. The builder converts screen coordinates to
the `pos_x, pos_y` world coordinates stored in the `.pzs`.

### Blocks and columns

- The text before the first `===` is the full-width header.
- Every `===` starts a new column block. The first block after `===` is the
  leftmost column.
- `=== x=45 width=400` or `=== {x=45 width=400}` sets the column's left edge and
  wrap width. Omit both to get equal-width columns.
- Column attributes: `x`, `width`, `y`, `spacing` (stack spacing), `gap`
  (space after this column before the next default-positioned column).
- A column's `y` defaults to just below the header. Override it for a staggered
  layout.

### Line markup

| Prefix | Style | Default size / colour |
|---|---|---|
| `# ` | Title | 56 pt / `ffffff` |
| `## ` | Heading | 28 pt / `ffd166` |
| `### ` | Subheading | 22 pt / `d0d0d0` |
| `- ` or `* ` | Bullet | 18 pt / `d0d0d0` |
| `> ` | Caption | 16 pt / `9a9a9a` |
| none | Body | `default_size` / `default_color` |

A blank line adds a small paragraph gap. The builder wraps long lines to the
column width. Markdown emphasis (`**bold**`, `*italic*`, links) is **not**
interpreted; it appears literally. Do not use `===` inside text.

### Per-line directives

Put an optional `{...}` block at the end of a line. Keys are separated by
spaces; values must not contain spaces.

```markdown
# Title {size=56 color=#ffffff}
Subtitle {size=24 color=#d0d0d0}
- item {size=18 color=#bbbbbb}
Floating note {x=700 y=100 size=24 color=#ff0000 align=center}
Nudged line {x=120}
```

| Key | Effect |
|---|---|
| `size` | Font size in points; overrides the line style |
| `zoom` | Object zoom; **overrides `size`**. `size = 24 * 2^(scene_zoom + zoom)` |
| `color` | Six hex digits, with or without `#` |
| `width` | Wrap width in pixels; defaults to the column width |
| `x`, `y` | Screen position. **Both** → absolute top-level object (not part of column flow). **Only one** → that coordinate override stays in the column flow. |
| `align` | `left`, `center`, or `right`. Requires `x`; `center`/`right` use `x` as the anchor. |
| `advance` | Explicit vertical advance in the column, in pixels |

For an intentional free canvas, use `x` and `y` on the line. For normal content,
omit both and let the column stack it.

## Shapes and diagrams

Use an `@shapes` block to draw schemes with ZooUI’s built-in single-element SVG
templates. The block is only a source shorthand: **each shape line becomes its
own standard `SVGMediaObject`**, so every shape is independently selectable and
editable with ZooUI’s Modify SVG dialog. There is no composite SVG object.

```text
@shapes x=45 y=650 width=1190 height=260 color=#94a3b8 thickness=4
rect x=0 y=0 w=220 h=80 color=#38bdf8
circle x=250 y=0 size=100 color=#fb923c
triangle up x=380 y=0 size=80 color=#34d399
arrow right x=500 y=40 length=140 color=#38bdf8
stick horizontal x=680 y=40 length=100
label x=900 y=40 "Synthesis" size=20 color=#fb923c anchor=middle
@end
```

The block expands to five `SVGMediaObject` records plus one
`StringMediaObject` for the label. The shape SVGs contain exactly one primitive
(plus one polygon for an arrow), matching ZooUI’s shape detection:

| Command | Emitted SVG |
|---|---|
| `rect x y w h [rx=...]` / `square x y size` | one `<rect>` |
| `circle x y size` / `ellipse x y w h` | one `<circle>` or `<ellipse>` |
| `triangle up\|down x y size` | one 3-point `<polygon>` |
| `arrow DIRECTION x y length` | one `<line>` + one `<polygon>` |
| `stick ORIENTATION x y length` | one `<line>` |
| `label x y "text"` | a separate `StringMediaObject` |

- Arrow directions: `right`, `left`, `up`, `down`, `upright`, `upleft`,
  `downright`, `downleft`.
- Stick orientations: `horizontal`, `vertical`, `diagonal`.
- Common shape attributes: `color=#rrggbb`, `thickness=N`, `rx=N`,
  `head=N` (arrows).
- `x`/`y` inside the block are local coordinates; the block’s `x`/`y` are the
  screen origin. With both block coordinates the group is absolute; without
  them it flows inside the current column. `height` controls the flow advance
  and is auto-computed when omitted.
- Shape `x`/`y` are the top-left of that shape’s SVG object. `w`/`h`/`size`
  describe the visible primitive; the emitted SVG object is slightly larger
  because of stroke padding. `pzs_board_parser` prints the exact object size.
- Labels are separate ZooUI text objects, so they remain independently
  editable. Moving a shape does not move its label.
- Use `pzs_board_parser` to see shape lines, sizes, and flow heights.
  `pzs_parser --verbose` reports each SVG box, visibility, and overlaps.
- Diagram children are intentionally excluded from the builder’s blocking
  text-overlap check; overlapping arrows/labels inside a diagram are expected.
  Inspect the verbose PZS report instead.
- Do not put raw SVG or a composite diagram in `@shapes`; the only supported
  geometry is the built-in template set above.

## Local build and feedback loop

Install the commands once from the Odyssey repo:

```bash
data/personal_docs/install_cli.sh
```

This links `pzs_board_parser`, `pzs_from_outline`, and `pzs_parser` into
`~/.local/bin` (or `${XDG_BIN_HOME}`). If that directory is not on `PATH`, add
it to the shell profile. The symlinks point into the repo, so re-run the
installer after moving the repository.

Then run these from any directory:

```bash
# Validate the Markdown outline before building
pzs_board_parser <slug>.board.md

# Default output: strip .board.md -> <slug>.pzs
pzs_from_outline <slug>.board.md

# Explicit output, overwrite, validate only
pzs_from_outline <slug>.board.md -o <slug>.pzs --force
pzs_from_outline <slug>.board.md --check --strict

# Allow intentional layered text
pzs_from_outline <slug>.board.md --allow-overlap
```

`pzs_board_parser` is read-only. It prints the front matter, every block and
item with its **source line number**, the resolved style/size/color/wrap and
position, then runs the shared builder to report warnings. It exits 1 if the
outline is malformed, has blocking overlap, or has warnings under `--strict`.
Use `--json` for a machine-readable report and `--pzs` to print the generated
PZS to stdout.

`lines=N` on an item means the line wraps to N visual lines at the current
width/size. If headings wrap too much, widen the column, reduce the font size,
or use fewer columns. A board taller than 1280×720 is valid: content below or
to the right of the saved frame is reachable by panning/zooming. The inspector
only flags text that is entirely above/left of the canvas or actually overlaps;
positive overflow is normal for a tall board.

The build script prints a header/camera/object summary and the builder's
warnings. It refuses overlapping text by default and suggests concrete `x`/`y`
adjustments in **spec paths** such as `objects[0].items[1]`.

For a detailed report of the generated PZS (actual object indices, screen
positions, estimated boxes, visibility, and pairwise overlaps):

```bash
pzs_parser <slug>.pzs --verbose
```

Feed that output back to the agent, not just "it failed". The agent should map
the reported `objects[i]` / column line back to the Markdown and make the
suggested spacing or position change. If the viewport is not 1280×720, add
`--canvas WIDTHxHEIGHT` to the verbose command.

The parser is also available for structural checks:

```bash
pzs_parser <slug>.pzs --verify --strict
pzs_parser <slug>.pzs --json
```

If the commands are not installed, replace `pzs_*` with
`python3 data/personal_docs/pzs_*.py` from the repo root.

## Optional fallback: Library-stored `.pzs` spec

Only use this when the user explicitly wants a `.pzs` stored directly in the
Library without the local conversion step. Name it `<slug>.pzs` and pass `spec`
instead of `content`. The server uses the same builder and rejects overlaps
unless `allow_overlap` is true. This path stores PZS directly but loses the
easy-to-edit Markdown intermediate file; the primary workflow above is
preferred.

```make_library_file
{"name": "starter-board.pzs", "spec": {"header": "# Title\nSubtitle\n\nIntro...", "columns": ["## Column 1\n- item\n- item", "## Column 2\n- item\n- item"], "column_gap": 20}}
```

The compact spec accepts `header`, `columns`, `outline`, `column_gap`,
`column_widths`, `styles`, and `allow_overlap`. The advanced `objects` form is
token-heavy; use it only for pixel-precise layouts and read
`reference/zooui-pzs-format.md` first.

## Pitfalls

- **One call, then stop.** Do not read the `.board.md` back, do not delete and
  recreate it, and do not loop. The user converts and reports errors.
- Use `content`, not `spec`, for the primary `.board.md` workflow. `spec` mode
  only accepts a `.pzs` filename.
- The JSON `content` string must use `\n` escapes. Literal newlines inside a
  JSON string make the tool call invalid.
- The agent has **no shell/Python/filesystem tools** on this branch. Do not
  promise to run `pzs_from_outline.py`, execute Python, or write a filesystem
  path. The user previews the board from the Library with **Preview scene**.
- Omit `folder` for Unfiled. Creating in a real folder needs human approval.
- `make_library_file` always creates a new document. On a revision, create
  `<slug>-v2.board.md`; do not delete/recreate in a loop.
- The `.board.md` is **not** normal Markdown. `#`/`##`/`-`/`>` are ZooUI styles;
  bold/italic/links are literal. Do not put `===` inside a text line. Inside an
  `@shapes` block, `===` is treated as shape content and the block must be
  closed with `@end`.
- Front matter delimiters are exactly `---` at the start and a closing `---`
  line. Do not use `...`.
- Attribute values cannot contain spaces. Put the `{...}` block at the very end
  of the line; a line ending in a literal `}` can be mistaken for directives.
- `x`/`y` are screen pixels in the saved 1280×720 frame, not world coordinates.
  Use both for absolute placement; use only one for an in-flow nudge.
- The builder rejects overlapping text unless `allow_overlap: true` is in the
  front matter or the user passes `--allow-overlap`. Do not enable it just to
  silence a real collision; fix the spacing or use columns. Shape and label
  children inside `@shapes` are excluded from this blocking check.
- Each `@shapes` line must be one built-in shape or label. Do not create a
  composite SVG or raw SVG; the agent-facing format intentionally emits one
  standard SVGMediaObject per shape.
- ZooUI hides strings that are too wide or too tall for the viewport. At
  1280×720 keep the estimated width under 1280 px and the font above ~10 pt.
- There is no z-index. Render order is by on-screen area (`smaller_on_top` by
  default), not file order.
- The opening animation starts 5 zoom levels out and moves to the saved camera.
  Content outside the saved frame may require panning.
- Font metrics differ slightly by platform. The builder estimates them; confirm
  visually in ZooUI.

## Verification

The agent's verification is limited to the single `make_library_file` result:

- It returns `exit_code: 0` and a document id for `<slug>.board.md`.
- The filename ends in `.board.md`; the content starts with the optional front
  matter or a markup line.
- Stop there and give the user the conversion command.

The user verifies the actual scene:

- **Preview scene** in the Library opens the board without a build error and
  shows readable text with no clipping or collisions.
- For offline use, `pzs_board_parser <slug>.board.md` exits 0 and shows
  `ok: outline is valid`, and `pzs_from_outline <slug>.board.md` writes
  `<slug>.pzs`.
- `pzs_parser <slug>.pzs --verify --strict` reports no warnings/errors.
- `pzs_parser <slug>.pzs --verbose` shows `visible=True`, no `overlap
  warnings`, and sensible `screen`/`pt`/`est` values. For diagrams it lists
  each `SVGMediaObject` with `intrinsic` and `onscreen` dimensions.

## Worked example

Create the board:

```make_library_file
{"name": "starter-board.board.md", "content": "---\nname: starter-board.pzs\nscene_zoom: 0\norigin: 0, 0\nhome: true\ncanvas: 1280x720\nmargin: 80\ndefault_color: d0d0d0\ndefault_size: 20\n---\n# ZooUI Text Board {size=56 color=#ffffff}\nA generated text-only scene\n\n=== x=45 width=400\n## Left column {color=#ffd166}\n- First point\n- Second point\n\n=== x=465 width=400\n## Right column {color=#ffd166}\n> A caption\n- Another point\n"}
```

Then stop and tell the user:

```bash
pzs_board_parser starter-board.board.md
pzs_from_outline starter-board.board.md
pzs_parser starter-board.pzs --verbose
```

The output starts with a 6-field camera header (`scene_zoom origin_x origin_y
home_zoom home_origin_x home_origin_y`), then one `StringMediaObject` line per
visible text item with five whitespace-separated fields. The script computes
object zoom from the requested point size and handles URL encoding.

## Reference

- `reference/zooui-pzs-format.md` — complete PZS file format, media-ID rules,
  coordinate derivation, visibility thresholds, and source references. Load it
  only for advanced `objects` layouts or debugging.
- `data/personal_docs/pzs_board_parser.py` — local `.board.md` validator and
  inspector (`pzs_board_parser`): front matter, line-numbered blocks/items, and
  builder warnings without writing a file.
- `data/personal_docs/pzs_from_outline.py` — local Markdown → PZS build script
  (`pzs_from_outline`).
- `data/personal_docs/pzs_parser.py` — local structural parser, verifier,
  clusterer, and `--verbose` layout/overlap report (`pzs_parser`).
- `data/personal_docs/install_cli.sh` — links all three commands into
  `${XDG_BIN_HOME:-~/.local/bin}`.
- `src/pzs_builder.py` — shared builder used by the local script and the
  optional `make_library_file` spec mode.
- `read-and-summarize-pzs-spatial-boards` — parse, verify, and summarize
  existing `.pzs` boards.
