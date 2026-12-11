"""Spec 007: standard parts (R1, R2, R4 part 1, R5 part 1).

The parts are built in the worker through Runner (inspect + runpy on tests/fixtures/parts_report.py); this
process never imports build123d. Expected numbers are typed from docs/STANDARD_PARTS.md, not read from the code.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from instacad.runner import Runner

pytestmark = pytest.mark.anyio
FIX = Path(__file__).parent / "fixtures"
REPORT = FIX / "parts_report.py"
TOL = 0.1  # spec R1.a
BIG = 200.0


@pytest.fixture(scope="module")
def prunner():
    r = Runner()
    r.start_spare()
    yield r
    r.close()


async def report(r, *args, **kwargs):
    expr = f"__import__('runpy').run_path({str(REPORT)!r})['report'](*{args!r}, **{kwargs!r})"
    out = await r.run(REPORT, op="inspect", args={"expr": expr}, timeout=120)
    assert "error" not in out, out
    assert out["result"]["repr"] is False, out["result"]["value"]
    return out["result"]["value"]


def near(actual, expected):
    assert actual == pytest.approx(expected, abs=TOL)


def check_common(rep, label, holes, cutout_min, cutout_max):
    assert rep["label"] == label and rep["valid"]
    # Hole count, centers and diameters
    assert len(rep["holes"]) == len(holes)
    for (got_p, got_d), (exp_p, exp_d) in zip(sorted(rep["holes"]), sorted(holes)):
        near(got_p, exp_p)
        near(got_d, exp_d)
    # R1.c (and plain parts): each hole center lies on the shape (on the tab or flange face)
    assert max(rep["hole_to_shape"]) <= TOL
    # R1.b: a plate minus cutout(0.2) does not touch the part; with cutout(0) a grown part does
    assert rep["overlap_02"] <= 0.01
    assert rep["overlap_0_grown"] > 0.01
    near(rep["cutout_bbox"]["min"], cutout_min)
    near(rep["cutout_bbox"]["max"], cutout_max)


def B(z0, z1, x0=-BIG, x1=BIG, y0=-BIG, y1=BIG):
    return (x0, x1, y0, y1, z0, z1)


SERVO_PROBES = {"below": B(-BIG, 0), "tab_zone": B(0.01, 0.5)}


async def test_sg90(prunner):
    probes = dict(SERVO_PROBES, shaft=B(3.0, BIG), tab_end=B(-BIG, BIG, x1=-6.5))
    rep = await report(prunner, "SG90", probes, (-40, 50, -30, 30, -10, 2.5))
    p = rep["probes"]
    # Body 22.2 x 11.8, shaft offset 6 from the body end, 16 below the tab underside (R1.a, R2.a)
    near(p["below"]["min"], [-6.0, -5.9, -16.0])
    near(p["below"]["max"], [16.2, 5.9, 0.0])
    # Tabs: 32.2 across, 2.5 thick, from Z = 0
    near([p["tab_zone"]["min"][0], p["tab_zone"]["max"][0]], [-11.0, 21.2])
    near([p["tab_end"]["min"][2], p["tab_end"]["max"][2]], [0.0, 2.5])
    # Shaft: on the Z axis, diameter 4.8, top at Z = 14 (S6; 31 includes the horn)
    near(p["shaft"]["size"][:2], [4.8, 4.8])
    near([(p["shaft"]["min"][i] + p["shaft"]["max"][i]) / 2 for i in (0, 1)], [0.0, 0.0])
    near(p["shaft"]["max"][2], 14.0)
    near(rep["bbox"]["max"][2], 14.0)
    # Holes 27.9 apart (S8), centered on the body: 5.1 -/+ 13.95
    check_common(rep, "std:SG90", [([-8.85, 0, 0], 2.0), ([19.05, 0, 0], 2.0)],
                 cutout_min=[-11.2, -6.1, -66.2], cutout_max=[21.4, 6.1, 2.7])


async def test_sg90_moved(prunner):
    # R1.c: Location((10, 0, 0), (0, 0, 90)) maps (x, y, z) to (10 - y, x, z)
    loc = ((10, 0, 0), (0, 0, 90))
    rep = await report(prunner, "SG90", {"below": B(-BIG, 0)}, (-30, 50, -40, 60, -10, 2.5), loc=loc)
    near(rep["probes"]["below"]["min"], [10 - 5.9, -6.0, -16.0])
    near(rep["probes"]["below"]["max"], [10 + 5.9, 16.2, 0.0])
    check_common(rep, "std:SG90", [([10, -8.85, 0], 2.0), ([10, 19.05, 0], 2.0)],
                 cutout_min=[10 - 6.1, -11.2, -66.2], cutout_max=[10 + 6.1, 21.4, 2.7])


async def test_mg996r(prunner):
    probes = dict(SERVO_PROBES, shaft=B(11.0, BIG), housing=B(3.5, 9.5), tab_end=B(-BIG, BIG, x1=-10.5))
    rep = await report(prunner, "MG996R", probes, (-40, 60, -30, 30, -10, 3.0))
    p = rep["probes"]
    # Body 40.3 x 20, shaft offset 10, 26.6 below the tab underside
    near(p["below"]["min"], [-10.0, -10.0, -26.6])
    near(p["below"]["max"], [30.3, 10.0, 0.0])
    # Tabs 53.6 across, 3.0 thick
    near([p["tab_zone"]["min"][0], p["tab_zone"]["max"][0]], [-16.65, 36.95])
    near([p["tab_end"]["min"][2], p["tab_end"]["max"][2]], [0.0, 3.0])
    # Gear housing top at 36.6 - 26.6 = 10, body footprint
    near(p["housing"]["size"][:2], [40.3, 20.0])
    # Shaft 5.8 on the Z axis, top at 47.6 - 26.6 = 21
    near(p["shaft"]["size"][:2], [5.8, 5.8])
    near([(p["shaft"]["min"][i] + p["shaft"]["max"][i]) / 2 for i in (0, 1)], [0.0, 0.0])
    near(p["shaft"]["max"][2], 21.0)
    hx = [10.15 - 24.75, 10.15 + 24.75]
    check_common(rep, "std:MG996R", [([x, y, 0], 4.5) for x in hx for y in (-5.0, 5.0)],
                 cutout_min=[-16.85, -10.2, -76.8], cutout_max=[37.15, 10.2, 3.2])


async def test_nema17(prunner):
    probes = {"below": B(-BIG, 0), "boss": B(0.01, 1.99), "boss_ring": B(0.01, BIG, x0=4.0), "shaft": B(2.5, BIG), "flat": B(3.5, BIG),
              "flat_side": B(2.5, BIG, y0=2.1)}
    rep = await report(prunner, "NEMA17", probes, (-40, 40, -40, 40, 0, 5))
    p = rep["probes"]
    # Face 42.3 square on the Z axis, body 40 long behind the flange face
    near(p["below"]["min"], [-21.15, -21.15, -40.0])
    near(p["below"]["max"], [21.15, 21.15, 0.0])
    # Pilot boss 22, 2 high
    near(p["boss"]["size"][:2], [22.0, 22.0])
    near(p["boss_ring"]["max"][2], 2.0)  # outside the shaft, the boss top is the highest point
    # Shaft 5, top at Z = 23; D-flat 20 long from the tip, 4.5 across the flat
    near(p["shaft"]["size"][:2], [5.0, 5.0])
    near(p["shaft"]["max"][2], 23.0)
    near(p["flat"]["size"][:2], [5.0, 4.5])
    near(p["flat_side"]["max"][2], 3.0)  # past the flat (Y > 2) the round shaft ends at 23 - 20
    check_common(rep, "std:NEMA17:40", [([x, y, 0], 3.5) for x in (-15.5, 15.5) for y in (-15.5, 15.5)],
                 cutout_min=[-17.25, -17.25, 0.0], cutout_max=[17.25, 17.25, 50.0])


async def test_labels_and_arguments(prunner):
    # R4.a part 1, through the real build: `s` keeps the label after .moved, `p` (fused) does not
    out = await prunner.run(REPORT, op="inspect", args={"expr": "{n: s.label for n, s in parts.items()}"})
    assert out["result"]["value"] == {"s": "std:SG90", "p": ""}
    expr = f"__import__('runpy').run_path({str(REPORT)!r})['labels']()"
    v = (await prunner.run(REPORT, op="inspect", args={"expr": expr}))["result"]["value"]
    assert (v["shape"], v["moved"], v["standard"]) == ("std:SG90", "std:SG90", "std:M3x10")
    assert v["fused"] == ""
    # build123d 0.13 keeps the label through a cut. So a label alone does not prove a bought part, and the
    # worker needs the volume check of R4 (label set and volume within 0.1 % of the catalog part).
    assert v["cut"] == "std:SG90"
    near(v["nema_48"]["min"][2], -48.0)
    assert "SG90" in v["unknown"]


def test_catalog_without_build123d():
    # R5.a part 1: the catalog imports with build123d and bd_warehouse blocked
    code = ("import sys; sys.modules['build123d'] = None; sys.modules['bd_warehouse'] = None\n"
            "from instacad import parts_catalog as c\n"
            "assert 'build123d' not in sys.modules or sys.modules['build123d'] is None\n"
            "print(sorted(c.PARTS), sorted(c.WAREHOUSE))\n"
            "for n, p in c.PARTS.items():\n"
            "    for k, (v, st, src) in p['sizes'].items():\n"
            "        assert st in ('Sourced', 'Unverified') and src in c.SOURCES, (n, k)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         cwd=Path(__file__).parent.parent)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "['MG996R', 'NEMA17', 'SG90'] ['bearings', 'fasteners', 'gears', 'threads']"


# 007 review 9: each bad value is named, so an empty list cannot pass.
BAD_CLEARANCE = [-1, -0.01, 2.5, float("nan"), float("inf"), True, "0.2", None]
BAD_LENGTH = [10, 19.9, 80.5, float("nan"), float("-inf"), True, "40", 10**1000]


@pytest.fixture(scope="module")
async def bad_errors(prunner):
    expr = ("(lambda P, err: {'clearance': [err(lambda v=v: P.servo('SG90').cutout(v)) for v in " + repr(BAD_CLEARANCE)
            .replace("nan", "float('nan')").replace("inf", "float('inf')") + "], "
            "'length': [err(lambda v=v: P.stepper('NEMA17', v)) for v in "
            + repr(BAD_LENGTH[:-1]).replace("nan", "float('nan')").replace("inf", "float('inf')")
            + " + [10**1000]]})(__import__('instacad.parts').parts, "
            "__import__('runpy').run_path(" + repr(str(REPORT)) + ")['_err'])")
    out = await prunner.run(REPORT, op="inspect", args={"expr": expr}, timeout=120)
    assert "error" not in out, out
    return out["result"]["value"]


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("i, value", list(enumerate(BAD_CLEARANCE)), ids=[repr(v) for v in BAD_CLEARANCE])
async def test_bad_clearance(bad_errors, i, value):
    e = bad_errors["clearance"][i]
    assert e and "clearance" in e, (value, e)


@pytest.mark.parametrize("i, value", list(enumerate(BAD_LENGTH)), ids=["10", "19.9", "80.5", "nan", "-inf", "True",
                                                                     "'40'", "10**1000"])
async def test_bad_length(bad_errors, i, value):
    e = bad_errors["length"][i]
    assert e and "length" in e, (value, e)
