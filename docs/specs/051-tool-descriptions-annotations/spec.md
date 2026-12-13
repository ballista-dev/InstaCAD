# 051: Tool descriptions and annotations (Glama TDQS tier A)

**Status:** Verified (unit, CI, Glama) 2026-12-12: Glama TDQS **A, 4.4/5.0** across 24 tools, every tool A (was B, 3.4); harness tasks open · Approved 2026-12-12 (owner: "Approve") · **Gates needed:** G-push (release to `main`), G-plugin (the skill
text changes; installing the new plugin); G-install and G-net for the TDQS scorer (given 2026-12-12)
**Related:** 050 (Docker image for Glama), 031 (`check`, compact results), plan row 047 (skill v2, removes
`check_printable` and `check_interference`). Research notes are private.

## Why

Glama shows InstaCAD's Tool Definition Quality Score (TDQS) as tier B, 3.4 of 5; tier A starts at 3.5. The score is
made from the tool descriptions, schemas and annotations only. Three things hold it down. First, the worst tool
counts for 40 % of the description score, and `measure` is at 2.9. Second, 22 of 23 tools do not say when to use
them and when to use another tool. Third, no tool has annotations, so each description alone must say what the tool
changes, and most do not. The same gaps make a real agent pick the wrong tool (for example `measure` for mass, or
`open_viewer` for a rebuild). This spec rewrites the 24 descriptions to one pattern and declares annotations. No
tool is added, removed or renamed, and no result changes.

## Measured today

Glama, scored 2026-12-11 on 0.2.x (23 tools): overall 3.4 (B). Seven tools under 3.5: `measure` 2.9, `bom` 3.0,
`history`, `redo`, `restore` 3.2, `doctor` 3.3, `inspect` 3.4. Server dimensions: Disambiguation 4, Naming 4,
Tool Count 3, Completeness 4. Recomputed with the TDQS 1.2 formulas: mean 3.62, min 2.95, quality 3.35,
coherence 3.75, overall 3.47. `check` (0.3.0) is not scored yet.

## Assumptions

1. Glama's listing uses the TDQS 1.2 formulas: overall = 0.7 x (0.6 x mean + 0.4 x min of the tool scores) + 0.3 x
   coherence. The recomputed 3.47 fits the shown 3.4. — Found wrong if the score after the change does not move
   as the tool scores do.
2. An LLM does the rubric scoring, so two runs can differ. — The target has a margin (Go/no-go); found wrong if a
   rescan without changes moves a tool by more than 0.5.
3. Clients treat annotations as hints only (MCP spec). Declaring them changes no behavior of the server. — Found
   wrong if a client refuses or re-prompts a tool after the change (harness check).
4. A longer tool list text costs tokens in every session. — T1 measures the bytes of `tools/list` before and
   after; R7 limits the growth.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Every tool description starts with one sentence that has a verb, the thing acted on and the scope, and is not the tool name restated. No description names a spec number | [Prop] | unit | — |
| R2 | Every description has a usage line of the form "Use to ... . Not for ... (use `X`)." with at least one sibling tool named, as the table "Usage lines" gives it. A boundary between two tools is stated in both. No line gives an order rule ("always call first") | [Prop] | unit | — |
| R3 | Every description says what the call changes: the model file, a history step, files in `exports/` or `imports/`, the viewer scene, a started program; or that it changes none of these. Tools that build say that the model's Python code runs (not sandboxed) and that `timeout` stops it (default 60 s, max 600 s) | [Prop] | unit | — |
| R4 | Every description gives the result: its fields with units, or "the `run_model` result" plus the extra fields; and the error form `{code, message, line?}` with the codes that tool adds (for example `stale_revision`, `history`, `part`) | [Prop] | unit | — |
| R5 | Every tool declares `ToolAnnotations` with all four hints, with the values of the table "Annotations". Each tool also gets a `title` (2 to 4 words) | [Prop] | unit | — |
| R6 | No description contradicts its annotations. A tool with `readOnlyHint: true` writes no file and starts no program; a test proves it for each such tool | [Prop] | unit | — |
| R7 | The UTF-8 size of the `tools/list` result (`json.dumps` of the tools as `python -m instacad.server` returns them over stdio, `separators=(",", ":")`) grows by at most 35 % over the base commit `b5ac5ec` (the number is written into this spec in T1: 32 169 bytes, so the limit is 43 428), and no description is longer than 900 characters; a test asserts both | [Prop] | unit | — |
| R8 | Where an argument changes the result in a way the schema does not say, the description says it in one clause: `params` and `joints` are one-call trials and do not change the file; `expect_revision`; `other_part` needs `part` | [Prop] | unit | — |
| R9 | `plugin/skills/instacad/SKILL.md`, the tool table in `docs/MODEL_FORMAT.md` and the server `instructions` agree with the new boundaries (same sibling for the same job). No tool name changes. The public plugin copy is rebuilt with the release (`docs/RELEASING.md` steps 1-2) | [Prop] | unit (plugin build), harness | G-plugin |
| R11 | Usage lines follow the code, not a rough split (critique 3-5): `check` says which half uses which pose (print: zero pose; overlaps: the given `joints`) and that `parts` filters overlaps only; a skipped or incomplete overlap check in a build result points to `check`; `check_printable` / `check_interference` are for one half alone; `open_viewer` keeps spec 010's first-build cue (show `viewer.url` from the build result; call `open_viewer()` only when there is no URL; `open_viewer(path)` rebuilds); `export` (one file per part, any format, no program started) vs `send_to_slicer` (one 3MF of the printed parts in the zero pose, starts the slicer: only when the user asks to print); `measure` answers sizes, distances and per-part mass when known; `mass_properties` the assembly mass, center and inertia; `get_selection`: check `stale` and pass the revision on | [Prop] | unit, harness | — |
| R10 | The Glama target of Go/no-go | [Prop] | CI, then Glama (owner or agent reads the listing) | G-push |

### Acceptance

- **R1.a** Given `tools/list` over stdio, then no description matches `spec \d+`, and none equals its name or title
  (case and spaces ignored).
- **R1.b** Given `bom`, then its first sentence starts with a verb ("Build the model and list ..."); given `check`,
  it starts with "Run the print checks and the overlap check", not with a question.
- **R2.a** Given each of the 24 tools, then its description holds "Use " and "Not for" (or "not for") and the name of
  at least one other tool that exists in the inventory.
- **R2.b** Given `set_placement` and `set_reference`, `measure` and `mass_properties`, `undo` and `restore`,
  `export` and `send_to_slicer`, then each of the two descriptions names the other tool.
- **R3.a** Given `redo` and `restore`, then the description says the model file is overwritten with that step, that
  a change on disk is recorded first, and that no history step is deleted.
- **R5.a** Given `tools/list` over stdio, then every tool has `annotations` with four booleans equal to the table, and
  a `title` of 2 to 4 words.
- **R6.a** Given `get_selection` and `list_standard_parts`, when each runs over stdio in a temp folder with a model
  file, then no file in the folder tree is created or changed (names, sizes and hashes before and after), no worker
  is started for the call, and the viewer generation is unchanged.
- **R6.b** Given a tool with `idempotentHint: true` (the query tools, `doctor`, `export`), when it is called twice
  with the same arguments, then the second call changes no model byte, no history head or version, and no viewer
  generation (for `export`, the output files have the same bytes). Given `set_params` with the same values twice,
  the test records that the viewer generation moves (why it is `idempotentHint: false`).
- **R6.c** Given a tool with `readOnlyHint: false`, then its description does not hold "read-only" or "changes
  nothing"; given `readOnlyHint: true`, it does not hold "writes" or "records".
- **R7.a** Given the base commit's `tools/list` bytes (T1 writes the number here), then the new size is at most
  1.35 times it.
- **R9.a** Given `scripts/plugins.py build --public`, then the built skill names the same sibling for mass
  (`mass_properties`), for "ready?" (`check`) and for printing (`send_to_slicer`) as the descriptions do.
- **Suites.** The tool inventory tests (`tests/test_mcp_session.py`, `tests/test_package.py`,
  `scripts/smoke_docker.py`) pass unchanged: 24 tools, same names.

## Approach

- **Only `instacad/server.py` text and decorators**: each `@mcp.tool()` becomes
  `@mcp.tool(title=..., annotations=ToolAnnotations(read_only_hint=..., destructive_hint=..., idempotent_hint=...,
  open_world_hint=...))`; `ToolAnnotations` comes from `mcp.types`. The docstring stays the description.
- **One pattern** per description, in this order, 3 to 6 sentences:
  1. What it does (verb, thing, scope).
  2. "Use to ... . Not for ... (use `X`)."
  3. What it changes or does not.
  4. Result fields and units; errors.
- **Example, `measure`** (today: "Measure parts: bbox, volume, area, center of mass. With other_part: the minimum
  distance (mm)."):

  > Build the model and return each part's size: bbox {min, max, size} (mm), volume (mm³), area (mm²),
  > center_of_mass (mm) and the mass fields. With part and other_part: also distance, the smallest gap between the
  > two (mm; 0 = touching or overlapping). Use to confirm a size or a gap. Not for inertia or printed mass (use
  > mass_properties), overlaps between all parts (use check), or a value no tool returns (use inspect). Does not
  > change the model file; params and joints are one-call trials. Like every model tool it runs the model's Python
  > (timeout: default 60 s) and first records an edit made outside as a history step. Errors: {code, message,
  > line?}, e.g. part (unknown name), stale_revision.

- **A new test file** `tests/test_tool_definitions.py` for R1 to R8 over stdio `tools/list`; it holds the two
  tables below as data, so a later edit that breaks a boundary fails.
- **Docs and skill**: the lines that route between tools only (R9).

Rejected: renaming or merging tools (breaks saved prompts; 053); output schemas (052: more bytes in every session,
strict clients); a long "Args:" block in each description (repeats the schema: the Conciseness rule says to cut
what repeats structured fields); `readOnlyHint: true` on tools that can record a history step (see Open questions).

### Usage lines (R2)

| Tool | Use to | Not for (use) |
|---|---|---|
| `run_model` | build after each edit of the model file and read `problems` | saving a value (`set_params`); a check in another pose or bed (`check`). The agent writes the model file with its own file tools: there is no create or delete tool |
| `set_params` | save a PARAMS value in the file | a one-call trial (`params` on `run_model`); moving a part (`set_placement`) |
| `set_placement` | move, turn or scale a part that `build()` returns | an imported reference (`set_reference`); a joint pose (`set_joints`) |
| `set_joints` | save a pose | a one-call trial (`joints` on `run_model`, `check`) |
| `set_reference` | place an imported reference | a part (`set_placement`) |
| `history` | list the steps and get an id | going back (`undo`, `restore`) |
| `undo` | go back one step | several steps or another branch (`restore`) |
| `redo` | go forward after `undo` | a step by id (`restore`) |
| `restore` | jump to any step by its id from `history` | one step back or forward (`undo`, `redo`) |
| `open_viewer` | (as today: get the URL once; not only for the URL, `run_model` has it) | — |
| `get_selection` | read what the user picked when they say "this face" | listing parts (`run_model`); face data (`inspect` with the index) |
| `render_image` | look at the shape after a change | numbers (`measure`); the user's live view (`open_viewer`) |
| `measure` | confirm a size or a gap between two parts | inertia, printed mass (`mass_properties`); all overlaps (`check`); other values (`inspect`) |
| `mass_properties` | get center of gravity and inertia | plain sizes (`measure`); a parts list (`bom`) |
| `bom` | list what to print and what to buy, with masses | center of mass (`mass_properties`); a CSV file (`export` with `bom_csv`); the catalog (`list_standard_parts`) |
| `inspect` | read a value no other tool returns (hole radii, face normals) | bbox, volume, distance (`measure`); changing the model (edit the file, `set_params`) |
| `check` | confirm print and overlaps before you say it is ready, or in another pose or bed | sizes (`measure`). `run_model` already reports the same problems for its own build |
| `check_printable` | get every print-check field for one part | the usual check (`check`) |
| `check_interference` | get every overlap field (shared-volume bbox) | the usual check (`check`); a gap (`measure`) |
| `export` | write STL, 3MF, STEP or the BOM CSV for the user | printing now (`send_to_slicer`) |
| `send_to_slicer` | open the printed parts in the slicer | files only (`export`); the check alone (`check`) |
| `import_file` | bring a STEP or STL into the model folder | placing it after (`set_reference`); bought parts in the catalog (`list_standard_parts`) |
| `list_standard_parts` | find a bought part (servo, stepper, fastener) before you model it | the parts of this model (`bom`) |
| `doctor` | find why a tool fails (`worker_died`, `viewer`) or check a new install | checking a model (`check`) |

### Annotations (R5)

Reading used: `readOnlyHint` true only when the call writes no file and starts no program. Every tool that takes a
model path first records the file as a history step if it was edited outside ([Code] `instacad/server.py` `_run`,
`history`), so those are `readOnlyHint: false`, `destructiveHint: false` (they only add a step) and
`idempotentHint: true` (a second call adds nothing beyond that step). A tool that builds and publishes to the viewer is
not idempotent (the scene generation changes and a pick goes stale). No InstaCAD tool reaches the network itself:
`openWorldHint: false`, except `send_to_slicer`, which starts another program. The model file is Python that runs
with the user's permissions (R3 says so in each building tool); the hints describe InstaCAD's own effects, not what a
model file may do.

| Tools | readOnly | destructive | idempotent | openWorld | Reason |
|---|---|---|---|---|---|
| `get_selection`, `list_standard_parts` | true | false | true | false | Read server state or bundled data; `get_selection` also notes the client's name for the viewer (in memory) |
| `doctor` | false | false | true | false | Starts a fresh worker process (and its temporary log) to check the CAD import; changes no project file (critique 2) |
| `measure`, `mass_properties`, `bom`, `check`, `check_printable`, `check_interference`, `render_image`, `history` | false | false | true | false | Never change the model file; may add one history step for an outside edit. `inspect` runs the given expression as Python |
| `inspect` | false | true | false | true | The expression is the caller's own Python: it can write or reach other systems, so not idempotent and open-world (A1, 2026-12-12: the scorer flagged the earlier values as a contradiction) |
| `run_model`, `open_viewer` | false | false | false | false | As above, and each build publishes a new viewer scene: a repeat bumps the generation and makes the user's pick stale (critique 1). `open_viewer` with no path only returns the URL |
| `set_params`, `set_placement`, `set_joints`, `set_reference` | false | false | false | false | Overwrite values in the model file, but the earlier file stays in history (`undo` brings it back); the same values again add no step ([Code] `instacad/history.py:403`), but they rebuild and republish (stale pick), so not idempotent (critique 1). `destructiveHint: false` is the owner's choice (2026-12-12) |
| `undo`, `redo` | false | false | false | false | Overwrite the model file with another step; an unrecorded change is recorded first; no step is deleted. A second call moves again |
| `restore` | false | false | false | false | As `undo`; the same id again rewrites the file and moves the history version (critique 1) |
| `import_file` | false | false | false | false | Copies a file into `imports/`, never over an existing one; a second call makes `name_2` |
| `export` | false | true | true | false | Replaces earlier export files of the same name in the output folder |
| `send_to_slicer` | false | true | false | true | Replaces `<model>.3mf` in `exports/` and starts the slicer program |

### Prior art

| Choice | Platform docs | Other prior art | This spec |
|---|---|---|---|
| When-to-use line with the sibling named | tdqs.dev/dimensions/usage-guidelines (read 2026-12-12): 5 = when to use, when not, and the alternative; naming a sibling to mark a boundary earns full marks; order rules belong to the tool set | Glama's reviewer on `open_viewer` (Usage 5): it says when not to call it and names `run_model` | R2 |
| Verb + resource + sibling in the first sentence | tdqs.dev/dimensions/purpose-clarity (read 2026-12-12): 5 = specific verb and resource, distinguished from siblings; 4 = no sibling differentiation | — | R1, R2 |
| Annotations, and the description for the rest | tdqs.dev/dimensions/behavioral-transparency (read 2026-12-12): with annotations the bar is lower; a contradiction scores 1 and raises a flag. MCP spec 2025-06-18, Tools (read 2026-12-12): `annotations` are optional properties that describe tool behavior; clients MUST treat them as untrusted unless the server is trusted | MCP Python SDK 2.3.0 [Code]: `MCPServer.tool(title=, annotations=ToolAnnotations(...))`; hint defaults: readOnly false, destructive true, idempotent false, openWorld true | R5, R6 |
| Return fields in the description | tdqs.dev/dimensions/contextual-completeness (read 2026-12-12): without an output schema the description should say what the tool returns | — | R4 |
| No repeat of the schema | tdqs.dev/dimensions/conciseness-structure and parameter-semantics (read 2026-12-12): cut what repeats structured fields; schema coverage above 80 % already gives the baseline 3 | — | R7, R8 |
| Worst tool first | tdqs.dev/spec (read 2026-12-12): quality = 0.6 x mean + 0.4 x min; overall = 0.7 x quality + 0.3 x coherence; A >= 3.5 | — | R10 |

## Boundaries

- **Always:** keep the 24 tool names, arguments and results as they are; keep each annotation true to the code;
  state each boundary in both tools.
- **Ask first:** removing, renaming or merging a tool; `readOnlyHint: true` on a tool that can record a history
  step; running the TDQS CLI or hosted API (a new tool on the machine, tool definitions sent to a third party, a
  public report page).
- **Never:** write a description to please the scorer that is not true of the code; add order rules ("always call
  first"); put spec numbers, personal names or local paths in a description.

## Out of scope

- Output schemas (052). Tool merges and renames (053, with 047).
- The server `instructions` text beyond R9. The MCP Registry `server.json` description.
- Any change to what a tool does or returns.

## Open questions

- Settled 2026-12-12 (owner: "go with Fable's annotation proposals"): the nine query tools get `readOnlyHint: false`,
  `destructiveHint: false`, `idempotentHint: true` (they can add a history step and they run model code);
  `destructiveHint: false` for the `set_*` and history tools (history keeps every earlier file).
- Settled 2026-12-12 (owner: "score before releasing"): the TDQS score is measured before the push with the TDQS
  scorer (`mcp-tdqs` CLI or the hosted API), on the base commit and on the change. T1 finds out what it needs (a
  model key or a GitHub sign-in) and what it sends; a scored report gets a public page (tdqs.dev). This is G-install
  (a new tool) and G-net (our tool definitions to a third party): both given by the owner's words, for TDQS scoring
  of InstaCAD's own tool list only.

## Go/no-go

`Go/no-go:` the TDQS scorer, run twice on the base commit and twice on the change (same scorer version and model,
written in the build report). **Go** when both runs of the change give overall >= 3.6, no tool under 3.5 and no
"Annotation Contradiction" flag. **Inconclusive** when the two runs disagree on that, or a base run differs from
Glama's 3.4 by more than 0.2: the owner decides (more runs, or release and read Glama). **No-go** otherwise: the
tool reasons decide the next edit. After the release: Glama's listing, read once it shows 24 tools scored after the
release date, is recorded as evidence (it is not a second gate; Glama's formula is **Unverified**).

## Verification plan

| Level | Command or check | Covers |
|---|---|---|
| unit | `uv run pytest` (full suite, alone); new `tests/test_tool_definitions.py`; `tests/test_mcp_session.py` and `tests/test_package.py` (inventory unchanged); `tests/test_plugins.py` | R1–R9 |
| CI | the `tests` and `docker` workflows on the pushed commit (the Docker smoke reads the tool inventory) | inventory, R5 over the image |
| harness | One Claude Code or Codex session with the new build, before and after: the tools list loads; three fixed tasks on a jointed model: "how heavy is it, and does it fit the bed?" (expects `mass_properties` and `check`, print in the zero pose), "save it as a 3MF for later" on a one-part model (expects `export`, not `send_to_slicer`; code review 2), "show me what you built" (expects the build's `viewer.url`, no second build); record tool calls and the session's tokens | assumption 3, R2, R9, R11 |
| Glama | Read the listing and tool pages after the re-score; save them in the private notes | R10 |

## Approval record

2026-12-12 — the owner approved the spec as critiqued ("Approve"), with the annotation values corrected after the
critique (idempotence for building tools and `restore`; `doctor` not read-only). G-install and G-net for the TDQS
scorer given 2026-12-12; G-push and G-plugin asked at release.

Amendments: A1 (`amendment-A1.md`, 2026-12-12, `inspect` destructive true, idempotent false, open-world true): approved by the owner 2026-12-12.
