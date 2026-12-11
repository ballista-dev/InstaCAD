"""T6: the examples build, every part is valid and closed, and box_lid matches its PARAMS (R11.a)."""

from pathlib import Path

import pytest

from conftest import EXAMPLES as EXAMPLES_DIR
from instacad import server

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
EXAMPLES = ["box_lid.py", "bracket.py", "filleted_plate.py", "robot_arm.py", "motor_mount.py", "standard_parts.py"]


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


@pytest.mark.parametrize("name", EXAMPLES)
async def test_example_parts_valid_and_closed(name):
    out = (await server.run_model(str(EXAMPLES_DIR / name))).structured_content
    assert "error" not in out, out
    assert len(out["parts"]) >= 1
    assert all(p["valid"] and p["closed"] and p["solids"] >= 1 for p in out["parts"])


async def test_box_lid_matches_params():
    path = str(EXAMPLES_DIR / "box_lid.py")
    # Horizontal faces of the box: [size X, size Y, z]. The cavity floor is the one at z = floor.
    expr = ('{"names": sorted(parts), "outer": list(parts["box"].bounding_box().size), '
            '"flat": [[f.bounding_box().size.X, f.bounding_box().size.Y, f.center().Z] '
            'for f in parts["box"].faces().filter_by(Axis.Z)]}')
    out = (await server.inspect(path, expr)).structured_content
    p, v = out["params"], out["value"]
    assert v["names"] == ["box", "lid"]
    assert v["outer"] == pytest.approx([p["width"], p["depth"], p["height"]], abs=0.1)
    (floor,) = [f for f in v["flat"] if 0.01 < f[2] < p["height"] - 0.01]
    cavity = [floor[0], floor[1], p["height"] - floor[2]]
    assert cavity == pytest.approx([p["width"] - 2 * p["wall"], p["depth"] - 2 * p["wall"],
                                    p["height"] - p["floor"]], abs=0.1)
    assert (p["width"] - floor[0]) / 2 == pytest.approx(p["wall"], abs=0.1)
    assert floor[2] == pytest.approx(p["floor"], abs=0.1)


async def test_018_r10a_standard_parts_side_by_side():
    out = (await server.run_model(str(EXAMPLES_DIR / "standard_parts.py"))).structured_content
    assert [(p["name"], p.get("standard")) for p in out["parts"]] == [
        ("sg90", "SG90"), ("mg996r", "MG996R"), ("nema17", "NEMA17")]
    boxes = [(p["bbox"]["min"], p["bbox"]["max"]) for p in out["parts"]]
    for (_, a_max), (b_min, _) in zip(boxes, boxes[1:]):
        assert b_min[0] - a_max[0] == pytest.approx(20, abs=0.01)  # 20 mm gaps along X, no overlap


async def test_filleted_plate_hole_radii():
    expr = '[e.radius for e in parts["plate"].faces().sort_by(Axis.Z)[-1].inner_wires().edges()]'
    out = (await server.inspect(str(EXAMPLES_DIR / "filleted_plate.py"), expr)).structured_content
    assert out["value"] == pytest.approx([out["params"]["hole_d"] / 2] * 4)


async def test_r8a_motor_mount_pocket():
    """006 R8.a: the plate has the pocket where the motor reference is (the R4.a bbox check)."""
    path = str(EXAMPLES_DIR / "motor_mount.py")
    out = (await server.run_model(path)).structured_content
    assert [p["name"] for p in out["parts"]] == ["plate"] and [r["name"] for r in out["references"]] == ["motor"]
    blank = 'Pos(0, 0, p["thickness"] / 2) * Box(p["size"], p["size"], p["thickness"])'.replace(
        'p["', 'PARAMS["')
    expr = (f'(lambda PARAMS: [list(({blank} - parts["plate"]).bounding_box().min), '
            f'list(({blank} - parts["plate"]).bounding_box().max)])({out["params"]})')
    lo, hi = (await server.inspect(path, expr)).structured_content["value"]
    f = 42.3 / 2
    assert lo == pytest.approx([-f, -f, 0], abs=0.1) and hi == pytest.approx([f, f, 8], abs=0.1)


def test_model_format_doc_covers_the_contract():
    doc = (ROOT / "docs" / "MODEL_FORMAT.md").read_text(encoding="utf-8")
    for word in ["PARAMS", "build(p)", "run_model", "render_image", "measure", "inspect", "export", "doctor",
                 "expect_revision", "syntax", "params", "bad_result", "timeout", "worker_died", "too_large",
                 "stale_revision", "`path`", "`export`", "`part`", "`inspect`"]:
        assert word in doc, word
