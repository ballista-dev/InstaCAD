# 001: Core engine + MCP server

**Status:** Verified (harness) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** G-install (uv: approved and done
2026-10-23, see ledger)
**Related:** `docs/OWNER_QUESTIONS.md` (interview 2026-10-23), critique `docs/review/001-spec-codex.md`. Next specs:
002 viewer, 003 snapshots, 009 plugins. This spec has no UI, so it has no mock.

## Why

Nothing else in InstaCAD can exist until the agent can build a CAD model from code and check its own work. This
spec gives Claude Code and Codex one MCP server. With it the agent can run a model file, see a picture of it,
measure it and query it, and export files to print. The viewer (002) and the plugins (009) build on this server.

## Assumptions

1. build123d 0.13.0 installs from wheels on Windows x64 and macOS arm64 with Python 3.12. It needs
   `cadquery-ocp-novtk>=8.0,<8.1` and `lib3mf`, and no compiler. Source: PyPI metadata, checked 2026-10-23. — T1
   (compatibility check) proves it on Windows. macOS stays **Unverified** until it runs on a Mac.
2. The MCP Python SDK (`mcp` 2.3.0, 2026-10-23) supports a stdio server whose async tools return text, structured
   JSON and PNG image content. — **Unverified** for 2.x. T1 checks it against the SDK docs for that version.
3. OCP 8.0 novtk has no VTK, so we draw the images ourselves: tessellate, draw a numpy depth buffer, then write the
   PNG with Pillow. — Speed is **Unverified**. T1 builds a prototype and R3.c measures it.
4. build123d 0.13 exports STL, 3MF and STEP. — The API names are **Unverified**. T1 checks them.
5. Model files are **trusted code**. They run with the owner's permissions, like any script the agent writes. The
   worker process stops crashes and hangs. It is not a security sandbox.

## Model file format

```python
from build123d import *

PARAMS = {"width": 40.0, "depth": 30.0, "wall": 2.0}

def build(p):
    return {"body": Box(p["width"], p["depth"], 20)}
```

- **Units:** millimetres. **Axes:** Z is up, X is right. The `front` view looks along +Y.
- **`PARAMS`:**
  - Exactly one top-level assignment in the file. It must be a literal dict: string keys, and values that are int,
    float, bool or str. NaN and inf are not allowed.
  - The parser reads it with `ast`, without running the file.
  - An override key that is not in `PARAMS` is an error. A value of the wrong type is an error, except that an int
    is accepted for a float.
  - Spec 004 will rewrite these values in place, so `PARAMS` must stay a plain literal.
  - Range, label and unit metadata are left to spec 004.
- **`build(p)`:**
  - It gets the effective parameters: `PARAMS` with the overrides applied.
  - It returns one shape (named `main`) or a non-empty dict of parts.
  - Part names must match `[A-Za-z0-9_-]+`.
  - Each part is one or more solids with a total volume > 0.
  - Anything else gives a structured error that says what was returned.

## Tool contract

All tools are async and never block the event loop. Each one accepts `timeout` (seconds, default 60, max 600) and
an optional `expect_revision`. Each one returns:

- `revision`: a hash of the source bytes and the effective parameters;
- `params`: the effective parameters;
- `log`: the model's stdout and stderr, cut to 20 kB;
- on failure, `error` = `{code, message, line?}`.

Error codes: `syntax`, `params`, `build`, `bad_result`, `timeout`, `worker_died`, `too_large`, `stale_revision`,
`path`, `export`, `part` (an unknown part name in `measure`, `render_image` `parts` or `export` `part`), `inspect` (an
exception raised by `expr`).

| Tool | Arguments | Returns |
|---|---|---|
| `run_model` | `path, params?` | per part: name, bbox (mm), volume, solid count, valid, closed |
| `render_image` | `path, params?, view?=iso, size?=800x600, parts?` | PNG + legend and scale bar in the image |
| `measure` | `path, params?, part?, other_part?` | bbox, volume, area, center of mass (all parts when `part` is left out). With `other_part`: the minimum distance, where 0 means touching or overlapping |
| `inspect` | `path, params?, expr` | the JSON result of the Python expression `expr`, evaluated in the worker with `parts` (a dict of name → shape) and build123d in scope. Example: `[f.radius for f in parts["body"].edges().filter_by(GeomType.CIRCLE)]` |
| `export` | `path, format(stl\|3mf\|step), params?, part?, out_dir?` | absolute file paths. Default: one file per part in `<model dir>/exports/` |
| `doctor` | — | versions and per-check status: `ok`, `warn` or `fail`, with a suggested fix |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R0 | A compatibility check proves on Windows that, with the pinned versions, these all work: the imports, building a box, tessellating it, the three exports, and an MCP stdio round trip that returns text, JSON and a PNG. The exact versions go in the ledger. | [Prop] | unit | — |
| R1 | `uv sync` creates the pinned environment (Python 3.12, build123d 0.13.0, mcp 2.x). `uv run instacad-mcp` starts a stdio MCP server. | [Prop] | unit | — |
| R2 | `run_model` follows the format and tool contract above. | [Prop] | unit | — |
| R3 | `render_image` draws the model correctly in all 7 views (`iso`, `front`, `back`, `left`, `right`, `top`, `bottom`). Each part gets its own color, and the image has a legend and a mm scale bar. | [Prop] | unit | — |
| R4 | `measure` follows the contract above. | [Prop] | unit | — |
| R5 | `export` writes files that read back with the right geometry. It writes to a temporary name and then renames the file, so a failed export leaves no file. | [Prop] | unit | — |
| R6 | `inspect` evaluates an expression against the built parts in the worker and returns JSON. A result that is not JSON becomes `repr` text. | [Prop] | unit | — |
| R7 | `doctor` reports the environment, and it still works when importing build123d fails. | [Prop] | unit | — |
| R8 | The worker stops failures from spreading. A crash, hang, `sys.exit`, `os._exit`, a print flood or an oversized result in a model never stops the server and never corrupts MCP stdout. All OCP work runs in the worker, and the server process never imports OCP. One worker runs at a time. | [Prop] | unit | — |
| R9 | Paths: tools accept absolute paths and paths relative to the server's working directory. A relative `out_dir` resolves against the model folder and must stay inside it. An absolute `out_dir` is used as given (model code is trusted). Paths with spaces and non-ASCII characters work. | [Prop] | unit | — |
| R10 | The server works from a real session through the project `.mcp.json`: in Claude Code (R10.a) and in Codex (R10.b). | [Prop] | harness | — |
| R11 | The repo has `examples/` with `box_lid.py`, `bracket.py` (two parts) and `filleted_plate.py` (fillets and 4 holes), and `docs/MODEL_FORMAT.md`, which describes the format and the tool contract. | [Prop] | unit | — |

### Acceptance

- **R0.a** On Windows x64, the compatibility check passes and the ledger records the Python, build123d, OCP, lib3mf
  and mcp versions. On macOS arm64 it stays Unverified.
- **R1.a** Given a clean clone and `uv`, when the owner runs `uv sync` and `uv run pytest`, then all tests pass on
  Windows x64.
- **R2.a** Given `box_lid.py` with `{"width": 50}`, when `run_model` runs, then the bbox of `box` is 50 mm in X and
  `params.width` is 50.
- **R2.b** Given a syntax error on line 7, then the error is `{code: syntax, line: 7}` and no exception reaches the
  client.
- **R2.c** Given `build` returns `None`, `{}`, a Face or a part with zero volume, then the code is `bad_result` and
  the message names what was returned.
- **R2.d** Given an unknown override key, or `"wide"` for a float, then the code is `params`.
- **R2.e** Given `PARAMS` assigned twice or built from an expression, then the code is `params`, with the line
  number.
- **R2.f** Given the file is edited between two calls, then the revisions differ. Given an `expect_revision` that is
  stale, then the code is `stale_revision`.
- **R3.a** Given an asymmetric L-shaped fixture (a 60 × 10 × 10 mm bar along X and a 10 × 10 × 40 mm post at +X),
  when `render_image` runs with `view=front`, then:
  - the pixels where the post must appear are the part's color;
  - the pixels to the left of the post and above the bar are the background;
  - a check on all 7 views confirms the post's side and height.
- **R3.b** Given a two-part model, then both part colors appear outside the legend area, and the scale bar's length
  in pixels matches its mm label within 2 %.
- **R3.c** Performance on the dev machine, recorded in the ledger:
  - Drawing a 200k-triangle fixture at 1024 × 768 (edges included) takes ≤ 1.0 s, median of 5 warm runs.
  - A full `render_image` call on `bracket.py` from a cold worker takes ≤ 5 s.
  - If a limit is missed, optimize. If it is still missed, record the numbers, mark R3.c `Failed` in this spec and in
    the morning report, and continue. The owner decides in the morning. Do not pass it with a note.
- **R4.a** Given two 10 mm cubes 5 mm apart, then the distance is 5.0 ± 0.01. Given touching cubes, then it is 0.
  Given an unknown part name, then the code is `part` and the message lists the valid names. Given
  `other_part` without `part`, then the code is `params`.
- **R5.a** For each format, export `bracket.py`, read the file back, and check:
  - 2 files;
  - each bbox within 0.05 mm (STEP) or 0.2 mm (STL, 3MF) of the source;
  - each volume within 0.1 % (STEP) or 2 % (STL, 3MF);
  - the meshes are closed.
- **R5.b** Given an export that fails partway, then no file with the final name exists.
- **R6.a** Given `filleted_plate.py`, when `inspect` runs the expression for circular edge radii, then it returns
  the 4 hole radii from `PARAMS`.
- **R7.a** Given a working environment, then every check is `ok`. Given an environment where importing build123d is
  forced to fail (test fixture), then `doctor` returns `fail` with a fix, and the server stays up.
- **R8.a** Each of these models returns the expected code, and the next `run_model` call works:
  - `while True: pass` with `timeout=2` returns `timeout` in ≤ 3 s;
  - `sys.exit(3)` returns `worker_died`;
  - `os._exit(1)` returns `worker_died`;
  - printing 10 MB returns `log` cut to 20 kB, and MCP still works;
  - a result over 200 MB returns `too_large`.
  - This is tested through a real MCP client session in the test suite, not by calling the functions directly.
- **R9.a** Given a model in `C:\…\mödel dir\` (a space and non-ASCII), then `run_model` and `export` work. Given a
  relative `out_dir="../.."` (outside the model folder), then the code is `path`.
- **R10.a** Run headless: `claude -p "<prompt>" --mcp-config <file>` (or the project `.mcp.json`) with the prompt
  "a 60 × 40 × 20 mm box with 2 mm walls and a lid". Then the agent uses the tools and an STL exists. Checked with
  `inspect`: the outside is 60 × 40 × 20 ± 0.1, the walls are 2 ± 0.1, and the parts are `box` and `lid`. Save the
  transcript in the ledger. Label it [Live] with the date only if a real harness session called the tools. Otherwise
  it stays Unverified.
- **R10.b** The same in Codex with `codex exec` and the MCP server configured. If it cannot run, it stays Unverified
  and is said so.
- R10 does not stop the spec from reaching Verified (unit).
- **R11.a** For `box_lid.py` with the defaults, `inspect` confirms the outside size, the cavity size, the wall and
  floor thickness from `PARAMS`, and the parts `box` and `lid`. Every example has all parts valid and closed, and at
  least 1 part.

## Approach

- **Layout:** package `instacad/` with these modules:
  - `server.py`: the MCP tools. Thin and async.
  - `params.py`: the `PARAMS` AST parser.
  - `runner.py`: the worker supervisor.
  - `worker.py`: build, tessellate, measure, inspect and export, all inside the worker.
  - `render.py`: the numpy rasterizer. It works on meshes and edge polylines from the worker.
  - `doctor.py`

  Also `tests/`, `examples/`, `pyproject.toml` (script `instacad-mcp`), `uv.lock` and `.mcp.json`.
- **Worker:**
  - A `multiprocessing` spawn context, one process per call. The target is a function you can import at module
    level, behind a `__main__` guard.
  - Its stdout and stderr go to temporary files at the OS file-descriptor level, so native output is caught too.
  - The result goes back over a `Pipe`. The parent waits on the pipe and on the process sentinel together, with a
    single deadline for the whole call.
  - On a timeout or a death the parent calls `kill()`, then cleans up the temporary files. The result size is
    capped. A lock makes sure only one worker runs at a time.
  - A warm pool can come later if R3.c needs it.
  - **Rejected:** `exec` in the server process, because it fails R8.
- **Dependencies:** build123d (with its OCP and lib3mf), mcp, numpy, Pillow. Dev: pytest, pytest-asyncio or anyio.
- **For 002:** the runner is a Python API, not only MCP tools. Its result keeps the per-part mesh (vertices,
  triangles, edge polylines, tolerance), so the viewer can show the same build that `run_model` reported. The 200 MB
  result cap is a setting, so tests can use a small cap.
- **Rendering:**
  - Orthographic camera, fixed light, flat shading in a numpy z-buffer.
  - Edges come from build123d edges, drawn with a depth test.
  - Pillow writes the PNG.
  - **Rejected:** matplotlib 3D (wrong draw order, slow), pyrender/OpenGL (needs a GPU context, fragile on Windows),
    VTK (not in OCP 8 novtk).

## Boundaries

- **Always:**
  - pin versions in `uv.lock`;
  - keep all OCP and model code inside the worker;
  - return errors as tool results;
  - use millimetres;
  - reserve stdout for MCP.
- **Ask first:**
  - a new runtime dependency that the Approach does not name. Dev-only test dependencies may be added without
    asking;
  - a change to the model file format or the tool contract after approval.
- **Never:**
  - InstaCAD's own code makes no network calls and writes nothing outside the model folder, `out_dir` and temporary
    files;
  - no change to the owner's global Claude Code or Codex config (that is spec 009, gate G-plugin);
  - no claim that model code is sandboxed.

## Out of scope

- Viewer, the viewer process state, selection and selected-face measurement (002); snapshots (003); `set_param` and
  `PARAMS` metadata (004).
- Joints (005); import (006); standard parts (007); print checks and the slicer (008); plugins (009).
- A real security sandbox for model code; a warm worker pool.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** The owner delegated spec approval to a Fable advisor for
the overnight run (`docs/OWNER_QUESTIONS.md`). Verdict: APPROVE WITH CHANGES. Required changes, all applied:

1. R3.c: a missed limit is recorded as `Failed` and the run continues, instead of Blocked.
2. R9: one `out_dir` rule. Relative resolves against the model folder and must stay inside. Absolute is used as given.
3. New error codes `part` and `inspect`. R4.a now expects `part`.
4. Dependencies named in the Approach. Dev-only test dependencies need no approval.
5. R10 wording: headless harness runs, [Live] only when a real session called the tools.
6. Disposition text in `docs/review/001-spec-codex.md` fixed (#3, #12, #14).

Fable's non-binding notes also taken: the runner keeps per-part meshes for 002, the result cap is a setting,
`exports/` in `.gitignore`, and `other_part` without `part` is a `params` error.

**2026-10-23 — Orchestrator clarification during implementation (no requirement changed):** R8 "one worker runs at a
time" means that model code runs in one process at a time. The runner also keeps one idle spare process that has
already imported build123d, and each call still uses a fresh process. Worker start-up (spawn and import) has its own
60 s limit and is not counted in `timeout`. Reason: a cold call takes about 3 s, so `timeout=2` would always fail,
and the viewer needs fast rebuilds. Codex code review findings 3 and 4 (`docs/review/001-code-codex.md`) flagged it.
The owner can review it in the morning report (decision 4).
