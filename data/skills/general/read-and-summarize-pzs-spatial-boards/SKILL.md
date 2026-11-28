---
name: read-and-summarize-pzs-spatial-boards
description: Read, parse, verify, and summarize ZooUI .pzs spatial boards: decode 3/6-field camera headers and 5-field object records, URL-decode string/SVG payloads, and cluster notes around PDF anchors by scene-coordinate proximity.
version: 2.0.0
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

1. Locate the `.pzs` file. It is plain UTF-8 text, not JSON, XML, or Markdown.
   Read it with a file/library tool or run the reviewed parser.
2. Run the parser when possible:
   `python3 data/personal_docs/pzs_parser.py board.pzs --json`.
   Use `--verify --strict` for a fast structural check, or
   `--mode nearest` (default) / `--mode all` for clustering.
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
7. Cluster notes/images around PDF anchors using Euclidean distance in scene
   coordinates (`sqrt((x1-x2)^2 + (y1-y2)^2)`). The reviewed parser attaches each
   note/image to its **single nearest** anchor within `--threshold` (default
   25,000 scene units) and deduplicates repeated text within a cluster.
   `--mode all` attaches to every anchor within the threshold (the old
   attach-all behaviour, still deduplicated per cluster).
8. Name each cluster from the PDF basename (use `--json` for `anchor_path` when
   two files share a basename).
9. Summarize, filter, or export as requested. If writing a CSV, write it
   directly to the requested folder; do not assume the library indexes `.csv`.
10. State any assumptions: clustering is a heuristic, and the threshold is
    board-specific.

## Pitfalls

- Not Markdown/JSON/XML: a `.pzs` is a whitespace-separated plain-text scene
  save. A Markdown parser will merge or misread records.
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
  `--json` when disambiguating.

## Verification

- `python3 data/personal_docs/pzs_parser.py board.pzs --verify --strict` exits 0.
- Header has 3 or 6 numeric fields; every object line has exactly 5 fields.
- Per-type counts match the expected corpus table below.
- Decoded strings read as human text (including `%0A`, `%27`, `%28`, and
  accented characters).
- PDF paths and pages decode correctly; paths with `%20` become real spaces.
- Every note/image within the threshold is assigned to exactly one cluster in
  `nearest` mode.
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

**Parser usage**

The reviewed parser lives at `data/personal_docs/pzs_parser.py`:

```bash
python3 data/personal_docs/pzs_parser.py board.pzs
python3 data/personal_docs/pzs_parser.py board.pzs --threshold 25000 --mode nearest
python3 data/personal_docs/pzs_parser.py board.pzs --json
python3 data/personal_docs/pzs_parser.py board.pzs --verify --strict
```

- `--mode nearest` (default): attach each note/image to its nearest PDF anchor
  within the threshold; deduplicate by text/path per cluster.
- `--mode all`: attach to every anchor within the threshold (historical
  behaviour).
- `--json`: machine-readable header, counts, warnings, errors, and clusters
  (including `anchor_path`).
- `--verify`: validate structure only; `--strict` turns warnings into errors.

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

- `create-zooui-pzs-scene-files` — generate a new text-only `.pzs` board.
- `data/personal_docs/pzs_parser.py` — reviewed parser, verifier, and clusterer.
