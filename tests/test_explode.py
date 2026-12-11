"""Spec 014 R7: render_image(explode=...)."""

import shutil

import pytest

from conftest import EXAMPLES
from instacad import server

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


def sc(r):
    return r.structured_content


def expected_offsets(boxes: dict, t: float) -> dict:
    lo = [min(b["min"][i] for b in boxes.values()) for i in range(3)]
    hi = [max(b["max"][i] for b in boxes.values()) for i in range(3)]
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    out = {}
    for n, b in boxes.items():
        d = [(b["min"][i] + b["max"][i]) / 2 - c[i] for i in range(3)]
        out[n] = [x * t * 1.5 for x in d] if sum(x * x for x in d) >= 0.25 else [0.0] * 3
    return out


async def test_r7a_offsets_follow_the_rule(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    path = str(tmp_path / "ex" / "bracket.py")
    boxes = {p["name"]: p["bbox"] for p in sc(await server.measure(path))["parts"]}
    plain = await server.render_image(path)
    out = await server.render_image(path, explode=100)
    r = sc(out)
    assert r["explode"] == 100
    want = expected_offsets(boxes, 1.0)
    assert set(r["explode_offsets"]) == set(want)
    for n, v in want.items():
        assert r["explode_offsets"][n] == pytest.approx(v, abs=0.01), n
    assert any(any(abs(x) > 1 for x in v) for v in want.values())  # the rule moves something on this model
    assert out.content[1].data != plain.content[1].data  # the image changed
    # The parts filter does not move the center.
    only = sc(await server.render_image(path, explode=100, parts=["base"]))
    assert only["explode_offsets"]["base"] == pytest.approx(r["explode_offsets"]["base"], abs=1e-9)
    half = sc(await server.render_image(path, explode=50))
    for n, v in expected_offsets(boxes, 0.5).items():
        assert half["explode_offsets"][n] == pytest.approx(v, abs=0.01)


async def test_r7a_one_part_never_moves(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    r = sc(await server.render_image(str(tmp_path / "ex" / "filleted_plate.py"), explode=100))
    assert all(v == [0.0, 0.0, 0.0] for v in r["explode_offsets"].values())


@pytest.mark.parametrize("bad", [True, 150, -1, float("nan"), "50"])
async def test_r7a_bad_explode(tmp_path, bad):
    shutil.copytree(EXAMPLES, tmp_path / "ex")
    out = sc(await server.render_image(str(tmp_path / "ex" / "bracket.py"), explode=bad))
    assert out["error"]["code"] == "params"
