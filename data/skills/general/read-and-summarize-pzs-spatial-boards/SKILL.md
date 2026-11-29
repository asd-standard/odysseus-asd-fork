---
name: read-and-summarize-pzs-spatial-boards
description: "Read, parse, verify, and summarize ZooUI .pzs spatial boards: decode 3/6-field camera headers and 5-field object records, URL-decode string/SVG payloads, and cluster notes around PDF anchors by scene-coordinate proximity."
version: 2.0.5
category: general
tags: [pzs, zooui, spatial-canvas, parsing, verification, clustering]
status: published
confidence: 0.85
source: taught
owner: admin
created: "2026-08-18T16:21:32Z"
---

## When to Use

When the user asks to read, parse, verify, explain, summarize, or export a ZooUI
`.pzs` board/scene file, or mentions objects like `StringMediaObject`,
`PdfMediaObject`, `TiledMediaObject`, `SVGMediaObject`, or
`WidgetMediaObject` with coordinates and zoom levels. This is the reviewed,
consolidated replacement for the older PZS parsing skills. For creating a new
text board, use `create-zooui-pzs-scene-files`.

## Procedure

1. Locate and read the board:
   - **Library document:** `list_library_files`, then
     `read_library_file name="<board>.pzs"`.
   - **Chat attachment:** `read_upload` with the upload id. It reads any
     non-image UTF-8 text file, including `.pzs`.
   - There is no direct filesystem read tool on this branch. If the user names a
     path, ask them to attach the file or import it into the Library.
2. Parse manually using the rules below. The agent cannot run Python on this
   branch; `data/personal_docs/pzs_parser.py` is an optional local tool for the
   user.
3. Parse the header: the first non-blank line has **3 or 6** numeric fields:
   `scene_zoom, origin_x, origin_y` and optionally
   `home_zoom, home_origin_x, home_origin_y`. The header is camera state, **not
   viewport size**. Ignore it for relative clustering; use it to reproduce the
   camera or convert world→screen.
4. Parse each later object line as exactly five whitespace-separated fields:
   `ClassName`, URL-encoded `media_id`, `object_zoom`, `pos_x`, `pos_y`.
   `line.split()` matches ZooUI's loader; ZooUI itself writes tabs.
5. URL-decode the **whole** media ID before dispatching on class. ZooUI applies
   `urllib.parse.unquote` to the field before constructing the object.
6. Decode by type:
   - `StringMediaObject`: `string:RRGGBB:<text>`; after decoding,
     `media_id[7:13]` is the color and `media_id[14:]` is the text. Text may
     contain newlines.
   - `PdfMediaObject`: `<path>:page:<N>`; split with `rsplit(":page:", 1)`.
     `N` is zero-based; strip it for the article name.
   - `TiledMediaObject`: image path, or a `dynamic:` provider.
   - `SVGMediaObject`: `.svg` path, or `embedded:<decoded SVG>` for modified
     SVGs.
   - `WidgetMediaObject`: interactive widget; ignore for text content.
7. Cluster manually for small boards, or recommend the user run the local
   parser for large boards. The parser's `--mode nearest` attaches each
   note/image to its single nearest PDF anchor within `--threshold` (default
   25,000 scene units) and deduplicates per cluster; `--mode all` attaches to
   every anchor within the threshold.
8. Name each cluster from the PDF basename; use the full `anchor_path` when two
   files share a basename.
9. Summarize, filter, or export as requested. If writing a CSV, write it
   directly to the requested folder; do not assume the library indexes `.csv`.
10. State any assumptions: clustering is a heuristic, and the threshold is
    board-specific.

## Pitfalls

- Not Markdown/JSON/XML: a `.pzs` is a whitespace-separated plain-text scene
  save. A Markdown parser will merge or misread records.
- The agent has **no shell/Python/filesystem tools** on this branch. Do not claim
  to run `pzs_parser.py`; read the board with `read_library_file` or
  `read_upload` and parse it manually.
- Library documents are read with `read_library_file name="<board>.pzs"`; chat
  attachments with `read_upload`. There is no direct filesystem read tool.
- Manual URL decoding is error-prone for non-ASCII. For large or non-ASCII
  boards, ask the user to run the local parser instead.
- The header is **not** "viewport size". The extra three fields are the home
  point. The viewport is normalized to 1280×720 at save time but is not stored.
- Both 3-field and 6-field headers occur in real boards. Handle both.
- On-screen scale is `2**(scene_zoom + object_zoom)`, not `2**object_zoom`.
- The `-10..12` zoom clamp is only the default `ZoomManager` range; it is
  configurable.
- Blank lines, missing fields, or extra fields make ZooUI's loader abort.
  Report them; do not silently skip them.
- URL-decode file paths too. ZooUI encodes the whole media ID, so a path with
  spaces is stored with `%20`.
- `+` is a literal plus; spaces are `%20`.
- `embedded:` SVG is used only for modified/embedded SVGs; ordinary SVG objects
  store a file path.
- Clustering ignores object size, object zoom, and scene zoom. "Notes near a
  PDF are related" is a heuristic, not a format rule.
- Duplicate note text can appear at several positions. Deduplicate per cluster
  and keep the nearest copy.
- The same PDF basename can appear in different folders; use `anchor_path` from
  the local parser's `--json` output when disambiguating.

## Verification

- The board text was obtained with `read_library_file` or `read_upload`.
- Header has 3 or 6 numeric fields; every object line has exactly 5 fields.
- Per-type counts match the expected corpus table below.
- Decoded strings read as human text (including `%0A`, `%27`, `%28`, and
  accented characters).
- PDF paths and pages decode correctly; paths with `%20` become real spaces.
- Every note/image within the threshold is assigned to exactly one cluster in
  `nearest` mode.
- If the user runs the local parser, `--verify --strict` exits 0.
- The review fixture `08-08-26-Saul-Ref-Art.pzs` reproduces 17 PDF anchors and
  the type counts in the corpus table.

## Reference

**Format summary**

```
line 1: <scene_zoom> <origin_x> <origin_y> [<home_zoom> <home_origin_x> <home_origin_y>]
line N: <ClassName> <URL-encoded media_id> <object_zoom> <pos_x> <pos_y>
```

- `pos` is the object's top-left in scene/world coordinates, not screen pixels.
- `screen = origin + pos * 2**scene_zoom`.
- The header's camera is used only for rendering/reproduction; relative distances
  between objects are meaningful without it.
- `StringMediaObject` text is URL-decoded in full; the `string:` prefix and
  six-digit color are structural.
- No comments. No blank lines. Exactly five object fields.

**Optional local parser (host-only)**

The agent cannot run Python on this branch. The reviewed parser lives at
`data/personal_docs/pzs_parser.py`; `data/personal_docs/install_cli.sh` links it
as `pzs_parser` for use from any directory:

```bash
pzs_parser board.pzs
pzs_parser board.pzs --threshold 25000 --mode nearest
pzs_parser board.pzs --json
pzs_parser board.pzs --verify --strict
pzs_parser board.pzs --verbose
```

If the command is not installed, use
`python3 data/personal_docs/pzs_parser.py board.pzs` from the repo root.

- `--mode nearest` (default): attach each note/image to its nearest PDF anchor
  within the threshold; deduplicate by text/path per cluster.
- `--mode all`: attach to every anchor within the threshold (historical
  behaviour).
- `--json`: machine-readable header, counts, warnings, errors, and clusters
  (including `anchor_path`).
- `--verify`: validate structure only; `--strict` turns warnings into errors.
- `--verbose`: detailed layout report with each object's screen position,
  estimated size, visibility, and pairwise overlap warnings with concrete
  `objects[i]` fixes. `SVGMediaObject` entries also show intrinsic and
  on-screen dimensions. Use `--canvas WIDTHxHEIGHT` if the viewport is not
  1280×720. This is the report to paste back to the agent when a `.board.md`
  conversion looks wrong.

The parser accepts both 3- and 6-field headers, unquotes all payloads, reports
malformed lines instead of silently dropping them, and understands
`WidgetMediaObject`.

**Verified test corpus**

Counts from `pzs_parser.py --verify` on 2026-11-28:

| File | Header | Objects | Types |
|---|---|---|---|
| `08-08-26-Saul-Ref-Art.pzs` | 6 | 187 | 149 String, 17 PDF, 15 SVG, 6 Tiled |
| `17-08-26-Saul_Refs-Art.pzs` | 6 | 196 | 158 String, 15 PDF, 18 SVG, 5 Tiled |
| `OrientarsiNeiConflitti.pzs` | 3 | 536 | 534 String, 2 SVG |
| `App-Giuly.pzs` | 3 | 7 | 4 String, 3 Tiled |
| `unabomber.pzs` | 3 | 47 | 46 String, 1 SVG |
| `Ecf4Clim.pzs` | 3 | 74 | 61 String, 5 SVG, 8 Tiled |
| `Iniziative-Formazione` backup | 6 | 11 | 11 String |

All pass `--verify --strict` with zero warnings and zero errors. The Saul board
is the primary regression fixture because it contains a 6-field header,
`embedded:` SVGs, and all major object types.

**Audit corrections**

This skill replaces four older PZS skills. The main corrections:

- The header is camera state (zoom + origin + optional home point), not
  viewport size.
- On-screen scale is `2**(scene_zoom + object_zoom)`.
- `.pzs` is not Markdown.
- `embedded:` SVG is not universal.
- File paths in media IDs are URL-encoded too.
- Blank/extra fields are loader errors, not ignorable noise.
- Clustering is a heuristic; threshold and "notes on the right" are
  board-specific.
- The Saul board has 17 PDF anchors, not exactly 12.

The redundant skills (`parse-zooui-pzs-spatial-board-files`,
`summarize-pzs-spatial-boards-to-csv`,
`parse-pzs-spatial-boards-into-article-summaries-and-csv`) were archived
during the review and removed from the active skill store.

**Full reference**

Read `reference/zooui-pzs-format.md` for the complete format, coordinate
derivation, media-ID rules, visibility thresholds, and source references.

**See also**

- `create-zooui-pzs-scene-files` — generate a new text-only `.pzs` board via a
  Markdown `.board.md` outline and the local build script.
- `data/personal_docs/pzs_parser.py` — reviewed parser, verifier, clusterer, and
  verbose layout/overlap report.
