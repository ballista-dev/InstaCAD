"""Spec 006: import_file in a real MCP session (R1.a), import steps and the junction check (R2.a), the revision
(R3.a), the model helpers (R4.a), references in the worker (R5.a) and set_reference (R7 tool part).

The fixtures come from scripts/make_fixtures.py: tests/fixtures/imports/two_boxes.step (boxes 10x20x30 at the origin
and 5x5x5 at x=30), open_box.stl, and examples/imports/nema17_ref.stl (stepper("NEMA17", 40)).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from conftest import EXAMPLES, FIX
from instacad import history as hist
from instacad import server
from instacad import viewer_server as vs
from instacad.params import ModelError, parse_model, rewrite_references
from test_viewer_server import _post, viewer_running

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
TWO_BOXES = FIX / "imports" / "two_boxes.step"
OPEN_STL = FIX / "imports" / "open_box.stl"
NEMA = EXAMPLES / "imports" / "nema17_ref.stl"
F = 42.3 / 2  # NEMA17 face half size


@pytest.fixture(autouse=True)
def _fresh_state(runner, monkeypatch):
    monkeypatch.setattr(vs, "state", vs.ViewerState())
    monkeypatch.setenv(vs.PORTS_ENV, "47852-47855")


def sc(r):
    return r.structured_content


def model_dir(tmp_path, source: str, imports=()) -> Path:
    (tmp_path / "imports").mkdir(parents=True, exist_ok=True)
    for f in imports:
        shutil.copy(f, tmp_path / "imports" / Path(f).name)
    path = tmp_path / "m.py"
    path.write_bytes(source.encode())
    return path


MOTOR_REF = ('REFERENCES = {"motor": {"file": "imports/nema17_ref.stl", "move": [0.0, 0.0, 4.0], '
             '"rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]}}\n')
HEAD = "from build123d import *\nfrom instacad.model import step, mesh, ref\nPARAMS = {\"t\": 8.0}\n"


# ---- R1.a: through a real MCP session ----

async def test_r1a_import_file_in_a_real_session(tmp_path):
    model = model_dir(tmp_path, HEAD + 'def build(p):\n    return {"body": Box(10, 10, 10)}\n')
    before = model.read_bytes()
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                   env={**os.environ, "INSTACAD_VIEWER_PORTS": "47856-47859"})
    async with Client(params) as c:
        async def call(**args):
            return (await c.call_tool("import_file", {"path": str(model), **args})).structured_content

        out = await call(file=str(TWO_BOXES))
        assert "error" not in out, out
        assert (out["imported"], out["kind"], out["solids"]) == ("imports/two_boxes.step", "solid", 2)
        assert out["bbox"]["min"] == pytest.approx([-5, -10, -15], abs=0.01)
        assert out["bbox"]["max"] == pytest.approx([32.5, 10, 15], abs=0.01)
        assert (tmp_path / "imports" / "two_boxes.step").read_bytes() == TWO_BOXES.read_bytes()
        assert model.read_bytes() == before
        assert 'step("imports/two_boxes.step")' in out["snippet"]
        again = await call(file=str(TWO_BOXES))
        assert again["imported"] == "imports/two_boxes_2.step"
        assert (await call(file=r"\\server\share\x.stl"))["error"]["code"] == "path"
        obj = tmp_path / "x.obj"
        obj.write_text("v 0 0 0\n")
        assert (await call(file=str(obj)))["error"]["code"] == "params"
        assert (await call(file=str(tmp_path)))["error"]["code"] == "path"
        assert (await call(file=str(TWO_BOXES), name="bad name"))["error"]["code"] == "params"
        assert sorted(p.name for p in (tmp_path / "imports").iterdir()) == ["two_boxes.step", "two_boxes_2.step"]


# ---- R2.a ----

async def test_r2a_import_file_reference_corrupt_and_junction(tmp_path):
    src = HEAD + 'PLACEMENTS = {}\n\n\ndef build(p):\n    return {"body": Box(60, 60, p["t"])}\n'
    model = model_dir(tmp_path / "a", src)
    stl = tmp_path / "Nema 17 (ref).stl"
    shutil.copy(NEMA, stl)
    out = sc(await server.import_file(str(model), str(stl), mode="reference"))
    assert "error" not in out, out
    assert (out["imported"], out["kind"], out["triangles"], out["closed"]) == \
        ("imports/Nema_17__ref_.stl", "reference", 522, True)
    new = model.read_bytes()
    entry = parse_model(new)["references"]["Nema_17__ref_"]
    assert entry["file"] == "imports/Nema_17__ref_.stl" and entry["move"] == [0.0, 0.0, 0.0]
    assert new.startswith(src.encode().split(b"\n\n\ndef")[0])  # every byte before stays
    assert new.endswith(b'\n\n\ndef build(p):\n    return {"body": Box(60, 60, p["t"])}\n')
    nodes = hist.tree(model)["nodes"]
    assert (nodes[-1]["label"], nodes[-1]["author"]) == ("Imported Nema_17__ref_", "agent")
    assert [p["name"] for p in out["parts"]] == ["body"]  # rebuilt: a reference is not a part

    bad = tmp_path / "corrupt.step"
    bad.write_text("ISO-10303-21;\nHEADER;garbage\n")
    listing = sorted(os.listdir(model.parent / "imports"))
    out = sc(await server.import_file(str(model), str(bad)))
    assert out["error"]["code"] == "build", out
    assert sorted(os.listdir(model.parent / "imports")) == listing

    # imports/ is a junction to a folder outside the model folder
    outside = tmp_path / "outside"
    outside.mkdir()
    m2 = model_dir(tmp_path / "c", src)
    shutil.rmtree(m2.parent / "imports")
    link = m2.parent / "imports"
    if sys.platform == "win32":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True)
        made = r.returncode == 0
    else:
        try:
            link.symlink_to(outside, target_is_directory=True)
            made = True
        except OSError:
            made = False
    if not made:
        pytest.skip("cannot make a junction here")
    out = sc(await server.import_file(str(m2), str(TWO_BOXES)))
    assert out["error"]["code"] == "path", out
    assert os.listdir(outside) == []


# ---- R3.a ----

async def test_r3a_replaced_import_gives_stale_revision(tmp_path):
    model = model_dir(tmp_path, HEAD + MOTOR_REF + 'def build(p):\n    return {"body": Box(60, 60, 8)}\n',
                      [NEMA])
    async with viewer_running() as st:
        out = sc(await server.run_model(str(model)))
        assert "error" not in out, out
        shown = st.scene["revision"]
        f = tmp_path / "imports" / "nema17_ref.stl"
        data = bytearray(f.read_bytes())
        data[0] ^= 1  # same size, new header byte; the mtime changes too
        os.utime(f, ns=(f.stat().st_atime_ns, f.stat().st_mtime_ns + 10**9))
        f.write_bytes(bytes(data))
        status, body = await _post(st, "export", {"format": "stl", "generation": st.generation})
        assert status == 200 and body["error"]["code"] == "stale_revision", body
        assert not (tmp_path / "exports").exists()
        assert sc(await server.run_model(str(model)))["revision"] != shown


# ---- R4.a ----

async def test_r4a_helpers(tmp_path):
    model = model_dir(tmp_path, HEAD + 'def build(p):\n    s = step("imports/two_boxes.step")\n'
                      '    return {"body": s.solids().sort_by(Axis.X)[0].fillet(1, [s.solids().sort_by(Axis.X)[0]'
                      '.edges()[0]])}\n', [TWO_BOXES, OPEN_STL, NEMA])
    out = sc(await server.run_model(str(model)))
    assert "error" not in out, out
    (p,) = out["parts"]
    assert p["valid"] and p["closed"] and p["volume"] < 6000

    # Box - ref("motor"): the pocket is the overlap of the box and the placed motor.
    model.write_text(HEAD + MOTOR_REF + 'def build(p):\n    return {"body": Pos(0, 0, 4) * Box(60, 60, 8) - ref("motor")}\n',
                     encoding="utf-8")
    expr = ('[list((Pos(0, 0, 4) * Box(60, 60, 8) - parts["body"]).bounding_box().min), '
            'list((Pos(0, 0, 4) * Box(60, 60, 8) - parts["body"]).bounding_box().max), parts["body"].volume, '
            '(Pos(0, 0, 4) * Box(60, 60, 8) & Pos(0, 0, 4) * __import__("instacad.parts").parts.stepper("NEMA17", 40)'
            '.shape).volume]')
    out = sc(await server.inspect(str(model), expr))
    assert "error" not in out, out
    lo, hi, vol, overlap = out["value"]
    assert lo == pytest.approx([-F, -F, 0], abs=0.1) and hi == pytest.approx([F, F, 8], abs=0.1)
    assert vol == pytest.approx(60 * 60 * 8 - overlap, rel=0.01)

    for body, code, words in [
        ('mesh("imports/open_box.stl")', "build", "not closed"),
        ('step("../../x.step")', "path", "imports"),
        ('step("imports/missing.step")', "build", "missing.step"),
        ('mesh("C:/x.stl")', "path", "relative"),
    ]:
        model.write_text(HEAD + f'def build(p):\n    return {{"body": {body}}}\n', encoding="utf-8")
        err = sc(await server.run_model(str(model)))["error"]
        assert err["code"] == code and words in err["message"], (body, err)

    # The triangle limit is counted before the conversion.
    from instacad import model as helpers
    assert helpers.stl_triangle_count(NEMA) == 522
    model.write_text(HEAD + 'import instacad.model as m\nm._ctx["max_triangles"] = 100\n'
                     'def build(p):\n    return {"body": mesh("imports/nema17_ref.stl")}\n', encoding="utf-8")
    err = sc(await server.run_model(str(model)))["error"]
    assert err["code"] == "build" and "522" in err["message"] and "100" in err["message"], err


# ---- R5.a, set_reference ----

async def test_r5a_references_in_the_worker_and_set_reference(tmp_path):
    model = model_dir(tmp_path, HEAD + MOTOR_REF + 'def build(p):\n    return {"body": Pos(40, 0, 0) * Box(10, 10, 10)}\n',
                      [NEMA])
    async with viewer_running() as st:
        out = sc(await server.run_model(str(model)))
        assert [p["name"] for p in out["parts"]] == ["body"]
        (r,) = out["references"]
        assert "mesh" not in r and r["name"] == "motor" and r["triangles"] == 522
        import json
        scene = json.loads(st.model_json())["scene"]
        (ref,) = scene["references"]
        assert ref["placement"]["move"] == [0.0, 0.0, 4.0] and ref["mesh"]["vertices"]
        assert ref["bbox"]["min"] == pytest.approx([-F, -F, -36], abs=0.01)

        status, body = await _post(st, "selection", {"kind": "reference", "name": "motor", "generation": st.generation})
        assert status == 200 and body["kind"] == "reference" and body["name"] == "motor"

        exp = sc(await server.export(str(model), "stl"))
        assert [Path(p).name for p in exp["paths"]] == ["m_body.stl"]
        m = sc(await server.measure(str(model), part="body", other_part="motor"))
        assert m["distance"] == pytest.approx(35 - F, abs=0.05), m
        (mr,) = sc(await server.measure(str(model), part="motor"))["parts"]
        assert mr["volume"] == pytest.approx(72722, rel=0.001) and mr["reference"]
        png = await server.render_image(str(model))
        assert not png.is_error

        before = model.read_bytes()
        out = sc(await server.set_reference(str(model), "motor", move=[0, 0, 14]))
        assert "error" not in out, out
        assert parse_model(model.read_bytes())["references"]["motor"]["move"] == [0.0, 0.0, 14.0]
        assert model.read_bytes().split(b"REFERENCES")[0] == before.split(b"REFERENCES")[0]
        assert hist.tree(model)["nodes"][-1]["label"] == "Moved motor +10 Z"
        assert sc(await server.set_reference(str(model), "nope", move=[0, 0, 1]))["error"]["code"] == "part"

        # Tier 2 server side: POST /api/reference with an old generation is 409 and writes nothing.
        written = model.read_bytes()
        status, _ = await _post(st, "reference", {"name": "motor", "move": [0, 0, 0], "generation": st.generation - 1})
        assert status == 409 and model.read_bytes() == written


def test_references_parse_and_rewrite():
    src = b'PARAMS = {"a": 1}\nPLACEMENTS = {}  # placed\n\ndef build(p):\n    pass\n'
    out = rewrite_references(src, "m", file="imports/m.stl", move=[0, 0, 1])
    assert out.startswith(b'PARAMS = {"a": 1}\nPLACEMENTS = {}  # placed\nREFERENCES = {\n    "m": {"file": "imports/m.stl"')
    assert out.endswith(b'\n\ndef build(p):\n    pass\n')
    assert parse_model(out)["references"]["m"]["move"] == [0.0, 0.0, 1.0]
    for bad in ['{"m": {"file": "x.stl"}}', '{"m": {"file": "imports/../x.stl"}}', '{"m": {"file": "imports/x.obj"}}',
                '{"m": {"file": "imports/x.stl", "color": 1}}', '{"m": {}}', '{"bad name": {"file": "imports/x.stl"}}',
                '{"m": {"file": "C:/imports/x.stl"}}']:
        with pytest.raises(ModelError) as e:
            parse_model(f'PARAMS = {{}}\nREFERENCES = {bad}\n')
        assert e.value.code == "params", bad


# ---- Codex code review of 006 ----

async def test_review2_import_never_merges_into_an_existing_reference(tmp_path):
    model = model_dir(tmp_path, HEAD + MOTOR_REF + 'def build(p):\n    return {"body": Box(60, 60, 8)}\n', [NEMA])
    stl = tmp_path / "motor.stl"
    shutil.copy(NEMA, stl)
    out = sc(await server.import_file(str(model), str(stl)))
    assert "error" not in out, out
    assert out["imported"] == "imports/motor_2.stl"
    refs = parse_model(model.read_bytes())["references"]
    assert refs["motor"]["file"] == "imports/nema17_ref.stl" and refs["motor"]["move"] == [0.0, 0.0, 4.0]
    assert refs["motor_2"]["file"] == "imports/motor_2.stl"


async def test_review3_failed_rename_leaves_no_files(tmp_path, monkeypatch):
    model = model_dir(tmp_path, HEAD + 'def build(p):\n    return {"body": Box(10, 10, 10)}\n')

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(server.os, "replace", boom)
    out = sc(await server.import_file(str(model), str(TWO_BOXES)))
    monkeypatch.undo()
    assert out["error"]["code"] == "path" and "disk full" in out["error"]["message"], out
    assert os.listdir(tmp_path / "imports") == []


async def test_review4_temporary_import_names_are_refused(tmp_path):
    model = model_dir(tmp_path, HEAD + 'def build(p):\n    return {"body": step("imports/.instacad-import-ab.step")}\n')
    shutil.copy(TWO_BOXES, tmp_path / "imports" / ".instacad-import-ab.step")
    err = sc(await server.run_model(str(model)))["error"]
    assert err["code"] == "path" and "temporary" in err["message"], err
    with pytest.raises(ModelError) as e:
        parse_model('PARAMS = {}\nREFERENCES = {"m": {"file": "imports/.instacad-import-1.stl"}}\n')
    assert e.value.code == "path"


@pytest.mark.parametrize("rel", ["C:/x.stl", "C:x.stl", "C:\\x.stl", "/x.stl", "\\x.stl", "\\\\server\\share\\x.stl",
                                 "//server/share/x.stl"])
def test_033_r2a_helper_paths_refused_on_every_system(tmp_path, rel, monkeypatch):
    """033 R2: a drive, a root or a UNC path is refused the same way on Windows, macOS and Linux."""
    from instacad import model as helpers

    monkeypatch.setitem(helpers._ctx, "dir", tmp_path)
    with pytest.raises(helpers.HelperError) as e:
        helpers.resolve(rel)
    assert e.value.instacad_code == "path" and "relative" in str(e.value), (rel, str(e.value))


@pytest.mark.parametrize("rel", ["imports/a.step", "imports\\a.step", Path("imports") / "a.step", "imports/x/../a.step"])
def test_033_r2a_portable_helper_paths_work(tmp_path, rel, monkeypatch):
    """033 R2: forward and back slashes both separate, on every system; a Path works too."""
    from instacad import model as helpers

    (tmp_path / "imports").mkdir()
    (tmp_path / "imports" / "a.step").write_text("x", encoding="utf-8")
    monkeypatch.setitem(helpers._ctx, "dir", tmp_path)
    assert helpers.resolve(rel) == (tmp_path / "imports" / "a.step").resolve()

