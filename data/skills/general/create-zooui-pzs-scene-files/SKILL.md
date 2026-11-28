---
name: create-zooui-pzs-scene-files
description: Create ZooUI .pzs text-scene files from a JSON layout spec, with correct 3/6-field camera headers, URL-encoded StringMediaObject records, screen-to-world coordinates, and visibility checks.
version: 1.0.0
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
2. Fetch the helper with
   `manage_skills action="view_ref" name="create-zooui-pzs-scene-files" path="scripts/make_pzs.py"`.
   Write it to a temp file if the skills directory is not directly runnable.
3. Decide where the `.pzs` goes. Ask the user for an absolute path unless they
   already gave one. Use a real filesystem path: ZooUI opens the file from disk;
   `make_library_file` is not a substitute.
4. Design on a 1280×720 black canvas. Use 56pt title, 28–32pt headings, 20–24pt
   body, 16–18pt captions. Use light text (`ffffff`, `d0d0d0`, `ffd166`,
   `9fd67a`). Keep lines under about 75 characters at 24pt; let `wrap_px` handle
   longer paragraphs.
5. Write a JSON spec with `scene.zoom=0`, `scene.origin=[0,0]`,
   `scene.home=true`. Use `x`/`y` as **screen pixels of the text's top-left**.
   Use `column` blocks for stacked headings/lists.
6. Run `python3 make_pzs.py spec.json out.pzs --strict --force`.
7. If a warning mentions width, a very small font, off-canvas coordinates, or a
   tiny wrap width, fix the spec and re-run. Do not ignore `--strict` failures.
8. Run `python3 make_pzs.py spec.json out.pzs --check` to print the object
   summary and confirm the generated file is structurally valid.
9. Tell the user the absolute `.pzs` path and that they can open it with ZooUI →
   File → Open Scene. Report the object count and any remaining warnings.
10. Do not claim success until the verifier exits 0 and, when possible, the
    generated file has been opened in ZooUI.

## Pitfalls

- This helper is **text-only**. It emits only `StringMediaObject`; do not use it
  for images, SVG, or PDF unless you deliberately extend the spec.
- Never hand-write spaces or newlines inside the media ID. The helper URL-encodes
  them. If you edit the `.pzs` by hand, use `%20` for spaces and `%0A` for
  newlines; `+` is a literal plus, not a space.
- The header is **camera state**, not viewport size. Three fields are
  `scene_zoom, origin_x, origin_y`; six fields add the home point
  `home_zoom, home_origin_x, home_origin_y`.
- The on-screen font size is `24 * 2**(scene_zoom + object_zoom)`. Object zoom
  alone is not the scale.
- ZooUI hides strings that are too wide or too tall for the viewport. At
  1280×720, keep the estimated width under 1280px and the font above ~10pt.
- There is no z-index. Render order is by on-screen area (`smaller_on_top` by
  default), not by file order.
- The opening animation starts 5 zoom levels out and moves to the saved camera.
  Content outside the saved 1280×720 frame may require panning.
- Font metrics differ slightly by platform. The helper estimates them; treat
  the generated file as a first draft and confirm visually in ZooUI.
- If Python cannot run, fall back to writing the five-field records by hand
  using the format section below and `reference/zooui-pzs-format.md`.

## Verification

- `python3 make_pzs.py spec.json out.pzs --check` exits 0.
- The header has 3 or 6 numeric fields; every object line has exactly 5
  whitespace-separated fields.
- Each `StringMediaObject` media ID starts with `string:`, has six hex color
  digits, and URL-decodes to readable text.
- Open the file in ZooUI and confirm the text is visible, not clipped, and not
  overlapping. If text is missing, check `size_pt`, the estimated width, and
  `scene.zoom`.
- For a quick structural check, run the reviewed parser:
  `python3 data/personal_docs/pzs_parser.py out.pzs --verify --strict`.
- Confirm the object count and screen positions in the helper's summary match
  the layout you intended.

## Reference

**Coordinate model**

A `.pzs` file stores world coordinates and a camera. The relationship is:

```
screen_x = origin_x + pos_x * 2**scene_zoom
screen_y = origin_y + pos_y * 2**scene_zoom
font_pt  = 24 * 2**(scene_zoom + object_zoom)
```

With `scene.zoom = 0` and `scene.origin = [0, 0]`, screen pixels and raw PZS
positions are identical. That is the recommended authoring mode. The helper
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

**Helper usage**

Spec schema:

```json
{
  "scene": {"zoom": 0, "origin": [0, 0], "home": true},
  "canvas": {"width": 1280, "height": 720, "margin": 80},
  "defaults": {
    "color": "ffffff",
    "size_pt": 24,
    "wrap_px": 1088,
    "spacing_px": 16
  },
  "objects": [
    {"text": "Title", "x": 80, "y": 60, "size_pt": 56},
    {"text": "Body text", "x": 80, "y": 150, "size_pt": 24, "color": "d0d0d0"},
    {
      "type": "column",
      "x": 80,
      "y": 240,
      "spacing_px": 14,
      "items": [
        {"text": "First item"},
        {"text": "Second item", "color": "bbbbbb"}
      ]
    }
  ]
}
```

- `x`, `y`: screen pixels of the text top-left at the saved camera.
- `pos`: optional `[world_x, world_y]` escape hatch; bypasses the screen→world
  conversion.
- `size_pt`: target on-screen font point size. The helper computes object zoom.
- `color`: `RGB` or `RRGGBB`, with or without `#`.
- `wrap_px`: optional per-object wrap width in screen pixels. Defaults to
  `canvas.width - 2*margin`; use `false` to disable wrapping.
- `center_x` / `right_x`: optional alignment anchors; they use estimated font
  metrics. Use left-aligned `x` when exact placement matters.
- `column`: layout-only. Items stack vertically with `spacing_px`; each item may
  override `x`, `y`, `size_pt`, `color`, `wrap_px`, or `advance_px`.

CLI:

```bash
python3 make_pzs.py spec.json out.pzs
python3 make_pzs.py spec.json out.pzs --check
python3 make_pzs.py spec.json out.pzs --strict --force
python3 make_pzs.py spec.json -            # PZS to stdout
python3 make_pzs.py - out.pzs              # spec from stdin
```

**Worked example**

Input `demo_spec.json` (the bundled demo):

```json
{
  "scene": {"zoom": 0, "origin": [0, 0], "home": true},
  "defaults": {"color": "ffffff", "size_pt": 24, "wrap_px": 1088},
  "objects": [
    {"text": "ZooUI Text Board", "x": 80, "y": 60, "size_pt": 56},
    {"text": "A generated text-only scene", "x": 80, "y": 180, "size_pt": 24, "color": "9fd67a"}
  ]
}
```

Relevant output lines:

```
0	0	0	0	0	0
StringMediaObject	string:ffffff:ZooUI%20Text%20Board	1.22239242134	80	60
StringMediaObject	string:9fd67a:A%20generated%20text-only%20scene	0	80	180
```

`1.22239242134 = log2(56/24)`, so the first string renders at 56pt on screen.

**Full reference**

Read `reference/zooui-pzs-format.md` for the complete format, media-ID rules,
coordinate derivation, visibility thresholds, verified test corpus, and source
references.

**See also**

- `read-and-summarize-pzs-spatial-boards` — parse, verify, and summarize existing
  `.pzs` boards.
- `data/personal_docs/pzs_parser.py` — the reviewed structural parser and
  clustering helper.
