# InstaCAD architecture

This page describes what is built. The specs in `docs/specs/` give the full contracts. Owner decisions are in
the owner questions file (private notes, see `AGENTS.md`).

## One process

The harness (Claude Code or Codex) starts one process: `uv run instacad-mcp`. This process does three things:

1. It is the **MCP server** on stdin and stdout (`instacad/server.py`, mcp 2.3.0 `MCPServer`). Stdout carries only
   MCP messages. All logs go to stderr.
2. It is the **viewer server** on `http://127.0.0.1:<port>/` (`instacad/viewer_server.py`, starlette and uvicorn in
   the same anyio task group). The port is the first free one from 47800 to 47819. A viewer failure never stops the
   MCP tools. When the harness closes stdin, both stop.
3. It **supervises the worker processes** (`instacad/runner.py`).

The server process never imports build123d or OpenCascade. The `doctor` tool checks this (`server_isolation`).

## Worker processes

All CAD work runs in a worker process (`instacad/worker.py`): building the model, tessellation, measuring,
`inspect`, export and the images for `render_image` (`instacad/render.py`, a numpy z-buffer, no GPU).

- Each call gets a **fresh process** (spawn). A crash, a hang, `sys.exit`, `os._exit` or a print flood in model code
  cannot stop the server.
- The runner keeps **one idle spare process** that has already imported build123d (about 3 s on Windows). A call
  takes the spare, and a new spare starts. So a warm call takes about 0.05 s.
- Model code runs in one process at a time. The user `timeout` starts when the request is sent. Start-up has its own
  60 s limit.
- The worker's stdout and stderr go to a temporary log file at the file-descriptor level. The tool result returns
  the first 20 kB as `log`. Above 50 MB of output, the worker is stopped (`too_large`).
- Replies come back over a pipe. The parent unpickles them with a filter that allows only builtins and numpy types.
- Model files are **trusted code**. They run with the owner's permissions. The worker is not a security sandbox, and
  child processes started by model code are not cleaned up.

## The model file

One Python file per model is the single source of truth (`docs/MODEL_FORMAT.md`). It has literal blocks that
InstaCAD reads with `ast`, without running the file:

| Block | Written by | Spec |
|---|---|---|
| `PARAMS` | the agent; values by the viewer and `set_params` | 001, 004 |
| `PARAMS_META` | the agent | 004 |
| `PLACEMENTS` | the viewer gizmo and `set_placement` | 004 |
| `JOINTS` | the agent; values by the viewer and `set_joints` | 005 |
| `REFERENCES` | `import_file` and the viewer | 006 |
| `PART_INFO` | the agent (kind, label, material, mass, note per part) | 012 |

The viewer changes only the bytes of these values or blocks. Every other byte stays the same.

The **revision** is a hash of the file bytes, the effective parameters, the effective joint values, the list of
files in `imports/`, the default material from `.instacad/printer.json` (left out when it is PLA, spec 012) and
the print settings `infill_percent` and `wall_mm` (only when both are valid, spec 020). Tools accept `expect_revision` and fail with `stale_revision` when it differs.

## Weight, BOM and the exploded view (specs 012–014)

- The worker computes each part's mass after a build or a measure: `PART_INFO` first, then the material table
  (`instacad/materials.py`, densities with sources), then the catalog mass of a standard part
  (`instacad/parts_catalog.py`). A printed part's mass is solid (an upper bound).
- `instacad/bom.py` (no build123d) groups the parts into BOM lines from the full-precision masses. A scene build
  carries its BOM, so the viewer's BOM tab and `bom` agree on one revision.
- The exploded view is a viewer-only transform (`scene.js`): each part group matrix is `T(offset) · preview`, with
  the offset from the posed boxes. `render_image(explode=...)` moves the shapes in the worker with the same rule.

## Interference check (spec 021)

- The worker tests the part pairs of the posed parts: a bounding-box test first, then `intersect` per pair, each
  pair in its own `try`. A scene build carries the result (`interference` in the scene, not in the `run_model`
  reply) with one mesh per shared volume, within limits (pairs, time, mesh bytes). `viewer_server.py` encodes
  those meshes as reference meshes.
- Isolate is viewer-only (`scene.js`): the other parts and the references are hidden, the pair is see-through in
  every display mode, the shared volume is a magenta mesh outside the picked objects, and hit tests use only the
  shown parts. A new scene isolates again when the same pair is still an interference.

## View cube and fullscreen (specs 016–017)

- The view cube is CSS 3D (six `<button>` faces), not a second WebGL scene. After each frame `Viewer.orientation()`
  gives the cube matrix `F · R · B` (camera rotation only; `B` maps the cube's CSS axes to model axes) and the model
  directions of the camera, screen up and screen right. `ui.js` turns the cube, keeps only the drawn faces in the tab
  order, and names the four face-on triangles. Every view change goes through `setGroup('view', …)`.
- `render_image` has the same seven views: Iso, Front, Back, Left, Right, Top and Bottom (`instacad/render.py`).
- Fullscreen asks the browser for fullscreen of `<main class="main">`; when the browser refuses (an embedded
  browser can), the page "fills the window": `.main` is `position: fixed` and the other regions are `inert`. The
  011 layout and `localStorage` are not touched.

## History

Every change to a model file is a snapshot (`instacad/history.py`), whether the agent or the viewer made it.

- Store: `<model dir>/.instacad/history/<name>/`, one blob per distinct content (named by its sha256) and
  `tree.json` (the nodes, `head`, a `version` counter, and `redo_child` per node).
- Write order: blob, then `tree.json`, then the model file, each through a temporary file and a rename.
- A change made outside InstaCAD (the agent's own file edit) is captured at the next InstaCAD call, with the author
  `agent`.
- Undo, redo and restore move `head` and write that node's content back. An undone branch stays and can be restored.
- One lock per model file covers capture, build and write.

## Viewer

The viewer is plain ES modules in `instacad/viewer/` (no framework, no bundler). Three.js 0.186.1, its controls and
the fonts (Inter, JetBrains Mono) are vendored in `instacad/viewer/vendor/`, so the viewer makes no request outside
its own origin.

- **Scene:** only a successful `run_model` or `open_viewer(path)` (and undo, redo, restore) publishes a scene. Each
  publish increments a **generation** counter. A failed build keeps the old scene and sets `last_error`.
- **Mesh data:** each face is tessellated on its own (0.05 mm), so every triangle knows its face. Edges come as
  polylines. Face and edge hints (type, center, normal, radius, area, size, length) are in model millimetres.
- **Live updates:** `GET /api/events` is a server-sent event stream. Events carry only `{type, generation}` or a
  history `version`. The page then fetches `GET /api/model` or `GET /api/history`, and ignores older answers.
- **Viewer info:** `run_model`, `open_viewer`, `set_params`, `set_placement`, `set_joints`, `set_reference`,
  `import_file`, `undo`, `redo` and `restore` add `viewer: {url, connected, hint}` to every result, success or error
  (spec 010). `connected` is true while at least one authenticated event stream is open; it is only advice, because
  another browser also counts. With the HTTP server down, it is `{url: null, connected: false}`. The skill uses it to
  show the viewer once per task in the Codex app's in-app browser.
- **Selection:** the page posts a pick with its generation. The server refuses an old one (409). After a rebuild, the
  old selection stays with `stale: true`. The agent reads it with `get_selection`.

## Access control for the viewer

- The server binds to 127.0.0.1 only.
- At start it makes a random **token**. `open_viewer` returns the URL with `?t=<token>`. The page keeps the token in
  memory, removes it from the address bar, and sends it in the `X-InstaCAD-Token` header on every `/api/*` request.
  A request without the token gets 403.
- Every request must have the `Host` `127.0.0.1:<port>` or `localhost:<port>` (421 otherwise, against DNS rebinding).
  A POST must have no `Origin` or the viewer's own origin, and a JSON body.
- No route takes a file path from the browser. The server resolves the model from the shown scene.

**Note:** the viewer URL, with its token, appears in the harness chat transcript. On your own machine this is
acceptable. Anyone who has the URL can use the viewer while the server runs.

**Token rule (spec 010 R6):** the token stays only in live tool results, the browser and the URL given to the user.
Kept files (ledger transcripts, records, screenshots, logs, reports) write `?t=<token>` instead.
`scripts/plugins.py` redacts its records, and a test scans the private ledgers and reports when they are present.

## Tests

- `uv run pytest`: the Python kernel, the tools through real MCP stdio sessions, the viewer server.
- `npx playwright test`: the viewer in Chromium. `e2e/serve.py` is the single MCP client of the server under test and
  has a test-only control port.
