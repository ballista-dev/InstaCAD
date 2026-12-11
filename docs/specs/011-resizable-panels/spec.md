# 011: Resizable side panels, and side panels that stay beside the view

**Status:** Verified (e2e): `npx playwright test` 65 passed, `uv run pytest` 375 passed, Chromium, 2026-10-24 (Codex in-app browser and real touch: Unverified) · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 002 (layout shell, R16), the approved mock `docs/mockups/v1/project/Main.dc.html` and
`Narrow.dc.html`, `docs/OWNER_QUESTIONS.md` rows "Viewer layout?" and "Mock layout gap L1". Owner request
2026-10-24 (screenshot of the viewer at about 1170 px wide in the Codex in-app browser). Critique:
`docs/review/011-spec-codex.md`.

## Why

The owner opens the viewer in a harness side pane. Two problems:

1. The panel widths are fixed (tree 240 px, properties 300 px). The owner cannot make a panel wider or narrower.
2. At 960 px or less, the viewer changes to the "narrow" layout of spec 002: the tree is hidden behind a rail button,
   and the properties panel moves under the view. The owner must scroll down to reach Params. The owner wants the
   panels to stay beside the view at every width. The view gets smaller, not the panels. The owner hides a panel
   with a toggle when the view is too small.

This spec supersedes spec 002 R16 for the work area at both mock widths: the narrow layout (760 px) changes, and the
wide layout (1440 px) gets the icon rail and the dividers. It changes an approved mock decision. The owner asked for
it on 2026-10-24. The top bar, the toolbar and the canvas bar keep the mock layout.

## Assumptions

1. The viewer already resizes its renderer when the `.viewport` element changes size. — [Code] `scene.js:117` has a
   `ResizeObserver` on the viewport container. No change needed.
2. `localStorage` works in the Codex in-app browser and in Chromium for `http://127.0.0.1:<port>`. — **Unverified**
   for the Codex app. If it fails, the viewer uses the defaults each time (no error). Storage is per origin, so it
   includes the port: on a fallback port (47801–47819, spec 002 R1) the layout stored for port 47800 is not used.
   This is accepted.

## Terms

- **Stored width:** the width the user set for a panel (by drag or keyboard), kept in `localStorage`.
- **Shown width:** the width the panel has on screen. It is the stored width, except when the window is too narrow
  (R6).

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | A divider sits between the tree and the view, and one between the view and the properties panel. A drag on a divider sets the stored width of that panel. The pointer shows `col-resize` over a divider. The divider takes 6 px in the layout, and shows a 2 px accent line on hover, on focus and while dragging. On a coarse pointer (touch), the hit area is 16 px wide (it overlaps the panel and the view by 5 px each side); the layout width stays 6 px. A drag that starts on a divider never moves the camera, also when the pointer moves over the canvas. A drag ends on `pointerup`, `pointercancel` or `lostpointercapture`. Only the primary pointer starts a drag. | [Prop] | e2e | — |
| R2 | Stored width limits: tree 180–480 px, properties 260–560 px. A drag or key that would make the view narrower than 160 px stops at the width that leaves 160 px for the view, but never under the panel minimum. | [Prop] | e2e | — |
| R3 | A double-click on a divider sets the stored width of that panel to its default (tree 240 px, properties 300 px). | [Prop] | e2e | — |
| R4 | Keyboard: each divider is focusable, with `role="separator"`, `aria-orientation="vertical"`, `aria-controls` (the panel id), `aria-label` ("Resize model tree", "Resize properties"), `aria-valuemin` and `aria-valuemax` (the R2 limits) and `aria-valuenow` (the stored width). When the shown width is less than the stored width, `aria-valuetext` is "<stored> px, shown at <shown> px"; else "<stored> px". ArrowRight and ArrowLeft move the divider 16 px in that direction (tree divider: ArrowRight makes the tree wider; properties divider: ArrowLeft makes the panel wider). Home sets the minimum, End the maximum, Enter the default. Keys change the stored width, with the R2 rules. | [Prop] | e2e | — |
| R5 | The viewer keeps the layout in `localStorage` under the key `instacad.layout.v1` as JSON `{"tree": <px>, "props": <px>, "treeOpen": <bool>, "propsOpen": <bool>}`, written after each change (drag end, key, double-click, rail toggle). On load, a field that is missing, not a finite number or not a boolean gets its default. A number out of range is clamped to the R2 limits. A failed read or write (exception) is ignored. | [Prop] | e2e | — |
| R6 | At every window width, the rail, the tree, the view and the properties panel are side by side in this order, with the same top. The properties panel is never under the view. When the window gets narrower, the view gets narrower first. When the view would be less than 160 px, the shown widths of the shown panels are scaled by the same factor so that the view is 160 px. The stored widths do not change. The smallest supported window is 360 px wide; below that the work area can scroll horizontally. | [Prop] | e2e | — |
| R7 | An icon rail is always shown at the left edge, at every width. **Model tree** and **Properties** are toggle buttons with `aria-expanded` and `aria-controls`; they show or hide their panel. A hidden panel and its divider take no width (both grid tracks are 0). Both panels can be hidden at once; the view then takes all the width right of the rail. **History** is a plain button (no `aria-expanded`): it shows the tree if it is hidden, expands the History section if it is collapsed, and scrolls the tree so that the History section is at the top (or as far as the tree can scroll). Esc no longer hides the tree (it is not an overlay any more). | [Prop] | e2e | — |
| R8 | Defaults on first load (no stored layout): both panels shown at their default widths, at every width. | [Prop] | e2e | — |
| R9 | The Params tab uses the one-column field grid of the wide layout at every width. The two-column narrow grid of mock gap L1 is removed, because the properties panel is now always a side column. | [Prop] | e2e | — |
| R10 | At 960 px or less these stay as today: the compact top bar (brand name and agent text visually hidden, short Slicer label, no file dir and revision), the Pick, View and Display dropdowns, hidden Snap and cursor, the hidden axis widget, and the compact selection card (`.card-area`, `.sel-card`, `.sel-hints`, `.sel-help`). Only the work-area layout changes. | [Prop] | e2e | — |

### Acceptance

Widths are measured with `boundingBox()` in CSS px, ±1 px.

- **R1.a** Given the viewer at 1440 × 900, when the test drags the tree divider 100 px to the right, then the tree
  is 340 px and the view is 100 px narrower. The renderer drawing buffer width (`canvas.width / devicePixelRatio`)
  and the camera aspect match the new view size.
- **R1.b** Given the same, when the test drags the properties divider 80 px to the left, then the properties panel
  is 380 px.
- **R1.c** Given a scene with a model at 1440 × 900, when the test presses on the tree divider, moves the pointer
  300 px to the right (over the canvas) and releases, then the camera position and target are unchanged.
- **R1.d** Given a drag in progress, when the test dispatches `pointercancel`, then a later pointer move changes no
  width.
- **R2.a** Given 1440 × 900, when the test drags the tree divider 600 px left, then the tree is 180 px; 600 px right,
  then 480 px.
- **R2.b** Given 1000 × 900, both panels at default, when the test drags the properties divider 400 px left, then
  the properties panel is 1000 − 48 − 240 − 12 − 160 = 540 px and the view is 160 px. A further drag left changes
  nothing.
- **R3.a** Given a tree at 400 px, when the test double-clicks the tree divider, then the tree is 240 px.
- **R4.a** Given focus on the properties divider at 1440 px, when the test presses ArrowLeft twice, then the panel
  is 332 px and `aria-valuenow` is 332. Enter gives 300, Home 260, End 560.
- **R4.b** Given 500 × 900 with both panels at default, then the properties divider has `aria-valuenow="300"` and an
  `aria-valuetext` that contains "shown at".
- **R5.a** Given the test sets the tree to 320 px and hides the properties panel, when the page reloads, then the
  tree is 320 px, the properties panel is hidden, and the Properties rail button has `aria-expanded="false"`.
- **R5.b** Given `localStorage` holds `{"tree": "abc", "props": 9999, "treeOpen": 1}`, when the page loads, then the
  tree is 240 px, the properties panel is 560 px, the tree is shown, and the page has no error.
- **R5.c** Given `localStorage.setItem` throws, when the test drags a divider, then the width changes and the page
  has no error.
- **R6.a** For each width 1440, 961, 960, 760 and 660: the rail, tree, view and properties panel have the same top
  and increasing x. At 1440, 961, 960 and 760 the panels have their stored widths. At 660 the view is 160 px.
- **R6.b** Given 500 × 900 with both panels at default, then the view is 160 px, the page has no horizontal scroll
  bar, and tree : properties = 240 : 300 (±2 %). When the viewport goes back to 1440 px, the panels are 240 and
  300 px.
- **R6.c** Given a 720 px CSS viewport with `deviceScaleFactor` 2 (as at 200 % browser zoom of 1440 px), then R6.a
  holds at 720 px.
- **R7.a** Given 1440 × 900, when the test clicks Properties in the rail, then the properties panel and its divider
  are hidden, the view is 306 px wider, and the button has `aria-expanded="false"`. A second click shows the panel
  again at its stored width.
- **R7.b** Given both panels hidden, then the view starts at x = 48 and ends at the window edge.
- **R7.c** Given a model with enough parts that the tree scrolls, the History section collapsed, the tree scrolled
  to the top and then hidden, when the test clicks History, then the tree is shown, the History section is
  expanded, and its top is within 4 px of the tree's top, or the tree is scrolled to its end.
- **R8.a** Given empty `localStorage`, at 760 × 900, then both panels are shown at 240 and 300 px.
- **R9.a** Given 760 × 900 with a model, then each param label is left of its input (same row).
- **R10.a** At 960 px: the Pick, View and Display dropdowns are visible, the axis widget is hidden, `.sel-help` is
  hidden. At 961 px: the button groups and the axis widget are visible.

## Approach

- `index.html`: add two `<div role="separator" class="splitter" tabindex="0">` elements to `.workspace`, one after
  `.tree` and one after `main`. Remove `aria-expanded` and `aria-controls` from the History rail button.
- `style.css`: the workspace grid becomes
  `48px var(--tree-col) var(--s1-col) minmax(0, 1fr) var(--s2-col) var(--props-col)` with the areas
  `rail tree s1 main s2 props`. JS sets the four variables: the shown width and 6 px, or 0 and 0 when the panel is
  hidden. The `.rail` and `.rail-btn` rules move out of the media query. Splitter rules: `cursor: col-resize`,
  `touch-action: none`, the hover, focus and drag line, and a `::before` hit area under `@media (pointer: coarse)`.
  In the `@media (max-width: 960px)` block, delete: the `.workspace` grid and `overflow-y`, the `.rail` placement,
  the `.tree` overlay rules, `.main { height: auto }`, `.view { height: 400px }`, the `.props` border and
  `[data-collapsed]` rules, and the L1 Params rules (`.field-grid`, `.field-row` and children). Keep the rest of the
  block (the R10 list).
- `ui.js`: replace the rail section with a layout section: one state object `{tree, props, treeOpen, propsOpen}`,
  load and save (R5), a `layout()` function that computes the shown widths from the `.workspace` width (R6) and
  writes the CSS variables and ARIA values, a `ResizeObserver` on `.workspace` that calls it, the splitter pointer
  and key handlers (R1–R4), and the rail handlers (R7).
- Tests: change `e2e/layout.spec.ts` (narrow test) and `e2e/params.spec.ts` (L1 test) to the new layout. Add
  `e2e/panels.spec.ts` for R1–R8 and R10.

Rejected: a resize library (one more vendor file for about 100 lines); CSS `resize: horizontal` (no keyboard support,
handle in the corner only); auto-hiding the panels at narrow widths (the owner asked the opposite).

## Boundaries

- **Always:** keep every control reachable by keyboard; keep the viewer free of requests outside its origin (002
  R17).
- **Ask first:** changing the top bar or toolbar layout; adding a vendor file.
- **Never:** move the properties panel under the view; hide a panel by itself because of the window width.

## Out of scope

- Resizing the canvas bar or the top bar.
- Moving panels (docking), or more than two side panels.
- Touch tests on a real device (R1 touch hit area is checked in Chromium with a coarse-pointer emulation only).
- The features of the Vibe CAD screenshot. They are listed in the reply of 2026-10-24 for the owner to choose from.

## Open questions

- Decisions taken by the author, for the owner to confirm at approval: the limits in R2, the 160 px view minimum in
  R2 and R6, R8 (both panels shown at first load, also at 760 px), and the rail at 1440 px (R7, needed so that the
  owner can hide a panel at every width).

## Approval record

2026-10-24 — owner: "approve 011". Approved as written, with the four author decisions (R2 limits, 160 px view minimum, both panels open on first load, rail at every width).
