"""Spec 007 integration: bd_warehouse in the worker (R3.a), `standard` in results (R4.a), parts.py errors as
`params`, list_standard_parts without build123d (R5.a) and the servos in robot_arm.py (R8.a)."""

import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from mcp import Client, StdioServerParameters

from conftest import EXAMPLES
from instacad import server
from instacad.worker import FAIL_IMPORT_ENV

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def part(out, name):
    return next(p for p in out["parts"] if p["name"] == name)


WAREHOUSE = '''from build123d import *
from bd_warehouse.bearing import SingleRowDeepGrooveBallBearing
from bd_warehouse.fastener import HexNut, SocketHeadCapScrew
from bd_warehouse.gear import SpurGear
from bd_warehouse.thread import IsoThread

PARAMS = {"w": 1.0}


def build(p):
    rod = Cylinder(2.5, 20) + IsoThread(major_diameter=6, pitch=1, length=20, external=True, end_finishes=("fade", "fade"))
    return {"gear": SpurGear(module=1, tooth_count=20, pressure_angle=20, thickness=5),
            "rod": Pos(40, 0, 0) * rod,
            "screw": Pos(0, 40, 0) * SocketHeadCapScrew("M3-0.5", 10),
            "nut": Pos(0, 60, 0) * HexNut("M3-0.5"),
            "bearing": Pos(40, 40, 0) * SingleRowDeepGrooveBallBearing("M8-22-7")}
'''


async def test_r3a_bd_warehouse_parts_build_valid(tmp_path):
    path = tmp_path / "warehouse.py"
    path.write_text(WAREHOUSE, encoding="utf-8")
    out = sc(await server.run_model(str(path), timeout=300))
    assert "error" not in out, out["error"]
    assert {p["name"]: p["valid"] for p in out["parts"]} == dict.fromkeys(["gear", "rod", "screw", "nut", "bearing"],
                                                                           True)


STD = '''from build123d import *
from instacad.parts import servo

PARAMS = {"name": "SG90"}
PLACEMENTS = {"s": {"move": [0.0, 0.0, 5.0], "rotate": [0.0, 0.0, 30.0]}}
JOINTS = {"j": {"type": "hinge", "parent": "p", "child": "s", "origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0],
                "min": -90.0, "max": 90.0, "value": 20.0}}


def build(p):
    s = servo(p["name"])
    return {"s": s.moved(Location((40, 0, 0), (0, 0, 90))).shape, "p": s.shape + Box(5, 5, 5),
            "c": Pos(0, 0, -60) * (s.shape - Pos(0, 0, -8) * Box(4, 4, 4))}
'''


async def test_r4a_standard_label_and_volume(tmp_path):
    path = tmp_path / "std.py"
    path.write_text(STD, encoding="utf-8")
    out = sc(await server.run_model(str(path)))
    assert "error" not in out, out["error"]
    assert part(out, "s")["standard"] == "SG90"  # moved, placed and posed: still the bought part
    assert "standard" not in part(out, "p")  # fused: printed
    assert "standard" not in part(out, "c")  # a cut keeps the label, but not the catalog volume
    out = sc(await server.run_model(str(path), params={"name": "XX9"}))
    assert out["error"]["code"] == "params" and "unknown servo" in out["error"]["message"]


async def test_r8a_servo_moves_with_its_link(tmp_path):
    path = tmp_path / "robot_arm.py"
    shutil.copy(EXAMPLES / "robot_arm.py", path)
    out = sc(await server.run_model(str(path)))
    assert [part(out, n)["standard"] for n in ("shoulder_servo", "elbow_servo")] == ["SG90", "SG90"]

    async def com(shoulder):
        m = sc(await server.measure(str(path), joints={"shoulder": shoulder}))
        return {p["name"]: np.array(p["center_of_mass"]) for p in m["parts"]}

    a, b = await com(30), await com(60)
    t = np.radians(30)  # 30° more about +Y through the shoulder: x' = x cos + z sin, z' = -x sin + z cos
    ry = np.array([[np.cos(t), 0, np.sin(t)], [0, 1, 0], [-np.sin(t), 0, np.cos(t)]])
    o = np.array([0.0, 0.0, 40.0])
    for n in ("upper_arm", "elbow_servo"):
        assert b[n] == pytest.approx(o + ry @ (a[n] - o), abs=0.01)
    assert b["shoulder_servo"] == pytest.approx(a["shoulder_servo"], abs=1e-6)  # it sits in the turret

    # 007 review 6: the elbow servo's shaft direction (center of mass -> shaft face center) turns with its link.
    expr = ('[list(f.center()) for f in parts["elbow_servo"].faces().filter_by(GeomType.CYLINDER) '
            'if abs(f.radius - 2.4) < 1e-6]')

    async def shaft_dir(shoulder, c):
        pts = sc(await server.inspect(str(path), expr, joints={"shoulder": shoulder}))["value"]
        d = np.mean(np.array(pts), axis=0) - c
        return d / np.linalg.norm(d)

    da, db = await shaft_dir(30, a["elbow_servo"]), await shaft_dir(60, b["elbow_servo"])
    assert db == pytest.approx(ry @ da, abs=1e-6)
    assert abs(np.dot(db, da)) < 1 - 1e-3  # it did turn


async def test_r5a_list_standard_parts_without_build123d():
    env = {**os.environ, "INSTACAD_VIEWER_PORTS": "47852-47855", FAIL_IMPORT_ENV: "1"}
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT), env=env)
    async with Client(params) as c:
        r = await c.call_tool("list_standard_parts", {})
        out = r.structured_content
        assert not r.is_error
        assert [p["name"] for p in out["parts"]] == ["SG90", "MG996R", "NEMA17"]
        assert [k["kind"] for k in out["bd_warehouse"]] == ["gears", "threads", "fasteners", "bearings"]
        assert out["parts"][0]["sizes"]["body_length"] == {"value": 22.2, "status": "Sourced", "source": "S1"}
        # 007 review 5 and 7: hole centers and diameters (from docs/STANDARD_PARTS.md), datums Unverified.
        holes = {p["name"]: p["holes"] for p in out["parts"]}
        assert holes["SG90"] == [{"center": [-8.85, 0.0, 0.0], "diameter": 2.0},
                                 {"center": [19.05, 0.0, 0.0], "diameter": 2.0}]
        assert holes["MG996R"] == [{"center": [x, y, 0.0], "diameter": 4.5} for x in (-14.6, 34.9) for y in (-5.0, 5.0)]
        assert holes["NEMA17"] == [{"center": [x, y, 0.0], "diameter": 3.5} for x in (-15.5, 15.5) for y in (-15.5, 15.5)]
        sizes = {p["name"]: p["sizes"] for p in out["parts"]}
        assert sizes["SG90"]["hole_spacing_x"] == {"value": 27.9, "status": "Sourced", "source": "S8"}
        assert sizes["SG90"]["shaft_top"] == {"value": 14.0, "status": "Sourced", "source": "S6"}
        assert sizes["NEMA17"]["hole_diameter"] == {"value": 3.5, "status": "Sourced", "source": "S6"}
        assert sizes["SG90"]["body_height"]["status"] == sizes["MG996R"]["body_height"]["status"] == "Unverified"
        assert sizes["NEMA17"]["shaft_length"]["status"] == "Unverified"
        doc = (await c.call_tool("doctor", {})).structured_content
        assert doc["status"] == "fail"


STEPPERS = """from build123d import *
from bd_warehouse.fastener import SocketHeadCapScrew
from instacad.parts import standard, stepper

PARAMS = {"length": 40.0}


def build(p):
    m = stepper("NEMA17", p["length"]).shape
    return {"motor": m, "short": Pos(60, 0, 0) * (m - Pos(0, 0, -40) * Box(50, 50, 20)),
            "screw": Pos(0, 60, 0) * standard(SocketHeadCapScrew("M3-0.5", 10) - Box(1, 1, 1), "M3x10")}
"""


async def test_review1_stepper_label_has_its_length(tmp_path):
    path = tmp_path / "steppers.py"
    path.write_text(STEPPERS, encoding="utf-8")
    for length in (40.0, 48.0):
        out = sc(await server.run_model(str(path), params={"length": length}))
        assert "error" not in out, out
        assert part(out, "motor")["standard"] == "NEMA17"
        assert "standard" not in part(out, "short")  # cut 10 mm shorter: the geometry of a 30 mm stepper, printed
        assert part(out, "screw")["standard"] == "M3x10"  # a marked bd_warehouse part is label-only
    labels = sc(await server.inspect(str(path), "parts['motor'].label", params={"length": 48.0}))["value"]
    assert labels == "std:NEMA17:48"


async def test_review8_huge_int_is_params(tmp_path):
    path = tmp_path / "huge.py"
    path.write_text("from instacad.parts import stepper\nPARAMS = {}\n\ndef build(p):\n"
                    "    return stepper('NEMA17', 10**1000).shape\n", encoding="utf-8")
    err = sc(await server.run_model(str(path)))["error"]
    assert err["code"] == "params" and "length" in err["message"], err


async def test_review2_zero_pose_export_accepts_the_run_model_revision(tmp_path):
    path = tmp_path / "robot_arm.py"
    shutil.copy(EXAMPLES / "robot_arm.py", path)
    rev = sc(await server.run_model(str(path)))["revision"]
    out = sc(await server.export(str(path), "stl", part="base", pose="zero", expect_revision=rev))
    assert "error" not in out, out
    path.write_bytes(path.read_bytes() + b"\n# changed\n")
    out = sc(await server.export(str(path), "stl", part="base", pose="zero", expect_revision=rev))
    assert out["error"]["code"] == "stale_revision"
