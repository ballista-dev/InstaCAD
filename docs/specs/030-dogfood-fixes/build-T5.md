Status: done

# 030 T5 build report: full runs and code review

- Agent: Claude Code (desktop app), model claude-opus-5-5 · Dates: 2026-12-10 (paused), 2026-12-11 · Base: overnight/v1 c2517d0 (uncommitted) · Machine: owner's Windows 11 PC

## Changes
- `instacad/viewer/app.js` `doWrite`: after a successful write, the page reselects the old pick only while the server still holds that same pick (kind, part or reference, index, model file; stale is fine) and the page shows at least the generation the write published. Review round 1 (M1) and round 2 (R2-M1); see `docs/review/030-impl-codex.md`.
- `instacad/viewer/app.js`: `window.__instacad.writesDone()` returns the write chain, so tests wait for it in place of a sleep.
- `e2e/select.spec.ts`: "030 R3.d (review)" (A → B → A), "030 R3.d (review 2)" (same-file rebuild during a held move); the two held-move tests wait on `writesDone()`.

## Verification
- "030 R3.d (review)" on the T4 code: failed (`get_selection` gave `part`). After the fix: passed. [Test]
- "030 R3.d (review 2)" on the round-1 rule: failed (`stale` was `true`). After the round-2 fix: passed. `npx playwright test e2e/select.spec.ts e2e/gizmo.spec.ts e2e/references.spec.ts e2e/params.spec.ts:131`: 18 passed. [Test]
- `uv run --no-sync pytest` alone: 508 passed (28 min). [Test]
- `npx playwright test` alone (after the round-1 fix): 113 passed, 3 failed (params R10.a, R12.a; print R6.a). Alone, the three passed; `params.spec.ts` + `print.spec.ts` `--repeat-each=3`: 42 passed. Flaky late in a long run on this PC; cause not found. The full run on the commit is in the ledger. [Test]
- Codex review: round 1 (4 Medium, 4 Low) and round 2 (1 Medium, 2 Low). Dispositions: `docs/review/030-impl-codex.md`.

Deviations: R2-M1 was fixed after round 2 without a third review round; the owner asked to keep going without stops (2026-12-11). The T3 test-first miss is recorded in build-T3.
Worked around: none
Hindsight: run the two full suites one at a time from the start; in parallel they crash browsers on this PC.

## Handoff
- Branch and head: overnight/v1 c2517d0 (uncommitted)
- Done: T5
- Not done: T6 (live check), T7 (living docs)
- Files touched: instacad/viewer/app.js, e2e/select.spec.ts, docs/review/030-impl-codex.md
- Next step: T6 in the Codex desktop app
- Method: agent-skills eb9be4c
