# 030 T1 build report: palette of 16 colours (R4)

- Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-10 · Base: overnight/v1 c2517d0 (uncommitted) · Machine: owner's Windows 11 PC

## Changes
- `instacad/render.py:14-19`: `PALETTE` gets 8 more colours (16 in all). The first 8 are unchanged. The viewer takes its colours from the same list (`instacad/viewer_server.py:57`), so one change serves both.
- `tests/test_render.py` (end): `test_030_r4b_first_eight_colours_unchanged`, `test_030_r4a_sixteen_distinct_colours_far_apart` (CIE76 ΔE, D65, floor 20), `test_030_r4a_viewer_and_legend_use_sixteen_colours` (viewer payload colours and `render_image` legend swatches).

## Measurements (Go/no-go)
- Closest pair among today's 8: ΔE 35.3. Today's orange to the viewer pick orange: ΔE 12.2 (handled by `PICK_ALT`, not changed).
- New colours, chosen greedily from 28 candidates (tab20 light shades and darker hues) by the largest smallest distance: violet 38.1, light olive 34.6, maroon 31.3, lime 30.4, dark green 28.8, dark teal 28.6, plum 27.1, light red 26.8. Smallest: **26.8 ≥ 20** (also measured against the edge colour `#1d2330` in the selection script).
- Prior art: matplotlib's colormap tutorial lists `tab10`, `tab20`, `tab20b`, `tab20c` as qualitative colormaps (search 2026-12-10, matplotlib.org colormaps tutorial sources; the official reference page was not opened). Four tab20 light shades were candidates; only light red was kept, the others were too near the first 8.

## Verification
- `uv run --no-sync pytest tests/test_render.py -k 030` on the old palette: 2 failed (`assert 8 == 16`), 1 passed (first 8). [Test]
- `uv run --no-sync pytest tests/test_render.py`: 16 passed. [Test]

Deviations: none
Worked around: the viewer payload helper needs `face_hints` and `edge_hints`; the test adds empty lists.
Hindsight: same

## Handoff
- Branch and head: overnight/v1 c2517d0 (uncommitted)
- Done: T1, `uv run --no-sync pytest tests/test_render.py` (16 passed)
- Not done: not run yet: e2e
- Files touched: instacad/render.py, tests/test_render.py
- Next step: T2, the printed-or-bought rule in `instacad/worker.py`
- Method: agent-skills eb9be4c
