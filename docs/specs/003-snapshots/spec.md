# 003: Snapshots, undo and history tree

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none
**Related:** spec 001 (runner, `revision`), spec 002 (viewer, `ViewerState`, generation, access control), the
approved mock `docs/mockups/v1/project/Main.dc.html` (History section, Undo and Redo buttons),
`docs/OWNER_QUESTIONS.md` rows "Undo and history?", "Mock v1 rejected", "Where does history go?", and the default
"Agent and GUI editing at the same time". Critique: `docs/review/003-spec-codex.md`.

## Why

The agent and the owner both change the model. A bad change must be easy to take back, and the owner must see who
changed what. The owner asked for built-in snapshots of every change, undo and redo in the viewer, and a history
tree in the left sidebar where an undone branch stays and can be restored.

## Assumptions

1. The model file is the whole source of truth for a model (001 format; 004 and 005 add `PARAMS_META`,
   `PLACEMENTS` and `JOINTS` to the same file). So a snapshot of the file bytes is a full snapshot. — If a later spec
   adds state outside the file, that spec must add it to the snapshot.
2. The `params` argument of a tool call (001 overrides) is a one-call trial, not a change to the model. It is not
   in the history. A GUI parameter edit rewrites the file (004), so it is in the history.
3. The agent edits the model file with its own file tools, not through InstaCAD. So InstaCAD sees an agent change
   only at the next tool call on that file, or at the next GUI write. — Accepted limit.

## Mock regions

| Mock region | This spec |
|---|---|
| Top bar: Undo, Redo buttons | Built |
| Left sidebar: History section, collapsible, "History · N", newest last, author and time, current step marked, undone branch shown as an indented step | Built |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Store: each model `<dir>/<name>.py` has a history in `<dir>/.instacad/history/<name>/`. It has one blob file per distinct file content (named by its sha256), and `tree.json` with `version` (a counter that goes up on every change), `head`, and the nodes `{id, parent, sha, author, label, time, redo_child}`. `redo_child` is the child that head last came from or went to. | [Prop] | unit | — |
| R2 | Write order: the blob first, then `tree.json` (temporary name, then rename), then the model file (temporary name, then rename). A crash between steps leaves a state that R3 repairs at the next call. A `tree.json` that cannot be read is never replaced: the call fails with the new code `history`. The message names the file and gives the fix (move `.instacad/history/<name>/` aside). `doctor` does not check history. | [Prop] | unit | — |
| R3 | Capture: every InstaCAD operation on a model holds that model's lock from the read to the end. It reads the file bytes once, compares their sha256 with the head node, and, if they differ, adds a node as a child of head and moves head to it. The worker then builds exactly those bytes. The same content never adds a node twice in a row. A file change found this way has author `agent`, because the agent is the only other writer (documented in `docs/MODEL_FORMAT.md`). | [Prop] | unit | — |
| R4 | GUI writes (004, 005): first R3 captures any change already on disk (author `agent`). Then the write happens, and the new content is captured with author `you`. | [Prop] | unit | — |
| R5 | Labels: a tool call can pass an optional `note` (max 80 characters) that becomes the label of the node it creates. Without a note, a change that only touches `PARAMS` values gets `<key> <old> → <new>` (first two keys, then `+N more`). Other changes, and changes where either side's `PARAMS` does not parse, get `Edited <file name> (+A −D lines)`. A first capture gets `Opened <file name>`. | [Prop] | unit | — |
| R6 | Undo moves head to its parent. Redo moves head to its `redo_child`, or to the newest child when `redo_child` is not set. "Nothing to redo" means that head has no children. Restore moves head to any node. Each updates `redo_child` on the way, writes the node's content to the model file (R2 order), rebuilds the model and publishes the scene if the build succeeds (this extends 002 R4). If the build fails, head and the file stay at the new node, the scene stays, and the result has the error and the new revision. The rebuild uses no `params` overrides, so the scene matches the file. Undo at the root and redo at a leaf change nothing and return the code `history` with a message. A node whose blob file is missing makes undo, redo or restore fail with the code `history`, with the file name, and changes nothing. Just before the model file rename, the server reads the file sha again. If it changed since the capture, the call fails with `history` and writes nothing. | [Prop] | unit | — |
| R7 | Branches: a new node on a head that already has children starts a new branch. Old children and their subtrees stay and can be restored. Nothing is deleted. | [Prop] | unit | — |
| R8 | Before undo, redo or restore writes the file, R3 runs. So an uncaptured change on disk becomes a node first, and no content is lost. Undo then goes to the parent of that new node. | [Prop] | unit | — |
| R9 | MCP tools: `history(path)` returns `{version, head, nodes}` with every node. `undo(path)`, `redo(path)`, `restore(path, id)`. Each one follows the 001 contract and returns the new revision. | [Prop] | unit | — |
| R10 | HTTP: `GET /api/history`, `POST /api/undo`, `POST /api/redo`, `POST /api/restore {id}`. They act on the shown scene's model (resolved on the server; no path from the browser). Each POST carries the shown `generation` and the `head` the page shows. The server checks them **before** the R8 capture. A mismatch, or a POST when no scene is shown, gets 409 and changes nothing. All of 002 R2 (token, Host, Origin, JSON) applies. A change sends an SSE `history` event with the history `version`. The page fetches `/api/history` when that version is newer than the one it shows, and on connect and reconnect. This is separate from the scene generation. | [Prop] | unit, e2e | — |
| R11 | Viewer list: the History section shows every node. The main line is the path from the root to head, then on through `redo_child` to its leaf, newest last. Each other branch is shown right under the node where it splits off, indented one level per depth, and marked "undone branch". Siblings are in creation order. Each step shows the label and "Agent · 21:04" or "You · 21:09"; head shows "now" when it is the newest node. Head has `aria-current="step"`. The header shows "History · N" and collapses. | [Prop] | e2e | — |
| R12 | Viewer actions: Undo and Redo buttons in the top bar, disabled when there is nothing to do. Ctrl+Z (Cmd+Z on macOS) undoes. Ctrl+Shift+Z, Ctrl+Y and Cmd+Shift+Z redo. The shortcuts do nothing while focus is in an input, a select or a text area. Each history step is a button: Tab reaches it, Enter or Space restores it, a click restores it. After an update, focus stays on the same step if it still exists. | [Prop] | e2e | — |

### Acceptance

- **R1.a** Given a new model, when `run_model` runs, then `tree.json` has one root node with author `agent` and the
  label `Opened <name>`, and its blob exists.
- **R2.a** Given a `tree.json` with bad JSON, when `run_model` runs, then the code is `history`, and the bad file is
  unchanged.
- **R3.a** Given the file is edited outside InstaCAD and `run_model` runs, then a second node exists with author
  `agent`. Given `run_model` runs again with no edit, then there are still two nodes.
- **R4.a** Given an uncaptured agent edit E, when a GUI parameter write W happens, then E is a node by `agent` and W
  is its child by `you`.
- **R5.a** Given only `width` changes from 40 to 50, then the label is `width 40 → 50`. Given `note="Added lid"`,
  then the label is `Added lid`.
- **R6.a** Given A → B → C with head C, when `undo` runs twice, then the file bytes equal A and head is A. When
  `redo` runs, then the file equals B. Given B has a syntax error, then the result has the code `syntax`, head is B,
  and the scene still shows A.
- **R6.b** Given A with children B (older) and C (newer), when the test restores B, then C, then undoes, restarts the
  server and redoes, then head is C.
- **R7.a** Given A → B → C, undo to B, then an edit D, then the tree has B with children C and D, head D, and
  `restore(C)` makes the file equal C.
- **R8.a** Given head B and an uncaptured edit E on disk, when `undo` runs, then E is a node, and head moves to B.
- **R9.a** Through a real MCP session, `history`, `undo`, `redo` and `restore` give the results of R6.a and R7.a.
- **R10.a** Given a POST `undo` with an old generation or an old head, then 409, and the file bytes are the same.
  Given a failed build that captured a node, then the page's History list shows the node, and the scene
  generation is the same.
- **R11.a** Given the viewer at A → B → C, when the test clicks Undo, then the model rebuilds, the History list
  marks B as current, and C is still listed. Given Ctrl+Z, then the same. Given focus in a text input, Ctrl+Z does
  not undo.
- **R11.b** Given a root with three child branches and one nested branch, then every node is listed, the branches
  are indented by depth, and each "undone branch" step can be restored with the keyboard (Tab, Enter).

## Approach

- `instacad/history.py`: the store (pure Python, no OCP): `capture(path, author, note)`, `undo`, `redo`, `restore`,
  `tree`. One `anyio.Lock` per resolved model path serializes all operations on that model.
- `server.py`: each model tool calls `capture` under the model lock and passes the captured bytes to the runner.
  The 001 runner gets an optional `source` argument, so it builds those bytes instead of reading the file again.
- `viewer_server.py`: the R10 routes.
- Viewer: the History section and the Undo and Redo buttons in the existing modules.
- **Rejected:** git as the store (the model folder is often inside the owner's own git repo, and we must not write
  commits there); a SQLite store (JSON is enough for hundreds of nodes and is easy to read); a write-ahead journal
  (the R2 order plus the R3 repair cover a crash at any step).

## Boundaries

- **Always:** the R2 write order; capture before overwrite; keep every node.
- **Ask first:** deleting or pruning history.
- **Never:** write outside the model folder; touch the owner's git repo; replace an unreadable `tree.json`.

## Out of scope

- History across several model files at once (each model has its own tree).
- Pruning, squashing and naming of branches. A diff view between two nodes.
- Overrides from the `params` tool argument (Assumption 2).

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable agreed with the
rejection of Codex finding #1 (overrides stay out of the history) and with the partial #2 and #3. Required changes,
all applied:

1. R10: the generation and head check runs before the R8 capture. A POST with no scene gets 409.
2. R6: redo with no `redo_child` goes to the newest child.
3. R12: Cmd+Z and Cmd+Shift+Z for macOS.
4. R6 and R5: a missing blob fails with `history`. An unparsable `PARAMS` gives the "Edited" label.
5. R6: the rebuild after undo, redo or restore uses no overrides.

Non-binding notes taken: a sha check just before the rename (R6); the corrupt-tree message gives the fix; MCP writes
are `agent`, HTTP writes are `you`; a gizmo drag captures once at the end; tests use copies of the examples, and
`.instacad/` goes in `.gitignore`.
