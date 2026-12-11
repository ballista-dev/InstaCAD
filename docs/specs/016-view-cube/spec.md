# 016: Clickable view cube

**Status:** Verified (e2e): `npx playwright test` 95 passed after the code review fixes (`e2e/viewcube.spec.ts` 8); `uv run pytest` 396 passed, Chromium, 2026-10-24 · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 002 (R10 view presets, the axis widget), 011 (layout, 960 px breakpoint, "every control reachable
by keyboard"), 014 (canvas bar). Owner request 2026-10-24 (Vibe CAD comparison; next session prompt in
`docs/OVERNIGHT_REPORT_2026-10-24.md` §5). Critique: `docs/review/016-017-spec-codex.md`. Code review: `docs/review/016-017-code-codex.md`.

## Why

The top-right corner of the 3D view has a 64 px box that only prints the view name ("ISO", "TOP", "3D"). It does not
show which way the model faces after an orbit, and only four views exist (Iso, Front, Top, Right). A view cube shows
the camera orientation at a glance and turns the camera with one click on a face, including the back, left and
bottom views that the viewer does not have today.

## Assumptions

1. A CSS 3D cube (six `<button>` faces in a `transform-style: preserve-3d` box, turned with the camera's rotation)
   is enough. No second WebGL renderer. — If a face does not take clicks where it is drawn in Chromium, R1.a fails.
2. The camera is orthographic and looks at `controls.target`, so only its rotation matters for the cube. — [Code]
   `instacad/viewer/scene.js:75-77`, `scene.js:190-200`.
3. The new views keep the existing frame: model Z up, `VIEW_DIRS` is the direction **from the target to the
   camera**, the front view looks along +Y. — [Code] `scene.js:2`, `scene.js:31-37`. The six-view screen
   directions in R2 were checked with the installed Three.js by the critic ([Test] in the review).

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The axis widget (`#axis-widget`, 64 × 64 px, top right of the view) becomes a view cube: six faces labelled **Front, Back, Left, Right, Top, Bottom**, orthographic CSS 3D (no `perspective`), same border and surface tokens as today. Its orientation matches the camera after a preset, an orbit, Fit and a new scene. A face whose outward model normal · (camera − target) ≤ 0.05 is not drawn and takes no clicks (`backface-visibility: hidden` plus `pointer-events: none`). A click on the cube never reaches the canvas (no pick, no measure point). | [Prop] | e2e | — |
| R2 | `VIEW_DIRS` gets `back` (0, 1, 0), `left` (−1, 0, 0) and `bottom` (0, −1e-4, −1) normalised. On screen (right, up): Front +X, +Z; Back −X, +Z; Left −Y, +Z; Right +Y, +Z; Top +X, +Y; Bottom +X, −Y. | [Prop] | e2e | — |
| R3 | The cube matrix is defined once. Cube-local axes: Right face = +x, Front = +z, Top = −y (CSS y points down). Basis `B` maps local (x, y, z) to model (x, −z, −y). `R` is the camera's world-to-view rotation only (no translation, no zoom). `F = diag(1, −1, 1)` flips view y to CSS y. The cube's `transform` is `matrix3d(F · R · B)`, written column-major. | [Prop] | e2e | — |
| R4 | Clicking a face calls `setGroup('view', <name>)` (the path of the bar presets), so the camera turns, the bar button of that view (if any) is pressed, the narrow View `<select>` shows it, and an orbit afterwards releases it (`checkPreset`, `scene.js:203`). Iso has no face: in Iso the bar's Iso is pressed and no face is pressed. | [Prop] | e2e | — |
| R5 | The cube is `role="group"` named "View cube" (the old `aria-hidden="true"` on `#axis-widget` is removed). Each face is a `<button>` named "<Face> view" with `aria-pressed`. A face is in the tab order (`tabindex="0"`) only while drawn (R1); otherwise `tabindex="-1"` and `aria-hidden="true"`. If the focused face stops being drawn, focus moves to the face of the new preset view, or, after an orbit, to the drawn face nearest the camera. Enter or Space activates a face. Hover and focus-visible states use the existing button tokens. | [Prop] | e2e | — |
| R6 | **Ways out of a face-on view and to every view (owner choice, after the Autodesk ViewCube and Onshape).** (a) In a face-on view (a preset face is pressed), four triangle buttons show on the four sides of the cube (Autodesk ViewCube). The triangle on a screen side goes to the view whose `VIEW_DIRS` vector is the model axis pointing that way on screen (for example in Front: up → Top, right → Right; in Top: up → Back). Each is named "<Face> view" plus its side, for example "Top view (up)", and is hidden in Iso and after an orbit. (b) Shift+1 … Shift+7 set Front, Back, Left, Right, Top, Bottom, Iso (Onshape), through `setGroup('view', …)`, read from `KeyboardEvent.code` `Digit1`…`Digit7`. They do nothing when focus is in an `input`, `textarea`, `select` or contenteditable element, or with Ctrl, Alt or Meta held. The toolbar help or the View group title lists them. (c) At ≤ 960 px the View `<select>` gets Back, Left, Bottom after Right. | [Prop] | e2e | — |
| R7 | At ≤ 960 px the cube stays hidden, as the axis widget is today (011 R10.a). | [Prop] | e2e | — |

### Acceptance

- **R1.a** Given `bracket.py` at 1440 × 900 in Iso, when the test clicks an interior point of each of Front, Right
  and Top (from each face's own `getBoundingClientRect` shrunk by 25 %), then the camera turns to that view each
  time; `elementFromPoint` at those points before the click returns that face. Back, Left and Bottom have
  `pointer-events: none` and `aria-hidden="true"`. After each click the selection and the measure points are
  unchanged.
- **R1.b** Given Iso, when the test orbits by a left drag of 200 px to the right, then the cube's computed
  `transform` equals `matrix3d(F · R · B)` computed in the test from the camera quaternion (tolerance 1e-6), and the
  drawn faces are the ones whose normal · (camera − target) > 0.05.
- **R2.a** For each of the six views, after `setView(name)`, the camera direction is within 0.01 rad of
  `VIEW_DIRS[name]`, and the screen projection of each model axis has the sign in R2 (axes not in R2 for that view
  project to under 1 % of the axis length).
- **R3.a** In each of the six views, the face of that view is the drawn face nearest the camera, and its text reads
  upright (its screen "up" points up).
- **R4.a** Given Iso, when the user clicks "Top view", then the camera direction equals `VIEW_DIRS.top`, the bar's
  Top and the cube's "Top view" are pressed. Given an orbit from Iso that shows Back, Left and Bottom (the test
  checks those three are drawn first), when the user clicks "Back view", then no bar button is pressed and "Back
  view" is pressed; after one more orbit, nothing is pressed.
- **R4.b** The tests that read the widget text (`e2e/layout.spec.ts:76,86`, `e2e/view.spec.ts:22,70`) now check:
  Iso → the bar's Iso pressed and no face pressed; Top → "Top view" pressed; after an orbit → nothing pressed.
- **R5.a** Given Iso, Tab through the cube visits exactly Front, Right and Top. Given focus on "Top view", when the
  user presses Enter, then the view is Top, only "Top view" has `tabindex="0"`, and it keeps focus. Given focus on
  "Right view", when the test orbits until Right is no longer drawn, then focus is on a drawn face.
- **R6.a** Given Front, the four triangles are visible with the names "Top view (up)", "Bottom view (down)", "Left
  view (left)", "Right view (right)"; clicking "Top view (up)" sets `VIEW_DIRS.top`, and then "Back view (up)" is
  shown and sets `VIEW_DIRS.back`. Given Iso or an orbit, no triangle is visible.
- **R6.b** Given Iso with focus on the page body, Shift+2, Shift+3 and Shift+6 set Back, Left and Bottom, and
  Shift+7 sets Iso. With focus in a Params input, Shift+1 does not change the view; Ctrl+Shift+1 does
  nothing to the view.
- **R6.c** At 960 × 900 the `<select>` has Iso, Front, Top, Right, Back, Left, Bottom; choosing Bottom sets
  `VIEW_DIRS.bottom`.
- **R7.a** 011 R10.a (`e2e/panels.spec.ts:267`) keeps passing: hidden at 960 px, visible at 961 px.

## Approach

- `instacad/viewer/index.html`: `#axis-widget` loses `aria-hidden`, gets `role="group"` and `aria-label`, and holds
  a `.cube` with six `<button class="cube-face" data-value="…">`; three `<option>`s in `#view-select`.
- `instacad/viewer/style.css`: a 40 px cube centred in the 64 px box, `transform-style: preserve-3d`, each face
  rotated and `translateZ(20px)` in local axes (R3), `backface-visibility: hidden`.
- `instacad/viewer/scene.js`: the three `VIEW_DIRS`; a new `onOrient(matrix)` callback from the controls `change`
  event and from `setView`, with `F · R · B` already built.
- `instacad/viewer/ui.js` / `app.js`: write the matrix and the drawn faces' `tabindex`/`aria-hidden`; a face click
  calls `setGroup('view', value)` and stops the event; `setGroup` also sets the faces' `aria-pressed`. Remove the
  `textContent` line (`ui.js:24`).
- e2e: new `e2e/viewcube.spec.ts`; update the four widget-text checks (R4.b).
- Rejected: a second WebGL scene in the corner (harder to make accessible and to click in tests); edges and corners
  (Tier 2).

### Tiers

- **Tier 1 (Verified needs this):** R1–R7.
- **Tier 2 (only if the owner asks):** the two Autodesk roll arrows (90° about the view direction: OrbitControls keeps
  +Z up on screen, so a roll needs its own camera-up handling); clicks on the 12 edges and 8 corners; a short turn
  animation.

## Boundaries

- **Always:** use `setGroup('view', …)`, so the bar, the `<select>` and the cube never disagree; keep every control
  reachable by keyboard (011).
- **Ask first:** changing the 002 view directions or the meaning of Iso; changing the bar layout beyond the option
  the owner picks; showing the cube at ≤ 960 px.
- **Never:** change `render_image` or any MCP tool in this spec.

## Out of scope

- `render_image` views Back, Left and Bottom.
- Edges, corners, animation (Tier 2); 90° roll arrows.

## Why the triangles (R6)

In a face-on view the four side faces are edge-on, so only the current face can be clicked. The R6 triangles (the
Autodesk answer) give the four neighbouring faces one click each; Shift+1…7 (Onshape) reach every view by keyboard.

## Open questions

(none)

## Approval record

2026-10-24 — owner: "1 + 4, approve 016 and 017". R6 = Autodesk ViewCube face triangles (1) + Onshape Shift+1…7
(4); citations in the reply of 2026-10-24 (help.autodesk.com 3ds Max "Change the Current View",
cad.onshape.com keyboard shortcuts). The cube stays hidden at ≤ 960 px (R7). Roll arrows moved to Tier 2 (author,
see Tiers).
