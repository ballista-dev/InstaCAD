# How InstaCAD works: shared state and checked writes

This page explains, for a reader who does not know the code, how the agent and the human edit one model without
breaking it. It is the source for the "how it works" part of a project website. Full detail:
[`ARCHITECTURE.md`](ARCHITECTURE.md). File and tool contract: [`MODEL_FORMAT.md`](MODEL_FORMAT.md).

## In one paragraph

The agent (Claude Code or Codex) and the human (in the viewer) change the same file: one build123d Python file per
model. Every write carries the revision that the writer saw. If the file changed since then, the write fails and
changes nothing. Before every write, InstaCAD saves a snapshot, so every change can be undone. The CAD work runs in a
separate worker process, so a crash or a hang in model code cannot stop the server.

## Diagram

```mermaid
flowchart TB
  subgraph Inputs
    A["Agent in Claude Code or Codex<br/>writes Python, calls MCP tools"]
    H["Human in the viewer (Three.js)<br/>picks, moves, edits sizes and joints"]
  end
  A -- "MCP over stdio" --> S
  H -- "HTTP + server-sent events<br/>127.0.0.1, token" --> S
  S["One server process (instacad-mcp)<br/>revision check · one lock per model · snapshot before write"]
  S -- "reads and writes" --> F[("Model file (.py)<br/>PARAMS · PLACEMENTS · JOINTS · REFERENCES · PART_INFO")]
  S -- "snapshot" --> Hs[(".instacad/history<br/>blobs + tree.json")]
  S -- "one fresh process per call" --> W["Worker process<br/>build123d / OpenCascade<br/>build · tessellate · measure · render · export"]
  W -- "scene, checks, images" --> S
  S -- "new generation" --> H
```

Plain-text version for places without Mermaid:

```
Agent (MCP tools) ──┐                       ┌── Human (viewer on localhost)
                    ▼                       ▼
        Server process: revision check, model lock, snapshot
                    │                 │
        Model file (.py)      Worker process (build123d, OpenCascade)
        + history tree        fresh per call, crash and hang safe
```

## The two input paths

| Path | What it can change | How |
|---|---|---|
| Agent | Anything in the model file | It edits the Python, or calls `set_params`, `set_placement`, `set_joints`, `set_reference`, `import_file`. Then `run_model` builds and checks |
| Human | Only values in the literal blocks: sizes (`PARAMS`), part positions (`PLACEMENTS`), joint values (`JOINTS`), reference placement (`REFERENCES`) | The viewer posts the change. The server rewrites only those bytes and rebuilds |
| Human to agent | Nothing directly | The human picks a part, face or edge. The agent reads it with `get_selection` and acts on "this face" |

The viewer has no language model and needs no API key. Requests that need new geometry go through the agent in the
chat (owner decision, 2026-10-23).

## The rules that keep the model safe

Each rule has its evidence. Labels are from `AGENTS.md`.

| Rule | What happens | Evidence |
|---|---|---|
| Revision check | The revision is a hash of the file bytes, the effective values and the imports. A write with an old `expect_revision` fails with `stale_revision` | [Test] `tests/test_runner.py::test_revision_follows_file_edits_and_expect_revision`, `tests/test_set_tools.py::test_review_expect_revision_on_writes` |
| Old viewer state is refused | A viewer write with an old scene generation gets HTTP 409 and writes nothing | [Test] `e2e/params.spec.ts` "R11.a", `e2e/joints.spec.ts` "R9.a" |
| Snapshot before every write | Every change, from the agent or the viewer, is a node in a history tree. Undo, redo and restore work on both | [Test] `tests/test_history.py`, `e2e/history.spec.ts` |
| Outside edits are kept | An edit made outside InstaCAD (the agent's own file write) is captured at the next call, as author `agent` | [Test] `tests/test_history.py::test_r3a_outside_edit_and_no_duplicate` |
| Write order | Blob, then `tree.json`, then the model file, each through a temporary file and a rename. A change in between stops the write | [Test] `tests/test_history.py::test_r6_change_while_temp_file_is_written`, `tests/test_set_tools.py::test_r4a_outside_change_between_capture_and_rename` |
| One lock per model | Capture, build and write for one model run one at a time | [Test] `tests/test_history.py::test_model_lock_serializes_same_model` |
| Only literal values change | The viewer and the `set_*` tools change only the bytes of the values. Comments and code stay the same | [Test] `tests/test_rewrite.py` |
| Bad values change nothing | A bad value fails before the write | [Test] `tests/test_set_tools.py::test_r5_bad_values_write_nothing`, `tests/test_rewrite.py::test_bad_values_raise_and_change_nothing` |
| A failed build keeps the old scene | The viewer keeps showing the last good model and shows the error | [Test] `tests/test_viewer_server.py::test_r4a_only_successful_builds_publish`, `e2e/scene.spec.ts` "R14.a" |
| Worker isolation | A crash, hang, `sys.exit`, print flood or endless output in model code stops only the worker | [Test] `tests/test_runner.py::test_worker_death`, `test_timeout_then_next_call_works`, `test_endless_output_is_stopped` |
| The server never loads the CAD kernel | So the server stays small and cannot crash in OpenCascade | [Test] `tests/test_runner.py::test_server_process_never_imports_ocp` |
| A stale pick is marked | After a rebuild, the old selection stays with `stale: true`. Faces have no fixed IDs in OpenCascade | [Test] `tests/test_viewer_server.py::test_selection_generation_and_stale`, `e2e/select.spec.ts` "R9.a + R13.a" |
| Viewer access | The server listens on 127.0.0.1 only, needs a random token, checks `Host` and `Origin` | [Test] `tests/test_viewer_server.py::test_r2a_access_control` |

## A typical round trip

1. The user asks: "Make a bracket for an SG90 servo."
2. The agent writes `bracket.py` and calls `run_model`. The worker builds it and returns parts, sizes, mass and
   checks. The viewer shows it.
3. The user drags the `wall` slider in the Params tab from 3 to 4 mm. The server checks the generation, saves a
   snapshot, rewrites `PARAMS`, rebuilds, and the viewer updates.
4. The user picks the top face and asks: "Put two M3 holes on this face."
5. The agent calls `get_selection`, gets the face center and normal, edits the code and builds again with the new
   revision.
6. If the user changed a value between steps 4 and 5, the agent's write gets `stale_revision`. The agent reads the
   file again and repeats the change.
7. The agent calls `check` (print checks and overlaps, with `problems`), then `send_to_slicer`. The 3MF opens in
   the slicer.

## Compared with a typed-operation CAD

Some agent CAD tools (for example Vibe CAD) keep a document of typed operations and give the agent one tool per
operation. InstaCAD keeps code as the source. The agent uses all of build123d, and the human edits only the values
that the code exposes. Comparison: [`research/vibe-cad-comparison.md`](research/vibe-cad-comparison.md).
