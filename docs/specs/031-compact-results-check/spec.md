# 031: Compact build results, one `check` tool, a located hint for a solid that is not closed

**Status:** Verified (unit, e2e) 2026-12-11; go/no-go met (15 %, 27 %, 13 % of the base bytes); harness check (R8) open, it needs the 0.3.0 release · Critiqued (Codex, 9 findings + 1 low), code review 2 rounds · Approved 2026-12-11 (owner: "Approve, keep both") · **Gates needed:** G-plugin (the skill text changes; installing the
new plugin into the owner's Claude Code or Codex config)
**Related:** overhaul plan row 031 (friction items F8, F12); 008 (print checks), 010 (viewer hint in every build
result), 021 (interference check), 030 (bought parts). Plan rows 041 (fit check) and 047 (skill v2) build on this.

## Why

Every build result goes into the agent's context. Today `run_model` on the dogfood models returns 8 to 13 kB of text
(measured below), on every call: 16 fields per part, many of them `null`, numbers such as `3.809264518842369e-15`,
and the same printer note once per printed part. The largest single item is not the model at all: the `log` carries
build123d's own INFO messages ("None context requested by fillet", one line per operation). On a long session this
costs tokens and time and hides the two facts that matter: did it build, and is anything wrong. To learn "is anything
wrong" the agent must also call two tools, `check_printable` and `check_interference`. And when a part is not closed,
the only message is "base is not a valid closed solid: its shared volumes may be wrong": nothing says where, or what
fixes it (F12). A beginner cannot fix that, and the agent guesses.

This spec makes the default build result short and complete (problems first), keeps today's full result behind
`detail="full"`, adds one `check` tool for print and overlaps, and gives a part that is not closed a hint with a
location and a fix.

## Measured today

Text reply of `run_model` (the `TextContent` JSON, `indent=1`), base commit `52f80a6`, Windows, scratch script that
calls `server.run_model` as the tests do; viewer not running:

| Model | Parts | Bytes | Bytes without indentation | `log` characters |
|---|---|---|---|---|
| `examples/box_lid.py` | 2 | 1 838 | 1 365 | 0 |
| `examples/overhaul-dogfood/esp32_enclosure.py` | 7 | 8 202 | 6 703 | 2 644 (build123d INFO lines only) |
| `examples/overhaul-dogfood/rc_car.py` | 14 | 10 724 | 7 831 | 758 |
| `examples/overhaul-dogfood/watch_movement.py` | 10 | 13 100 | 11 046 | 4 773 (one model `print`, rest build123d) |

Cause of the log noise [Code]: importing `instacad.server` creates the MCP server, which sets the root logger to INFO
with a stderr handler (checked: `logging.getLogger().level == 20` after `from instacad import server`). The worker is
a `spawn` child, which imports the parent's main module again, so the root handler exists in the worker too; the
worker sends fd 2 to the log file (`instacad/worker.py:26-43`), and build123d's INFO messages land in `log`.
**Unverified** for the installed `instacad-mcp` entry point (it imports the same module, so the same is expected);
T1 measures it.

## Assumptions

1. The client passes the tool result text to the model, so fewer bytes means fewer tokens. The MCP spec does not say
   whether a client gives the model `structuredContent` or the `TextContent` copy (read 2026-12-11, see Prior art).
   This spec shrinks both, so either way works. — Found wrong if a harness token count does not drop (R8).
2. The viewer never reads the tool reply: it gets the scene through `viewer.state.publish` before the reply is shaped
   [Code] `instacad/server.py:183-195`. So a shorter reply cannot change the viewer. — Found wrong if any e2e test
   fails after the change.
3. Agents read a problem list more reliably than they scan 16 fields per part for a `false`. — Not measured; the
   harness check (R8) is the only evidence this spec plans.
4. A part that is not closed always has at least one edge that does not have exactly two faces (that is how
   build123d's `is_manifold` decides it [Code] `.venv/.../build123d/topology/shape_core.py:513`, build123d 0.13.0).
   — Found wrong if a part has `closed: false` and the hint finds no edge; R5.c covers that case.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Build results (`run_model`, `open_viewer`, `set_params`, `set_placement`, `set_joints`, `set_reference`, `import_file`, `undo`, `redo`, `restore`) are compact by default and accept `detail`: `"compact"` (default) or `"full"` (today's result, unchanged except R3, R4 and the R5 field). The server checks the value itself and returns error `params` for any other value, before it reads, writes or builds anything | [Prop] | unit | — |
| R2 | Compaction changes only three things in the reply and passes every other field through as it is (for example `revision`, `params`, `joints`, `head`, `imported`, `snippet`, `generation`, `viewer`, `error`, `log`): (a) each part keeps `name`, `size` (mm, 2 decimals), `volume` (mm³, 1 decimal), `mass_g`, `printed_mass_g` when known, and the other fields only when they differ from the usual case (`kind` when not printed, `solids` when not 1, `valid`/`closed` when false, `standard`); no part field is `null`; (b) `references` become their names; (c) it adds `problems` and `checks` (R3a). The `viewer` envelope of 010 is kept whole, `url: null` included | [Prop] | unit | — |
| R3a | `checks` summarises the print and overlap checks of the same build call (never a later scene): `print`: `"ok"`, `"nothing to print"`, or the count of problems; `overlaps`: the pair count, plus `"incomplete"` with the count of pairs not checked, plus `"skipped"` with the reason. `problems` holds one plain sentence for each: a print message (not closed, not valid, bed fit, "fits only when rotated", "nothing to print"), the bed fallback warning, an overlap pair (`a` and `b` share N mm³), a pair not checked (with its reason), a part whose overlap volumes may be wrong, a skipped overlap check ("call check"). A build that succeeded is never reported as failed: there is no `ok` field in a build result; `error` alone means it failed | [Prop] | unit | — |
| R3 | The worker starts the model with Python logging as in a fresh interpreter (no handler inherited from the server's import), so `log` holds what a plain `python model.py` run would print: the model's `print`, native output, warnings, and log records at WARNING or above (Python's default), not build123d's INFO records | [Prop] | unit | — |
| R4 | `_reply` writes the text as `json.dumps(out, separators=(",", ":"))`; `json.loads(text) == structured_content`; images are kept | [Prop] | unit | — |
| R5 | A part that is not closed gets a hint with a location: the number of open edges (one face) and of edges shared by more than two faces, and the box around them, in the pose that check used (build: built pose; print checks: zero pose); and what it means (open edges: the surface has a hole; shared edges: shapes meet only along a line or at a point, so make them overlap into one volume or leave a gap). The hint is in the compact `problems`, in the print messages (`check`, `check_printable`) and in the overlap part warnings. Full parts carry `not_closed: {open_edges, shared_edges, near: {min, max}}`. If the edge scan fails or finds no edge, the message is today's sentence without a location, and the build or check goes on | [Prop] | unit | — |
| R6 | A new tool `check(path, params?, joints?, parts?, bed?, expect_revision?, timeout?, detail?)` runs the print checks (zero pose, as `check_printable`) and the overlap check (the posed parts, as `check_interference`) from one model load. `parts` limits the overlap pairs only (as `check_interference`, with its list rules and errors). Compact: `revision`, `params`, `joints`, `warnings`, `problems` (as R3a), `print: {ok, bed, not_printed, nothing_to_print?}`, `overlaps: {pairs: [{parts, volume_mm3}], pairs_tested, failed, part_warnings}`. Full: `print` is the payload of today's `check_printable` (`checks` contents) and `overlaps` today's `check_interference` payload, each without the shared fields `revision`, `params`, `joints`, `log`, `warnings`, which are at the top once | [Prop] | unit | — |
| R7 | The skill tells the agent: a build result without `error` is built and shown; read `problems`; after a change call `check`; ask `detail="full"` when it needs bboxes, centers of mass or mass notes, or call `measure` after a write instead of repeating the write | [Prop] | unit (plugin build), harness | G-plugin |
| R8 | Size target: see Go/no-go. Harness: one fixed Codex task, before and after, compares the session's tokens (described, not a gate) | [Prop] | unit, harness | — |

### Acceptance

- **R1.a** Given `box_lid.py`, when `run_model(path)` runs, then the reply has `problems` and `checks`, and no part has
  `bbox`; with `detail="full"` the parts have `bbox`, `center_of_mass`, `mass_note` as today.
- **R1.b** Given `detail="verbose"` on `set_params` over stdio, then the reply is error `params` naming both values,
  and the file, the history and the viewer scene are unchanged.
- **R1.c** Given a syntax error, then the compact reply equals today's error reply (`log`, `error`, `revision` when the
  runner gives it, `viewer`).
- **R1.d** Given `undo` and a `restore` that moves to a broken snapshot, then the compact reply keeps `head` and the
  error; given `import_file` of a solid and of a reference, then `imported` and `snippet` are kept.
- **R2.a** Given `esp32_enclosure.py`, then compact `mass_unknown` lists the four screws, no part field is `null`, and
  the printer note is not repeated per part.
- **R2.b** Given the viewer HTTP server could not start, then the compact `viewer` is `{url: null, connected: false,
  hint}` as 010 tests it today.
- **R3a.a** Given `overlap_pair.py` (or a fixture with two overlapping parts), when `run_model` runs, then there is no
  `error`, `checks.overlaps` is 1, and `problems` names the pair and its volume.
- **R3a.b** Given a scene overlap check where one pair raises (monkeypatched `shared_shape`) and no pair is found,
  then `checks.overlaps` says incomplete, 1 not checked, and `problems` names that pair and the reason; the same for
  a pair stopped by the scene time limit, and for a skipped check (too many pairs).
- **R3a.c** Given the rotated-bar fixture of `tests/test_print.py`, then `problems` says it fits only when rotated;
  given a model of bought parts only, then `checks.print` is `"nothing to print"`; given a bad `printer.json` bed,
  then the fallback warning is in the reply.
- **R3.a** Given a fixture that calls `logging.getLogger("build123d").info("lib-info")`, `logging.warning("own")`,
  and `print("hello")`, when it builds through the server, then `log` has `own` and `hello` and not `lib-info`; the
  same through `python -m instacad.server` over stdio, and a second call after it still works.
- **R4.a** Given `run_model` and `render_image` over stdio, then the text equals
  `json.dumps(structured_content, separators=(",", ":"))` and the image is still the second content item.
- **R5.a** Given a fixture part made of two boxes fused so that they touch along one edge, the test first asserts
  `is_manifold` is false (if it is not, the task picks another fixture: screw posts that touch a wall along a line, the
  F12 case). Then `problems` has one sentence naming the part, shared edges, and a box within 0.01 mm of the edge.
- **R5.b** The open-shell case is tested at helper level (`closed_hint` on a box shell with one face removed): open
  edges and the box of the hole. A model cannot return a shell (`bad_result`, no solids), so no tool test.
- **R5.c** Given `closed_hint` raises (monkeypatched), then the build succeeds and the message is today's sentence.
- **R5.d** Given a closed part, then `closed_hint` is not called (spy).
- **R6.a** Given the `CUBES` fixture with `params={"gap": -1}`, when `check(path)` runs, then `overlaps.pairs` has
  `a`/`b` with `volume_mm3` 100 ± 0.01, `print.ok` is true, and `problems` names the pair.
- **R6.b** Given the same arguments, then `check(detail="full")` `print` equals `check_printable`'s `checks` and
  `overlaps` equals `check_interference`'s payload, both minus the shared fields.
- **R6.c** Given a model with a saved joint pose and `joints={...}` as a trial, then overlaps use the trial pose and
  print checks the zero pose; `joints` in the reply is the effective value.
- **R6.d** Given `parts=[]`, a duplicate name, an unknown part, or a reference name, then the same errors as
  `check_interference` today.
- **R6.e** Given a stale `expect_revision`, then error `stale_revision`.
- **R7.a** Given `scripts/plugins.py build --public`, then the built skill mentions `check`, `problems` and
  `detail="full"`; `tests/test_plugins.py` passes.
- **Suites.** The tool inventory in `tests/test_mcp_session.py` (also read by `scripts/smoke_docker.py`) and the count
  in `tests/test_package.py` include `check`; tests and `e2e/weight.spec.ts` that read full fields pass
  `detail="full"`.

## Approach

- **Server** (`instacad/server.py`): a `detail` argument (plain `str`, checked by the server so the error is ours,
  R1); `_run` returns the scene `checks` and `interference` of its own call next to `out`, and a pure
  `compact(out, checks, interference)` shapes the reply at the end of the tool; `_reply` writes compact JSON (R4).
  The ten build tools pass `detail` through.
- **Worker** (`instacad/worker.py`, `main`): before the model runs, remove the root handlers and reset the root
  level to WARNING, as in a fresh interpreter (R3). The parent's import is what added them
  (`.venv/.../mcp/server/mcpserver/utilities/logging.py:19-39`, it configures INFO when logging is not configured).
- **Hint** (`instacad/worker.py`): `closed_hint(shape)` builds the edge-to-face map as build123d's `is_manifold`
  does, skips degenerate edges, counts edges with one face and with more than two, and returns the counts and their
  box (0.01 mm). Called only for parts with `is_manifold` false, inside `try`, from `op_build`, `check_parts` and
  `interference` (R5).
- **`check` tool**: a worker op `check_all` that returns `check_parts(zero, …)` and `interference(parts, names)`;
  server-side argument checks reuse those of `check_printable` (bed) and `check_interference` (parts).
- **Skill** (`plugin/skills/instacad/SKILL.md`): steps 2 and 9 and the print section.
- **Tests**: new `tests/test_compact.py`, `tests/test_check.py`; existing full-field tests pass `detail="full"`.

Rejected: an `ok` field on build results (an agent could read "not ok" as "not built" and not show the viewer, 010);
a fixed repair distance in the hint (the right overlap depends on the design); dropping `check_printable` and
`check_interference` now (see Open questions); a smaller `params` echo (the agent needs the effective values after a
trial); summarising the log (the model's own prints are the agent's debug channel).

### Prior art

| Choice | Platform docs | Other prior art | This spec |
|---|---|---|---|
| A verbosity argument, short by default | Anthropic, "Writing effective tools for AI agents" (2025-09-11, read 2026-12-11): a `response_format` enum, `"concise"` / `"detailed"`, and return high-signal fields only | — | R1, R2 |
| One tool for one job instead of several | Same article: consolidate tools that are used together (its examples merge three tools into one) and avoid overlapping tools | — | R6 |
| Structured content and its text copy | MCP spec 2025-06-18, Tools, Structured Content (read 2026-12-11): a tool that returns structured content SHOULD also return the serialized JSON as text; the spec does not say which one the model sees | — | R4, assumption 1 |
| Non-manifold detection | build123d 0.13.0 `Shape.is_manifold` (edge-to-face map, exactly two faces per edge) [Code] | OCCT `TopExp::MapShapesAndAncestors` | R5 |

## Boundaries

- **Always:** keep `detail="full"` equal to today's result except R3, R4 and the R5 field; keep the viewer path unchanged; error
  results stay as they are.
- **Ask first:** removing or renaming any existing tool; changing a field name in the full result.
- **Never:** compute the hint for a closed part; change what the print or overlap checks decide.

## Out of scope

- Fit and gap checks against a preset (041), print orientation and overhangs (043), skill v2 (047).
- A `detail` argument on `measure`, `mass_properties`, `bom`, `inspect`, `render_image` (their results are what the
  agent asked for).

## Open questions

- Settled 2026-12-11 (owner: keep both): keep `check_printable` and `check_interference` next to `check`. Plan: keep both this
  release, with "prefer `check`" in their descriptions, and remove them in 047 (skill v2) after one release. Removing
  now saves two tool descriptions in every session but breaks any saved prompt that names them.

## Go/no-go

`Go/no-go:` first, every acceptance test above passes (a smaller reply that loses a problem is a failure). Then the
compact `run_model` text reply (UTF-8 bytes of the text content) is at most 30 % of the base commit's for each of
`esp32_enclosure.py`, `rc_car.py` and `watch_movement.py`. Instrument: a pytest in `tests/test_compact.py` that calls
`run_model` over stdio (`python -m instacad.server`, as `tests/test_mcp_session.py`), viewer HTTP on, no page
connected, the fixture files and `printer.json` as in the repo. T1 measures the base commit the same way and writes
the three numbers into this spec before any code changes (the table above is the scratch-script number, for
scale only). Base commit `52f80a6` over stdio (T1, 2026-12-11): 8 258, 10 780 and 13 156 bytes, so the limits are
2 477, 3 234 and 3 946 bytes. `log` bytes are reported apart. The harness token count (R8) is described, not a gate.

## Verification plan

| Level | Command or check | Covers |
|---|---|---|
| unit | `uv run pytest` (full suite, alone); new `tests/test_compact.py`, `tests/test_check.py`; `tests/test_mcp_session.py` (inventory, stdio cases) | R1–R6, R7.a, R8 gate |
| e2e | `npx playwright test` (full suite, alone): the viewer is unchanged; `weight.spec.ts` on `detail="full"` | assumption 2 |
| CI | the `docker` workflow on the pushed commit (its smoke reads the tool inventory) | inventory |
| harness | One fixed Codex task (the ESP32 enclosure prompt of the dogfood) with plugin 0.2.1 and with the new build; compare the session's tokens and whether the agent read `problems`. Notes stay in `.private/` | R7, R8 |

## Approval record

2026-12-11 — the owner approved the spec as critiqued ("Approve, keep both"). Decision: `check_printable` and
`check_interference` stay this release, with "prefer `check`" in their descriptions; removal is for 047. Approving
the spec does not approve G-plugin (installing the new plugin): asked separately.
