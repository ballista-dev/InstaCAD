"""Spec 004 T2: PLACEMENTS in the worker (R6, R6.a without the browser preview), part-name check, centers."""

import pytest

from conftest import EXAMPLES

pytestmark = pytest.mark.anyio

BAR = '''from build123d import *

PARAMS = {"length": 40.0}
{placements}

def build(p):
    return {"bar": Pos(100, 50, 5) * Box(p["length"], 10, 10), "other": Pos(0, 0, 5) * Box(10, 10, 10)}
'''


def bar_model(tmp_path, placements: str = ""):
    path = tmp_path / "bar.py"
    path.write_text(BAR.replace("{placements}", placements), encoding="utf-8")
    return path


def part(out, name):
    return next(p for p in out["result"]["parts"] if p["name"] == name)


def center(bbox):
    return [(a + b) / 2 for a, b in zip(bbox["min"], bbox["max"])]


async def test_r6a_rotate_about_the_center(runner, tmp_path):
    path = bar_model(tmp_path, 'PLACEMENTS = {"bar": {"rotate": [0.0, 0.0, 90.0]}}')
    out = await runner.run(path, "measure")
    bar = part(out, "bar")
    assert bar["bbox"]["size"] == pytest.approx([10, 40, 10], abs=1e-6)
    assert center(bar["bbox"]) == pytest.approx([100, 50, 5], abs=1e-6)
    assert part(out, "other")["bbox"]["size"] == pytest.approx([10, 10, 10])  # only the named part moves


async def test_r6a_per_axis_scale_doubles_the_volume(runner, tmp_path):
    plain = part(await runner.run(bar_model(tmp_path), "measure"), "bar")
    path = bar_model(tmp_path, 'PLACEMENTS = {"bar": {"scale": [2.0, 1.0, 1.0]}}')
    out = await runner.run(path, "build")
    bar = part(out, "bar")
    assert bar["bbox"]["size"][0] == pytest.approx(80, abs=1e-6)
    assert bar["volume"] == pytest.approx(2 * plain["volume"], rel=1e-3)
    assert bar["valid"] is True
    # c is the bbox center from build, before the placement (004 R7).
    assert out["result"]["centers"]["bar"] == pytest.approx([100, 50, 5])


async def test_scale_is_about_the_bbox_center(runner, tmp_path):
    # The lid is a fused shape whose location is not its center: the scale must still be about c.
    src = (EXAMPLES / "box_lid.py").read_text(encoding="utf-8")
    path = tmp_path / "box_lid.py"
    path.write_text(src.replace("\ndef build", '\nPLACEMENTS = {"lid": {"scale": [2.0, 1.0, 1.5]}}\n\ndef build', 1),
                    encoding="utf-8")
    lid = part(await runner.run(path, "measure"), "lid")
    assert center(lid["bbox"]) == pytest.approx([0, 0, 19.5], abs=1e-6)
    assert lid["bbox"]["size"] == pytest.approx([120, 40, 7.5], abs=1e-6)


async def test_r6_order_scale_then_rotate_then_move(runner, tmp_path):
    # Scale X by 2 first (80 long in X), then turn 90 deg about Z (80 long in Y), then move +10 Z.
    path = bar_model(tmp_path, 'PLACEMENTS = {"bar": {"move": [0.0, 0.0, 10.0], "rotate": [0.0, 0.0, 90.0], '
                               '"scale": [2.0, 1.0, 1.0]}}')
    bar = part(await runner.run(path, "measure"), "bar")
    assert bar["bbox"]["size"] == pytest.approx([10, 80, 10], abs=1e-6)
    assert center(bar["bbox"]) == pytest.approx([100, 50, 15], abs=1e-6)


async def test_r6_x_then_y_about_fixed_axes(runner, tmp_path):
    # Rx 90 keeps the bar 40 long in X; Ry 90 then turns X into Z, so it ends 40 tall.
    path = bar_model(tmp_path, 'PLACEMENTS = {"bar": {"rotate": [90.0, 90.0, 0.0]}}')
    bar = part(await runner.run(path, "measure"), "bar")
    assert bar["bbox"]["size"] == pytest.approx([10, 10, 40], abs=1e-6)


async def test_unknown_placement_part_is_a_part_error(runner, tmp_path):
    path = bar_model(tmp_path, 'PLACEMENTS = {"nope": {"move": [1.0, 0.0, 0.0]}}')
    out = await runner.run(path, "build")
    assert out["error"]["code"] == "part" and "nope" in out["error"]["message"]


async def test_bad_placement_is_a_params_error_with_the_line(runner, tmp_path):
    path = bar_model(tmp_path, 'PLACEMENTS = {"bar": {"move": [1.0, 0.0]}}')
    before = path.read_bytes()
    out = await runner.run(path, "build")
    assert out["error"]["code"] == "params" and out["error"]["line"] == 4
    assert path.read_bytes() == before


async def test_override_checked_against_meta(runner, tmp_path):
    path = tmp_path / "m.py"
    path.write_text(BAR.replace("{placements}", 'PARAMS_META = {"length": {"min": 10}}'), encoding="utf-8")
    out = await runner.run(path, "build", params={"length": 5})
    assert out["error"]["code"] == "params"
    assert "result" in await runner.run(path, "build", params={"length": 12})


async def test_file_value_out_of_range_is_a_warning(runner, tmp_path):
    path = tmp_path / "m.py"
    path.write_text(BAR.replace("{placements}", 'PARAMS_META = {"length": {"max": 30}}'), encoding="utf-8")
    out = await runner.run(path, "build")
    assert "result" in out and out["warnings"] == [{"key": "length", "message": "length = 40.0 is above max 30"}]


async def test_assumption2_per_axis_scale_on_bracket(runner, tmp_path):
    """build123d keeps a per-axis scale of the bracket (with holes: cylinders become B-splines) a valid solid."""
    src = (EXAMPLES / "bracket.py").read_text(encoding="utf-8")
    names = [p["name"] for p in (await runner.run(EXAMPLES / "bracket.py", "build"))["result"]["parts"]]
    path = tmp_path / "bracket.py"
    path.write_text(src.replace("\ndef build", f'\nPLACEMENTS = {{"{names[0]}": {{"scale": [1.5, 1.0, 0.5]}}}}\n'
                                               "\ndef build", 1), encoding="utf-8")
    out = await runner.run(path, "build")
    first = part(out, names[0])
    assert first["valid"] is True and first["closed"] is True
