"""Spec 031 R6: the `check` tool (print checks in the zero pose and overlaps in the built pose, one call)."""

import json
import shutil

import pytest

from conftest import EXAMPLES as EX, FIX
from instacad import server

pytestmark = pytest.mark.anyio
SHARED = ("revision", "params", "joints", "log", "warnings")
CUBES = """from build123d import *
PARAMS = {"gap": 5.0}
def build(p):
    return {"a": Box(10, 10, 10), "b": Pos(10 + p["gap"], 0, 0) * Box(10, 10, 10)}
"""


@pytest.fixture(autouse=True)
def _shared(runner):
    """Every tool call uses the session runner (server.runner) and its warm spare."""


def sc(result):
    return result.structured_content


async def test_r6a_overlap_and_print(tmp_path):
    path = tmp_path / "cubes.py"
    path.write_text(CUBES, encoding="utf-8")
    out = sc(await server.check(str(path), params={"gap": -1}))
    assert "error" not in out, out
    (pair,) = out["overlaps"]["pairs"]
    assert pair["parts"] == ["a", "b"] and pair["volume_mm3"] == pytest.approx(100, abs=0.01)
    assert out["print"] == {"ok": True, "bed": [256.0, 256.0, 256.0], "not_printed": []}
    assert out["problems"] == ["a and b overlap by 100 mm³"]
    clean = sc(await server.check(str(path)))
    assert clean["problems"] == [] and clean["overlaps"]["pairs"] == []


async def test_r6b_full_equals_the_two_tools(tmp_path):
    model = tmp_path / "bought_mix.py"
    shutil.copy(FIX / "bought_mix.py", model)
    shutil.copytree(FIX / "imports", tmp_path / "imports")
    full = sc(await server.check(str(model), bed=[256, 256, 256], detail="full"))
    assert "error" not in full, full
    printable = sc(await server.check_printable(str(model), bed=[256, 256, 256]))
    overlaps = sc(await server.check_interference(str(model)))
    assert full["print"] == printable["checks"]
    assert full["overlaps"] == {k: v for k, v in overlaps.items() if k not in SHARED}
    compact = sc(await server.check(str(model), bed=[256, 256, 256]))
    assert sorted(compact["print"]["not_printed"]) == ["battery", "motor", "servo_b"]


async def test_r6b_bed_problem_and_nothing_to_print(tmp_path):
    big = tmp_path / "big.py"
    big.write_text('from build123d import *\nPARAMS = {}\n\ndef build(p):\n    return {"slab": Box(300, 300, 10)}\n',
                   encoding="utf-8")
    out = sc(await server.check(str(big)))
    assert out["print"]["ok"] is False and any("does not fit" in p for p in out["problems"]), out
    bought = tmp_path / "bought.py"
    bought.write_text('from build123d import *\nPARAMS = {}\nPART_INFO = {"a": {"kind": "bought"}}\n\n'
                      'def build(p):\n    return {"a": Box(10, 10, 10)}\n', encoding="utf-8")
    out = sc(await server.check(str(bought)))
    assert out["print"]["nothing_to_print"] is True and out["print"]["not_printed"] == ["a"]


async def test_r6c_joint_pose_for_overlaps_zero_pose_for_print():
    path = str(FIX / "overlap_pair.py")
    zero = sc(await server.check(path))
    assert [p["parts"] for p in zero["overlaps"]["pairs"]] == [["a", "b"]] and zero["joints"] == {"slide": 0.0}
    posed = sc(await server.check(path, joints={"slide": 20}, detail="full"))
    assert posed["overlaps"]["pairs"] == [] and posed["joints"] == {"slide": 20}  # b moved away
    assert posed["print"] == sc(await server.check_printable(path))["checks"]  # print: the zero pose
    # A hinge that turns a part changes its size, so a posed print check would differ from the zero pose.
    arm = str(EX / "robot_arm.py")
    turned = sc(await server.check(arm, joints={"shoulder": 90}, detail="full"))
    assert turned["print"] == sc(await server.check_printable(arm))["checks"]
    posed_size = sc(await server.measure(arm, part="upper_arm", joints={"shoulder": 90}))["parts"][0]["bbox"]["size"]
    row = next(r for r in turned["print"]["parts"] if r["name"] == "upper_arm")
    assert row["size"] != pytest.approx(posed_size)


async def test_r6d_r6e_argument_errors(tmp_path):
    path = str(FIX / "overlap_pair.py")
    for parts, code in (([], "params"), ("a", "params"), (["zz"], "part")):
        r = await server.check(path, parts=parts)
        assert r.is_error and sc(r)["error"]["code"] == code, (parts, sc(r))
    mix = tmp_path / "bought_mix.py"
    shutil.copy(FIX / "bought_mix.py", mix)
    shutil.copytree(FIX / "imports", tmp_path / "imports")
    r = await server.check(str(mix), parts=["shell"])
    assert r.is_error and sc(r)["error"]["code"] == "part" and "reference" in sc(r)["error"]["message"]
    dup = sc(await server.check(path, parts=["a", "a"]))
    assert "error" not in dup
    r = await server.check(path, expect_revision="0000000000000000")
    assert r.is_error and sc(r)["error"]["code"] == "stale_revision"
    r = await server.check(path, detail="short")
    assert r.is_error and sc(r)["error"]["code"] == "params"
