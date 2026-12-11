# 001 tasks

Ordered by dependency. Check a box only after its verification has run.

`uv` below means the full path in the ledger header, because `uv` is not on PATH in the run's shell.

- [x] **T1** Compatibility check and project setup (R0, R1)
  - Acceptance: `pyproject.toml` pins Python 3.12, build123d 0.13.0 and mcp 2.x. `uv.lock` exists. `uv sync`
    works. `scripts/compat_check.py` imports everything, builds a box, tessellates it, exports STL, 3MF and STEP,
    reads them back, and does one MCP stdio round trip that returns text, JSON and a PNG. It prints the versions of
    Python, build123d, OCP, lib3mf and mcp. `uv run instacad-mcp` starts (a stub server is fine at this step).
  - Verify: `uv run python scripts/compat_check.py` (Windows x64); versions go in the ledger.
  - Files: `pyproject.toml`, `uv.lock`, `.python-version`, `scripts/compat_check.py`, `instacad/__init__.py`,
    `instacad/server.py` (stub), `.gitignore`

- [x] **T2** `PARAMS` parser (R2.d, R2.e)
  - Acceptance: `params.py` reads `PARAMS` with `ast` and applies overrides with the type rules in the spec. Errors
    carry the code `params` and a line number where there is one.
  - Verify: `uv run pytest tests/test_params.py`
  - Files: `instacad/params.py`, `tests/test_params.py`

- [x] **T3** Worker and supervisor (R8, R2.b, R2.c, R2.f)
  - Acceptance: one spawned process per call, stdout and stderr captured at the file-descriptor level, one deadline,
    `kill()` on a timeout, a result size cap, one worker at a time. Errors `syntax`, `build`, `bad_result`, `timeout`,
    `worker_died`, `too_large`. The server process never imports OCP. `revision` and `expect_revision` work.
  - Verify: `uv run pytest tests/test_runner.py`
  - Files: `instacad/runner.py`, `instacad/worker.py`, `tests/test_runner.py`, `tests/fixtures/*.py`

- [x] **T4** Tools `run_model`, `measure`, `inspect`, `export`, `doctor`, and paths (R2, R4, R5, R6, R7, R9)
  - Acceptance: the tool contract in the spec. Exports go to a temporary name and are renamed. Path checks give
    `path`. `doctor` works when the build123d import fails.
  - Verify: `uv run pytest tests/test_tools.py`
  - Files: `instacad/server.py`, `instacad/worker.py`, `instacad/doctor.py`, `tests/test_tools.py`

- [x] **T5** Renderer and `render_image` (R3)
  - Acceptance: 7 views, part colors, legend, scale bar, R3.a and R3.b pixel checks pass. R3.c timings meet the
    limits and go in the ledger.
  - Verify: `uv run pytest tests/test_render.py`; `uv run python scripts/bench_render.py`
  - Files: `instacad/render.py`, `instacad/worker.py`, `tests/test_render.py`, `scripts/bench_render.py`

- [x] **T6** Examples and format doc (R11)
  - Acceptance: `examples/box_lid.py`, `examples/bracket.py`, `examples/filleted_plate.py`, `docs/MODEL_FORMAT.md`.
    R11.a and R6.a checks pass.
  - Verify: `uv run pytest tests/test_examples.py`
  - Files: `examples/*.py`, `docs/MODEL_FORMAT.md`, `tests/test_examples.py`

- [x] **T7** Real MCP client tests and `.mcp.json` (R8.a, R9.a, R1)
  - Acceptance: the R8.a list runs through a real stdio MCP client session in pytest. The project `.mcp.json`
    starts the server.
  - Verify: `uv run pytest` (all)
  - Files: `tests/test_mcp_session.py`, `.mcp.json`

- [x] **T8** Harness check (R10) — orchestrator, not the worker
  - Acceptance: R10.a in headless Claude Code, R10.b in `codex exec`, with the result checked by `inspect`.
  - Verify: `claude -p … --mcp-config .mcp.json`; `codex exec …`; results in the ledger.
  - Files: none (ledger only)
