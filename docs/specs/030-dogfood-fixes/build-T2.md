# 030 T2 build report: one printed-or-bought rule for checks and slicer (R1)

- Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-10 · Base: overnight/v1 c2517d0 (uncommitted) · Machine: owner's Windows 11 PC

## Changes
- `instacad/worker.py` (212:def part_kind(name: str, standard: dict, info: dict) -> str: 738:def check_parts(parts: dict, standard: dict, bed, info: dict | None = None) -> dict: 778:def op_slicer(parts: dict, args: dict) -> dict: ): new `part_kind(name, standard, info)` (the 012 rule, now shared). `part_masses` uses it. `check_parts` takes `info` (optional, default none, so the 008 inspect test keeps its 3-argument call); a bought row keeps `standard` only for a catalog part. `op_check`, the build path that attaches checks, and `op_slicer` pass `_part_info`. `op_slicer`: default list is the printed parts; a bought part in `parts` is a `params` error that names it ("marked bought in PART_INFO" or "a standard part (SG90)"); none printed is "nothing to print: every part is bought".
- `instacad/server.py`: `check_printable` and `send_to_slicer` help text say bought parts.
- `docs/MODEL_FORMAT.md`: the `check_printable` and `send_to_slicer` rows.
- `tests/fixtures/bought_mix.py` (new) and four tests at the end of `tests/test_print.py` (R1.a–R1.e).

## Verification
- On the old worker: `uv run --no-sync pytest tests/test_print.py -k 030`: 4 failed (battery and motor printed, servo_a bought, no "every part is bought" message). [Test]
- After: `uv run --no-sync pytest tests/test_print.py`: 13 passed. `uv run --no-sync pytest tests/test_print.py tests/test_weight.py tests/test_bom.py tests/test_printing.py`: 67 passed, 1 failed before the optional-argument fix (`test_r1b_closed_check_on_an_open_shell` calls `check_parts` with 3 arguments); `test_print.py` then 13 passed. [Test]

Deviations: none
Worked around: `servo()` returns a `StdPart`; the fixture uses `.shape`, as the examples do.
Hindsight: same

## Handoff
- Branch and head: overnight/v1 c2517d0 (uncommitted)
- Done: T2, `uv run --no-sync pytest tests/test_print.py` (13 passed)
- Not done: not run yet: the full pytest suite, e2e
- Files touched: instacad/worker.py, instacad/server.py, docs/MODEL_FORMAT.md, tests/test_print.py, tests/fixtures/bought_mix.py
- Next step: T3, viewer labels in `instacad/viewer/app.js` and `e2e/print.spec.ts`
- Method: agent-skills eb9be4c
