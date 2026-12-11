# 017: Fullscreen view button

**Status:** Verified (e2e): `npx playwright test` 95 passed after the code review fixes (`e2e/fullscreen.spec.ts` 10; `uv run pytest` 396 passed; native fullscreen ran in headless Chromium, not skipped), Chromium, 2026-10-24. Codex in-app browser: Unverified · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 002 (canvas bar, Esc clears measure or selection), 004 (gizmo Esc), 011 (panel rail, layout,
`localStorage`), 014 (Explode popover Esc), 016 (view cube). Owner request 2026-10-24 (Vibe CAD comparison; next
session prompt in `docs/OVERNIGHT_REPORT_2026-10-24.md` §5). Critique: `docs/review/016-017-spec-codex.md`. Code review: `docs/review/016-017-code-codex.md`.

## Why

The 3D view shares the window with the top bar, the toolbar, the model tree and the properties panel. To look at a
model, or to show it to someone, the owner wants the view alone on the screen with one click, and back with one
click or Esc.

## Assumptions

1. The Fullscreen API (`Element.requestFullscreen`) works in Chromium on `localhost` after a user click. —
   Unverified for Playwright headless Chromium, the Codex in-app browser and the Claude desktop browser pane. An
   embedded browser can refuse it. R3 covers that.
2. The view region is `<main class="main">` (the 3D view and the canvas bar), [Code]
   `instacad/viewer/index.html:114-173`. The canvas bar stays, so zoom, Fit, views, Display and Explode still work.
3. Esc already has three owners: the gizmo cancels a drag in the capture phase ([Code] `scene.js:549`), the Explode
   popover closes on Esc ([Code] `app.js:1191`), and the page Esc clears the measure, else the selection ([Code]
   `app.js:1441`).

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The canvas bar gets a **Fullscreen** toggle button at its right end, named "Fullscreen", with `aria-pressed`. It shows at every width, including a wrapped bar at 360 px. | [Prop] | e2e | — |
| R2 | One state, `mode`: `off`, `native` or `fill`. Click when `off`: try `main.requestFullscreen()`; on success `mode = native`; when the API is missing or the promise rejects, `mode = fill`. Click when `native`: `document.exitFullscreen()`. Click when `fill`: `mode = off`. A `fullscreenchange` with no `fullscreenElement` sets `mode = off` (Esc, F11 or the browser's own UI). `aria-pressed` is `mode !== 'off'`. After an exit, focus goes to the Fullscreen button. | [Prop] | e2e | — |
| R3 | `fill` mode: `<main class="main">` gets `position: fixed; inset: 0` above the rest of the page, and every other region (top bar, toolbar, rail, tree, splitters, props) gets `inert`. The 011 layout state and `localStorage` are not touched, so hidden panels and widths come back as they were (shown widths may be recomputed by 011 R6 if the window changed size). | [Prop] | e2e | — |
| R4 | Esc order in `fill` mode: the gizmo drag cancel and the Explode popover keep Esc first (they already `preventDefault`); else Esc leaves `fill` and is consumed, so it does not also clear the measure or the selection. In `native` mode the browser takes Esc; the page Esc handler must not clear the measure or the selection on that same key press. | [Prop] | e2e | — |
| R5 | Entering and leaving (both modes) keeps the camera (position, target, zoom), the selection, the measure points, an attached gizmo, the joint preview and the Explode value: no rebuild, no `fit`. The renderer resizes through the existing `ResizeObserver`. A click on the button never reaches the canvas. | [Prop] | e2e | — |
| R6 | The selection card, the banners and the 016 view cube (when shown, > 960 px) stay inside the view rectangle in both modes. | [Prop] | e2e | — |

### Acceptance

- **R1.a** At 1440 × 900, 760 × 900 and 360 × 640, the button "Fullscreen" is visible and inside the window with
  `aria-pressed="false"`.
- **R2.a (native)** Given `bracket.py` in Chromium, when the user clicks "Fullscreen", then `document.fullscreenElement`
  is `.main`, `aria-pressed` is true, and the canvas CSS size equals the `.view` rectangle (±1 px; the pattern of
  `e2e/panels.spec.ts:43`). After `document.exitFullscreen()`, `aria-pressed` is false and focus is on the button.
  If headless Chromium refuses the request, this test is reported as skipped with the reason, and native mode stays
  **Unverified** in the spec status; the fill tests do not count for it.
- **R2.b** With `Element.prototype.requestFullscreen` stubbed to reject (and, in a second test, deleted), click →
  `mode = fill`, `aria-pressed` true; second click → `off`, `aria-pressed` false.
- **R3.a** Given non-default widths (tree 300, props 360) and the properties panel hidden (011 layout), in `fill` mode the
  `.main` rectangle equals the window rectangle (±1 px), the page has no scroll overflow, and the other regions are
  `inert`. After leaving, the panel widths, the hidden state, the rail `aria-expanded` values and the stored
  `localStorage` JSON equal their values before (exact).
- **R4.a** In `fill` mode with a selected face: Esc leaves `fill`, and the selection is still set. With the Explode
  popover open (narrow bar): the first Esc closes the popover and `fill` stays; the second Esc leaves `fill`.
- **R5.a** Three cases, each entering and leaving `fill` (and `native` when R2.a runs): (1) Top view, zoom 200 %, a
  measure with two points, Explode 0; (2) an attached Move gizmo, Explode 0; (3) `robot_arm.py` with an unsaved
  joint preview and Explode 40 %. Then the camera position, target and zoom, the measure points, the gizmo part,
  the part group matrices and the explode value equal their values before.
- **R6.a** At 1440 × 900 in both modes, the selection card and the view cube rectangles are inside the viewport
  rectangle; at 760 × 900, the selection card is.

## Approach

- `instacad/viewer/index.html`: `<button type="button" class="tbtn sm toggle" id="fullscreen" aria-pressed="false">`
  at the end of the canvas bar.
- `instacad/viewer/app.js`: the `mode` state and click handler (R2); a `fullscreenchange` listener; one Esc branch
  at the top of the existing document `keydown` handler (`app.js:1441`) for `fill` (R4), and a guard there that
  skips the clear when the key press left native fullscreen.
- `instacad/viewer/style.css`: `body[data-fill="true"] .main { position: fixed; inset: 0; z-index: 30; }`. No
  change to the 011 grid code.
- e2e: new `e2e/fullscreen.spec.ts`.
- Rejected: hiding grid children with CSS (the workspace tracks and the top bar stay, critique 2); fullscreen of the
  whole page (the panels stay); fullscreen of the canvas only (the bar and the overlays go).

## Boundaries

- **Always:** keep Esc order R4; leave the saved layout alone.
- **Ask first:** a keyboard shortcut (for example F); hiding the canvas bar in fullscreen.
- **Never:** write the fullscreen state to `localStorage` or to the model file.

## Out of scope

- A keyboard shortcut; auto-hiding the canvas bar.
- F11 browser fullscreen of the whole page (browser-dependent; R2 only listens to `fullscreenchange`).
- The Codex in-app browser check is a harness check (owner or agent), recorded in the ledger.

## Open questions

(none)

## Approval record

2026-10-24 — owner: "approve 016 and 017"; the canvas bar stays visible in fullscreen ("I say yes").
