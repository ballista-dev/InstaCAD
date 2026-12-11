"""Spec 013: BOM lines, the bom tool, the scene BOM and the CSV export."""

import csv
import shutil

import pytest

from conftest import EXAMPLES
from instacad import bom, server
from instacad import viewer_server as viewer

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def row(name, kind="printed", mass=None, material="PLA", **kw):
    return {"name": name, "kind": kind, "mass_g": mass, "material": material, **kw}


def test_r1b_grouping_and_line_mass():
    rows = [row("a", mass=10.0, label="Wheel"), row("b", mass=10.0, label="Wheel")]
    (line,) = bom.lines(rows)
    assert (line["qty"], line["mass_each_g"], line["mass_g"], line["parts"]) == (2, 10.0, 20.0, ["a", "b"])
    rows = [row("a", mass=10.0, label="Wheel"), row("b", mass=12.0, label="Wheel")]
    (line,) = bom.lines(rows)
    assert (line["mass_each_g"], line["mass_g"]) == (None, 22.0)
    # The line total is the full-precision sum when the worker gives it.
    (line,) = bom.lines(rows, {"a": 10.04, "b": 12.04})
    assert line["mass_g"] == 22.1


def test_r1_order_kind_material_and_notes():
    rows = [row("z", kind="bought", material=None, standard="SG90", note="pocket"),
            row("y", kind="bought", material=None, standard="SG90", note="pocket"),
            row("b"), row("a", label="arm", note="x"), row("c", material="PETG", label="arm", note="y"),
            row("d", label="Arm")]
    lines = bom.lines(rows)
    assert [(l["item"], l["name"], l["kind"]) for l in lines] == [
        (1, "Arm", "printed"), (2, "arm", "printed"), (3, "arm", "printed"), (4, "b", "printed"),
        (5, "SG90", "bought")]
    assert lines[4]["parts"] == ["z", "y"] and lines[4]["note"] == "pocket" and lines[4]["qty"] == 2
    assert [l["material"] for l in lines[1:3]] == ["PLA", "PETG"]  # same key: build order


def test_r1c_mixed_known_and_unknown():
    (line,) = bom.lines([row("a", kind="bought", mass=5.0, label="Cell"), row("b", kind="bought", label="Cell")])
    assert (line["mass_g"], line["mass_each_g"]) == (None, None)


async def test_r1a_r2a_robot_arm(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    path = str(tmp_path / "ex" / "robot_arm.py")
    out = sc(await server.bom(path))
    built = sc(await server.run_model(path))
    assert out["revision"] == built["revision"]
    sg90 = next(l for l in out["lines"] if l["name"] == "SG90")
    assert (sg90["kind"], sg90["qty"]) == ("bought", 2)
    assert sg90["parts"] == [p["name"] for p in built["parts"] if p.get("standard") == "SG90"]
    printed = [l for l in out["lines"] if l["kind"] == "printed"]
    assert printed and all(l["qty"] == 1 for l in printed)
    assert out["mass_total_g"] == built["mass_total_g"] and out["mass_unknown"] == built["mass_unknown"]


async def test_r4a_scene_carries_the_bom_of_its_build(tmp_path):
    import anyio

    shutil.copytree(EXAMPLES, tmp_path / "ex")
    path = str(tmp_path / "ex" / "box_lid.py")
    # Two builds at once (code review 6): whichever is shown, its BOM is the BOM of that build.
    async with anyio.create_task_group() as tg:
        for w in (50.0, 70.0):
            tg.start_soon(server.run_model, path, {"width": w})
    scene = viewer.state.scene
    shown = sc(await server.bom(path, params=scene["params"]))
    assert scene["revision"] == shown["revision"]
    assert scene["bom"] == shown["lines"]


async def test_r5a_csv_export(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    path = str(tmp_path / "ex" / "robot_arm.py")
    out = sc(await server.export(path, "bom_csv"))
    (p,) = out["paths"]
    assert p.endswith("robot_arm_bom.csv")
    with open(p, encoding="utf-8", newline="") as f:
        raw = f.read()
    assert not raw.startswith("﻿") and "\r\n" in raw
    read = list(csv.DictReader(raw.splitlines()))
    lines = sc(await server.bom(path))["lines"]
    assert len(read) == len(lines)
    for r, l in zip(read, lines):
        assert r["name"] == l["name"] and int(r["qty"]) == l["qty"]
        assert r["parts"] == ";".join(l["parts"])
        assert r["mass_g"] == ("" if l["mass_g"] is None else str(l["mass_g"]))
    bad = sc(await server.export(path, "bom_csv", part="base"))
    assert bad["error"]["code"] == "params"
