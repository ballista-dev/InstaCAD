# 002: Viewer + selection

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** G-install for project npm packages and
Playwright Chromium (allowed for the overnight run, `docs/OWNER_QUESTIONS.md`)
**Related:** spec 001 (runner, tools), the approved mock `docs/mockups/v1/project/Main.dc.html` and `Narrow.dc.html`
(v4, 2026-10-23), `docs/OWNER_QUESTIONS.md` rows "Which viewer tools?", "Where does the user type prompts?",
"Viewer layout?", "Where does history go?". Critique: `docs/review/002-spec-codex.md`. Next: 003 snapshots, 004
params + gizmo, 005 joints.

## Why

The owner must see what the agent builds, and point at it. Today the agent can only send a PNG. This spec adds a
Three.js viewer that the MCP server process serves on localhost. The owner sees the model update when the agent
changes it, picks a part, face or edge, and then asks the agent about "this face" in the harness chat. The agent
reads the pick with `get_selection`.

## Assumptions

1. The MCP server process can also run an HTTP server (starlette + uvicorn, both already dependencies of `mcp`
   2.3.0) in the same anyio event loop as the stdio transport. — The research probe of 2026-10-23 saw `GET /health`
   answer during a live stdio session. T1 proves it in the repo.
2. Three.js from npm (`three`, exact version pinned in `package.json`) runs without a bundler as ES modules with an
   import map. — T2 proves it in Chromium.
3. Claude Code reports a client name in the MCP `initialize` request. — **Unverified** for Codex. When there is no
   name, the top bar says "Agent connected".

## Mock regions

| Mock region | This spec | Later spec |
|---|---|---|
| Top bar: logo, file name, revision, agent status | Built | — |
| Top bar: Undo, Redo | Shown, disabled | 003 |
| Top bar: Export ▾ | Built (STL, 3MF, STEP of the shown scene) | — |
| Top bar: Send to slicer | Shown, disabled | 008 |
| Toolbar: Select, Measure, Pick Part / Face / Edge | Built | — |
| Toolbar: Move, Rotate, Scale | Shown, disabled | 004 |
| Left: Parts section (color chip, name, per-part note) | Built | — |
| Left: Joints, References, History sections | Shown with an empty state, collapsible | 005, 006, 003 |
| 3D view, axis widget, selection card | Built | — |
| Bottom bar: zoom −/%/+, Fit, Iso/Front/Top/Right, Shaded/Wireframe/X-ray, Grid, cursor X Y Z | Built | — |
| Bottom bar: Snap | Shown, kept as a setting | 004 uses it |
| Right: Properties tabs Params, Part, Joints, Checks | Part tab built. The others show an empty state | 004, 005, 008 |
| Narrow (760 px): icon rail, properties under the view, bottom bar with dropdowns | Built | — |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | When `instacad-mcp` starts, it also serves the viewer on `http://127.0.0.1:<port>/`. The default port is 47800. If it is busy, the next free port up to 47819 is used. The server binds to 127.0.0.1 only. The HTTP server runs in its own task with its own error handling: a failed HTTP start or crash never stops the MCP tools. When stdin closes, both stop. | [Prop] | unit | — |
| R2 | Access control: the server makes a random token at start. The viewer URL carries it once (`/?t=<token>`). The page then sends it in an `X-InstaCAD-Token` header on every `/api/*` request, and in the `t` query value for the event stream. A request to `/api/*` (the event stream included) without the right token gets 403. `GET /` and the static files need no token. The page keeps the token in memory and removes `t` from the address bar. Every request must have a `Host` of `127.0.0.1:<port>` or `localhost:<port>` (else 421). A `POST` must have no `Origin` or the viewer's own origin (else 403) and a JSON content type. No route takes a file path from the browser. Static files come only from `instacad/viewer/`. | [Prop] | unit | — |
| R3 | Tools. `open_viewer(path?, params?, timeout?)`: with `path`, builds that model like `run_model` and publishes it. It returns `{url, port, model_path, revision, generation}`. It does not launch a browser. With no `path` and no scene yet, it returns `{url, port, model_path: null, revision: null, generation: 0}` and no error. `get_selection()` returns `{kind, part, index, hints, revision, generation, stale}`, or `{kind: null}`. Both return errors as in 001 (`path`, `build`, and the new code `viewer` when the HTTP server is down). `timeout` and `expect_revision` do not apply to `get_selection`. | [Prop] | unit | — |
| R4 | Publishing: only a successful `run_model` or `open_viewer(path)` publishes a scene. `measure`, `inspect`, `export` and `render_image` do not. A scene is published at once and in full: model path, params, revision, a new **generation** (a counter that goes up by 1 on every publish), and the per-part meshes and hints. A failed build does not change the scene. It sets a separate `last_error` with its model path. | [Prop] | unit | — |
| R5 | Live updates: `GET /api/events` is a server-sent event stream. Events carry only `{type, generation}` (`scene`, `error`, `selection`). On connect and on reconnect, the page fetches `GET /api/model`. On an event, it fetches again only if the generation is newer than the one it shows. A response with an older generation than the one shown is ignored. | [Prop] | unit, e2e | — |
| R6 | The viewer shows the scene: one mesh per part in the 001 part color, the part edges as lines, and a grid. The first scene is fitted to the view. A later scene keeps the camera. Replaced meshes are disposed. A notice says "Model updated by the agent" with the revision. With `bracket.py`, the new scene is on screen ≤ 1 s after `run_model` returns. With a 200k-triangle fixture, ≤ 3 s. | [Prop] | e2e | — |
| R7 | Mesh data: the worker tessellates each face on its own, so every triangle belongs to exactly one face by construction. Per part it returns float32 vertices, uint32 indices, a per-triangle face index, edge polylines with an edge index, and hints. All coordinates are model coordinates in mm. Face hints: `type` (`planar`, `cylinder`, `cone`, `sphere`, `torus`, `bspline`, `other`), `center`, `normal` (planar only, else null), `radius` (cylinder and sphere, else null), `area`, `size` (bounding box). Edge hints: `type` (`line`, `circle`, `other`), `length`, `center`, `radius` (circle only, else null). Tessellation: 0.05 mm linear, 0.2 rad angular (settings). | [Prop] | unit | — |
| R8 | Selection: in Pick Part, Face or Edge mode, a click picks the nearest visible hit under the pointer. A click is a press and release that moves less than 4 CSS px. A longer move is an orbit. For edges, the nearest edge within 6 CSS px of the pointer wins. In X-ray mode, the nearest hit wins too. The selected entity gets a highlight, and the selection card shows its hints. Esc or a click on empty space clears it. A click on a part in the Parts tree selects that part. The page posts the selection with its generation. The server rejects a selection whose generation is not the current one (409). The page then fetches the scene again and asks the user to pick again. | [Prop] | unit, e2e | — |
| R9 | Stale selection: after a new scene, the old selection is kept with `stale: true` and its old hints, and the highlight is removed. The card says that the selection is from an older build. | [Prop] | unit, e2e | — |
| R10 | View controls: orbit (left drag), pan (right drag), zoom (wheel); zoom − and + and a % label where 100 % is the Fit zoom; Fit; Iso, Front, Top and Right presets with the 001 view directions (Z up, front looks along +Y); Shaded, Wireframe and X-ray; Grid on and off; the cursor position in mm on the model surface under the pointer, blank over empty space. | [Prop] | e2e | — |
| R11 | Measure mode: the first click sets a point on a surface. The second click sets the second point and shows the distance and dX, dY, dZ in mm as a line with a label. A third click starts a new measure. A click on empty space does nothing. Esc clears it. | [Prop] | e2e | — |
| R12 | Export ▾ (STL, 3MF, STEP) exports the shown scene. The page sends the format and the shown generation. The server uses that scene's path, params, and revision as `expect_revision`. If the file changed since, the export fails with `stale_revision` and the page says so. The result lists the file paths. | [Prop] | unit, e2e | — |
| R13 | Part tab: name, color, bounding box size, volume, solid count, valid, closed, from the 001 data. The Parts tree shows a short note per part: "1 face" or "1 edge" when the selection is in that part. (005 adds "moving", 007 adds the part type.) | [Prop] | e2e | — |
| R14 | A failed build keeps the shown scene. A banner shows the model path, the error code, the message and the line. The next good scene removes the banner. | [Prop] | e2e | — |
| R15 | Accessibility: every control has a label. Focus is visible. Buttons, tabs, collapsible sections and the Parts tree work with the keyboard (Tab, Enter, Space, arrows in the tree). The selection card, the update notice and the error banner are `aria-live` regions. The selection is not shown by color alone (the card names it). | [Prop] | e2e | — |
| R16 | The layout matches the mock at 1440 × 900 and at 760 × 900 (regions, order, grouping). Each difference has a reason in `docs/review/002-mock-compare.md`. | [Prop] | e2e | — |
| R17 | The viewer makes no request outside its own origin. Three.js, `OrbitControls` and the fonts are served from the package. A wheel built with `uv build` contains every viewer file. | [Prop] | unit, e2e | — |

### Tiers

- **Tier 1:** R1–R10, R13, R14, R15 without arrow keys in the tree, R16 at 1440 × 900, R17. The spec reaches
  Verified on Tier 1 alone.
- **Tier 2 (build last):** R11 Measure, R12 Export ▾, R16 at 760 × 900 (narrow layout), arrow keys in the Parts tree
  (R15). A Tier 2 item that is not built keeps its control shown and disabled, gets a reason in
  `002-mock-compare.md`, and goes in the morning report as deferred: Export ▾ to 008, Measure to 004, the narrow
  layout to 009.

### Acceptance

- **R1.a** Given the server starts, when a test sends `GET /health`, then it answers `{"ok": true}`. Given port 47800
  is taken by another socket, then the server uses 47801 and `open_viewer` returns that URL.
- **R1.b** Given all 20 ports are taken, then `run_model` still works through a real MCP session, `open_viewer`
  returns the code `viewer`, and `doctor` reports `fail` for the viewer with a fix. Given stdin closes, then the
  process exits within 5 s.
- **R1.c** Given a worker build of 5 s is running, then `GET /health` answers within 0.5 s.
- **R2.a** Given no token, a wrong token, `Host: evil.example`, or `Origin: http://evil.example` on a POST, then the
  answers are 403, 403, 421 and 403. Given `GET /../pyproject.toml`, then 404.
- **R3.a** Given a real stdio MCP client session, when it calls `open_viewer` on `bracket.py`, then the URL answers,
  and `GET /api/model` returns the two parts, the same revision and generation 1.
- **R4.a** Given a shown model A, when `run_model` on model B fails, then `/api/model` still shows A, and
  `last_error` names B. When `measure` runs on B, then the scene is still A.
- **R5.a** Given the page shows generation 3, when a delayed response for generation 2 arrives, then the page still
  shows generation 3 (test with a route that delays the response).
- **R6.a** Given the viewer is open in Chromium, when the test edits `width` in a copy of `box_lid.py` and calls
  `run_model`, then within 1 s the scene bounding box has the new width and the notice shows the new revision. The
  camera position is the same.
- **R7.a** Given a fixture part with a hole (cylinder face), moved by (10, 20, 30) mm, then each triangle's face index
  points to a face whose hints match (triangle center inside the face's bounding box, type and radius equal).
- **R8.a** Given `bracket.py` and a face whose center the page projects to screen coordinates, when the test clicks
  there in Face mode, then the card and `get_selection` show that face, type `planar` and the expected normal. A
  drag of 20 px does not select.
- **R8.b** Given Edge mode and the screen point of an edge's midpoint plus 3 px, then that edge is selected, with a
  length equal to the hint within 0.01 mm.
- **R8.c** Given a selection posted with an old generation, then the server answers 409 and keeps the current one.
- **R9.a** Given a face is selected, when the model rebuilds, then `get_selection` returns `stale: true` with the old
  hints.
- **R10.a** Given each preset, then the camera looks along the 001 direction for that view (from the camera matrix in
  the page). Given Fit, then the zoom label says 100 %. Given + once, then the label is more than 100 %.
- **R11.a** Given two 10 mm cubes with a 10 mm gap along X, in the Front view, when the test clicks the centers of
  both front faces, then the label shows 20.00 mm ± 0.05 and dX 20.00.
- **R12.a** Given Export ▾ → STL, then one STL per part exists in `<model dir>/exports/` and the page lists the paths.
  Given the file was edited after the scene was shown, then the page shows `stale_revision`, and no file is written.
- **R13.a** Given `bracket.py`, when the test selects a part, then the Part tab shows the same volume as `measure`.
- **R14.a** Given a model with a syntax error, when `run_model` runs, then the old meshes stay, and the banner shows
  `syntax` and the line.
- **R15.a** Given keyboard only, the test can open Export ▾, switch the Properties tab, collapse a section and select
  a part in the tree. Every button has an accessible name.
- **R16.a** `compare-vs-mock` at 1440 × 900 and 760 × 900 lists no defect in regions, order or grouping.
- **R17.a** Given a full Playwright session (load, rebuild, select, measure, export), then every request URL has the
  viewer origin. Given `uv build`, then the wheel lists `instacad/viewer/index.html`, the Three.js files and the
  fonts.

## Approach

- **Server:** `instacad/viewer_server.py`, a starlette app run by uvicorn in the same anyio task group as
  `run_stdio_async()`. The uvicorn task is wrapped, so its errors go to stderr and do not cancel the group. Routes:
  `GET /` and static files from `instacad/viewer/`, `GET /health`, `GET /api/model`, `GET /api/events`,
  `POST /api/selection`, `POST /api/export`. A middleware checks the token, `Host` and `Origin` (R2).
- **State:** one `ViewerState` object in the server process: `scene` (path, params, revision, generation, parts),
  `last_error`, `selection`. Only `run_model` and `open_viewer` replace `scene`, in one assignment.
- **Worker additions:** a mesh step after the build (R7). Arrays go to the browser as base64 in JSON.
- **Front end:** plain ES modules in `instacad/viewer/` (`index.html`, `app.js`, `scene.js`, `ui.js`, `style.css`).
  No framework and no bundler. `three.module.js`, `OrbitControls` and the fonts are copied from `node_modules` into
  `instacad/viewer/vendor/` by `scripts/vendor.mjs`, and committed with their license files. Picking uses a Three.js
  raycaster on the meshes, and a screen-space distance test on the edge polylines.
- **Tests:** `tests/test_viewer_server.py` (pytest: HTTP, access control, MCP session), `e2e/*.spec.ts` (Playwright
  Chromium). The viewer state lives in the one server process, so the tests cannot start a second MCP client.
  `playwright.config.ts` starts `e2e/serve.py`. It is the single stdio MCP client of `instacad-mcp`. It also opens a
  test-only control port on 127.0.0.1 that takes a tool call as JSON (`POST /call {name, arguments}`), forwards it to
  the server and returns the result. It prints the viewer URL and the control URL. The control port exists only in
  the test helper, not in the product.

### Decisions (A/B/C)

| # | Question | Options | Choice | Why |
|---|---|---|---|---|
| D1 | How to build the front end | A: plain ES modules + import map, vendored files. B: Vite bundle. C: load Three.js from a CDN | A | No build step for the owner. C breaks R17 and G-net. B adds a toolchain for little gain at this size |
| D2 | How the viewer gets live updates | A: server-sent events + POST. B: websocket. C: polling | A | No new dependency (`sse-starlette` and starlette come with `mcp`). uvicorn needs an extra package for a websocket. C is slower. **This differs from the owner-overridable default "through a websocket"** in `docs/OWNER_QUESTIONS.md`. The effect for the owner is the same |
| D3 | Fonts | A: vendor Inter and JetBrains Mono from `@fontsource` (OFL). B: system fonts only | A | Matches the mock. Fonts load from the package, so no network |
| D4 | Which builds the viewer shows | A: every successful `run_model`, plus `open_viewer(path)`. B: only `open_viewer` | A | The owner sees the agent's work without an extra step. Other tools do not change the scene (R4) |
| D5 | Localhost security | A: token in the URL + Host and Origin checks. B: no checks (localhost only). C: OS user check | A | With B, any web page in the owner's browser can send requests to the server. C is not portable |

## Boundaries

- **Always:** bind 127.0.0.1 only; check the token, `Host` and `Origin`; serve every viewer file from the package;
  keep OCP out of the server process; keep stdout for MCP.
- **Ask first:** a new runtime Python dependency; any front-end framework.
- **Never:** a network call to a third party (G-net); an LLM or API key in the viewer; a GUI action that edits model
  code (only 004 writes `PARAMS`); a file path from the browser.

## Out of scope

- History and undo (003), parameter edits and the gizmo (004), joints (005), references and import (006), standard
  parts (007), print checks and the slicer (008), plugins (009).
- Opening the viewer inside the harness chat (MCP Apps).
- Launching a browser from the server.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable agreed with D1–D5
(D3 with a fallback: system fonts if vendoring stalls, recorded as a mock deviation). Required changes, all applied:

1. Tiers: Tier 2 (Measure, Export ▾, narrow layout, tree arrow keys) is built last. Verified needs Tier 1 only.
2. The e2e control channel: `e2e/serve.py` is the single MCP client and has a test-only control port.
3. R2: the token is needed only for `/api/*`. Static files need none. The page removes `t` from the address bar.
4. R3: `open_viewer()` with no scene returns generation 0 and no error.

Non-binding notes taken: on a 409 the page fetches again and asks the user to pick again; `render_image` and the
viewer use the same mesh; `docs/ARCHITECTURE.md` says the URL token appears in the harness transcript.
