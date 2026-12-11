"""Spec 005 T1/T2: JOINTS parser (R1.a), pose in the worker (R2.a, R2.b), revision (R3.a), export (R4.a),
set_joints in a real MCP session (R5.a) and POST /api/joints (R9 server side).

R2.a computes the expected points with quaternions here, not with instacad/joints.py.
"""

import os
import shutil
import struct
import sys
from pathlib import Path

import anyio
import numpy as np
import pytest
from mcp import Client, StdioServerParameters

from conftest import EXAMPLES
from instacad import history as hist
from instacad import server
from instacad import viewer_server as vs
from instacad.params import ModelError, parse_model
from test_viewer_server import _post, viewer_running

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def _fresh_state(runner, monkeypatch):
    monkeypatch.setattr(vs, "state", vs.ViewerState())
    monkeypatch.setenv(vs.PORTS_ENV, "47834-47837")


@pytest.fixture
def arm(tmp_path):
    path = tmp_path / "robot_arm.py"
    shutil.copy(EXAMPLES / "robot_arm.py", path)
    return path


def sc(r):
    return r.structured_content


def bbox(out, name):
    return next(p for p in out["parts"] if p["name"] == name)["bbox"]


# ---- R1.a ----

def _joints(body: str) -> str:
    return 'PARAMS = {"w": 1.0}\nJOINTS = {\n' + body + "}\n"


H = '"type": "hinge", "origin": [0, 0, 0], "axis": [0, 0, 1], "min": -90, "max": 90, "value": 0'


@pytest.mark.parametrize("body, line, words", [
    (f'    "a": {{"parent": "p", "child": "c", {H}}},\n    "b": {{"parent": "q", "child": "c", {H}}},\n',
     4, "already the child"),
    (f'    "a": {{"parent": "p", "child": "c", {H}}},\n    "b": {{"parent": "c", "child": "p", {H}}},\n', 3, "cycle"),
    ('    "a": {"type": "hinge", "parent": "p", "child": "c", "origin": [0, 0, 0], "axis": [0, 0, 0], '
     '"min": 0, "max": 1, "value": 0},\n', 3, "axis must not be all 0"),
    ('    "a": {"type": "slider", "parent": "p", "child": "c", "origin": [0, 0], "axis": [0, 0, 1], '
     '"min": 0, "max": 1, "value": 0},\n', 3, "origin must be a list of three"),
    ('    "a": {"type": "slider", "parent": "p", "child": "c", "origin": [0, 0, 0], "axis": [0, 0, 1], '
     '"min": 5, "max": 1, "value": 0},\n', 3, "min <= value <= max"),
    ('    "a": {"type": "fixed", "parent": "p", "child": "p"},\n', 3, "different parts"),
    ('    "a": {"type": ["hinge"], "parent": "p", "child": "c"},\n', 3, "type must be"),
    ('    "a": {"type": "fixed", "parent": "p", "child": "c", "value": 1},\n', 3, "unknown fields"),
    ('    "a": {"type": "hinge", "parent": "p", "child": "c", "origin": [0, 0, 0], "axis": [0, 0, 1], '
     '"min": 0, "max": 1, "value": True},\n', 3, "finite number"),
])
def test_r1a_parser_rules(body, line, words):
    with pytest.raises(ModelError) as e:
        parse_model(_joints(body))
    assert e.value.code == "params" and e.value.line == line and words in e.value.message


def test_r1_parser_reads_and_normalizes():
    j = parse_model(_joints('    "s": {"type": "slider", "parent": "p", "child": "c", "origin": [1, 2, 3], '
                            '"axis": [0, 3, 4], "min": 0, "max": 9, "value": 2},\n'
                            '    "f": {"type": "fixed", "parent": "c", "child": "d"},\n'))["joints"]
    assert j["s"]["axis"] == pytest.approx([0, 0.6, 0.8]) and j["s"]["value"] == 2.0
    assert j["f"] == {"type": "fixed", "parent": "c", "child": "d"}
    for big in ("1e308", "1e-300"):  # 005 review 6: no overflow or underflow in the norm
        j = parse_model(_joints(f'    "s": {{"type": "slider", "parent": "p", "child": "c", "origin": [0, 0, 0], '
                                f'"axis": [{big}, {big}, 0], "min": 0, "max": 9, "value": 2}},\n'))["joints"]
        assert j["s"]["axis"] == pytest.approx([2 ** -0.5, 2 ** -0.5, 0])


async def test_r1a_unknown_part_is_part(tmp_path):
    path = tmp_path / "m.py"
    path.write_text('from build123d import *\nPARAMS = {"w": 1.0}\n'
                    'JOINTS = {"f": {"type": "fixed", "parent": "a", "child": "zzz"}}\n'
                    'def build(p):\n    return {"a": Box(1, 1, 1)}\n', encoding="utf-8")
    out = sc(await server.run_model(str(path)))
    assert out["error"]["code"] == "part" and "zzz" in out["error"]["message"]


# ---- R2.a: an independent computation of the pose rule ----

CHAIN = '''from build123d import *

PARAMS = {"w": 1.0}
PLACEMENTS = {"a": {"move": [3.0, -2.0, 1.0], "rotate": [0.0, 0.0, 20.0]}}
JOINTS = {
    "h1": {"type": "hinge", "parent": "a", "child": "b", "origin": [5.0, -4.0, 12.0], "axis": [0.0, 0.0, 1.0],
           "min": -180.0, "max": 180.0, "value": 35.0},
    "h2": {"type": "hinge", "parent": "b", "child": "c", "origin": [10.0, 3.0, 25.0], "axis": [1.0, 1.0, 0.0],
           "min": -180.0, "max": 180.0, "value": -50.0},
    "s": {"type": "slider", "parent": "c", "child": "d", "origin": [0.0, 0.0, 0.0], "axis": [0.0, 1.0, 2.0],
          "min": 0.0, "max": 30.0, "value": 12.0},
}


def build(p):
    return {"a": Box(20, 20, 10), "b": Pos(5, 0, 20) * Box(6, 6, 10), "c": Pos(10, 3, 32) * Box(4, 4, 12),
            "d": Pos(12, 6, 45) * Box(4, 6, 8)}
'''


def _qrot(v, axis, deg):
    """Rotate vector v about the unit axis by deg degrees, with a quaternion q v q*."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    w, u = np.cos(np.radians(deg) / 2), a * np.sin(np.radians(deg) / 2)
    t = 2 * np.cross(u, v)
    return np.asarray(v, float) + w * t + np.cross(u, t)


def _expected_point(x):
    # F_d = J_h1 · J_h2 · J_s: the slider acts first, then h2, then h1 (zero-pose origins and axes).
    a_s = np.array([0.0, 1.0, 2.0]) / np.sqrt(5)
    x = np.asarray(x, float) + a_s * 12.0
    o2 = np.array([10.0, 3.0, 25.0])
    x = o2 + _qrot(x - o2, [1, 1, 0], -50.0)
    o1 = np.array([5.0, -4.0, 12.0])
    return o1 + _qrot(x - o1, [0, 0, 1], 35.0)


async def test_r2a_chain_matches_an_independent_computation(tmp_path):
    path = tmp_path / "chain.py"
    path.write_text(CHAIN, encoding="utf-8")
    expr = ('{"v": [[v.X, v.Y, v.Z] for v in parts["d"].vertices()], '
            '"e": [[a.X - b.X, a.Y - b.Y, a.Z - b.Z] for a, b in '
            '[(e.position_at(1), e.position_at(0)) for e in parts["d"].edges()]]}')
    out = sc(await server.inspect(str(path), expr))
    assert "error" not in out, out["error"]
    got = np.array(out["value"]["v"])
    for corner in ([10, 3, 41], [14, 9, 49], [10, 9, 49]):  # three marked corners of d in the zero pose
        want = _expected_point(corner)
        assert np.min(np.linalg.norm(got - want, axis=1)) < 0.01, (corner, want)
    # A marked edge: along +X in the zero pose; only the hinges turn a direction.
    d = _qrot(_qrot([1.0, 0.0, 0.0], [1, 1, 0], -50.0), [0, 0, 1], 35.0)
    angles = [np.degrees(np.arccos(min(1.0, abs(np.dot(e, d)) / np.linalg.norm(e)))) for e in out["value"]["e"]]
    assert min(angles) < 0.01


async def test_r2b_bad_overrides_run_no_worker(arm, runner, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a worker ran")

    monkeypatch.setattr(runner, "_call", boom)
    for joints in ({"shoulder": 200}, {"nope": 1}, {"shoulder": "x"}, {"shoulder": True}):
        out = sc(await server.measure(str(arm), joints=joints))
        assert out["error"]["code"] == "params", joints


# ---- R3.a, R4.a ----

async def test_r3a_revision_includes_joint_values(arm):
    a = sc(await server.run_model(str(arm), joints={"shoulder": 0}))
    b = sc(await server.run_model(str(arm), joints={"shoulder": 45}))
    assert a["revision"] != b["revision"]
    assert a["joints"]["shoulder"] == 0.0 and b["joints"]["shoulder"] == 45.0 and b["joints"]["elbow"] == 90.0
    assert vs.state.scene["joints"]["shoulder"] == 45.0
    poses, defs = vs.state.scene["poses"], vs.state.scene["joint_defs"]
    assert poses["base"] == np.eye(4).tolist() and set(poses) == {p["name"] for p in b["parts"]}
    assert defs["shoulder"]["moves"][:2] == ["upper_arm", "forearm"]
    out = sc(await server.measure(str(arm), expect_revision=a["revision"]))
    assert out["error"]["code"] == "stale_revision"


def _stl_bbox(path: Path):
    data = path.read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    assert len(data) == 84 + 50 * n  # binary STL
    rec = np.frombuffer(data[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    pts = rec["v"].reshape(-1, 3)
    return pts.min(axis=0), pts.max(axis=0)


async def test_r4a_export_in_the_file_pose_and_the_zero_pose(arm, tmp_path):
    built = sc(await server.run_model(str(arm)))
    out = sc(await server.export(str(arm), "stl", out_dir=str(tmp_path / "file")))
    assert len(out["paths"]) == 7  # one file per part, the two servos included
    lo, hi = _stl_bbox(tmp_path / "file" / "robot_arm_upper_arm.stl")
    assert lo == pytest.approx(bbox(built, "upper_arm")["min"], abs=0.01)
    assert hi == pytest.approx(bbox(built, "upper_arm")["max"], abs=0.01)
    zero = sc(await server.export(str(arm), "stl", out_dir=str(tmp_path / "zero"), pose="zero"))
    assert set(zero["joints"].values()) == {0.0} and zero["revision"] != built["revision"]
    assert zero["revision"] == sc(await server.measure(str(arm), joints=dict.fromkeys(zero["joints"], 0)))["revision"]
    lo, hi = _stl_bbox(tmp_path / "zero" / "robot_arm_upper_arm.stl")
    assert lo == pytest.approx([-10, -10, 30], abs=0.01) and hi == pytest.approx([10, 10, 120], abs=0.01)


# ---- R5.a: set_joints in a real MCP session ----

async def test_r5a_set_joints_in_a_real_session(arm):
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                   env={**os.environ, "INSTACAD_VIEWER_PORTS": "47848-47851"})
    async with Client(params) as c:
        async def call(name, **args):
            return (await c.call_tool(name, {"path": str(arm), **args})).structured_content

        await call("run_model")
        want = bbox(await call("measure", part="forearm", joints={"shoulder": 45}), "forearm")
        before = arm.read_bytes()
        out = await call("set_joints", values={"shoulder": 45})
        assert "error" not in out, out
        assert arm.read_bytes() == before.replace(b'"value": 30.0', b'"value": 45.0')
        nodes = (await call("history"))["nodes"]
        assert (nodes[-1]["label"], nodes[-1]["author"]) == ("shoulder 30° → 45°", "agent")
        assert bbox(await call("measure", part="forearm"), "forearm") == pytest.approx(want)

        written = arm.read_bytes()
        for bad in ({"shoulder": 45, "elbow": 999}, {"shoulder": "45"}, {"shoulder": True}):
            out = await call("set_joints", values=bad)
            assert out["error"]["code"] == "params", bad
        assert (await call("run_model", joints={"shoulder": True}))["error"]["code"] == "params"
        assert (await call("measure", joints={"shoulder": "45"}))["error"]["code"] == "params"
        assert arm.read_bytes() == written and (await call("history"))["nodes"] == nodes
        assert "error" not in await call("undo")
        assert arm.read_bytes() == before


def test_joint_labels():
    hinge = {"type": "hinge", "value": 30.0}
    old = {"a": hinge, "b": hinge, "c": hinge, "lift": {"type": "slider", "value": 10.0}}
    new = {**old, "lift": {"type": "slider", "value": 20.0}}
    assert server.joints_label(old, new) == "lift 10 mm → 20 mm"
    new = {k: {**v, "value": 50.0} for k, v in old.items()}
    assert server.joints_label(old, new) == "a 30° → 50°, b 30° → 50° +2 more"


# ---- R9 server side: POST /api/joints ----

async def test_r9_api_joints_generation_under_the_lock(arm):
    async with viewer_running() as st:
        await server.run_model(str(arm))
        gen, before = st.generation, arm.read_bytes()
        assert (await _post(st, "joints", {"values": {"shoulder": 60}, "generation": gen - 1}))[0] == 409

        # Another scene is published while the save waits for the model lock: 409 under the lock.
        got = []
        async with anyio.create_task_group() as tg:
            async def post():
                got.append(await _post(st, "joints", {"values": {"shoulder": 60}, "generation": gen}))

            async with hist.model_lock(arm):
                tg.start_soon(post)
                await anyio.sleep(0.3)
                await server.run_model(str(EXAMPLES / "bracket.py"))
        nodes = hist.tree(arm)["nodes"]
        assert got[0][0] == 409 and arm.read_bytes() == before

        await server.run_model(str(arm))
        status, out = await _post(st, "joints", {"values": {"shoulder": 60}, "generation": st.generation})
        assert status == 200 and "error" not in out and st.scene["joints"]["shoulder"] == 60.0
        assert b'"value": 60.0' in arm.read_bytes()
        last = hist.tree(arm)["nodes"][-1]
        assert (last["author"], last["label"]) == ("you", "shoulder 30° → 60°")
        assert len(hist.tree(arm)["nodes"]) == len(nodes) + 1
