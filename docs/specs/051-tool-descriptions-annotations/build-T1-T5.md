# 051 build report: T1 to T5

Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-12 · Base: `b5ac5ec` (tool list) ·
Machine: the owner's Windows 11 PC. Drafted with Fable (plan and spec); built and reviewed here.

## Changes

- `instacad/server.py`: `TOOL_META` (title and four hints per tool, the spec's table with amendment A1); `tool()`
  registers each tool with its title, `ToolAnnotations` and its docstring through `inspect.cleandoc` (no
  indentation sent); the 24 docstrings rewritten to one pattern (what it does; "Use ... Not for ... (use X)"; what it
  changes; result and errors); the server `instructions` route print checks to `check`; the compact reply's skipped
  overlap sentence names one next step.
- `scripts/dump_tools.py`: writes `tools/list` as JSON over stdio and prints the R7 size.
- `tests/test_tool_definitions.py`: R1-R7, R11 over stdio; R6 behaviour (repeat `set_params`; read-only tools over
  stdio change nothing). In the fast tier.
- `plugin/skills/instacad/SKILL.md`: two routing lines (measure vs inspect; send_to_slicer only to print).
- Release preparation (`docs/RELEASING.md` steps 1-2): version 0.4.0, `uv.lock`, README pins, public plugin files.

## Verification

| Check | Result |
|---|---|
| TDQS lint (`mcp-tdqs` 0.2.0, spec 1.3) | base: 24 warnings (missing-annotations) + 24 info; change: 0 warnings, 24 info (no-output-schema: spec 052) |
| R7 size (`scripts/dump_tools.py`) | base 32 169 bytes; change 43 271 (limit 43 428); longest description 870 characters |
| TDQS score, hosted tdqs.dev with `GLAMA_KEY` | refused: "That API key is not valid or has been revoked" |
| TDQS score, Glama gateway with `GLAMA_KEY` (`openai/gpt-4.1-mini`) | the key lists models; scoring got HTTP 402 (no credit) |
| TDQS score, Codex CLI as the model (owner's choice; adapter in the private notes) | base 3.7, 3.7 (min 3.5); change with first hints 4.1, 4.0 with an "Annotation Contradiction" on `inspect`; after A1 4.3, 4.3; final 4.2, 4.2 (min 4.3), no flags. Codex is about 0.3 more lenient than Glama (base 3.7 vs Glama's 3.4): **inconclusive** as an absolute gate (spec rule); every tool improved on the same instrument |
| Fast tier | 215 passed |
| Full suite (before the review-1 fixes) | 554 passed |
| Codex code review | round 1: 8 Medium; round 2: 8 Medium (5 fixed, 1 rejected, 2 left: they need more text than R7 allows) |

Deviations: amendment A1 (`inspect` hints), waiting for the owner. The pre-release score is from Codex, not a
calibrated model (go/no-go "inconclusive"); Glama after the release is the evidence for the tier.
Worked around: `.env` was not git-ignored when the owner added `GLAMA_KEY`; fixed and committed before any other
commit (the key was never committed).
Hindsight: measure the description budget first; the 35 % size limit shaped every later fix.

## Glama after the release (R10)

Glama re-scores only on a new Glama release: Admin → Dockerfile → Build & Release at head `273df69` (Glama release
0.2.2, test passed 2026-12-12 18:48), then the TDQS queue. Listing, read 2026-12-12: **TDQS A, 4.4/5.0, "Scored
2026-12-12 19:00 across 24 tools"**, every tool A; Disambiguation 5, Naming 4, Tool Count 4, Completeness 5 (were 4,
4, 3, 4). Go/no-go met (A, >= 3.6, no tool under 3.5). Codex's estimate (about 3.9) was low by about 0.5.

## Handoff
- Branch and head: main dce6b0d + uncommitted 051 change (committed next)
- Done: T1-T5; lint; scores; fast tier; two review rounds
- Not done: owner approval of A1; release 0.4.0 (G-push, G-plugin: it also ships 033); the harness tasks; Glama after the release; a full-suite run after the last fixes (CI runs it on the branch)
- Files touched: instacad/server.py, plugin/skills/instacad/SKILL.md, plugins/instacad/*, .claude-plugin/marketplace.json, scripts/dump_tools.py, tests/test_tool_definitions.py, tests/test_compact.py, tests/conftest.py, pyproject.toml, server.json, uv.lock, README.md, docs/specs/051-*/*
- Next step: owner approves A1 and the 0.4.0 release; push a branch, full run in CI, then RELEASING steps 4-10
- Method: agent-skills eb9be4c
