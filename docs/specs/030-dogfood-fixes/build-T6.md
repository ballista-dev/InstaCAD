Status: done

# 030 T6 build report: live check in the Codex desktop app (R5)

- Agent: Claude Code (desktop app), model claude-opus-5-5, driving the Codex desktop app (Store `OpenAI.Codex`) with computer use, full-screen control approved by the owner · Date: 2026-12-11 · Code: overnight/v1 c2517d0 plus the uncommitted 030 work (T1–T5, review fixes included) · Machine: owner's Windows 11 PC

## Steps and results (R5.a)
1. New Codex project and task in `%USERPROFILE%\Documents\Projects\scratch-2026-12-10-030` (empty folder, trusted in Codex). Prompt 1 as written in tasks.md T6. Codex built `rover.py` with 10 parts, ran `check_printable` ("all eight printed parts are valid"), and opened the viewer in its in-app browser.
2. In that viewer tab: Pick Face on the chassis top. Card: "Selected: face of chassis" (planar, normal +Z, 60.0 × 100.0 mm, area 6000 mm²). Checks tab: `battery` and `motor` "Bought part, not printed"; the 8 other rows "Valid closed solid · fits the bed". Asked Codex to call `get_selection`: `{"kind": "face", "part": "chassis", "index": 32, ..., "generation": 1, "stale": false}`.
3. Prompt 2 as written in tasks.md T6, same task. Codex built `gearplate.py` (plate, small_gear, large_gear; it added gear clearance after an interference result and rebuilt).
4. Same viewer tab: `gearplate.py` with 3 parts and no selection card. `get_selection` after the final build: `{"kind": null}`.
5. Step 2's screenshot shows A's 10 parts in the tree and the scene: 10 different colours (chassis blue, rear_axle orange, rear_left_wheel green, rear_right_wheel red, front_axle teal, front_left_wheel pink, front_right_wheel yellow, bumper brown, battery purple, motor pale olive).

Result: R5 passed. [Live] 2026-12-11, Codex desktop app.

## Evidence
- Codex session file: `%USERPROFILE%\.codex\sessions\2026\12\11\rollout-2026-12-11T10-47-05-01a26600-4e29-71c0-8579-71b23aa15312.jsonl` (`"originator":"Codex Desktop"`, cwd the scratch folder; `instacad__run_model`, `instacad__check_printable` and `instacad__get_selection` calls in one task, so one MCP server).
- Screenshots, kept outside git because they show the owner's Codex sidebar, in `%USERPROFILE%\Documents\Projects\scratch-2026-12-10-030\evidence\`:
  - `014295be1964e0c94a50210c92483f190d9223dac28e7846220b21d251d7b69e  step2-face-pick-and-checks.jpg`
  - `6f805dded308f9408e788e18bad9fb3e23b18651e0cc23d9b9d9de238c5cda7f  step2-get-selection-face.jpg`
  - `e8cf472e4383dcb124d58c60bbe87f42b0782b9c51bb55356862c18b071e729a  step4-get-selection-null.jpg`
  - `cf4709d1ea5d4b6ff1f23fba1337a7279e0e759e7f5f320bb651632864ef0fdc  step4-gearplate-no-card.jpg`

Deviations: in step 2 an Escape key press (to close a Windows tray popup) also cleared the first pick; the face was picked again before `get_selection`. The page was zoomed out (Ctrl+−) so the whole Checks list showed.
Worked around: the Codex folder dialog does not take a typed path; the folder was chosen through the list.
Hindsight: same.

## Handoff
- Branch and head: overnight/v1 c2517d0 (uncommitted)
- Done: T6
- Not done: T7 (living docs, status, archive)
- Next step: T7, then commit
- Method: agent-skills eb9be4c
