# 019: Better `render_image`

**Status:** Verified (unit, e2e), 2026-10-26: `uv run pytest` 444 passed, `npx playwright test` 95 passed, shots 19 passed (R10 bytes unchanged). R11 (harness): Verified [Live] 2026-10-26 (session 4) · **Owner approval:** owner, 2026-10-26 · **Gates needed:** none (G-plugin only if the owner wants
the plugin updated after it, see Open questions)
**Related:** spec 001 R3 (the renderer), 006 R5 (references), 014 R7 (explode), 018 (`render-image` shot).
Plan: `docs/research/vibe-cad-comparison.md` row 019 (accepted 2026-10-26). Code: `instacad/render.py`,
`instacad/worker.py:548` (`op_render`), `instacad/server.py:471` (`render_image`). Critique:
`docs/review/019-spec-codex.md`.

## Why

`render_image` is the agent's eyes. Today it gives one picture per call from one of 7 fixed views, always shaded. To
check an assembly, the agent needs several calls, cannot look from an odd angle, cannot see an inner part through
an outer one, and cannot mark the face the user picked. Each extra call costs a worker start and a model build.
This spec gives the agent more views per call, any direction, see-through parts, highlights and a hidden-line style.

## Assumptions

1. The render path has per-triangle `face_index` and edge polylines ([Code] `instacad/worker.py:293-343`,
   `:560`). Some faces can have no triangles (`:315-318`), so the face count comes from `shape.faces()`.
2. `get_selection` gives the picked face as `part` and `index` (the `shape.faces()` index) with the scene revision.
   After a rebuild the index can point to another face ([Code] `plugin/skills/instacad/SKILL.md:101-105`).
3. An MCP result can carry more than one image content. Today `_reply` sends at most one
   ([Code] `instacad/server.py:73-77`). Claude Code shows all images: Unverified (R11). Codex: Unverified, out of
   scope.
4. `_basis` returns an up vector made at 90° to forward from a nominal up ([Code] `instacad/render.py:39-44`).
5. References are drawn after the part edges, in their own buffer, blended at 50 % where they are nearer than the
   opaque parts ([Code] `instacad/render.py:171-184`).
6. The worker reply limit is 200 MiB pickled ([Code] `instacad/runner.py:30`). The PNGs are then base64-encoded by
   `_reply`.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | `view` also takes a direction `[x, y, z]`: from the model toward the eye, 3 finite numbers, length > 0. Forward is −direction. The nominal up is +Z. When the direction is within 5° of ±Z, the nominal up is +Y (eye above) or −Y (eye below), as for `top` and `bottom`. `_basis` then makes up at 90° to forward, as today. | [Prop] | unit | — |
| R2 | New `views`: a list of 1 to 6 views (names or directions). `view` defaults to "not given": with no `view` and no `views`, the view is `iso`. `view` and `views` both given is a `params` error. With `views`, the model builds once and the result is the R3 shape. | [Prop] | unit | — |
| R3 | Result with `views`: the common fields `size`, `parts`, `explode`, `explode_offsets`, and `views`: a list with one object per image, in image order: `view` (the name, or the direction as a list), `mm_per_px`, `scale_bar`, `legend_box`, `camera`. One image content per view, in the same order. Without `views`, the result has today's flat fields and one image. | [Prop] | unit | — |
| R4 | New `transparent`: part names. They are drawn after the opaque parts and their edges, at 35 % over what is behind them, nearest surface per pixel among them, depth-tested against the opaque parts. Their own edges are not drawn. The legend writes "(see-through)" after their names. References are drawn after them, as today (Assumption 5). | [Prop] | unit | — |
| R5 | New `highlight`: a list of items. An item is a part name or `{"part": name, "face": index}` with index an integer from 0 to `len(shape.faces()) - 1`. Highlighted triangles use the color `#FF00FF` (owner-approved 2026-10-26; changed from `#E8590C` after the visual check), shaded like other parts. The legend gets a last line "highlight" in that color. Only with `style` `shaded`. | [Prop] | unit | — |
| R6 | New `style`: `shaded` (default, today's image); `hidden`: faces white (shaded gray, as a hidden-line drawing), visible edges black, hidden edges gray `(150, 150, 155)` and dashed: 4 px on, 4 px off, the dash distance carried along each edge polyline; hidden samples are those that fail today's biased depth test; visible edges are drawn after hidden ones. `wireframe`: no part faces, every part edge black, no depth test. References are drawn as today in every style. | [Prop] | unit | — |
| R7 | Names in `transparent` and `highlight` must be parts of the built model (else `part`), and parts that the image shows (in `parts`, when `parts` is given; else `params`, "not shown"). The modifiers apply after joints, placements and explode, and the part colors keep their index in the whole model (as today). | [Prop] | unit | — |
| R8 | Errors, each before any image is made, through the MCP tool: `views` empty, longer than 6, or not a list; a view that is not a known name or a valid direction; `style` not one of the three; `transparent` or `highlight` not a list, or an item of the wrong shape, or a face that is not an integer, or out of range; a part in both `transparent` and `highlight`; `transparent` with `hidden` or `wireframe`; non-empty `highlight` with `hidden` or `wireframe`; with `views`, the sum of pixels over 12 000 000. All `params`, except unknown part names (`part`). Without `views`, today's size limits stay (up to 4096 × 4096). | [Prop] | unit | — |
| R9 | With `views`, when the sum of the PNG sizes is over `MAX_IMAGES_BYTES` (20 000 000, a constant in `server.py`), the call returns `too_large` with no image. | [Prop] | unit | — |
| R10 | A call without the new arguments, or with `style="shaded"`, `transparent=[]` and `highlight=[]`, gives the same PNG bytes and the same result keys as before this spec. | [Prop] | unit | — |
| R11 | In a real Claude Code session, one `render_image` call with `views` of 2 entries shows 2 images to the agent. | [Live] 2026-10-26: Claude Code, plugin 0.1.5, 2 images received (R11.a) | harness | — |
| R12 | `docs/MODEL_FORMAT.md` (tool row), `plugin/skills/instacad/SKILL.md` and `docs/FEATURES.md` describe the new arguments. The skill says: to highlight a picked face, pass the selection's revision as `expect_revision`, with no `params` or `joints` trial. | [Prop] | — (doc check) | — |

### Acceptance

- **R1.a** `bracket.py`: `view=[0, -1, 0]` gives the same PNG bytes as `"front"`, `[0, 0, 1]` as `"top"`, and
  `[0, 0, -1]` as `"bottom"`.
- **R1.b** `view=[1, 1, 1]`: `camera.forward` = −(1, 1, 1)/√3 (±1e-9), `camera.up · forward` = 0 (±1e-9), and
  `camera.up` has Z > 0.
- **R1.c** `view=[0, 0.01, 1]`: `camera.up` equals +Y made at 90° to forward and normalized,
  about (0, 0.99995, −0.0099995) (±1e-9).
- **R2.a** `views` with no `view` works; `view="iso"` with `views` is a `params` error; no `view` and no `views`
  gives `iso`.
- **R2.b** A fixture whose `build` prints `BUILD-MARK` once: `views=["front", "top", [1, 1, 1]]` gives 3 images,
  and `log` has `BUILD-MARK` once. Each image has the same bytes as a single call with that view.
- **R3.a** The result keys of R2.b equal the R3 list exactly, and `views[2].view == [1, 1, 1]`.
- **R4.a** A fixture `tests/fixtures/two_boxes.py`: box `front` (40 × 10 × 40 mm) at y = −20, box `back`
  (20 × 10 × 20 mm) at y = +20, both centered on x = z = 0. In view `front` the opaque image shows no `back` pixel.
  With `transparent=["front"]`, the center pixel of the image equals the blend 0.35 × (shaded `front` color) +
  0.65 × (shaded `back` color) (±2 per channel), and the legend line reads "front (see-through)".
- **R4.b** The same fixture with a reference in front of `front` (`REFERENCES`): the reference is drawn last, as
  today, and the 006 reference tests pass.
- **R5.a** `bracket.py`, `highlight=[{"part": "base", "face": i}]`, `i` the base top face: inside the model area
  (outside `legend_box` and the scale bar band), the pixels with the highlight color (±12 per channel after shade)
  lie only where that face's triangles project, minus 2 px at its edges; at least 90 % of the face's inner pixels
  have it. The legend's last line is "highlight" with a swatch of `#FF00FF`.
- **R5.b** `highlight=["upright"]`: the same rule for all upright faces; no base face has it.
- **R6.a** `style="hidden"`, `bracket.py`, view `iso`: inside the model area no pixel has a part palette color.
  Along the projection of the rear rim of the upright hole (y = 0), which the upright hides in iso, the samples
  alternate gray and not-gray, with at least 2 runs of each.
- **R6.b** `style="wireframe"`, view `iso`: along that same rear rim, the samples are black; no pixel in the model
  area has a part palette color.
- **R7.a** One call on `robot_arm.py` with `joints={"shoulder": 45}`, `explode=50`, `parts=[...]` (5 of 7 parts),
  `views=["iso", "front"]`, `highlight=["turret"]`: `explode_offsets` equal the offsets of a single call with the
  same arguments, and the turret's legend swatch has its whole-model palette color.
- **R7.b** `highlight=["gripper"]` with `parts` not naming `gripper`: `params` ("not shown"). `highlight=["nope"]`:
  `part`.
- **R8.a** One MCP test per error case of R8, each with its code and no image content. And `size="4096x4096"`
  without `views` still renders.
- **R9.a** With `MAX_IMAGES_BYTES` patched to 1000: a 2-view call returns `too_large` and no image.
- **R10.a** Before any code change, `tests/fixtures/render_hashes.json` records the SHA-256 and the result keys of
  these calls with today's code: `bracket.py` in each of the 7 views, `robot_arm.py` with `parts` (2 parts), with
  `explode=50`, and `motor_mount.py` (a reference). A test checks every one after the change, both with no new
  argument and with the R10 empty arguments.
- **R11.a** In Claude Code: `render_image(robot_arm.py, views=["iso", "front"])`; the agent describes 2 pictures.
  Recorded as [Live] with the date.
  - [Live] 2026-10-26 (session 4), Claude Code, plugin server `plugin:instacad:instacad` 0.1.5: one call returned
    2 PNG images (800 × 600) and a `views` list with `iso` and `front`. Iso: the arm on its round blue base, orange
    turret, red upper arm up at 30°, purple forearm, yellow gripper, legend with 7 parts and a 50 mm bar. Front: the
    same arm seen along +Y, base and turret as rectangles, upper arm tilted, forearm at 90° to it. Revision
    `9fe0c342f0d4bb8c`.
- **R12.a** A test that the old "stale selection" text stays in `SKILL.md` and the new `expect_revision` sentence is
  there.

## Approach

- **First step:** make `tests/fixtures/render_hashes.json` with today's code (R10.a).
- `render.py`: `_basis(view)` takes a name or a direction (R1). `render()` gets `transparent`, `highlight` and
  `style`, with the old path unchanged when they are empty and `shaded`. Transparent parts: one more buffer like the
  references. Hidden edges: `_edges` returns the visible mask; hidden samples get the dash rule.
- `worker.py` `op_render`: checks names and face indices against the built parts (R7, R8), tessellates once, then
  renders each view. Returns `pngs` and `views` (R3), or today's fields.
- `server.py` `render_image`: argument shape checks (R8), `MAX_IMAGES_BYTES` (R9), one image per PNG. `_reply`
  takes a list of images.
- Tests: `tests/test_render.py` (renderer: R1, R4–R6), `tests/test_render_views.py` (MCP: R2, R3, R7–R10).
  Fixtures: `tests/fixtures/two_boxes.py`, `tests/fixtures/build_mark.py`, `tests/fixtures/render_hashes.json`.
- Docs: R12.

Alternatives rejected:

- A separate tool per feature: more tools for the agent to learn, same code.
- Perspective camera: the scale bar would be wrong.
- Highlight by dimming the other parts: the agent loses the part colors that the legend names.

## Boundaries

- **Always:** Keep the old output for old calls (R10). Build the model once per call.
- **Ask first:** A plugin update for the new skill text (G-plugin). A change to the viewer.
- **Never:** A GPU or a new dependency for rendering. A build log line in production code.

## Out of scope

- The same features in the viewer.
- Highlighting edges or joints. A focus box other than `parts`.
- Verifying several images in Codex.

## Open questions

(none: settled 2026-10-26, see the approval record)

## Approval record

2026-10-26 — owner: "Approve" (the spec as critiqued). Plugin: "Update": after 019, bump to 0.1.4 and update the
Claude Code and Codex plugin (G-plugin approved for this update only).

2026-10-26 — author change, for the owner to confirm: R5 highlight color `#E8590C` → `#FF00FF`. In the
robot arm images the orange was hard to tell from the turret (palette index 1, color-direction cosine 0.991);
magenta is at most 0.892 from every palette color.

2026-10-26 — owner: "magenta is fine". The R5 color `#FF00FF` is approved.
