# 050: Docker image for Glama's checks

**Status:** Verified (CI) 2026-12-11: the `docker` workflow passes all four phases on linux/amd64 (23 tools; `run_model` box + lid; temp dir `/work/.tmp` as uid 10001; `docker diff` 10 changes, all under `/work`); a `phase1_timeout=0` run fails in phase 1 and leaves no container. Found by building: `libgl1` (OCP needs `libGL.so.1`) and an ezdxf font cache in `~/.cache` (now under `/work`). Codex critique (7 findings) and code review (8 findings) addressed. Open: R6 (owner, Glama Deploy) · Approved 2026-12-11 (owner: "Approve, build it") · **Owner request:** 2026-12-11 ("Yes, start the spec", after InstaCAD was
submitted to Glama) · **Gates needed:** G-push (owner OK for the ballista-dev repo, 2026-12-11).
**Related:** 032 (package, release), plan row 033 (macOS and Linux: this is the first Linux run), plan row 034 (CI).

## Why

InstaCAD was submitted to the Glama MCP directory on 2026-12-11. Glama lists a server only after it builds it from a
Dockerfile and its automated checks pass; awesome-mcp-servers requires a Glama listing. Without a working Dockerfile,
Glama infers one with AI, and "if the inferred Dockerfile fails to produce a working build, distribution is withheld"
(https://glama.ai/mcp/methodology, 1.3, read 2026-12-11).

## Assumptions

1. Glama builds the image in a Firecracker microVM, then introspects the server with `tools/list`, `resources/list`
   and `prompts/list`; it does not call tools (methodology 1.3, 1.4, 2.2). The transport it uses for open-source
   builds is not documented (Unverified). The image starts the stdio server, the transport InstaCAD has.
2. Glama's sandbox flags filesystem writes outside the declared working directory and outbound network traffic to
   hosts the manifest does not name (methodology 1.5). At start, InstaCAD binds its viewer on `127.0.0.1` (a port in
   47800–47819, inside the container only), starts one spare worker that imports build123d, and writes that worker's
   log with `tempfile.mkstemp` (system temp dir) [Code] `instacad/runner.py:106`, `instacad/viewer_server.py:511`. It
   makes no outbound calls.
3. On Linux the OCP wheel needs system libraries that `python:3.12-slim` lacks (for example `libGL.so.1`). The exact
   list is found by building the image (Unverified until T2).
4. There is no Docker on the owner's PC; installing it is G-install. GitHub's `ubuntu-latest` runners have Docker, so
   the image is built and checked in GitHub Actions.
5. `glama.json` names the GitHub users who may maintain the listing; Glama asks for it for organization-owned repos
   and lists it in its ranking checklist (https://glama.ai/mcp/faq). ballista-dev is a user account, so it is
   recommended, not required.
6. The image is for Glama's discovery checks and for trusted models. It does not confine what a model or a tool
   call writes: model files are Python run with the process's permissions, `export` accepts absolute output folders,
   and history is written next to the model [Code] `instacad/worker.py:63`, `instacad/server.py:662`,
   `instacad/history.py:52`. Its viewer is not reachable from the host (127.0.0.1 inside the container). Users keep
   the uvx install.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | `Dockerfile` at the repo root, for linux/amd64: base `python:3.12-slim` pinned to a digest; the Debian packages that the OCP import needs, found by building (no guessed list); dependencies installed from `uv.lock` exactly (`uv sync --frozen --no-dev --no-editable` into `/opt/venv`, uv pinned to 0.13.5, the version that wrote the lock); explicit `COPY` of the install inputs only (`pyproject.toml`, `uv.lock`, `README.md`, `LICENSE`, `instacad/`); a non-root user; `WORKDIR /work` and `/work/.tmp` owned by that user, `TMPDIR=/work/.tmp`; `CMD ["instacad-mcp"]` (stdio). | [Prop] | CI (R4) | — |
| R2 | `.dockerignore` denies everything, then allows the R1 inputs, so a new local file can never enter the build context. | [Prop] | CI (R4) | — |
| R3 | `glama.json` at the root, `{"$schema": "https://glama.ai/mcp/schemas/server.json", "maintainers": ["ballista-dev"]}` (recommended by Glama; not a gate). | [Prop] | unit | — |
| R4 | `.github/workflows/docker.yml`, by hand and on pushes to `main` that change any build or check input (`Dockerfile`, `.dockerignore`, `glama.json`, `pyproject.toml`, `uv.lock`, `instacad/**`, `examples/box_lid.py`, `scripts/smoke_docker.py`, the workflow): build the image, then `scripts/smoke_docker.py`. The smoke runs the default command with `docker run -i --network none --name <run id> <image>` (no `--rm`), with these phases, each with a deadline: (1) `initialize`, `tools/list` equal to the exact tool set, `resources/list` and `prompts/list` answered without error (what Glama's discovery calls); (2) separately, `run_model` on `examples/box_lid.py` copied into `/work` builds `box` and `lid` (proves OCP loads); (3) a second short container as the runtime user prints `tempfile.gettempdir()`, which must be `/work/.tmp`; (4) after the session, `docker diff` of the stopped container shows no persisted change outside `/work`. The script names the failed phase, prints the native import error if phase 2 fails, and removes its containers in cleanup, also after a timeout. The image's architecture and base digest are printed. | [Prop] | CI | G-push |
| R5 | `docs/TESTING.md` says how the image is checked and that it is not a user install route. | [Prop] | review | — |
| R6 | Owner steps after Glama approves the submission: in Glama's Admin → Dockerfile, use the repo's `Dockerfile` at the commit the `docker` workflow passed, then Deploy; record Glama's verdict (including how it treats the viewer's loopback port) and check that the listing is public on glama.ai. | [Prop] | harness (owner) | — |

### Acceptance

- **R1.a / R4.a** The `docker` workflow passes on GitHub: image builds; with `--network none`, phases 1 and 2 pass.
- **R1.b** Phase 3 gives `/work/.tmp`; phase 4 shows no persisted change outside `/work`. Limit, recorded: writes
  created and deleted during the session are not traced, and an outbound attempt that a library catches is not
  observed; `--network none` proves only that the tested calls work offline.
- **R4.b** A forced timeout (a deadline of 0 s for phase 1, run once by hand) names phase 1 and leaves no container.
- **R3.a** `glama.json` parses and names `ballista-dev` (`tests/test_package.py`).
- **R6.a** Glama shows InstaCAD publicly for the CI-tested commit.

## Approach

- Find the Debian packages by building in CI: start with none and add only what the phase-2 import error names.
- `scripts/smoke_docker.py` reuses the phase and deadline pattern of `scripts/smoke_install.py`.
- If Glama flags the loopback viewer port (R6), a later spec adds a headless switch for the container only; the uvx
  route keeps its viewer.

## Boundaries

- **Always:** pin Python 3.12; keep the uvx install as the user route; no new Python dependency.
- **Ask first:** installing Docker on the owner's PC (G-install); any change to Glama settings (owner's account).
- **Never:** publish an image to a registry (Docker Hub, GHCR) in this spec; put tokens in the image.

## Out of scope

A user-facing Docker install with a reachable viewer (needs a `0.0.0.0` bind and a port map: a security decision),
image publishing, macOS and Linux support in general (plan row 033), the full CI test matrix (plan row 034).

## Open questions

1. Which transport Glama's build test uses for open-source servers (stdio assumed).
2. Whether Glama counts the viewer's localhost listening port as a finding.

## Verification plan

CI (R4) on the public repo; unit for R3; the owner's Glama Deploy result for R6. Codex critique of this spec first.
