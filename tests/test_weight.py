"""Spec 012: PART_INFO, materials and the weight estimate in run_model and measure."""

import json
import shutil

import pytest

from conftest import EXAMPLES
from instacad import parts_catalog as cat
from instacad import server

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def part(out, name):
    return next(p for p in out["parts"] if p["name"] == name)


FIELDS = {"kind", "label", "note", "material", "mass_g", "mass_source", "mass_note"}


def model(tmp_path, body: str, info: str = "") -> str:
    path = tmp_path / "m.py"
    path.write_text(f"from build123d import *\n\nPARAMS = {{\"s\": 10.0}}\n{info}\n\ndef build(p):\n{body}\n",
                    encoding="utf-8")
    return str(path)


CUBE = '    return {"lid": Box(p["s"], p["s"], p["s"]), "battery": Pos(30, 0, 0) * Box(20, 10, 5)}'


async def test_r1a_part_info_material_and_errors(tmp_path):
    out = sc(await server.run_model(model(tmp_path, CUBE, 'PART_INFO = {"lid": {"material": "PETG"}}')))
    assert part(out, "lid")["material"] == "PETG"
    out = sc(await server.run_model(model(tmp_path, CUBE, 'PART_INFO = {"nope": {}}')))
    assert out["error"]["code"] == "part"
    for bad in ('{"lid": {"mass_g": -1}}', '{"lid": {"colour": "red"}}', '{"lid": {"mass_g": True}}',
                '{"lid": {"material": "pla"}}', '{"lid": {"material": []}}', '{"lid": {"material": {}}}',
                '{"lid": {"kind": "made"}}', '{"lid": {"kind": []}}', '{"lid": {"label": ""}}'):
        out = sc(await server.run_model(model(tmp_path, CUBE, f"PART_INFO = {bad}")))
        assert out["error"]["code"] == "params", bad
        assert out["error"]["line"] == 4, bad


async def test_r2a_default_material_from_printer_json(tmp_path):
    path = model(tmp_path, CUBE)
    out = sc(await server.run_model(path))
    lid = part(out, "lid")
    assert (lid["mass_g"], lid["mass_source"], lid["material"]) == (1.2, "volume", "PLA")
    assert lid["mass_note"] == "solid, 100 % infill: an upper bound"
    (tmp_path / ".instacad").mkdir(exist_ok=True)
    settings = tmp_path / ".instacad" / "printer.json"
    settings.write_text(json.dumps({"default_material": "PETG"}), encoding="utf-8")
    out2 = sc(await server.run_model(path))
    assert part(out2, "lid")["mass_g"] == 1.3
    assert out2["revision"] != out["revision"]  # R8.a
    settings.write_text(json.dumps({"default_material": "pla"}), encoding="utf-8")
    out3 = sc(await server.run_model(path))
    assert part(out3, "lid")["mass_g"] == 1.2
    assert [w["key"] for w in out3["warnings"]] == ["default_material"]
    assert out3["revision"] == out["revision"]  # a bad value is PLA, as with no file


async def test_r3a_r4b_standard_part_kind_and_precedence(tmp_path):
    body = '    from instacad.parts import servo\n    return {"servo": servo("SG90").shape, "base": Box(40, 40, 3)}'
    out = sc(await server.run_model(model(tmp_path, body)))
    assert part(out, "servo")["kind"] == "bought"
    assert (part(out, "servo")["mass_g"], part(out, "servo")["mass_source"]) == (9.0, "catalog")
    out = sc(await server.run_model(model(tmp_path, body, 'PART_INFO = {"servo": {"kind": "printed"}}')))
    assert part(out, "servo")["kind"] == "printed"
    out = sc(await server.run_model(model(tmp_path, body, 'PART_INFO = {"servo": {"material": "PLA"}}')))
    servo = part(out, "servo")
    assert servo["mass_source"] == "volume"  # rule (2) wins over the catalog
    assert servo["mass_g"] == round(servo["volume"] / 1000 * 1.24, 1)


async def test_r4a_bought_envelope(tmp_path):
    info = 'PART_INFO = {"battery": {"kind": "bought", "mass_g": 52, "label": "3S 850 mAh", "note": "Galaxy"}}'
    out = sc(await server.run_model(model(tmp_path, CUBE, info)))
    b = part(out, "battery")
    assert (b["mass_g"], b["mass_source"], b["label"], b["note"]) == (52.0, "override", "3S 850 mAh", "Galaxy")
    assert out["mass_unknown"] == []
    out = sc(await server.run_model(model(tmp_path, CUBE, 'PART_INFO = {"battery": {"kind": "bought"}}')))
    b = part(out, "battery")
    assert (b["mass_g"], b["mass_source"], b["mass_note"]) == (None, None, "bought part without mass_g or material")
    assert out["mass_unknown"] == ["battery"]
    assert out["mass_total_g"] == part(out, "lid")["mass_g"]
    out = sc(await server.run_model(model(tmp_path, CUBE,
                                          'PART_INFO = {"battery": {"kind": "bought", "material": "aluminium"}}')))
    b = part(out, "battery")
    assert (b["mass_g"], b["mass_source"], b["mass_note"]) == (2.7, "volume", None)  # 1 cm³ × 2.70


async def test_r5a_robot_arm_totals_and_measure(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    path = str(tmp_path / "ex" / "robot_arm.py")
    out = sc(await server.run_model(path))
    for p in out["parts"]:
        assert FIELDS <= set(p), p["name"]
    known = [p for p in out["parts"] if p["mass_g"] is not None]
    assert abs(out["mass_total_g"] - sum(p["mass_g"] for p in known)) <= 0.05 * len(known)
    assert sorted(out["mass_unknown"]) == sorted(p["name"] for p in out["parts"] if p["mass_g"] is None)
    m = sc(await server.measure(path, part="base"))
    assert m["mass_total_g"] == part(m, "base")["mass_g"] == part(out, "base")["mass_g"]


async def test_r5_total_is_the_full_precision_sum(tmp_path):
    # Two 1 cm³ PLA cubes: 1.24 g each, shown as 1.2; the total is 2.48 -> 2.5, not 1.2 + 1.2 = 2.4 (review 4).
    body = '    return {"a": Box(10, 10, 10), "b": Pos(30, 0, 0) * Box(10, 10, 10)}'
    out = sc(await server.run_model(model(tmp_path, body)))
    assert [part(out, n)["mass_g"] for n in ("a", "b")] == [1.2, 1.2]
    assert out["mass_total_g"] == 2.5


async def test_r5_references_have_no_mass_fields(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    out = sc(await server.run_model(str(tmp_path / "ex" / "motor_mount.py")))
    # A reference keeps its own 006 `kind` (the file type); it gets none of the 012 fields.
    assert out["references"] and all(not ((FIELDS - {"kind"}) & set(r)) for r in out["references"])
    m = sc(await server.measure(str(tmp_path / "ex" / "motor_mount.py"), part="motor"))
    assert not (FIELDS & set(part(m, "motor"))) and m["mass_total_g"] == 0.0


async def test_r6a_catalog_mass_listed_and_nema_length(tmp_path):
    listed = sc(await server.list_standard_parts())
    sg90 = next(p for p in listed["parts"] if p["name"] == "SG90")
    assert "mass_g" in sg90
    if sg90["mass_g"] is not None:
        assert sg90["mass_g"]["source"] in cat.SOURCES
    body = '    from instacad.parts import stepper\n    return {"motor": stepper("NEMA17", length=63.0).shape}'
    out = sc(await server.run_model(model(tmp_path, body)))
    m = part(out, "motor")
    assert (m["mass_g"], m["mass_source"], m["mass_note"]) == (None, None, "no source for this catalog part")
