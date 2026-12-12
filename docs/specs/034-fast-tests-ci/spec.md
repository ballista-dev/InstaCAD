# 034: Fast test tier and CI on Windows, Linux and macOS

**Status:** Verified (unit, CI) 2026-12-12: fast tier green on Ubuntu, Windows and macOS with every required test run; full run reaches pytest on both systems (5 failures listed for 033 and a line-ending fix) · Critiqued (Codex: 3 High, 4 Medium, 2 Low) · Approved 2026-12-11 (owner: "Approve, separate workflow") · **Gates needed:** G-push (the new workflow runs only after a push)
**Related:** overhaul plan row 034; 050 (the `docker` workflow, which must stay green); plan row 033 (macOS and Linux:
"fix what CI finds"); `docs/TESTING.md`; `AGENTS.md` verification levels and agent rules ("Test runs").

## Why

The full Python suite takes about 30 minutes on the owner's PC and runs nowhere else. So a change is either tested
for half an hour or not at all, the suite is never run on Linux or macOS, and a contributor's pull request gets no
check. Plan row 033 (macOS and Linux support) needs a machine that tells it what breaks. This spec adds a fast tier
that a developer runs in under 2 minutes, runs it on every push and pull request on three operating systems, and runs
the full suite every night.

## Measured today

Full suite with per-test times (`uv run --no-sync pytest --junitxml`, base `b32121b`, Windows, alone):
533 tests, 532 passed, 1 failed (`test_project_mcp_json_starts_the_server`: another session's server holds the venv,
os error 32), 33 min wall, 1 983 s of test time.

| Group | Tests | Test time |
|---|---|---|
| Six modules with no worker process (`test_rewrite`, `test_params`, `test_joints_math`, `test_printing`, `test_history`, `test_package`) | 186 | 4.6 s |
| All tests under 1 s | 305 | 10.1 s |
| A test that builds a model in a fresh worker | — | about 3.5 to 5 s each (the worker imports build123d) |

So a fast tier is the pure tests plus a small, chosen set of worker and MCP tests. The worker, the stdio session and
the viewer server are where Windows, Linux and macOS differ (`instacad/worker.py:26-43` Win32 handles,
`instacad/viewer_server.py:508`, `instacad/server.py:910`).

The CAD kernel has wheels for all three systems in `uv.lock` (`cadquery_ocp_novtk` 8.0.1.1.0: win_amd64,
manylinux_2_28 x86_64 and aarch64, macosx_11_0 x86_64 and arm64) [Code].

## Assumptions

1. The fast tier keeps its value with about 30 chosen worker and MCP tests. — Found wrong if a bug that the full
   suite catches on Windows is missed by the fast tier more than once.
2. GitHub-hosted standard runners cost nothing for a public repository, macOS and Windows included (GitHub Docs,
   "About billing for GitHub Actions", read 2026-12-11).
3. `schedule` runs on the default branch only, can be delayed or dropped at busy times, and is disabled in a public
   repository after 60 days without activity. **Unverified**: read through a summary of the GitHub Docs page, not the
   text itself. T4 reads the page before the cron is written.
4. macOS may fail today (no one has run InstaCAD there). That is 033's work, not this spec's.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | A registered pytest marker `fast` (`--strict-markers` on) selects the fast tier: every test in the six worker-free modules, plus a named list of required tests (`tests/fast_required.txt`, one test id per line) that cover what differs between systems: a worker build, a build error, a timeout, a worker crash, native (DLL) output capture, a path with spaces and non-ASCII, "the server never imports OCP", a stdio MCP session (tool list and one build), closing MCP stdin and freeing the viewer port, the viewer access control and the next free port, and the skill contract | [Prop] | unit, CI | — |
| R2 | `uv run pytest -m fast` is the documented command (with a synced venv: `uv run --no-sync pytest -m fast`); `uv run pytest` still collects every test that it collected before 034 (the same ids, checked against a saved list) | [Prop] | unit | — |
| R3 | A new workflow `tests` runs the fast tier on every push (any branch) and on pull requests, on `ubuntu-latest`, `windows-latest` and `macos-latest`: `uv sync --locked`, Node from `actions/setup-node` (for the JS parity test), `fail-fast: false`. A CI step reads the JUnit XML and fails the job if a required test (R1 list) did not run or was skipped. Windows and Linux must pass; macOS has `continue-on-error: true` until 033 makes it required. A newer fast run on the same branch or PR cancels the older one; full runs have their own group and are never cancelled by a push | [Prop] | CI | G-push |
| R4 | The same workflow runs the full suite every night on `ubuntu-latest` and `windows-latest` (`schedule`), and on demand (`workflow_dispatch`). Each job uploads its JUnit XML (`if: always()`, one artifact per system) and writes the failed and the 15 slowest tests to the job summary. Both jobs must reach pytest and report; test failures are listed, and they split into fixture failures (fixed in this spec, R6) and product failures (033 input) | [Prop] | CI | G-push |
| R5 | `docs/TESTING.md` and the `AGENTS.md` verification levels name the fast tier and the CI runs. The `AGENTS.md` "Test runs" rule (no edits to tracked files during a suite) applies to the fast tier too | [Prop] | review | — |
| R6 | Test fixtures that only work on Windows get a POSIX twin: the fake `claude`/`codex` launchers in `tests/test_plugins.py` and the fake slicer shim in `tests/test_print.py` write an executable shell script next to the `.cmd` (chosen by `sys.platform`). No product code changes for this | [Prop] | unit, CI | — |
| R7 | Workflow safety: `permissions: contents: read`, `actions/checkout` with `persist-credentials: false`, no secrets, third-party actions (`astral-sh/setup-uv`) pinned to a commit SHA; untrusted code runs only through `pull_request`, never `pull_request_target` | [Prop] | review | G-push |

### Acceptance

- **R1.a** Given a new test in `test_params.py`, then `pytest -m fast --collect-only` collects it; given a new test in
  `test_compact.py` with no mark, then it does not.
- **R1.b** Given `@pytest.mark.fsat`, then collection fails (`--strict-markers`).
- **R1.c** `tests/test_fast_tier.py`: every id in `tests/fast_required.txt` is collected by `-m fast`; an id that no
  longer exists fails the test (so a renamed test cannot drop out silently).
- **R2.a** `pytest --collect-only -q` after 034 gives the same ids as before 034 (list saved in T1 from `b32121b`
  plus the ids 034 adds).
- **R3.a** On the candidate branch: the Windows and Linux fast jobs pass and the required-test step finds every R1 id
  run and not skipped (Node present, so the parity test runs); the macOS result is recorded either way.
- **R3.b** A second push to the same branch cancels the running fast run; a dispatch of the full run is not cancelled
  by a push.
- **R4.a** A `workflow_dispatch` full run on the candidate branch reaches pytest on Linux and Windows, uploads two
  XML artifacts, and lists failures in the summary. A deliberately failing test (one-time, on the branch, reverted)
  shows in the summary and the artifact.
- **R6.a** On Linux CI, `test_install_clean_home` and `test_r2a_send_to_slicer_in_a_real_session` run with the POSIX
  shims (pass, or fail for a product reason that is listed for 033).
- **R7.a** The workflow file has the permissions, `persist-credentials: false` and the SHA pin (read in review).

## Approach

- `pyproject.toml`: `markers = ["fast: ..."]`, `addopts = "--strict-markers"`.
- `tests/conftest.py`: `pytest_collection_modifyitems` adds `fast` to the six worker-free modules and to every id in
  `tests/fast_required.txt`. One list, read by the hook, by `tests/test_fast_tier.py` and by the CI check (a small
  `scripts/check_junit.py`), so the three cannot drift. `test_project_mcp_json_starts_the_server` is not in it (it
  runs a second, syncing `uv run`).
- `.github/workflows/tests.yml`: job `fast` (three systems), job `full` (two systems; `schedule` and
  `workflow_dispatch`); `astral-sh/setup-uv` with `enable-cache: true`; `timeout-minutes` 20 and 75.
- Landing: push the branch `ci/034` (G-push), run `tests` there and the `docker` workflow by dispatch on that branch,
  then fast-forward `main`. The `docker` workflow, `scripts/smoke_docker.py` and the literal tool-set assertion in
  `tests/test_mcp_session.py` that it parses are not changed.

Rejected: a `slow` marker on 228 tests (a new test would be fast by default); choosing fast tests by measured time at
run time (a slow machine would change the tier); `pytest-xdist` (session-wide workers and a shared viewer port range;
later); adding the jobs to the `docker` workflow (see Open questions); Playwright in CI (its own spec); fault injection
for each required test (each required test already fails on its own regression; the CI check only proves they ran).

### Prior art

| Choice | Platform docs | Other prior art | This spec |
|---|---|---|---|
| Marker-selected tier | pytest docs, "Working with custom markers" and "How to mark test functions" (read 2026-12-11): register markers, select with `-m`, `--strict-markers` turns an unknown mark into an error | — | R1 |
| OS matrix, one entry allowed to fail | GitHub Docs, "Running variations of jobs in a workflow" (read 2026-12-11): `strategy.matrix`, `fail-fast`, the "experimental" pattern with `continue-on-error` per entry | — | R3 |
| uv in Actions | uv docs, "Using uv in GitHub Actions" (page dated 2026-12-03, read 2026-12-11): `astral-sh/setup-uv`, `enable-cache` | — | R3, R4 |
| Nightly run | GitHub Docs, "Events that trigger workflows", `schedule` (**Unverified**, assumption 3) | — | R4 |
| Workflow safety (R7) | GitHub Docs, "Security hardening for GitHub Actions": **Unverified** (not read yet; T3 reads it before the workflow is written) | the uv docs pin `setup-uv` to a commit SHA | R7 |
| Cost | GitHub Docs, "About billing for GitHub Actions" (read 2026-12-11): standard hosted runners free in public repositories | — | R3, R4 |

## Boundaries

- **Always:** the full suite stays the gate for a spec's verification (`AGENTS.md` levels); the fast tier is for
  quick checks and CI; the "no edits during a run" rule holds for both.
- **Ask first:** making macOS required; adding Playwright or Docker to the new workflow; any secret in a workflow.
- **Never:** skip or delete a test to meet the 120 s target without the owner; change the `docker` workflow, its smoke
  script or the tool-set assertion it parses; `pull_request_target`.

## Out of scope

- Fixing what macOS or Linux CI finds (033). Playwright in CI. Parallel test runs.

## Open questions

- Settled 2026-12-11 (owner: separate workflow): the owner's brief said "growing the docker workflow". Recommendation: a separate `tests` workflow, and
  the `docker` workflow unchanged. Reason: `docker` must stay green for Glama (`AGENTS.md`), it runs only when the
  image's inputs change (its `paths` filter), and a flaky or macOS test failure in it would read as "the image is
  broken". Alternative: add the `fast` job to `docker.yml` and widen its triggers.

## Go/no-go

`Go/no-go:` on the candidate branch, the Windows and Linux fast jobs pass with every required test run (R3.a), and the
full jobs reach pytest and report on both systems (R4.a). Target, not a gate until measured: `uv run --no-sync pytest
-m fast` at most 120 s wall on the owner's PC (Windows, venv synced, no other heavy job). T1 measures it three times
with PowerShell `Measure-Command` and reports the median and the spread; if the median is over 120 s, the owner
decides (trim the required list, or accept the time).

## Verification plan

| Level | Command or check | Covers |
|---|---|---|
| unit | `uv run --no-sync pytest -m fast` three times (timed); `--collect-only -q` with and without `-m fast` against the saved list; `tests/test_fast_tier.py`; full `uv run --no-sync pytest` once, alone | R1, R2, R6 |
| CI | `tests` on the branch `ci/034`: fast on three systems, one full dispatch on two, one red run on purpose; `docker` by dispatch on the branch | R3, R4, R6, landing |
| review | the workflow file, `docs/TESTING.md`, `AGENTS.md` | R5, R7 |

## Approval record

2026-12-11 — the owner approved the spec as critiqued ("Approve, separate workflow"): a separate `tests`
workflow; the `docker` workflow unchanged. G-push (the branch and `main` pushes) is asked separately.

Amendments: A1 (`amendment-A1.md`, 2026-12-11, full run verified on `main` after landing): approved by the owner
2026-12-11 ("Yes, push"), with G-push for `ci/034` and `main`.
