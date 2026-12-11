"""Spec 004 T2: set_params and set_placement (R3.a, R4.a, R5, R5.a in a real MCP session, R7 scene fields)."""

import os
import shutil
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from conftest import EXAMPLES
from instacad import history as hist
from instacad import server
from instacad import viewer_server as vs
from instacad.params import rewrite_params

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def _fresh_state(runner, monkeypatch):
    monkeypatch.setattr(vs, "state", vs.ViewerState())


@pytest.fixture
def box_lid(tmp_path):
    path = tmp_path / "box_lid.py"
    shutil.copy(EXAMPLES / "box_lid.py", path)
    return path


def sc(r):
    return r.structured_content


def bbox(out, name):
    return next(p for p in out["parts"] if p["name"] == name)["bbox"]


async def test_r3a_set_placement_adds_merges_and_removes(box_lid):
    before = box_lid.read_bytes()
    lid0 = bbox(sc(await server.run_model(str(box_lid))), "lid")
    out = sc(await server.set_placement(str(box_lid), "lid", move=[0, 0, 25]))
    assert "error" not in out
    assert bbox(out, "lid")["min"][2] == pytest.approx(lid0["min"][2] + 25)
    text = box_lid.read_bytes()
    block = b'PLACEMENTS = {\n    "lid": {"move": [0.0, 0.0, 25.0]},\n}\n'
    end = before.index(b"}\n", before.index(b"PARAMS = {")) + 2
    assert text == before[:end] + block + before[end:]
    t = hist.tree(box_lid)
    assert (t["nodes"][-1]["label"], t["nodes"][-1]["author"]) == ("Moved lid +25 Z", "agent")

    await server.set_placement(str(box_lid), "lid", rotate=[0, 0, 90], scale=[1.5, 1, 1])
    assert hist.tree(box_lid)["nodes"][-1]["label"] == "Rotated lid 90° Z"  # the larger change of the two
    out = sc(await server.set_placement(str(box_lid), "lid", move=[0, 0, 5]))
    assert b'"lid": {"move": [0.0, 0.0, 5.0], "rotate": [0.0, 0.0, 90.0], "scale": [1.5, 1.0, 1.0]}' in \
        box_lid.read_bytes()
    assert hist.tree(box_lid)["nodes"][-1]["label"] == "Moved lid -20 Z"

    out = sc(await server.set_placement(str(box_lid), "lid", move=[0, 0, 0], rotate=[0, 0, 0], scale=[1, 1, 1],
                                        note="Back home"))
    assert "error" not in out and b"PLACEMENTS = {}\n" in box_lid.read_bytes()
    assert bbox(out, "lid") == pytest.approx(lid0)
    assert hist.tree(box_lid)["nodes"][-1]["label"] == "Back home"


def test_placement_labels():
    assert server.placement_label("lid", {}, {"scale": [1.5, 1.0, 1.0]}) == "Scaled lid ×1.5 X"
    assert server.placement_label("lid", {"rotate": [0, 0, 90]}, {"rotate": [0, 0, 45]}) == "Rotated lid -45° Z"
    assert server.placement_label("lid", {"move": [0, 0, 1]}, {"move": [10, 0, 1]}) == "Moved lid +10 X"
    assert server.placement_label("lid", {}, {}) is None


async def test_r5_bad_values_write_nothing(box_lid):
    text = box_lid.read_text(encoding="utf-8").replace("\ndef build", '\nPARAMS_META = {"width": {"min": 10}}\n'
                                                                       "\ndef build", 1)
    box_lid.write_text(text, encoding="utf-8")
    await server.run_model(str(box_lid))
    before, nodes = box_lid.read_bytes(), len(hist.tree(box_lid)["nodes"])
    for r in (await server.set_params(str(box_lid), {"width": 5}),
              await server.set_params(str(box_lid), {"nope": 1}),
              await server.set_params(str(box_lid), {"width": "wide"}),
              await server.set_placement(str(box_lid), "lid", scale=[0, 1, 1]),
              await server.set_placement(str(box_lid), "lid", move=[1, 2])):
        assert r.is_error and sc(r)["error"]["code"] == "params"
    # The shown scene is a build of these bytes, so a wrong part name is refused before the write.
    r = await server.set_placement(str(box_lid), "nope", move=[1, 0, 0])
    assert r.is_error and sc(r)["error"]["code"] == "part"
    assert box_lid.read_bytes() == before and len(hist.tree(box_lid)["nodes"]) == nodes


async def test_r7_scene_fields_and_revision(box_lid):
    out = sc(await server.set_params(str(box_lid), {"width": 70}))
    assert bbox(out, "box")["size"][0] == pytest.approx(70) and out["params"]["width"] == 70.0
    assert b'"width": 70.0,      # outside X' in box_lid.read_bytes()
    assert sc(await server.run_model(str(box_lid)))["revision"] == out["revision"]  # same bytes, no overrides
    await server.set_placement(str(box_lid), "lid", move=[0, 0, 10])
    s = vs.state.scene
    assert s["param_order"][:3] == ["width", "depth", "height"] and s["param_types"]["width"] == "float"
    assert s["placements"] == {"lid": {"move": [0.0, 0.0, 10.0]}} and s["params_meta"] == {}
    assert s["warnings"] == [] and s["file_params"]["width"] == 70.0
    assert s["centers"]["lid"] == pytest.approx([0, 0, 19.5])  # before the placement
    assert "centers" not in out and "model_info" not in out


def test_r4a_outside_change_between_capture_and_rename(box_lid):
    hist.capture(box_lid, "agent")
    done = []

    def hook():
        if not done:
            done.append(1)
            box_lid.write_bytes(box_lid.read_bytes().replace(b"# outside X", b"# outside X, edited"))

    new, _ = hist.write(box_lid, lambda b: rewrite_params(b, {"width": 50.5}), "you", None, True, before_check=hook)
    assert b'"width": 50.5,      # outside X, edited' in box_lid.read_bytes() == new
    nodes = hist.tree(box_lid)["nodes"]
    assert [(n["author"], n["label"]) for n in nodes[1:]] == [
        ("agent", "Edited box_lid.py (+1 −1 lines)"), ("you", "width 60.0 → 50.5")]
    assert nodes[2]["parent"] == nodes[1]["id"]


async def test_r5a_set_params_in_a_real_session(box_lid):
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                   env={**os.environ, "INSTACAD_VIEWER_PORTS": "47844-47847"})
    async with Client(params) as c:
        first = (await c.call_tool("run_model", {"path": str(box_lid)})).structured_content
        r = await c.call_tool("set_params", {"path": str(box_lid), "values": {"width": 70}, "detail": "full"})
        out = r.structured_content
        assert not r.is_error and out["revision"] != first["revision"]
        assert bbox(out, "box")["size"][0] == pytest.approx(70)
        t = (await c.call_tool("history", {"path": str(box_lid)})).structured_content
        assert (t["nodes"][-1]["label"], t["nodes"][-1]["author"]) == ("width 60.0 → 70.0", "agent")
        r = await c.call_tool("set_placement", {"path": str(box_lid), "part": "lid", "move": [0, 0, 25],
                                                "detail": "full"})
        assert not r.is_error and bbox(r.structured_content, "lid")["min"][2] == pytest.approx(17 + 25)


async def test_review_unknown_part_checked_before_the_write(box_lid):
    """004 code review 3: the name is checked against a build of the captured bytes, with no scene shown and with
    another model's scene, before anything is written."""
    await server.run_model(str(box_lid))
    before, nodes = box_lid.read_bytes(), hist.tree(box_lid)["nodes"]
    vs.state.scene = None
    out = sc(await server.set_placement(str(box_lid), "nope", move=[0, 0, 1]))
    assert out["error"]["code"] == "part" and "lid" in out["error"]["message"]
    await server.run_model(str(EXAMPLES / "bracket.py"))
    out = sc(await server.set_placement(str(box_lid), "nope", move=[0, 0, 1]))
    assert out["error"]["code"] == "part"
    assert box_lid.read_bytes() == before and hist.tree(box_lid)["nodes"] == nodes


async def test_review_expect_revision_on_writes(box_lid):
    rev = sc(await server.run_model(str(box_lid)))["revision"]
    box_lid.write_bytes(box_lid.read_bytes().replace(b'"width": 60.0', b'"width": 61.0'))
    out = sc(await server.set_params(str(box_lid), {"width": 70}, expect_revision=rev))
    assert out["error"]["code"] == "stale_revision" and b'"width": 61.0' in box_lid.read_bytes()
    out = sc(await server.set_placement(str(box_lid), "lid", move=[0, 0, 1], expect_revision=rev))
    assert out["error"]["code"] == "stale_revision" and b"PLACEMENTS" not in box_lid.read_bytes()
    rev = sc(await server.run_model(str(box_lid)))["revision"]
    assert "error" not in sc(await server.set_params(str(box_lid), {"width": 70}, expect_revision=rev))
