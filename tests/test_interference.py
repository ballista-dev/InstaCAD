"""Spec 021: the interference check, the check_interference tool and the scene field."""

import base64
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from conftest import EXAMPLES, FIX
from instacad import runner as runner_mod

pytestmark = pytest.mark.anyio

# Assumption 3: robot_arm.py in its saved pose (scratch script, 2026-10-27).
ROBOT_PAIRS = [(("turret", "upper_arm"), 4310.61), (("forearm", "gripper"), 3840.00),
               (("upper_arm", "forearm"), 2348.16), (("elbow_servo", "forearm"), 2312.80),
               (("shoulder_servo", "upper_arm"), 2213.88)]

# The run_model reply keys of robot_arm.py with the code before 021 (commit ef623b8, read 2026-10-27).
RUN_MODEL_KEYS = {"generation", "joints", "log", "mass_total_g", "mass_unknown", "params", "parts",
                  "references", "revision", "viewer", "warnings"}


@pytest.fixture
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def model(tmp_path, body: str, head: str = "", params: str = "{}") -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "m.py"
    path.write_text(f"from build123d import *\n\nPARAMS = {params}\n{head}\n\ndef build(p):\n{body}\n", encoding="utf-8")
    return str(path)


def copy(tmp_path, src: Path) -> str:
    folder = tmp_path / src.stem
    folder.mkdir(parents=True)
    shutil.copy(src, folder / src.name)
    if (src.parent / "imports").is_dir():
        shutil.copytree(src.parent / "imports", folder / "imports")
    return str(folder / src.name)


def names(out):
    return [tuple(p["parts"]) for p in out["pairs"]]


async def check(path, **kw):
    from instacad import server

    return sc(await server.check_interference(path, **kw))


# --- R1: the tool -----------------------------------------------------------------------------------------------

async def test_r1a_argument_errors(tmp_path, _shared):
    pair = copy(tmp_path, FIX / "overlap_pair.py")
    assert (await check(pair, parts=["nope"]))["error"]["code"] == "part"
    assert (await check(pair, parts=[]))["error"]["code"] == "params"
    assert (await check(pair, parts="a"))["error"]["code"] == "params"
    mm = copy(tmp_path, EXAMPLES / "motor_mount.py")
    err = (await check(mm, parts=["motor"]))["error"]
    assert err["code"] == "part" and "references are not checked" in err["message"]


async def test_r1b_joints(tmp_path, _shared):
    pair = copy(tmp_path, FIX / "overlap_pair.py")
    out = await check(pair, joints={"slide": 3})
    assert names(out) == [("a", "b")]
    assert out["pairs"][0]["volume_mm3"] == pytest.approx(200, abs=0.001)
    assert out["joints"] == {"slide": 3}
    assert (await check(pair, joints={"slide": 10}))["pairs"] == []
    arm = copy(tmp_path, EXAMPLES / "robot_arm.py")
    assert (await check(arm, joints={"elbow": -60}))["error"]["code"] == "params"


async def test_r1c_parts_scope(tmp_path, _shared):
    arm = copy(tmp_path, EXAMPLES / "robot_arm.py")
    out = await check(arm, parts=["gripper"])
    assert out["pairs_total"] == 6
    assert all("gripper" in p["parts"] for p in [*out["pairs"], *out["failed"]])
    assert names(out) == [("forearm", "gripper")]
    out = await check(arm, parts=["turret", "upper_arm", "turret"])
    assert out["pairs_total"] == 11
    assert names(out).count(("turret", "upper_arm")) == 1


async def test_r1d_edges(tmp_path, _shared):
    one = await check(model(tmp_path / "one", '    return {"cube": Box(10, 10, 10)}'))
    assert (one["pairs_total"], one["pairs_tested"], one["pairs"], one["failed"], one["part_warnings"]) == (
        0, 0, [], [], [])
    pair = copy(tmp_path, FIX / "overlap_pair.py")
    assert (await check(pair, expect_revision="0" * 16))["error"]["code"] == "stale_revision"
    std = copy(tmp_path, EXAMPLES / "standard_parts.py")
    out = await check(std, params={"gap": -5})
    assert ("sg90", "mg996r") in names(out)
    lid = copy(tmp_path, EXAMPLES / "box_lid.py")
    assert (await check(lid))["joints"] == {}


# --- R2: shared volume, threshold, order ----------------------------------------------------------------------

async def test_r2a_half_overlap(tmp_path, _shared):
    out = await check(copy(tmp_path, FIX / "overlap_pair.py"))
    assert names(out) == [("a", "b")]
    p = out["pairs"][0]
    assert p["volume_mm3"] == pytest.approx(500, abs=0.001)
    assert p["bbox"]["size"] == pytest.approx([5, 10, 10], abs=0.001)


async def test_r2b_contact_is_not_interference(tmp_path, _shared):
    pair = copy(tmp_path, FIX / "overlap_pair.py")
    face = await check(pair, params={"offset": 10})
    assert (face["pairs"], face["pairs_tested"]) == ([], 1)
    apart = await check(pair, params={"offset": 11})
    assert apart["pairs_tested"] == 0
    edge = await check(model(tmp_path / "edge", '    return {"a": Box(10, 10, 10), "b": Pos(10, 10, 0) * Box(10, 10, 10)}'))
    corner = await check(model(tmp_path / "corner",
                               '    return {"a": Box(10, 10, 10), "b": Pos(10, 10, 10) * Box(10, 10, 10)}'))
    for out in (edge, corner):
        assert (out["pairs"], out["pairs_tested"], out["failed"]) == ([], 1, [])


async def test_r2c_contained(tmp_path, _shared):
    out = await check(model(tmp_path, '    return {"big": Box(10, 10, 10), "small": Box(4, 4, 4)}'))
    assert out["pairs"][0]["volume_mm3"] == pytest.approx(64, abs=0.001)


async def test_r2d_several_shared_solids(tmp_path, _shared):
    # An L (x leg: x -15..15, y -5..5; y leg: x -15..-13, y 5..35; z -2.5..2.5) and a bar at x -15..-13, y 0..25
    # with y 10..20 cut out: two shared solids, 2 x 10 x 5 = 100 and 2 x 5 x 5 = 50 mm³.
    body = ('    l = Box(30, 10, 5) + Pos(-14, 20, 0) * Box(2, 30, 5)\n'
            '    bar = Pos(-14, 12.5, 0) * Box(2, 25, 5) - Pos(-14, 15, 0) * Box(4, 10, 7)\n'
            '    return {"l": l, "bar": bar}')
    out = await check(model(tmp_path / "two", body))
    assert out["pairs"][0]["volume_mm3"] == pytest.approx(150, abs=0.001)
    body = ('    twin = Compound([Solid.make_box(10, 10, 10), Solid.make_box(10, 10, 10).moved(Location((5, 0, 0)))])\n'
            '    return {"twin": twin, "cover": Pos(7.5, 5, 5) * Box(30, 20, 20)}')
    out = await check(model(tmp_path / "compound", body))
    assert out["pairs"][0]["volume_mm3"] == pytest.approx(1500, abs=0.001)  # the union, not 2000


async def test_r2e_order_and_box_only(tmp_path, _shared):
    body = ('    return {"a": Box(10, 10, 10), "b": Pos(5, 0, 0) * Box(10, 10, 10),\n'
            '            "c": Pos(0, 20, 0) * Box(10, 10, 10), "d": Pos(0, 25, 0) * Box(10, 10, 10),\n'
            '            "e": Pos(30, 0, 0) * Box(5, 5, 5), "f": Pos(32.5, 2.5, 2.5) * Box(5, 5, 5)}')
    out = await check(model(tmp_path / "order", body))
    assert names(out) == [("a", "b"), ("c", "d"), ("e", "f")]
    assert [p["volume_mm3"] for p in out["pairs"]] == pytest.approx([500, 500, 15.625], abs=0.001)
    body = ('    l = Box(20, 4, 4) + Pos(-8, 8, 0) * Box(4, 12, 4)\n'
            '    return {"l": l, "c": Pos(5, 8, 0) * Box(4, 4, 4)}')
    out = await check(model(tmp_path / "lbox", body))
    assert (out["pairs_tested"], out["pairs"]) == (1, [])


class _Box:
    """Tuples, not build123d vectors: this file never loads build123d into the pytest process."""

    def __init__(self, lo, hi):
        self.min, self.max, self.size = tuple(lo), tuple(hi), tuple(h - l for l, h in zip(lo, hi))


class _Solid:
    def __init__(self, volume):
        self.volume = volume

    def solids(self):
        return [self]

    def bounding_box(self):
        return _Box((0, 0, 0), (1, 1, 1))


class _Part:
    """A stub part: a box for the candidate test; intersect returns what the test gives."""

    def __init__(self, common=None, valid=True, raises=None):
        self.common, self.is_valid, self.is_manifold, self.raises = common, valid, valid, raises

    def bounding_box(self):
        return _Box((0, 0, 0), (10, 10, 10))

    def solids(self):
        return [_Solid(1000.0)]

    def intersect(self, other):
        if self.raises:
            raise self.raises
        return self.common


def test_review5_close_volumes_keep_model_order():
    """Volumes 2e-8 apart on both sides of a 6-decimal rounding edge: model order, not the rounded value."""
    from instacad import worker

    found = [(1.00000049, "a", "b", None, None), (1.00000051, "c", "d", None, None)]
    order = worker._by_volume(found, {"a": 0, "b": 1, "c": 2, "d": 3})
    assert [(f[1], f[2]) for f in order] == [("a", "b"), ("c", "d")]  # rounding to 6 decimals gave c/d first


def test_r2f_threshold():
    from instacad import worker

    out, _ = worker.interference({"a": _Part([_Solid(0.001)]), "b": _Part()})
    assert out["pairs"] == []
    out, _ = worker.interference({"a": _Part([_Solid(0.0011)]), "b": _Part()})
    assert [(p["parts"], p["volume_mm3"]) for p in out["pairs"]] == [(["a", "b"], 0.001)]


# --- R3: failures and warnings --------------------------------------------------------------------------------

class _Raises(_Solid):
    def __init__(self, where):
        super().__init__(1.0)
        self.where = where

    def __getattribute__(self, name):
        if name == object.__getattribute__(self, "where"):
            raise RuntimeError(f"{name} failed")
        return object.__getattribute__(self, name)


@pytest.mark.parametrize("where, common, message", [
    ("intersect", None, "OSError: boom"),
    ("fuse", "two", "RuntimeError: fuse failed"),
    ("volume", "volume", "RuntimeError: volume failed"),
    ("box", "bounding_box", "RuntimeError: bounding_box failed"),
    ("nan", "nan", "ValueError: the shared volume is nan"),
])
def test_r3a_failures_per_stage(where, common, message):
    from instacad import worker

    commons = {None: None, "two": [_Raises("fuse"), _Solid(1.0)], "volume": [_Raises("volume")],
               "bounding_box": [_Raises("bounding_box")], "nan": [_Solid(float("nan"))]}
    bad = _Part(commons[common], raises=OSError("boom") if where == "intersect" else None)
    out, _ = worker.interference({"a": bad, "b": _Part(), "c": _Part()})  # b/c: checked, no shared solid
    assert out["failed"] == [{"parts": ["a", "b"], "message": message}, {"parts": ["a", "c"], "message": message}]
    assert (out["pairs_tested"], out["pairs"]) == (3, [])


async def test_r3b_part_warnings_and_printer_warning(tmp_path, _shared):
    from instacad import worker

    out, _ = worker.interference({"bad": _Part([_Solid(1.0)], valid=False), "ok": _Part()})
    assert out["part_warnings"] == ["bad is not a valid closed solid: its shared volumes may be wrong"]
    path = copy(tmp_path, FIX / "overlap_pair.py")
    (Path(path).parent / ".instacad").mkdir()
    (Path(path).parent / ".instacad" / "printer.json").write_text('{"infill_percent": 300, "wall_mm": 1}',
                                                                  encoding="utf-8")
    out = await check(path)
    assert [w["key"] for w in out["warnings"]] == ["print_settings"]
    assert out["part_warnings"] == []


# --- R4, R5: the scene ----------------------------------------------------------------------------------------

def scene_pairs():
    from instacad import server

    return server.viewer.state.scene["interference"]


def strip(pairs):
    return [{k: v for k, v in p.items() if k not in ("mesh", "mesh_note")} for p in pairs]


async def test_r4a_scene_equals_tool(tmp_path, _shared):
    from instacad import server

    arm = copy(tmp_path, EXAMPLES / "robot_arm.py")
    reply = sc(await server.run_model(arm))
    assert "interference" not in reply
    assert set(reply) == RUN_MODEL_KEYS
    tool = await check(arm)
    scene = scene_pairs()
    assert strip(scene["pairs"]) == tool["pairs"]
    head = json.loads(server.viewer.state.scene_json)["interference"]
    for p in head["pairs"]:
        v = np.frombuffer(base64.b64decode(p["mesh"]["vertices"]), np.float32).reshape(-1, 3)
        t = np.frombuffer(base64.b64decode(p["mesh"]["triangles"]), np.uint32).reshape(-1, 3)
        assert len(v) and len(t) and t.max() < len(v)
        assert p["mesh_note"] is None
    pair = copy(tmp_path, FIX / "overlap_pair.py")
    await server.run_model(pair, joints={"slide": 3}, params={"offset": 5})
    assert scene_pairs()["pairs"][0]["volume_mm3"] == pytest.approx(200, abs=0.001)


def isolated(name: str, module: str = "test_interference") -> None:
    """Run `_iso_<name>()` of `module` in a fresh Python: it builds shapes, and OCP must never load here."""
    import subprocess
    import sys

    tests = Path(__file__).parent
    code = (f"import sys; sys.path[:0] = [{str(tests)!r}, {str(tests.parent)!r}]\n"
            f"import {module} as t\nt._iso_{name}()\nprint('ok')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300,
                         cwd=tests.parent)
    assert out.returncode == 0 and out.stdout.strip().endswith("ok"), out.stdout + out.stderr


def robot_parts():
    from instacad import model as model_mod
    from instacad import worker
    from instacad.params import joint_values, parse_model

    path = EXAMPLES / "robot_arm.py"
    source = path.read_text(encoding="utf-8")
    parsed = parse_model(source)
    model_mod.configure(path.parent, {})
    parts = worker._load_parts(str(path), source, parsed["params"])
    parts, _ = worker._place(parts, parsed.get("placements") or {})
    return worker._pose(parts, parsed["joints"], joint_values(parsed["joints"]))


def _iso_r6a():
    from instacad import worker

    out, _ = worker.interference(robot_parts())
    assert names(out) == [n for n, _ in ROBOT_PAIRS], names(out)
    assert [p["volume_mm3"] for p in out["pairs"]] == pytest.approx([v for _, v in ROBOT_PAIRS], rel=1e-3)


def test_r6a_robot_volumes():
    """Assumption 3 kept as a unit check (the e2e test checks the text)."""
    isolated("r6a")


def test_r4b_bom_does_not_check(monkeypatch):
    """The bom tool and BOM export build with args {} (`server.py`): op_build without `mesh` never runs the check."""
    from instacad import worker

    def boom(*a, **k):
        raise AssertionError("the check ran")

    monkeypatch.setattr(worker, "scene_interference", boom)
    monkeypatch.setattr(worker, "interference", boom)
    out = worker.op_build({"a": _Part(), "b": _Part()}, {})
    assert "interference" not in out and [p["name"] for p in out["parts"]] == ["a", "b"]


async def test_r4b_bom_tool(tmp_path, _shared):
    from instacad import server

    arm = copy(tmp_path, EXAMPLES / "robot_arm.py")
    out = await server.runner.run(Path(arm), op="build", args={})
    assert "error" not in out and "interference" not in out["result"]
    assert "lines" in sc(await server.bom(arm))


def _iso_r4c():
    from build123d import Box, Pos

    from instacad import worker

    def boom(shape, hints=False):
        raise RuntimeError("no mesh")

    worker.mesh_part = boom
    out = worker.scene_interference({"a": Box(10, 10, 10), "b": Pos(5, 0, 0) * Box(10, 10, 10)}, 0)
    assert out["pairs"][0]["mesh"] is None and out["pairs"][0]["mesh_note"] == "RuntimeError: no mesh"


def test_r4c_mesh_error_keeps_the_pair():
    isolated("r4c")


def _iso_r5a():
    from instacad import worker

    parts = robot_parts()
    worker.MAX_SCENE_PAIRS = 9
    out = worker.scene_interference(parts, 0)
    assert out == {"skipped": "10 part pairs to test; ask the agent to run check_interference"}, out
    worker.MAX_SCENE_PAIRS = 10
    assert len(worker.scene_interference(parts, 0)["pairs"]) == 5
    assert len(worker.interference(parts)[0]["pairs"]) == 5  # the tool: no pair limit


def test_r5a_pair_limit():
    isolated("r5a")


def _iso_r5b():
    import itertools
    import time

    from instacad import worker

    parts = robot_parts()
    worker.SCENE_SECONDS = 0
    ticks = itertools.count()
    time.monotonic = lambda: next(ticks)
    out = worker.scene_interference(parts, 0)
    assert out["pairs_tested"] == 10
    assert len(out["failed"]) == 9 and all(f["message"] == "not checked: time limit" for f in out["failed"])


def test_r5b_time_limit():
    isolated("r5b")


def _iso_r5c():
    from instacad import worker

    parts = robot_parts()
    first = worker.scene_interference(parts, 0)["pairs"][0]["mesh"]
    size = worker._mesh_bytes(first)
    worker.SCENE_MESH_BYTES = size
    pairs = worker.scene_interference(parts, 0)["pairs"]
    assert pairs[0]["mesh"] is not None
    assert all(p["mesh"] is None and p["mesh_note"] == "mesh over the size limit" for p in pairs[1:])
    worker.SCENE_MESH_BYTES = size - 1
    assert all(p["mesh"] is None for p in worker.scene_interference(parts, 0)["pairs"])


def test_r5c_mesh_budget():
    isolated("r5c")


async def test_r5d_small_result_cap(tmp_path):
    import pickle

    from instacad import worker

    arm = copy(tmp_path, EXAMPLES / "robot_arm.py")
    big = runner_mod.Runner()
    try:
        full = (await big.run(Path(arm), op="build", args={"mesh": True}))["result"]
    finally:
        big.close()
    used = sum(worker._mesh_bytes(m) for m in full["meshes"])
    overlap = sum(worker._mesh_bytes(p["mesh"]) for p in full["interference"]["pairs"])
    whole = len(pickle.dumps({"result": full}))
    without = whole - overlap
    # Half-way into the overlap bytes: the reply fits without the overlap meshes, not with them. (A re-pickle here
    # is about 1.2 kB larger than the worker's own pickle, so the margin must be wider than that.)
    cap = without + overlap // 2
    refs = sum(worker._mesh_bytes(r["mesh"]) for r in full["references"] if r.get("mesh"))
    # The R5 budget lets every overlap mesh in at this cap, so only the cap fallback can drop them (code review 6).
    assert cap < whole and overlap <= min(worker.SCENE_MESH_BYTES, 0.9 * cap - used - refs)
    small = runner_mod.Runner(max_result_bytes=cap)
    try:
        out = await small.run(Path(arm), op="build", args={"mesh": True})
    finally:
        small.close()
    assert "error" not in out, out.get("error")
    pairs = out["result"]["interference"]["pairs"]
    assert len(pairs) == 5 and all(p["mesh"] is None for p in pairs)


# --- R10: docs and skill ----------------------------------------------------------------------------------------

def test_r10a_docs_and_skill():
    root = Path(__file__).parent.parent
    skill = (root / "plugin" / "skills" / "instacad" / "SKILL.md").read_text(encoding="utf-8")
    fmt = (root / "docs" / "MODEL_FORMAT.md").read_text(encoding="utf-8")
    for text in (skill, fmt):
        assert "check_interference" in text and "volume_mm3" in text
    assert "Parts that only touch" in skill

