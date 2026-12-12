"""Spec 008 integration: check_printable (R1.a, R1.b, R1.c), send_to_slicer with the fake slicer in a real MCP
session (R2.a), a failed export and standard parts (R2.b), slicer resolution through the tool (R3.a), and the checks
in the published scene (R5). The fake slicer is tests/fixtures/fake_slicer.py; no real slicer ever starts."""

import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from conftest import EXAMPLES, FIX
from conftest import shim as make_shim
from instacad import printing
from instacad import server
from instacad import viewer_server as vs
from instacad.params import parse_model
from test_viewer_server import viewer_running

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
PRINTED = ["base", "turret", "upper_arm", "forearm", "gripper"]  # robot_arm.py without its two servos


@pytest.fixture(autouse=True)
def _fresh_state(runner, monkeypatch):
    monkeypatch.setattr(vs, "state", vs.ViewerState())
    monkeypatch.setenv(vs.PORTS_ENV, "47860-47863")
    monkeypatch.delenv("INSTACAD_SLICER", raising=False)


@pytest.fixture
def launched(monkeypatch):
    calls = []
    monkeypatch.setattr(printing, "launch", lambda kind, path, file, **kw: calls.append((kind, path, str(file))))
    return calls


def sc(r):
    return r.structured_content


def arm(tmp_path) -> Path:
    path = tmp_path / "robot_arm.py"
    shutil.copy(EXAMPLES / "robot_arm.py", path)
    return path


def by_name(checks):
    return {p["name"]: p for p in checks["parts"]}


# ---- R1 ----

async def test_r1a_bracket_and_bed_fit(tmp_path):
    out = sc(await server.check_printable(str(EXAMPLES / "bracket.py")))
    c = out["checks"]
    assert c["ok"] is True and c["bed"] == [256.0, 256.0, 256.0]
    assert all(p["valid"] and p["closed"] and p["fits_bed"] == "yes" and p["printed"] for p in c["parts"])
    model = tmp_path / "sizes.py"
    model.write_text('from build123d import *\nPARAMS = {}\n\ndef build(p):\n    return {"long": Box(300, 10, 200), '
                     '"cube": Box(256, 256, 256), "bar": Box(300, 10, 10)}\n', encoding="utf-8")
    c = by_name(sc(await server.check_printable(str(model), bed=[256, 256, 256]))["checks"])
    assert (c["long"]["fits_bed"], c["cube"]["fits_bed"], c["bar"]["fits_bed"]) == ("no", "yes", "no")
    out = sc(await server.check_printable(str(model), bed=[256, 256, 310]))
    assert by_name(out["checks"])["bar"]["fits_bed"] == "rotated"
    assert out["checks"]["ok"] is True and any("only when rotated" in m for m in out["checks"]["messages"])
    out = sc(await server.check_printable(str(model), bed=[256, 256, 256]))
    assert out["checks"]["ok"] is False and any("long" in m and "does not fit" in m for m in out["checks"]["messages"])
    assert sc(await server.check_printable(str(model), bed=[5, 256, 256]))["error"]["code"] == "params"
    (only,) = sc(await server.check_printable(str(model), part="cube"))["checks"]["parts"]
    assert only["name"] == "cube"


async def test_r1b_closed_check_on_an_open_shell(tmp_path):
    expr = ('__import__("instacad.worker").worker.check_parts({"s": Shell(Box(10, 10, 10).faces()[:5])}, {}, '
            '[256, 256, 256])["parts"][0]["closed"]')
    out = sc(await server.inspect(str(EXAMPLES / "bracket.py"), expr))
    assert out["value"] is False, out
    model = tmp_path / "shell.py"
    model.write_text('from build123d import *\nPARAMS = {}\n\ndef build(p):\n'
                     '    return {"s": Shell(Box(10, 10, 10).faces()[:5])}\n', encoding="utf-8")
    assert sc(await server.check_printable(str(model)))["error"]["code"] == "bad_result"


async def test_r1c_robot_arm_zero_pose_and_standard_parts(tmp_path):
    model = arm(tmp_path)
    model.write_bytes(re.sub(rb'("shoulder": \{[^}]*"value": )[-\d.]+', rb"\g<1>60.0", model.read_bytes()))
    assert parse_model(model.read_bytes())["joints"]["shoulder"]["value"] == 60.0
    c = by_name(sc(await server.check_printable(str(model)))["checks"])
    assert not c["shoulder_servo"]["printed"] and not c["elbow_servo"]["printed"]
    assert c["shoulder_servo"]["standard"] == "SG90"
    assert [n for n, p in c.items() if p["printed"]] == PRINTED
    zero = dict.fromkeys(k for k, j in parse_model(model.read_bytes())["joints"].items() if j["type"] != "fixed")
    m = sc(await server.measure(str(model), joints={k: 0 for k in zero}))
    for p in m["parts"]:
        assert c[p["name"]]["size"] == pytest.approx(p["bbox"]["size"], abs=1e-6), p["name"]
    posed = {p["name"]: p["bbox"]["size"] for p in sc(await server.measure(str(model)))["parts"]}
    assert posed["forearm"] != pytest.approx(c["forearm"]["size"], abs=1e-3)  # the shoulder at 60 moved it


# ---- R2 ----

def read_3mf(path: Path) -> dict:
    """{object name: lowest z} of a 3MF."""
    import xml.etree.ElementTree as ET

    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = {"m": root.tag[1:].split("}")[0]}
    out = {}
    for obj in root.iter(f"{{{ns['m']}}}object"):
        zs = [float(v.get("z")) for v in obj.iter(f"{{{ns['m']}}}vertex")]
        if zs:
            out[obj.get("name")] = min(zs)
    return out


async def test_r2a_send_to_slicer_in_a_real_session(tmp_path):
    model = arm(tmp_path)
    folder = tmp_path / "fake slicer ñ"
    folder.mkdir()
    shutil.copy(FIX / "fake_slicer.py", folder / "fake_slicer.py")
    shim = make_shim(folder / "fake slicer", folder / "fake_slicer.py")  # 034 R6: .cmd on Windows, sh elsewhere
    log = tmp_path / "argv.json"
    env = {**os.environ, "INSTACAD_VIEWER_PORTS": "47864-47867", "INSTACAD_SLICER": str(shim),
           "FAKE_SLICER_LOG": str(log)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT), env=env)
    async with Client(params) as c:
        out = (await c.call_tool("send_to_slicer", {"path": str(model)})).structured_content
        assert "error" not in out, out
        path = Path(out["path"])
        assert path == tmp_path / "exports" / "robot_arm.3mf" and out["slicer"] == str(shim)
        assert "arrange" in out["message"]
        objects = read_3mf(path)
        assert sorted(objects) == sorted(PRINTED)
        assert all(z == pytest.approx(0, abs=1e-6) for z in objects.values()), objects
        deadline = time.monotonic() + 30
        while not log.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert json.loads(log.read_text(encoding="utf-8")) == [str(path)]
        after = (await c.call_tool("run_model", {"path": str(model)})).structured_content
        assert "error" not in after, after


async def test_r2b_failed_export_keeps_the_old_file_and_standard_parts(tmp_path, launched):
    model = arm(tmp_path)
    exports = tmp_path / "exports"
    exports.mkdir()
    (exports / "robot_arm.3mf").write_bytes(b"old")
    (exports / "robot_arm.3mf.instacad-tmp").mkdir()  # the temp name cannot be written: the export fails
    out = sc(await server.send_to_slicer(str(model)))
    assert out["error"]["code"] == "export", out
    assert (exports / "robot_arm.3mf").read_bytes() == b"old" and launched == []
    (exports / "robot_arm.3mf.instacad-tmp").rmdir()
    for parts, code in [(["shoulder_servo"], "params"), (["nope"], "part")]:
        out = sc(await server.send_to_slicer(str(model), parts=parts))
        assert out["error"]["code"] == code, (parts, out)
    assert launched == []
    run = sc(await server.run_model(str(model)))
    out = sc(await server.send_to_slicer(str(model), parts=["base"], expect_revision=run["revision"]))
    assert "error" not in out, out
    assert sorted(read_3mf(exports / "robot_arm.3mf")) == ["base"] and len(launched) == 1


async def test_r3a_slicer_resolution_through_the_tool(tmp_path, launched, monkeypatch):
    model = arm(tmp_path)
    exe = tmp_path / "my slicer.exe"
    exe.write_bytes(b"")
    (tmp_path / ".instacad").mkdir(exist_ok=True)
    (tmp_path / ".instacad" / "printer.json").write_text(json.dumps({"slicer": str(exe), "bed": [256, 256, 256]}))
    monkeypatch.setenv("INSTACAD_SLICER", str(tmp_path / "missing.exe"))
    out = sc(await server.send_to_slicer(str(model)))
    assert out["slicer"] == str(exe) and launched[-1][:2] == ("exe", str(exe)), out
    assert any("INSTACAD_SLICER" in w for w in out["warnings"])
    monkeypatch.delenv("INSTACAD_SLICER")
    (tmp_path / ".instacad" / "printer.json").write_text("{}")
    monkeypatch.setattr(printing, "known_slicer_paths", lambda *a, **k: [])
    out = sc(await server.send_to_slicer(str(model)))
    assert out["slicer"] == "default app" and launched[-1][0] == "default", out


async def test_r5_checks_travel_with_the_scene(tmp_path):
    model = arm(tmp_path)
    async with viewer_running() as st:
        await server.run_model(str(model))
        checks = st.scene["checks"]
        assert checks["bed"] == [256.0, 256.0, 256.0] and len(checks["parts"]) == 7
        printing.write_bed(tmp_path, [180, 180, 180])
        await server.run_model(str(model))
        assert st.scene["checks"]["bed"] == [180.0, 180.0, 180.0]


# ---- Codex code review of 008 ----

async def test_review5_duplicate_parts_are_params(tmp_path, launched):
    out = sc(await server.send_to_slicer(str(arm(tmp_path)), parts=["base", "base"]))
    assert out["error"]["code"] == "params" and "base" in out["error"]["message"], out
    assert launched == []


async def test_review7_exports_is_a_file_gives_export(tmp_path, launched):
    model = arm(tmp_path)
    (tmp_path / "exports").write_text("not a folder")
    out = sc(await server.send_to_slicer(str(model)))
    assert out["error"]["code"] == "export", out
    assert launched == [] and (tmp_path / "exports").read_text() == "not a folder"


# ---- 030 R1: one printed-or-bought rule (PART_INFO kind, else bought for a catalog part) ----

def bought_mix(tmp_path) -> Path:
    shutil.copy(FIX / "bought_mix.py", tmp_path / "bought_mix.py")
    shutil.copytree(FIX / "imports", tmp_path / "imports")
    return tmp_path / "bought_mix.py"


async def test_030_r1a_check_printable_skips_bought_parts(tmp_path):
    model = bought_mix(tmp_path)
    out = sc(await server.check_printable(str(model), bed=[256, 256, 256]))
    assert "error" not in out, out
    c = by_name(out["checks"])
    assert sorted(c) == ["battery", "body", "motor", "servo_a", "servo_b"]  # the reference is not a row
    assert [n for n in sorted(c) if not c[n]["printed"]] == ["battery", "motor", "servo_b"]
    assert c["servo_b"]["standard"] == "SG90"
    assert "standard" not in c["battery"] and "standard" not in c["motor"]
    assert not any("battery" in m or "motor" in m for m in out["checks"]["messages"]), out["checks"]["messages"]
    assert out["checks"]["ok"] is True  # the 300 mm battery is bought: it does not fail the bed check


async def test_030_r1b_r1c_slicer_sends_printed_parts_only(tmp_path, launched):
    model = bought_mix(tmp_path)
    out = sc(await server.send_to_slicer(str(model)))
    assert "error" not in out, out
    path = tmp_path / "exports" / "bought_mix.3mf"
    assert sorted(read_3mf(path)) == ["body", "servo_a"] and len(launched) == 1
    before = path.read_bytes()
    out = sc(await server.send_to_slicer(str(model), parts=["battery"]))
    assert out["error"]["code"] == "params", out
    assert "battery" in out["error"]["message"] and "bought" in out["error"]["message"], out
    assert path.read_bytes() == before and len(launched) == 1


async def test_030_r1d_run_model_bom_and_checks_agree(tmp_path):
    model = bought_mix(tmp_path)
    run = sc(await server.run_model(str(model)))
    assert "error" not in run, run
    kinds = {p["name"]: p["kind"] for p in run["parts"]}
    checks = by_name(sc(await server.check_printable(str(model), bed=[256, 256, 256]))["checks"])
    assert {n: ("printed" if r["printed"] else "bought") for n, r in checks.items()} == kinds
    servo_a = next(p for p in run["parts"] if p["name"] == "servo_a")
    assert servo_a["mass_source"] == "catalog"  # 012: a printed SG90 keeps its catalog mass
    bom = sc(await server.bom(str(model)))
    assert "error" not in bom, bom
    assert {n: line["kind"] for line in bom["lines"] for n in line["parts"]} == kinds


async def test_030_r1e_every_part_bought(tmp_path, launched):
    model = tmp_path / "all_bought.py"
    model.write_text('from build123d import *\nPARAMS = {}\nPART_INFO = {"a": {"kind": "bought"}, "b": {"kind": '
                     '"bought"}}\n\ndef build(p):\n    return {"a": Box(10, 10, 10), "b": Pos(20, 0, 0) * Box(5, 5, 5)}\n',
                     encoding="utf-8")
    out = sc(await server.check_printable(str(model)))
    assert out["checks"]["message"] == "nothing to print" and out["checks"]["ok"] is True, out
    out = sc(await server.send_to_slicer(str(model)))
    assert out["error"]["code"] == "params" and out["error"]["message"] == "nothing to print: every part is bought", out
    assert launched == []
