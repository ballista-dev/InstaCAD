"""T4: tool contract (run_model, measure, inspect, export, doctor, paths), calling the tool functions directly.

Read-back of exports goes through the worker too, so this process never imports build123d.
"""

from pathlib import Path

import pytest

from instacad import doctor as doctor_mod
from instacad import server
from instacad.runner import Runner
from instacad.worker import FAIL_IMPORT_ENV

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
from conftest import EXAMPLES as EX, FIX


@pytest.fixture(autouse=True)
def _shared(runner):
    """Every tool call uses the session runner (server.runner) and its warm spare."""


def sc(result):
    return result.structured_content


async def test_run_model_box_lid_override():
    out = sc(await server.run_model(str(EX / "box_lid.py"), params={"width": 50}))
    box = next(p for p in out["parts"] if p["name"] == "box")
    assert box["bbox"]["size"][0] == pytest.approx(50)
    assert out["params"]["width"] == 50
    assert {"revision", "params", "log"} <= out.keys()


async def test_errors_are_tool_results():
    r = await server.run_model(str(FIX / "syntax_error.py"))
    assert r.is_error and sc(r)["error"] == {"code": "syntax", "message": "'(' was never closed", "line": 7}


CUBES = """from build123d import *
PARAMS = {"gap": 5.0}
def build(p):
    return {"a": Box(10, 10, 10), "b": Pos(10 + p["gap"], 0, 0) * Box(10, 10, 10)}
"""


async def test_measure(tmp_path):
    path = tmp_path / "cubes.py"
    path.write_text(CUBES, encoding="utf-8")
    out = sc(await server.measure(str(path), part="a", other_part="b"))
    assert out["distance"] == pytest.approx(5.0, abs=0.01)
    assert sc(await server.measure(str(path), params={"gap": 0}, part="a", other_part="b"))["distance"] == \
        pytest.approx(0, abs=1e-9)

    everything = sc(await server.measure(str(path)))
    a = everything["parts"][0]
    assert [p["name"] for p in everything["parts"]] == ["a", "b"]
    assert a["volume"] == pytest.approx(1000) and a["area"] == pytest.approx(600)
    assert a["center_of_mass"] == pytest.approx([0, 0, 0], abs=1e-9)

    bad = sc(await server.measure(str(path), part="c"))["error"]
    assert bad["code"] == "part" and "a, b" in bad["message"]
    assert sc(await server.measure(str(path), other_part="b"))["error"]["code"] == "params"


async def test_inspect():
    expr = '[e.radius for e in parts["plate"].faces().sort_by(Axis.Z)[-1].inner_wires().edges()]'
    out = sc(await server.inspect(str(EX / "filleted_plate.py"), expr, params={"hole_d": 6}))
    assert out["value"] == pytest.approx([3, 3, 3, 3]) and out["repr"] is False

    out = sc(await server.inspect(str(EX / "filleted_plate.py"), 'parts["plate"].bounding_box().size'))
    assert out["repr"] is True and "Vector" in out["value"]

    err = sc(await server.inspect(str(EX / "filleted_plate.py"), "1/0"))["error"]
    assert err["code"] == "inspect" and "ZeroDivisionError" in err["message"]


READBACK = """from build123d import *
PARAMS = {"files": ""}
def read(file):
    return import_step(file) if file.endswith(".step") else Compound(Mesher().read(file))
def build(p):
    return {f.rsplit("_", 1)[1].split(".")[0]: read(f) for f in p["files"].split("|")}
"""


@pytest.mark.parametrize("fmt, size_tol, vol_tol", [("step", 0.05, 0.001), ("stl", 0.2, 0.02), ("3mf", 0.2, 0.02)])
async def test_export_reads_back(tmp_path, fmt, size_tol, vol_tol):
    src = {p["name"]: p for p in sc(await server.run_model(str(EX / "bracket.py")))["parts"]}
    out = sc(await server.export(str(EX / "bracket.py"), fmt, out_dir=str(tmp_path)))
    assert "error" not in out, out
    assert len(out["paths"]) == 2
    reader = tmp_path / "readback.py"
    reader.write_text(READBACK, encoding="utf-8")
    assert all(Path(f).is_absolute() and Path(f).parent == tmp_path for f in out["paths"])
    back = sc(await server.run_model(str(reader), params={"files": "|".join(out["paths"])}))
    assert "error" not in back, back
    assert sorted(p["name"] for p in back["parts"]) == ["base", "upright"]
    for part in back["parts"]:
        name = part["name"]
        assert part["bbox"]["size"] == pytest.approx(src[name]["bbox"]["size"], abs=size_tol)
        assert part["volume"] == pytest.approx(src[name]["volume"], rel=vol_tol)
        assert part["closed"]


async def test_export_default_dir_and_single_part(tmp_path):
    model = tmp_path / "m.py"
    model.write_text((EX / "bracket.py").read_text(encoding="utf-8"), encoding="utf-8")
    out = sc(await server.export(str(model), "stl", part="base"))
    assert out["paths"] == [str(tmp_path / "exports" / "m_base.stl")]
    assert sorted(p.name for p in (tmp_path / "exports").iterdir()) == ["m_base.stl"]  # no temp files left


async def test_failed_export_publishes_nothing(tmp_path):
    model = tmp_path / "m.py"
    model.write_text((EX / "bracket.py").read_text(encoding="utf-8"), encoding="utf-8")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    # A directory where part 2's temp file must go makes part 2 fail after part 1 was written.
    (out_dir / "m_upright.stl.instacad-tmp").mkdir()
    # A temp file left by an earlier, killed export: the runner removes it after a failed export.
    (out_dir / "old_base.stl.instacad-tmp").write_bytes(b"partial")
    out = sc(await server.export(str(model), "stl", out_dir=str(out_dir)))
    assert out["error"]["code"] == "export", out
    assert sorted(p.name for p in out_dir.iterdir()) == ["m_upright.stl.instacad-tmp"]


async def test_bad_tool_arguments():
    box = str(EX / "box_lid.py")
    assert sc(await server.export(box, "obj"))["error"]["code"] == "params"
    assert sc(await server.render_image(box, view="side"))["error"]["code"] == "params"
    assert sc(await server.render_image(box, size="big"))["error"]["code"] == "params"
    assert sc(await server.render_image(box, parts=["nope"]))["error"]["code"] == "part"
    assert sc(await server.export(box, "stl", part="nope", out_dir="x"))["error"]["code"] == "part"


async def test_paths_with_space_and_non_ascii(tmp_path):
    d = tmp_path / "mödel dir"
    d.mkdir()
    model = d / "bóx.py"
    model.write_text((EX / "box_lid.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert "error" not in sc(await server.run_model(str(model)))
    out = sc(await server.export(str(model), "3mf", out_dir="out sub"))
    assert [Path(p).parent for p in out["paths"]] == [d / "out sub"] * 2
    assert all(Path(p).exists() for p in out["paths"])
    assert sc(await server.export(str(model), "stl", out_dir="../.."))["error"]["code"] == "path"


async def test_relative_model_path(monkeypatch):
    monkeypatch.chdir(EX.parent)
    assert "error" not in sc(await server.run_model("examples/box_lid.py"))


async def test_doctor_ok():
    out = sc(await server.doctor())
    assert out["status"] == "ok", out
    assert {c["name"] for c in out["checks"]} >= {"python", "build123d", "worker_build", "server_isolation"}
    assert out["versions"]["build123d"] == "0.13.0"


async def test_doctor_when_build123d_import_fails(monkeypatch):
    monkeypatch.setenv(FAIL_IMPORT_ENV, "1")
    broken = Runner()
    try:
        out = await doctor_mod.doctor(broken, 60)
        check = next(c for c in out["checks"] if c["name"] == "build123d")
        assert out["status"] == "fail" and check["status"] == "fail" and check["fix"]
        run = await broken.run(EX / "box_lid.py")
        assert run["error"]["code"] == "build" and "import" in run["error"]["message"]
    finally:
        broken.close()
