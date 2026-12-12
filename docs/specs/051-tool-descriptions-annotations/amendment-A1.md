# 051 amendment A1: `inspect` is destructive, not idempotent, and open-world

**Status:** Approved 2026-12-12 (owner: "Yes, release 0.4.0", after reading A1) · **Date:** 2026-12-12 · **Source:** the TDQS scorer (Codex as the model) flagged
"Annotation Contradiction" on `inspect` in two runs, after code review round 1 made its description say that the
expression is the caller's own Python and can write.

## Change

In the annotation table (R5), `inspect` moves from `readOnlyHint: false, destructiveHint: false, idempotentHint: true,
openWorldHint: false` to `destructiveHint: true, idempotentHint: false, openWorldHint: true` (read-only unchanged). The destructive hint was
added after code review round 2: the expression can overwrite an existing file. Reason:
the expression is arbitrary Python with the user's permissions; it can write files or reach other systems, so a
second call can have an effect and the tool can touch the open world. The description states this; the hints now
agree with it.

## Evidence

Scorer runs on the change (private notes): with the old values, `inspect` scored Behavior 1 and the flag in both runs
(overall 4.1 and 4.0); with the new values, no flag in two runs (overall 4.3 and 4.3).

## Effect on other requirements

None. R6's tests use the table; `tests/test_tool_definitions.py` holds the new row.
