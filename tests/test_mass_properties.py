"""Spec 020: print settings, printed mass, centers of mass, inertia and the mass_properties tool."""

import json
import os
import shutil
from pathlib import Path

import pytest

from conftest import FIX
from instacad import runner as runner_mod

pytestmark = pytest.mark.anyio

REVISIONS = Path(__file__).parent / "fixtures" / "rev020_revisions.json"
OLD_SETTINGS = {
    "none": None,
    "petg": {"default_material": "PETG"},
    "petg_bad": {"default_material": "PETG", "infill_percent": 120, "wall_mm": 1},
    "petg_half": {"default_material": "PETG", "infill_percent": 20},
    "petg_bool": {"default_material": "PETG", "infill_percent": True, "wall_mm": 1},
}
FIXED_NS = 1_700_000_000_000_000_000  # imports_list has mtime_ns: fix it, so the revision is the same on any copy


def rev_model(tmp_path, settings) -> Path:
    folder = tmp_path / "rev"
    shutil.copytree(FIX / "rev020", folder)
    os.utime(folder / "imports" / "open_box.stl", ns=(FIXED_NS, FIXED_NS))
    if settings is not None:
        (folder / ".instacad").mkdir()
        (folder / ".instacad" / "printer.json").write_text(json.dumps(settings), encoding="utf-8")
    return folder / "model.py"


def revisions(model: Path) -> dict:
    source = model.read_bytes()
    out = {"file": runner_mod.file_revision(source, model),
           "build": runner_mod._prepare(model, None)[3],
           "override": runner_mod._prepare(model, {"s": 12.0}, None, {"lift": 7.0})[3]}
    _, _, _, zero, parsed = runner_mod._prepare(model, None, None, None, True)
    out["zero"], out["zero_requested"] = zero, parsed["requested_revision"]
    return out


def test_r5a_old_revisions_stay(tmp_path):
    got = {name: revisions(rev_model(tmp_path / name, s)) for name, s in OLD_SETTINGS.items()}
    if os.environ.get("INSTACAD_WRITE_REV_HASHES") == "1":  # only with the code before spec 020 (R5.a)
        REVISIONS.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert got == json.loads(REVISIONS.read_text(encoding="utf-8"))


# --- helpers ------------------------------------------------------------------------------------------------------

PLA = 1.24  # g/cm³ (instacad/materials.py)


@pytest.fixture
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def part(out, name):
    return next(p for p in out["parts"] if p["name"] == name)


def model(tmp_path, body: str, head: str = "", settings: dict | None = None) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "m.py"
    path.write_text(f"from build123d import *\n\nPARAMS = {{}}\n{head}\n\ndef build(p):\n{body}\n", encoding="utf-8")
    if settings is not None:
        set_printer(tmp_path, settings)
    return str(path)


def set_printer(folder: Path, settings: dict) -> None:
    (folder / ".instacad").mkdir(exist_ok=True)
    (folder / ".instacad" / "printer.json").write_text(json.dumps(settings), encoding="utf-8")


PRINT = {"infill_percent": 20, "wall_mm": 1}
CUBE20 = '    return {"cube": Box(20, 20, 20)}'


def copy_example(tmp_path, name: str) -> Path:
    from conftest import EXAMPLES

    folder = tmp_path / name.removesuffix(".py")
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLES / name, folder / name)
    shutil.copytree(EXAMPLES / "imports", folder / "imports")  # motor_mount's reference
    return folder / name


# --- R1: print settings ---------------------------------------------------------------------------------------------

def test_r1a_print_settings_values():
    from instacad.printing import print_settings

    assert print_settings({"infill_percent": 20, "wall_mm": 1}) == ({"infill_percent": 20.0, "wall_mm": 1.0}, [])
    for bad in ({"infill_percent": 120, "wall_mm": 1}, {"infill_percent": True, "wall_mm": 1},
                {"infill_percent": "nan", "wall_mm": 1}, {"infill_percent": float("nan"), "wall_mm": 1},
                {"infill_percent": 20, "wall_mm": 0}, {"infill_percent": 20, "wall_mm": 10.01}):
        ps, warnings = print_settings(bad)
        assert ps is None and len(warnings) == 1, bad
    for ok in ({"infill_percent": 0, "wall_mm": 1}, {"infill_percent": 100, "wall_mm": 10}):
        assert print_settings(ok)[0] is not None, ok
    ps, warnings = print_settings({"infill_percent": 20})
    assert ps is None and len(warnings) == 1 and "wall_mm" in warnings[0]
    assert len(print_settings({"infill_percent": 120})[1]) == 2
    assert len(print_settings({"infill_percent": 120, "wall_mm": -1})[1]) == 2
    assert print_settings({}) == (None, [])


async def test_r1a_bad_setting_keeps_bed_and_material(tmp_path, _shared):
    from instacad import server

    path = model(tmp_path, CUBE20, settings={"bed": [100, 100, 100], "default_material": "PETG",
                                              "infill_percent": 120, "wall_mm": 1})
    out = sc(await server.run_model(path))
    cube = part(out, "cube")
    assert cube["material"] == "PETG" and cube["printed_mass_g"] is None
    assert [w["key"] for w in out["warnings"]] == ["print_settings"]
    assert server.viewer.state.scene["checks"]["bed"] == [100.0, 100.0, 100.0]


async def test_r1b_warnings_once_in_each_tool(tmp_path, _shared):
    from instacad import server

    path = model(tmp_path, CUBE20, settings={"infill_percent": 20})
    for out in (sc(await server.run_model(path)), sc(await server.measure(path)),
                sc(await server.mass_properties(path))):
        assert [w["key"] for w in out["warnings"]] == ["print_settings"], out


# --- R2: printed mass -----------------------------------------------------------------------------------------------

async def test_r2a_cube(tmp_path, _shared):
    from instacad import server

    cube = part(sc(await server.run_model(model(tmp_path, CUBE20, settings=PRINT))), "cube")
    assert (cube["printed_mass_g"], cube["mass_g"]) == (4.4, 9.9)
    assert cube["printed_mass_note"] == "estimate: 20 % infill, 1 mm walls"


async def test_r2b_thin_plate_is_all_shell(tmp_path, _shared):
    from instacad import server

    for infill in (0, 50):
        path = model(tmp_path / str(infill), '    return {"plate": Box(40, 40, 1)}',
                     settings={"infill_percent": infill, "wall_mm": 1})
        plate = part(sc(await server.run_model(path)), "plate")
        assert plate["printed_mass_g"] == plate["mass_g"] == 2.0


async def test_r2c_infill_100_and_0(tmp_path, _shared):
    from instacad import server

    full = part(sc(await server.run_model(model(tmp_path / "a", CUBE20, settings={"infill_percent": 100,
                                                                                  "wall_mm": 1}))), "cube")
    assert full["printed_mass_g"] == full["mass_g"]
    empty = part(sc(await server.run_model(model(tmp_path / "b", CUBE20, settings={"infill_percent": 0,
                                                                                   "wall_mm": 1}))), "cube")
    assert empty["printed_mass_g"] == 3.0


async def test_r2d_only_printed_volume_parts(tmp_path, _shared):
    from instacad import server

    body = ('    from instacad.parts import servo\n'
            '    return {"servo": servo("SG90").shape, "lid": Box(10, 10, 10), "bat": Pos(30, 0, 0) * Box(5, 5, 5),'
            ' "nut": Pos(-30, 0, 0) * Box(5, 5, 5)}')
    head = 'PART_INFO = {"lid": {"mass_g": 3.0}, "bat": {"kind": "bought"}}'
    out = sc(await server.run_model(model(tmp_path / "a", body, head, settings=PRINT)))
    for n in ("servo", "lid", "bat"):
        assert (part(out, n)["printed_mass_g"], part(out, n)["printed_mass_note"]) == (None, None), n
    assert part(out, "nut")["printed_mass_g"] is not None
    out = sc(await server.run_model(model(tmp_path / "b", body, head)))
    assert part(out, "nut")["printed_mass_g"] is None
    assert part(out, "nut")["printed_mass_note"] == "set infill_percent and wall_mm in .instacad/printer.json"


OLD_FIELDS = ("kind", "label", "note", "material", "mass_g", "mass_source", "mass_note")


async def test_r2e_012_fields_and_bom_unchanged(tmp_path, _shared):
    from instacad import server

    arm = copy_example(tmp_path, "robot_arm.py")
    before, bom_before = sc(await server.run_model(str(arm))), sc(await server.bom(str(arm)))
    set_printer(arm.parent, PRINT)
    after, bom_after = sc(await server.run_model(str(arm))), sc(await server.bom(str(arm)))
    assert [{k: p[k] for k in OLD_FIELDS} for p in before["parts"]] == \
        [{k: p[k] for k in OLD_FIELDS} for p in after["parts"]]
    assert before["mass_total_g"] == after["mass_total_g"]
    assert bom_before["lines"] == bom_after["lines"]
    assert any(p["printed_mass_g"] is not None for p in after["parts"])


def test_r2f_invalid_part_gets_the_estimate():
    """No closed-invalid part can be built from a model file here, so part_masses gets a stub shape (R2.f)."""
    from instacad import worker

    class Solid:
        volume = 8000.0

    class Stub:
        area, is_valid, is_manifold = 2400.0, False, False

        def solids(self):
            return [Solid()]

    rows = worker.part_masses({"bad": Stub()}, ["bad"], {}, {}, {}, "PLA", {"infill_percent": 20.0, "wall_mm": 1.0})
    row = rows["rows"]["bad"]
    assert row["printed_mass_g"] == 4.4
    assert row["printed_mass_note"].endswith("(the part is not a closed valid solid)")
    Stub.area = float("nan")
    row = worker.part_masses({"bad": Stub()}, ["bad"], {}, {}, {}, "PLA", {"infill_percent": 20.0, "wall_mm": 1.0})
    assert row["rows"]["bad"]["printed_mass_g"] is None
    assert row["rows"]["bad"]["printed_mass_note"].startswith("cannot compute the surface area")


# --- R3: per part centers in run_model, the scene ---------------------------------------------------------------

async def test_r3a_centers_and_references(tmp_path, _shared):
    from instacad import server

    arm = copy_example(tmp_path, "robot_arm.py")
    built, measured = sc(await server.run_model(str(arm))), sc(await server.measure(str(arm)))
    for p in built["parts"]:
        assert p["center_of_mass"] == pytest.approx(part(measured, p["name"])["center_of_mass"], abs=1e-3)
        assert "mass_used_g" not in p
    scene = server.viewer.state.scene
    assert scene["center_of_mass"] is not None and scene["mass_used_total_g"] > 0
    assert all("mass_used_g" in p for p in scene["parts"])
    mm = copy_example(tmp_path, "motor_mount.py")
    out = sc(await server.run_model(str(mm)))
    assert out["references"]
    new = {"printed_mass_g", "printed_mass_note", "center_of_mass", "mass_used_g"}
    for r in [*out["references"], *server.viewer.state.scene["references"]]:
        assert not new & set(r), r


# --- R4: the mass_properties tool --------------------------------------------------------------------------------

TWO_CUBES = '    return {"small": Box(10, 10, 10), "big": Pos(60, 30, -20) * Box(20, 20, 20)}'


def box_tensor(m, a, b, c):
    import numpy as np

    return np.diag([m * (b * b + c * c) / 12, m * (a * a + c * c) / 12, m * (a * a + b * b) / 12])


async def test_r4a_two_cubes(tmp_path, _shared):
    import numpy as np

    from instacad import server

    out = sc(await server.mass_properties(model(tmp_path, TWO_CUBES)))
    ms, mb = 1000 / 1000 * PLA, 8000 / 1000 * PLA
    cs, cb = np.zeros(3), np.array([60.0, 30.0, -20.0])
    c = (ms * cs + mb * cb) / (ms + mb)
    want = np.zeros((3, 3))
    for m, a, ci in ((ms, 10, cs), (mb, 20, cb)):
        d = ci - c
        want += box_tensor(m, a, a, a) + m * (d @ d * np.eye(3) - np.outer(d, d))
    assert out["center_of_mass"] == pytest.approx(c.tolist(), rel=1e-3)
    assert np.array(out["inertia_g_mm2"]) == pytest.approx(want, rel=1e-3)
    assert abs(out["inertia_g_mm2"][0][1]) > 1
    assert out["left_out"] == [] and out["print_settings"] is None
    assert part(out, "big")["mass_used_source"] == "volume"


async def test_r4b_rotated_box(tmp_path, _shared):
    import numpy as np

    from instacad import server

    head = 'PLACEMENTS = {"bar": {"rotate": [20.0, 0.0, 30.0]}}'
    out = sc(await server.mass_properties(model(tmp_path, '    return {"bar": Box(10, 20, 40)}', head)))

    def rx(a):
        a = np.radians(a)
        return np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])

    def rz(a):
        a = np.radians(a)
        return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])

    r = rz(30) @ rx(20)
    want = r @ box_tensor(8000 / 1000 * PLA, 10, 20, 40) @ r.T
    got = np.array(part(out, "bar")["inertia_g_mm2"])
    assert got == pytest.approx(want, rel=1e-3, abs=want.max() * 1e-3)


async def test_r4c_part_tensor_is_about_its_own_center(tmp_path, _shared):
    from instacad import server

    out = sc(await server.mass_properties(model(
        tmp_path, '    return {"a": Box(10, 20, 30), "b": Pos(100, 0, 0) * Box(10, 20, 30)}')))
    assert part(out, "a")["inertia_g_mm2"] == part(out, "b")["inertia_g_mm2"]


async def test_r4d_small_parts_full_precision(tmp_path, _shared):
    from instacad import server

    out = sc(await server.mass_properties(model(
        tmp_path, '    return {"one": Box(1, 1, 1), "two": Pos(100, 0, 0) * Box(2, 2, 2)}')))
    assert [p["mass_used_g"] for p in out["parts"]] == [0.0, 0.0]
    assert out["mass_used_total_g"] == 0.0
    assert out["center_of_mass"][0] == 88.89


async def test_r4e_unknown_mass_left_out(tmp_path, _shared):
    from instacad import server

    out = sc(await server.mass_properties(model(tmp_path, TWO_CUBES, 'PART_INFO = {"big": {"kind": "bought"}}')))
    assert out["left_out"] == [{"name": "big", "reason": "unknown mass"}]
    assert out["center_of_mass"] == [0.0, 0.0, 0.0]
    big = part(out, "big")
    assert big["center_of_mass"] == [60.0, 30.0, -20.0] and big["inertia_g_mm2"] is None
    out = sc(await server.mass_properties(model(tmp_path / "b", TWO_CUBES,
                                                'PART_INFO = {"big": {"kind": "bought"}, "small": {"kind": "bought"}}')))
    assert (out["mass_used_total_g"], out["mass_total_g"]) == (0.0, 0.0)
    assert out["center_of_mass"] is None and out["inertia_g_mm2"] is None


async def test_r4f_pose_moves_the_center(tmp_path, _shared):
    from instacad import server

    arm = str(copy_example(tmp_path, "robot_arm.py"))
    a = sc(await server.mass_properties(arm, joints={"elbow": 0}))
    b = sc(await server.mass_properties(arm, joints={"elbow": 90}))
    assert a["center_of_mass"] != b["center_of_mass"]
    assert (a["joints"]["elbow"], b["joints"]["elbow"]) == (0, 90)
    assert a["mass_used_total_g"] == b["mass_used_total_g"]


async def test_r4g_printed_mass_scales_the_inertia(tmp_path, _shared):
    import numpy as np

    from instacad import server

    solid = sc(await server.mass_properties(model(tmp_path / "a", CUBE20)))
    printed = sc(await server.mass_properties(model(tmp_path / "b", CUBE20, settings=PRINT)))
    cube = part(printed, "cube")
    assert (cube["mass_used_g"], cube["mass_used_source"]) == (cube["printed_mass_g"], "printed")
    vp = 2400 + 0.2 * 5600
    want = np.array(part(solid, "cube")["inertia_g_mm2"]) * vp / 8000
    assert np.array(cube["inertia_g_mm2"]) == pytest.approx(want, rel=1e-3, abs=0.2)
    assert printed["print_settings"] == {"infill_percent": 20.0, "wall_mm": 1.0}


async def test_r4h_part_selection(tmp_path, _shared):
    from instacad import server

    path = model(tmp_path, TWO_CUBES)
    assert sc(await server.mass_properties(path, parts=["nope"]))["error"]["code"] == "part"
    assert sc(await server.mass_properties(path, parts=[]))["error"]["code"] == "params"
    out = sc(await server.mass_properties(path, parts=["big", "big"]))
    assert [p["name"] for p in out["parts"]] == ["big"]
    assert out["mass_used_total_g"] == part(out, "big")["mass_used_g"]
    assert out["center_of_mass"] == part(out, "big")["center_of_mass"]
    assert out["inertia_g_mm2"] == part(out, "big")["inertia_g_mm2"]
    mm = copy_example(tmp_path, "motor_mount.py")
    ref = sc(await server.run_model(str(mm)))["references"][0]["name"]
    err = sc(await server.mass_properties(str(mm), parts=[ref]))["error"]
    assert err["code"] == "part" and "reference" in err["message"]


async def test_r4i_too_large(tmp_path):
    small = runner_mod.Runner(max_result_bytes=200)
    try:
        out = await small.run(model(tmp_path, TWO_CUBES), "mass_properties", args={"parts": None})
    finally:
        small.close()
    assert out["error"]["code"] == "too_large"


# --- R5: revisions --------------------------------------------------------------------------------------------------

async def test_r5a_print_settings_in_the_revision(tmp_path, _shared):
    from instacad import server

    path = model(tmp_path, CUBE20, settings={"infill_percent": 20, "wall_mm": 1})
    a = sc(await server.run_model(path))["revision"]
    set_printer(tmp_path, {"infill_percent": 25, "wall_mm": 1})
    b = sc(await server.run_model(path))["revision"]
    set_printer(tmp_path, {"infill_percent": 20.0, "wall_mm": 1.0})
    c = sc(await server.run_model(path))["revision"]
    assert a != b and a == c


async def test_r5b_expect_revision_with_print_settings(tmp_path, _shared):
    from instacad import server

    arm = copy_example(tmp_path, "robot_arm.py")
    set_printer(arm.parent, PRINT)
    rev = sc(await server.run_model(str(arm)))["revision"]
    out = sc(await server.export(str(arm), "stl", part="base", pose="zero", expect_revision=rev))
    assert "error" not in out, out
    out = sc(await server.set_params(str(arm), {"link_width": 22.0}, expect_revision=rev))
    assert "error" not in out, out


# --- R8: docs and skill ---------------------------------------------------------------------------------------------

def test_r8a_docs_and_skill():
    root = Path(__file__).resolve().parents[1]
    skill = (root / "plugin" / "skills" / "instacad" / "SKILL.md").read_text(encoding="utf-8")
    assert "mass_properties" in skill and "infill_percent" in skill
    fmt = (root / "docs" / "MODEL_FORMAT.md").read_text(encoding="utf-8")
    for word in ("mass_properties", "infill_percent", "wall_mm", "printed_mass_g"):
        assert word in fmt, word


# --- 020 code review fixes --------------------------------------------------------------------------------------

def test_review1_huge_integer_is_a_warning():
    from instacad.printing import print_settings

    ps, warnings = print_settings({"infill_percent": 10 ** 400, "wall_mm": 1})
    assert ps is None and len(warnings) == 1


def test_review2_non_finite_inertia_is_refused():
    from instacad import worker

    class Solid:
        volume = 1000.0

    class Stub:
        matrix_of_inertia = [[float("nan"), 0, 0], [0, 1, 0], [0, 0, 1]]

        def solids(self):
            return [Solid()]

    with pytest.raises(ValueError):
        worker.part_inertia(Stub(), 1.24)


async def test_review6_joints_without_joints(tmp_path, _shared):
    from instacad import server

    assert sc(await server.mass_properties(model(tmp_path, CUBE20)))["joints"] == {}
