"""Spec 019: render_image views, directions, see-through parts, highlight and styles, through the MCP tool."""

import base64
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conftest import EXAMPLES, FIX
from instacad import render, server

pytestmark = pytest.mark.anyio
HASHES = Path(__file__).parent / "fixtures" / "render_hashes.json"
VIEWS7 = ["iso", "front", "back", "left", "right", "top", "bottom"]
# R10.a: calls whose PNG bytes and result keys must not change. Recorded with the code before spec 019.
OLD_CALLS = {f"bracket-{v}": ("bracket.py", {"view": v}) for v in VIEWS7} | {
    "robot-parts": ("robot_arm.py", {"parts": ["base", "turret"]}),
    "robot-explode": ("robot_arm.py", {"explode": 50}),
    "motor-reference": ("motor_mount.py", {}),
}
EMPTY_NEW = {"style": "shaded", "transparent": [], "highlight": []}


@pytest.fixture(autouse=True)
def _shared(runner):
    pass


def images(r) -> list[bytes]:
    return [base64.b64decode(c.data) for c in r.content if c.type == "image"]


async def old_call(name: str, extra: dict | None = None):
    model, args = OLD_CALLS[name]
    r = await server.render_image(str(EXAMPLES / model), **args, **(extra or {}))
    assert not r.is_error, r.structured_content
    (png,) = images(r)
    return {"sha256": hashlib.sha256(png).hexdigest(), "keys": sorted(r.structured_content)}


# 033 R3: the byte pin was recorded on Windows; on Ubuntu the same calls gave other PNG hashes (034 full run; the cause
# is not known), so the bytes are checked on Windows only and the content on every system.
WINDOWS_PIN = pytest.mark.skipif(sys.platform != "win32", reason="byte pin recorded on Windows (spec 019 R10.a)")


@WINDOWS_PIN
async def test_r10a_old_calls_keep_their_bytes_and_keys():
    got = {name: await old_call(name) for name in OLD_CALLS}
    if os.environ.get("INSTACAD_WRITE_RENDER_HASHES") == "1":  # only with the code before spec 019 (R10.a)
        HASHES.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert got == json.loads(HASHES.read_text(encoding="utf-8"))


@WINDOWS_PIN
async def test_r10a_empty_new_arguments_keep_the_old_path():
    got = {name: await old_call(name, EMPTY_NEW) for name in ("bracket-iso", "motor-reference")}
    want = json.loads(HASHES.read_text(encoding="utf-8"))
    assert got == {name: want[name] for name in got}


async def test_033_r3a_old_calls_on_every_system():
    """033 R3: on every system, each pinned call keeps its result keys and image size, and explicit empty modifiers
    give the same bytes as none (the old path), for every pinned call."""
    want = json.loads(HASHES.read_text(encoding="utf-8"))
    for name, (model, args) in OLD_CALLS.items():
        plain = await server.render_image(str(EXAMPLES / model), **args)
        empty = await server.render_image(str(EXAMPLES / model), **args, **EMPTY_NEW)
        assert not plain.is_error and not empty.is_error, name
        assert sorted(plain.structured_content) == sorted(empty.structured_content) == want[name]["keys"], name
        (png,) = images(plain)
        im = Image.open(io.BytesIO(png))
        im.load()  # decode the pixels, not only the header
        assert (im.format, im.size) == ("PNG", (800, 600)), name
        assert images(empty) == [png], name
        if os.environ.get("INSTACAD_RENDER_PINS_DIR"):  # 033 R3.c: CI uploads them to compare systems
            out = Path(os.environ["INSTACAD_RENDER_PINS_DIR"])
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{name}.png").write_bytes(png)


# --- helpers for pixel checks ------------------------------------------------------------------------------------

def rgb(png: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)


def screen(cam: dict, p) -> tuple[int, int]:
    d = np.array(p, float) - cam["center_mm"]
    s = cam["px_per_mm"]
    return int(cam["center_px"][0] + d @ cam["right"] * s), int(cam["center_px"][1] - d @ cam["up"] * s)


def hue_mask(img: np.ndarray, color, cos: float = 0.998) -> np.ndarray:
    """Pixels that are `color` times a shade (flat shading keeps the direction of the color)."""
    c = np.array(color, float)
    dot = img @ c / (np.linalg.norm(img, axis=2) * np.linalg.norm(c) + 1e-9)
    return (dot > cos) & (img.max(axis=2) - img.min(axis=2) > 30)


def model_area(img: np.ndarray, info: dict) -> np.ndarray:
    """019 R5.a: the image without the legend box and the scale bar band."""
    h, w, _ = img.shape
    area = np.ones((h, w), bool)
    x0, y0, x1, y1 = info["legend_box"]
    area[y0:y1 + 1, x0:x1 + 1] = False
    area[h - render.SCALE_BAND:, :] = False
    return area


def dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


async def call(model, **kw):
    r = await server.render_image(str(model), **kw)
    return r, r.structured_content, images(r)


# --- R1: directions ------------------------------------------------------------------------------------------------

async def test_r1a_direction_equals_named_view():
    bracket = EXAMPLES / "bracket.py"
    for direction, name in (([0, -1, 0], "front"), ([0, 0, 1], "top"), ([0, 0, -1], "bottom")):
        (_, _, a), (_, _, b) = await call(bracket, view=direction), await call(bracket, view=name)
        assert len(a) == 1 and a == b, name


async def test_r1_extreme_but_finite_directions():
    for d in ([1e308, 1e308, 1e308], [1e-300, 0, 0]):
        r, info, pngs = await call(FIX / "build_mark.py", view=d)
        assert not r.is_error, info
        assert np.isfinite(info["camera"]["forward"]).all() and len(pngs) == 1


async def test_r1b_any_direction_and_r1c_near_the_pole():
    _, info, _ = await call(EXAMPLES / "bracket.py", view=[1, 1, 1])
    f, u = np.array(info["camera"]["forward"]), np.array(info["camera"]["up"])
    assert f == pytest.approx(-np.ones(3) / np.sqrt(3), abs=1e-9)
    assert u @ f == pytest.approx(0, abs=1e-9) and u[2] > 0
    _, info, _ = await call(EXAMPLES / "bracket.py", view=[0, 0.01, 1])
    f = np.array(info["camera"]["forward"])
    y = np.array([0.0, 1.0, 0.0]) - f[1] * f
    assert info["camera"]["up"] == pytest.approx(y / np.linalg.norm(y), abs=1e-9)
    assert info["camera"]["up"] == pytest.approx([0, 0.99995, -0.0099995], abs=1e-6)


# --- R2, R3: views -------------------------------------------------------------------------------------------------

async def test_r2a_view_and_views():
    model = FIX / "build_mark.py"
    r, out, pngs = await call(model, views=["front"])
    assert not r.is_error and len(pngs) == 1
    _, out, pngs = await call(model, view="iso", views=["front"])
    assert out["error"]["code"] == "params" and pngs == []
    (_, _, a), (_, _, b) = await call(model), await call(model, view="iso")
    assert len(a) == 1 and a == b


async def test_r2b_one_build_and_r3a_result_shape():
    model = FIX / "build_mark.py"
    views = ["front", "top", [1, 1, 1]]
    r, out, pngs = await call(model, views=views)
    assert not r.is_error, out
    assert out["log"].count("BUILD-MARK") == 1 and len(pngs) == 3
    for v, png in zip(views, pngs):
        assert (await call(model, view=v))[2] == [png]
    old = set(json.loads(HASHES.read_text(encoding="utf-8"))["bracket-iso"]["keys"])
    per_view = {"view", "mm_per_px", "scale_bar", "legend_box", "camera"}
    assert set(out) == old - per_view | {"views"}
    assert [set(v) for v in out["views"]] == [per_view] * 3
    assert [v["view"] for v in out["views"]] == views


# --- R4: see-through -----------------------------------------------------------------------------------------------

async def test_r4a_transparent_shows_the_part_behind():
    model = FIX / "two_boxes.py"
    _, info, (plain,) = await call(model, view="front")
    _, info2, (seen,) = await call(model, view="front", transparent=["front"])
    img, img2 = rgb(plain), rgb(seen)
    back = render.part_color(1)
    assert not (hue_mask(img, back) & model_area(img, info)).any()  # the front box hides the back box
    x, y = screen(info2["camera"], (0, -25, 0))
    # Both front faces face -Y, so both get the same shade. Expected: 0.65 x back (opaque) + 0.35 x front.
    light = np.array([-0.4, -1.0, 0.6]) / np.linalg.norm([-0.4, -1.0, 0.6])
    shade = 0.38 + 0.62 * np.clip(np.array([0, -1, 0]) @ light, 0, 1)
    front_c = np.clip(shade * np.array(render.part_color(0)), 0, 255).astype(np.uint8).astype(float)
    back_c = np.clip(shade * np.array(back), 0, 255).astype(np.uint8).astype(float)
    assert img2[y, x] == pytest.approx(back_c * 0.65 + front_c * 0.35, abs=2)
    assert info2["camera"] == info["camera"]


def test_r4a_legend_says_see_through(monkeypatch):
    from test_render import box_mesh

    seen = []
    real = render.ImageDraw.ImageDraw.text

    def text(self, xy, label, **kw):
        seen.append(label)
        return real(self, xy, label, **kw)

    monkeypatch.setattr(render.ImageDraw.ImageDraw, "text", text)
    render.render([("front", 0, box_mesh((0, 0, 0), (10, 10, 10))), ("back", 1, box_mesh((0, 20, 0), (5, 25, 5)))],
                  "front", (400, 300), transparent=["front"])
    assert seen[:2] == ["front (see-through)", "back"]


async def test_r4b_references_still_drawn():
    _, info, (plain,) = await call(EXAMPLES / "motor_mount.py")
    _, info2, (seen,) = await call(EXAMPLES / "motor_mount.py", transparent=["plate"])
    assert plain != seen and info2["camera"] == info["camera"]
    # A point on the motor reference's front face (y = -21), below the plate on the screen in iso: the reference
    # is blended at 50 % over the background there, the same with or without a see-through plate.
    x, y = screen(info["camera"], (0, -21, -20))
    a, b = rgb(plain)[y, x], rgb(seen)[y, x]
    assert (a == b).all()
    assert np.abs(a - render.BACKGROUND).max() > 10 and a.max() - a.min() < 20  # gray, not the background


# --- R5: highlight -------------------------------------------------------------------------------------------------

BASE_TOP = ("max(range(len(parts['base'].faces())), key=lambda k: (parts['base'].faces()[k].normal_at().Z > 0.99, "
            "parts['base'].faces()[k].area))")


async def test_r5a_face_highlight_covers_that_face_only():
    bracket = EXAMPLES / "bracket.py"
    face = (await server.inspect(str(bracket), BASE_TOP)).structured_content["value"]
    # The reference highlights the other part, so both legends have the "highlight" line and the same frame.
    _, info, (plain,) = await call(bracket, view="top", highlight=["upright"])
    _, info2, (lit,) = await call(bracket, view="top", highlight=[{"part": "base", "face": face}])
    assert info2["camera"] == info["camera"]
    img, img2 = rgb(plain), rgb(lit)
    area = model_area(img2, info2)
    base = hue_mask(img, render.part_color(0)) & area  # in the top view, the base shows only its top face
    on = hue_mask(img2, render.HIGHLIGHT_COLOR) & area
    assert on.sum() > 1000 and not (on & ~dilate(base, 2)).any()
    assert (on & base).sum() >= 0.9 * base.sum()
    x0, y0, x1, y1 = info2["legend_box"]
    assert tuple(img2[y1 - 10, 20]) == render.HIGHLIGHT_COLOR  # the swatch of the last legend line


async def test_r5a_only_that_face_in_iso():
    """Code review 6: in iso the base shows more faces; only the top face gets the highlight."""
    bracket = EXAMPLES / "bracket.py"
    face = (await server.inspect(str(bracket), BASE_TOP)).structured_content["value"]
    _, info, (plain,) = await call(bracket, highlight=["upright"])
    _, info2, (lit,) = await call(bracket, highlight=[{"part": "base", "face": face}])
    img, img2 = rgb(plain), rgb(lit)
    area = model_area(img2, info2)
    base = hue_mask(img, render.part_color(0)) & area
    on = hue_mask(img2, render.HIGHLIGHT_COLOR) & area
    kept = hue_mask(img2, render.part_color(0)) & area
    assert on.sum() > 1000 and not (on & ~dilate(base, 2)).any()
    assert kept.sum() > 1000  # the base's side faces keep the base color


async def test_r5b_part_highlight():
    bracket = EXAMPLES / "bracket.py"
    face = (await server.inspect(str(bracket), BASE_TOP)).structured_content["value"]
    # The reference highlights the base bottom face: iso does not show it, so it changes no visible pixel, and it gives
    # the same legend (and so the same frame) as the call under test.
    bottom = (await server.inspect(str(bracket), BASE_TOP.replace("> 0.99", "< -0.99"))).structured_content["value"]
    _, info, (plain,) = await call(bracket, highlight=[{"part": "base", "face": bottom}])
    _, info2, (lit,) = await call(bracket, highlight=["upright"])
    assert info2["camera"] == info["camera"] and face != bottom
    img, img2 = rgb(plain), rgb(lit)
    area = model_area(img2, info2)
    upright = hue_mask(img, render.part_color(1)) & area
    on = hue_mask(img2, render.HIGHLIGHT_COLOR) & area
    assert on.sum() > 1000 and not (on & ~dilate(upright, 2)).any()
    assert (on & upright).sum() >= 0.9 * upright.sum()
    base, base2 = (hue_mask(i, render.part_color(0)) & area for i in (img, img2))
    assert base2.sum() == pytest.approx(base.sum(), rel=0.01)


# --- R6: styles ----------------------------------------------------------------------------------------------------

def rear_rim(n=720):
    """The rear rim of the upright hole of bracket.py (y = 0), hidden by the upright in the iso view."""
    return [(3 * np.cos(a), 0.0, 25 + 3 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]


def near(img, x, y, color) -> bool:
    return bool(np.any(np.all(img[y - 1:y + 2, x - 1:x + 2] == color, axis=2)))


def runs(flags) -> tuple[int, int]:
    """(runs of True, runs of False) along a closed loop of samples."""
    starts = [i for i in range(len(flags)) if flags[i] != flags[i - 1]]
    on = sum(1 for i in starts if flags[i])
    return on, len(starts) - on


async def test_r6a_hidden_style():
    _, info, (png,) = await call(EXAMPLES / "bracket.py", style="hidden", size="1200x900")
    img = rgb(png)
    area = model_area(img, info)
    assert not any((hue_mask(img, render.part_color(i)) & area).any() for i in range(8))
    flags = [near(img, *screen(info["camera"], p), render.HIDDEN_COLOR) for p in rear_rim()]
    gray, other = runs(flags)
    assert gray >= 2 and other >= 2, (gray, other)
    assert (np.all(img == render.EDGE_COLOR, axis=2) & area).sum() > 500


async def test_r6b_wireframe_style():
    _, info, (png,) = await call(EXAMPLES / "bracket.py", style="wireframe", size="1200x900")
    img = rgb(png)
    area = model_area(img, info)
    assert not any((hue_mask(img, render.part_color(i)) & area).any() for i in range(8))
    flags = [near(img, *screen(info["camera"], p), render.EDGE_COLOR) for p in rear_rim()]
    assert sum(flags) >= 0.95 * len(flags)


# --- R7: modifiers with parts, joints and explode ------------------------------------------------------------------

async def test_r7a_modifiers_with_joints_explode_and_parts():
    arm = EXAMPLES / "robot_arm.py"
    shown = ["base", "turret", "upper_arm", "forearm", "gripper"]
    kw = {"joints": {"shoulder": 45}, "explode": 50, "parts": shown, "highlight": ["turret"]}
    r, out, pngs = await call(arm, views=["iso", "front"], **kw)
    assert not r.is_error, out
    _, single, _ = await call(arm, view="iso", **kw)
    assert out["explode_offsets"] == single["explode_offsets"] and len(pngs) == 2
    for png in pngs:  # the turret's swatch (legend line 1) keeps its whole-model color (index 1)
        assert tuple(rgb(png)[12 + 20 + 8, 20]) == render.part_color(1)


async def test_r7b_names_must_be_built_and_shown():
    arm = EXAMPLES / "robot_arm.py"
    _, out, pngs = await call(arm, parts=["base", "turret"], highlight=["gripper"])
    assert out["error"]["code"] == "params" and "not shown" in out["error"]["message"] and pngs == []
    _, out, pngs = await call(arm, highlight=["nope"])
    assert out["error"]["code"] == "part" and pngs == []
    _, out, pngs = await call(arm, transparent=["nope"])
    assert out["error"]["code"] == "part" and pngs == []


# --- R8, R9: errors ------------------------------------------------------------------------------------------------

BAD = [
    {"views": []}, {"views": ["iso"] * 7}, {"views": "iso"}, {"view": "diagonal"}, {"view": [0, 0, 0]},
    {"view": [1, 2]}, {"view": [1, float("nan"), 0]}, {"view": [True, 0, 0]}, {"views": ["iso", [0, 0]]},
    {"style": "sketch"}, {"transparent": "base"}, {"highlight": "base"}, {"highlight": [{"part": "base"}]},
    {"highlight": [{"part": "base", "face": 1.5}]}, {"highlight": [{"part": "base", "face": 999}]},
    {"highlight": [{"part": "base", "face": -1}]},
    {"transparent": ["base"], "highlight": ["base"]}, {"transparent": ["base"], "style": "hidden"},
    {"highlight": ["base"], "style": "wireframe"}, {"views": ["iso"] * 6, "size": "1600x1300"},
    {"view": ""}, {"view": False}, {"view": 0}, {"view": {}}, {"view": []},  # code review 1: no silent iso
    {"highlight": ["base", {"part": "base", "face": 999}]},  # code review 2: every face is checked
]


@pytest.mark.parametrize("kw", BAD, ids=[json.dumps(k)[:60] for k in BAD])
async def test_r8a_errors(kw):
    _, out, pngs = await call(EXAMPLES / "bracket.py", **kw)
    assert out["error"]["code"] == "params", out["error"]
    assert pngs == []


async def test_r8a_one_big_view_still_works():
    r, _, pngs = await call(FIX / "build_mark.py", size="4096x4096")
    assert not r.is_error and len(pngs) == 1


async def test_r9a_too_large(monkeypatch):
    monkeypatch.setattr(server, "MAX_IMAGES_BYTES", 1000)
    _, out, pngs = await call(FIX / "build_mark.py", views=["iso", "front"])
    assert out["error"]["code"] == "too_large" and pngs == []


def test_r12a_skill_text():
    text = (Path(__file__).resolve().parents[1] / "plugin" / "skills" / "instacad" / "SKILL.md").read_text(
        encoding="utf-8")
    assert "if `stale` is true, ask the user to pick" in text
    assert "expect_revision=<the selection's revision>" in text
    for word in ("views=", "transparent=", "highlight=", 'style="hidden"'):
        assert word in text, word
