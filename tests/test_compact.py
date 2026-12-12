"""Spec 031: compact build results, `problems` and `checks`, the clean log, compact JSON text, the closed-solid hint."""

import json
import sys
from pathlib import Path

import pytest
from mcp import Client

from conftest import EXAMPLES as EX, FIX
from instacad import server
from test_interference import isolated as _isolated
from test_mcp_session import server_params

pytestmark = pytest.mark.anyio


def isolated(name: str) -> None:
    _isolated(name, module="test_compact")
DOGFOOD = EX / "overhaul-dogfood"
# Go/no-go: base commit 52f80a6, text bytes of run_model over stdio (spec 031, T1).
BASE_BYTES = {"esp32_enclosure": 8258, "rc_car": 10780, "watch_movement": 13156}


@pytest.fixture(autouse=True)
def _shared(runner):
    """Every tool call uses the session runner (server.runner) and its warm spare."""


def sc(result):
    return result.structured_content


async def test_stdio_log_and_text():
    """R3.a and R4.a over stdio (`python -m instacad.server`). Only this path shows the bug: the spawn child imports
    the server module again, and the MCP SDK sets the root logger to INFO there (not so under pytest)."""
    async with Client(server_params()) as c:
        r = await c.call_tool("run_model", {"path": str(FIX / "log_sources.py")})
        log = r.structured_content["log"]
        assert "own-warning" in log and "own-print" in log and "lib-info" not in log
        assert r.content[0].text == json.dumps(r.structured_content, separators=(",", ":"))
        again = await c.call_tool("run_model", {"path": str(FIX / "box.py")})
        assert not again.is_error

        img = await c.call_tool("render_image", {"path": str(EX / "bracket.py")})
        assert img.content[0].text == json.dumps(img.structured_content, separators=(",", ":"))
        assert [x.type for x in img.content] == ["text", "image"]


async def test_stdio_size_go_no_go():
    """Go/no-go (R8): compact run_model text at most 30 % of the base commit's, over stdio."""
    async with Client(server_params()) as c:
        sizes = {}
        for name, base in BASE_BYTES.items():
            r = await c.call_tool("run_model", {"path": str(DOGFOOD / f"{name}.py")})
            assert not r.is_error, r.structured_content
            sizes[name] = len(r.content[0].text.encode())
            print(name, sizes[name], "of", base, f"({sizes[name] / base:.0%}), log",
                  len(r.structured_content["log"].encode()), file=sys.stderr)
        assert all(sizes[n] <= 0.30 * BASE_BYTES[n] for n in sizes), sizes


# R5: the located hint for a part that is not closed.

async def test_hint_on_build_print_and_overlap(tmp_path):
    """R5.a: the F12 case gets the count, the box around the touching line and what to do: in the full row, the
    default reply (said once), the print message; R5 in the built pose, also for a bought part."""
    path = str(FIX / "edge_touch.py")
    full = sc(await server.run_model(path, detail="full"))
    hint = full["parts"][0]["not_closed"]
    assert hint["shared_edges"] >= 1 and hint["open_edges"] == 0
    assert hint["near"] == {"min": [0.0, 2.0, 2.0], "max": [0.0, 2.0, 12.0]}  # the line x = 0, y = 2, z 2 to 12
    where = "near (0, 2, 2) to (0, 2, 12) mm"
    out = sc(await server.run_model(path))
    said = [p for p in out["problems"] if p.startswith("base is not")]
    assert len(said) == 1 and where in said[0] and "overlap into one volume" in said[0], out["problems"]
    assert out["parts"][0]["closed"] is False
    msgs = sc(await server.check_printable(path))["checks"]["messages"]
    assert any(where in m for m in msgs), msgs

    moved = tmp_path / "moved.py"
    moved.write_text((FIX / "edge_touch.py").read_text(encoding="utf-8").replace(
        "PARAMS = {}", 'PARAMS = {}\nPLACEMENTS = {"base": {"move": [100.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], '
        '"scale": [1.0, 1.0, 1.0]}}\nPART_INFO = {"base": {"kind": "bought"}}'), encoding="utf-8")
    out = sc(await server.run_model(str(moved)))
    assert out["checks"]["print"] == "nothing to print"
    assert any("near (100, 2, 2) to (100, 2, 12) mm" in p for p in out["problems"]), out["problems"]

    # In an overlap pair: the topology once, and the overlap warning kept.
    pair = tmp_path / "pair.py"
    pair.write_text((FIX / "edge_touch.py").read_text(encoding="utf-8").replace(
        'return {"base": base.part}', 'return {"base": base.part, "block": Pos(15, 15, 1) * Box(10, 10, 10)}').replace(
        "from build123d import Align,", "from build123d import Pos, Align,"), encoding="utf-8")
    out = sc(await server.run_model(str(pair)))
    assert sum(p.startswith("base is not") for p in out["problems"]) == 1, out["problems"]
    assert "base: its overlap volumes may be wrong" in out["problems"], out["problems"]
    assert out["checks"]["overlaps"] == 1, out["checks"]


def _iso_helper():
    from build123d import Box, Shell

    from instacad import worker

    shell = Shell(Box(10, 10, 10).faces()[:-1])  # the top face is gone: a square hole at z = 5
    hint = worker.closed_hint(shell)
    assert hint == {"open_edges": 4, "shared_edges": 0, "near": {"min": [-5.0, -5.0, 5.0], "max": [5.0, 5.0, 5.0]}}, hint
    assert "the surface has a hole" in worker.closed_text("lid", hint)
    assert worker.closed_text("lid", None) == "lid is not closed (it has holes in its surface)"
    import build123d.topology.shape_core as core

    core.get_top_level_topods_shapes = lambda s: 1 / 0
    assert worker.closed_hint(shell) is None  # R5.c: a failing scan gives no hint, not an error


def test_hint_helper_open_shell_and_failure():
    """R5.b at helper level (a model cannot return a shell: bad_result), R5.c a failing scan. In a fresh Python:
    build123d must never load in the test process (tests/test_runner.py)."""
    isolated("helper")


# R1, R2, R3a: the compact build result.

async def test_compact_default_and_full(tmp_path):
    """R1.a: compact by default (no bbox, problems and checks); detail="full" is today's result."""
    path = str(EX / "box_lid.py")
    out = sc(await server.run_model(path))
    assert out["problems"] == [] and out["checks"] == {"print": "ok", "overlaps": 0}
    box = next(p for p in out["parts"] if p["name"] == "box")
    assert set(box) <= {"name", "size", "volume", "mass_g", "printed_mass_g"}, box
    assert {"revision", "params", "log", "viewer", "generation"} <= out.keys()
    full = sc(await server.run_model(path, detail="full"))
    fbox = next(p for p in full["parts"] if p["name"] == "box")
    assert {"bbox", "center_of_mass", "mass_note", "valid", "closed"} <= fbox.keys()
    assert "problems" not in full and "checks" not in full
    assert box["size"] == [round(x, 2) for x in fbox["bbox"]["size"]]


async def test_bad_detail_changes_nothing(tmp_path):
    """R1.b over stdio: a bad detail (a wrong string, null) is our params error before anything is written."""
    model = tmp_path / "box.py"
    model.write_text((FIX / "box.py").read_text(encoding="utf-8"), encoding="utf-8")
    async with Client(server_params()) as c:
        first = (await c.call_tool("run_model", {"path": str(model)})).structured_content
        before = model.read_bytes()
        head = (await c.call_tool("history", {"path": str(model)})).structured_content["head"]
        for bad in ("verbose", None):
            r = await c.call_tool("set_params", {"path": str(model), "values": {"width": 12}, "detail": bad})
            out = r.structured_content
            assert r.is_error and out["error"]["code"] == "params", out
            assert '"compact" or "full"' in out["error"]["message"]
        assert model.read_bytes() == before
        assert (await c.call_tool("history", {"path": str(model)})).structured_content["head"] == head
        assert "generation" in first


async def test_errors_and_history_fields_pass_through(tmp_path):
    """R1.c: an error reply is today's. R1.d: undo keeps head."""
    err = sc(await server.run_model(str(FIX / "syntax_error.py")))
    full = sc(await server.run_model(str(FIX / "syntax_error.py"), detail="full"))
    assert err == full and err["error"]["line"] == 7
    model = tmp_path / "box.py"
    model.write_text((FIX / "box.py").read_text(encoding="utf-8"), encoding="utf-8")
    await server.run_model(str(model))
    model.write_text(model.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    await server.run_model(str(model))
    out = sc(await server.undo(str(model)))
    assert "head" in out and "problems" in out and "error" not in out


async def test_esp32_no_nulls_and_masses():
    """R2.a: no null part field, mass_unknown kept, no per-part printer note."""
    out = sc(await server.run_model(str(DOGFOOD / "esp32_enclosure.py")))
    assert set(out["mass_unknown"]) == {"screw_1", "screw_2", "screw_3", "screw_4"}
    assert all(v is not None for p in out["parts"] for v in p.values())
    assert "printer.json" not in json.dumps(out["parts"])


async def test_overlap_is_a_problem_not_a_failure():
    """R3a.a: overlaps are reported; the build is not an error and has no ok field."""
    out = sc(await server.run_model(str(FIX / "overlap_pair.py")))
    assert "error" not in out and "ok" not in out
    assert out["checks"]["overlaps"] == 1
    assert any(p.startswith("a and b overlap by 500 mm³") for p in out["problems"]), out["problems"]


def test_problems_incomplete_and_skipped():
    """R3a.b: a pair not checked, a part warning, a skipped check; the worker's dict shapes (021)."""
    overlaps = {"pairs": [], "pairs_total": 3, "pairs_tested": 2,
                "failed": [{"parts": ["a", "b"], "message": "not checked: time limit"}],
                "part_warnings": ["c is not a valid closed solid: its shared volumes may be wrong"]}
    problems, summary = server.problems_of({"messages": [], "warnings": []}, overlaps)
    assert summary == {"print": "ok", "overlaps": {"pairs": 0, "incomplete": 1}}
    assert "a and b not checked for overlap: not checked: time limit" in problems
    assert overlaps["part_warnings"][0] in problems
    skipped = "250 part pairs to test; ask the agent to run check_interference"  # worker.scene_interference
    problems, summary = server.problems_of(None, {"skipped": skipped})
    assert summary == {"overlaps": {"skipped": skipped}} and problems == ["overlap check skipped (250 part pairs to test): call check"]


async def test_print_sentences_in_compact(tmp_path):
    """R3a.c: rotated, nothing to print, and the bed fallback warning reach the compact reply."""
    model = tmp_path / "bar.py"
    model.write_text('from build123d import *\nPARAMS = {}\n\ndef build(p):\n    return {"bar": Box(300, 10, 10)}\n',
                     encoding="utf-8")
    (tmp_path / ".instacad").mkdir()
    (tmp_path / ".instacad" / "printer.json").write_text(json.dumps({"bed": [256, 256, 310]}), encoding="utf-8")
    out = sc(await server.run_model(str(model)))
    assert any("only when rotated" in p for p in out["problems"]), out["problems"]
    (tmp_path / ".instacad" / "printer.json").write_text(json.dumps({"bed": "big"}), encoding="utf-8")
    out = sc(await server.run_model(str(model)))
    assert any("bed" in p and "256" in p for p in out["problems"]), out["problems"]
    bought = tmp_path / "bought.py"
    bought.write_text('from build123d import *\nPARAMS = {}\nPART_INFO = {"a": {"kind": "bought"}}\n\n'
                      'def build(p):\n    return {"a": Box(10, 10, 10)}\n', encoding="utf-8")
    out = sc(await server.run_model(str(bought)))
    assert out["checks"]["print"] == "nothing to print"
    assert out["parts"][0]["kind"] == "bought"


async def test_check_bed_warnings_only_when_they_apply(tmp_path):
    """Code review 2: a bad saved bed is a problem only when the call used it; a slicer warning is not a problem."""
    model = tmp_path / "box.py"
    model.write_text((FIX / "box.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / ".instacad").mkdir()
    settings = tmp_path / ".instacad" / "printer.json"
    settings.write_text(json.dumps({"bed": "big"}), encoding="utf-8")
    out = sc(await server.check(str(model)))
    assert any("bad bed" in p for p in out["problems"]), out
    out = sc(await server.check(str(model), bed=[320, 320, 320]))
    assert not any("bad bed" in w for w in out["problems"] + out["warnings"]), out
    settings.write_text(json.dumps({"bed": [256, 256, 256], "slicer": 123}), encoding="utf-8")
    out = sc(await server.check(str(model)))
    assert out["problems"] == [] and any("slicer" in w for w in out["warnings"]), out
