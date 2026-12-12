"""T5: renderer. Pixel checks on the numpy rasterizer in-process (it has no OCP), plus render_image end to end."""

import base64
import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conftest import FIX
from instacad import render, server

ROOT = Path(__file__).parent.parent
BG = np.array(render.BACKGROUND)


def box_mesh(lo, hi) -> dict:
    """An axis-aligned box with outward triangles and its 12 edges, in the worker's mesh format."""
    lo, hi = np.array(lo, float), np.array(hi, float)
    c = np.array([[(hi if (i >> k) & 1 else lo)[k] for k in range(3)] for i in range(8)], np.float32)
    quads = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]  # -x +x -y +y -z +z
    tris = np.array([t for a, b, cc, d in quads for t in ((a, b, cc), (a, cc, d))], np.uint32)
    edges = [c[[i, j]] for i in range(8) for j in range(8) if i < j and bin(i ^ j).count("1") == 1]
    return {"vertices": c, "triangles": tris, "face_index": np.repeat(np.arange(6), 2).astype(np.uint32),
            "edges": edges, "tolerance": 0.01, "angular_tolerance": 0.2}


L_PARTS = [("bar", 0, box_mesh((0, 0, 0), (60, 10, 10))), ("post", 1, box_mesh((50, 0, 10), (60, 10, 50)))]


def draw(meshes, view, size=(800, 600)):
    png, info = render.render(meshes, view, size)
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int), info


def pixel(info, p):
    cam = info["camera"]
    d = np.array(p, float) - cam["center_mm"]
    s = cam["px_per_mm"]
    return int(cam["center_px"][0] + d @ cam["right"] * s), int(cam["center_px"][1] - d @ cam["up"] * s)


def classify(c):
    if np.abs(c - BG).max() <= 2:
        return "background"
    for name, idx in (("bar", 0), ("post", 1)):
        base = np.array(render.part_color(idx), float)
        if c @ base / (np.linalg.norm(c) * np.linalg.norm(base) + 1e-9) > 0.995:
            return name
    return "other"


def color_of(img, info, p):
    """'bar', 'post', 'background' or 'other' for the pixel at world point p."""
    x, y = pixel(info, p)
    return classify(img[y, x])


# Points on visible faces, away from edges. Each view: {world point: expected}.
CASES = {
    "front": {(55, 0, 30): "post", (25, 0, 5): "bar", (25, 0, 30): "background", (55, 0, 53): "background"},
    "back": {(55, 10, 30): "post", (25, 10, 5): "bar", (25, 10, 30): "background", (55, 10, 53): "background"},
    "left": {(0, 5, 5): "bar", (50, 5, 30): "post", (50, 5, 53): "background"},
    "right": {(60, 5, 5): "bar", (60, 5, 30): "post", (60, 5, 53): "background"},
    "top": {(55, 5, 50): "post", (25, 5, 10): "bar", (25, 15, 10): "background"},
    "bottom": {(25, 5, 0): "bar", (55, 5, 0): "bar", (25, 15, 0): "background"},
    "iso": {(55, 5, 50): "post", (25, 5, 10): "bar", (55, 0, 30): "post", (25, 0, 30): "background"},
}


@pytest.mark.parametrize("view", list(CASES))
def test_l_shape_all_views(view):
    img, info = draw(L_PARTS, view)
    got = {p: color_of(img, info, p) for p in CASES[view]}
    assert got == CASES[view]
    # The post's side: +X is on the screen right in front/top/bottom/iso and on the left in back.
    post_x, bar_x = pixel(info, (55, 5, 30))[0], pixel(info, (25, 5, 5))[0]
    if view in ("front", "top", "bottom", "iso"):
        assert post_x > bar_x
    if view == "back":
        assert post_x < bar_x
    # The post's height: its top (z = 50) is the top of the drawing in the side views.
    if view in ("front", "back", "left", "right"):
        drawn = np.abs(img - BG).max(axis=2) > 2
        drawn[: info["legend_box"][3] + 3] = False
        assert abs(np.nonzero(drawn)[0].min() - pixel(info, (55, 5, 50))[1]) <= 2


def test_hidden_edges_are_not_drawn():
    img, info = draw(L_PARTS, "iso")
    # The post's back-bottom edge (y = 10, z = 10) is hidden behind its +X face in the iso view.
    x, y = pixel(info, (55, 10, 10))
    assert classify(img[y, x]) == "post"


def test_two_parts_scale_bar_and_legend():
    img, info = draw(L_PARTS, "iso", (1024, 768))
    x0, y0, x1, y1 = info["legend_box"]
    outside = img.copy()
    outside[y0:y1 + 1, x0:x1 + 1] = BG
    names = [classify(c) for c in outside.reshape(-1, 3)[::7]]
    assert names.count("bar") > 100 and names.count("post") > 100

    bar = info["scale_bar"]
    row = img[bar["y"]]
    dark = np.nonzero(np.abs(row - np.array(render.EDGE_COLOR)).max(axis=1) <= 10)[0]
    run = dark[dark >= bar["x"]]
    run = run[: np.argmax(np.diff(np.append(run, 10**9)) > 1) + 1]  # the first contiguous run
    assert run[0] == bar["x"]
    assert len(run) == pytest.approx(bar["mm"] * info["camera"]["px_per_mm"], rel=0.02)


TEXT = np.array((20, 20, 20))  # render.py draws the legend names and the scale label in this colour


def text_pixels(img, box) -> int:
    """Pixels of the text colour (within 8: not EDGE_COLOR (35, 35, 40), which is 20 away)."""
    x0, y0, x1, y1 = box
    return int((np.abs(img[y0:y1 + 1, x0:x1 + 1] - TEXT).max(axis=2) <= 8).sum())


def label_boxes(info) -> list:
    """Each legend name (one row per part, 20 px apart from y = 12) and the scale bar label, as render.render draws
    them."""
    lx1 = info["legend_box"][2]
    rows = [[32, 12 + i * 20, lx1 - 2, 12 + i * 20 + 15] for i in range(len(info["parts"]))]
    bar = info["scale_bar"]
    return rows + [[bar["x"] + bar["px"] + 8, bar["y"] - 9, bar["x"] + bar["px"] + 80, bar["y"] + 9]]


def test_033_r3b_legend_and_scale_text_are_drawn():
    """033 R3.b: the text is there on every system (a font problem shows here, not only in a byte hash), and the
    check fails on an image whose text is blanked."""
    img, info = draw(L_PARTS, "iso")
    boxes = label_boxes(info)
    assert all(text_pixels(img, b) >= 20 for b in boxes), [text_pixels(img, b) for b in boxes]
    assert len(boxes) == 3  # two legend rows and the scale label, each checked alone
    for x0, y0, x1, y1 in boxes:
        blank = img.copy()
        blank[y0:y1 + 1, x0:x1 + 1] = (255, 255, 255)
        assert text_pixels(blank, [x0, y0, x1, y1]) == 0


@pytest.mark.anyio
async def test_render_image_end_to_end(runner):
    r = await server.render_image(str(FIX / "l_shape.py"), view="front", size="640x480")
    assert not r.is_error, r.structured_content
    (image,) = [c for c in r.content if c.type == "image"]
    img = np.asarray(Image.open(io.BytesIO(base64.b64decode(image.data))).convert("RGB")).astype(int)
    info = r.structured_content
    assert img.shape == (480, 640, 3) and info["parts"] == ["bar", "post"]
    assert {p: color_of(img, info, p) for p in CASES["front"]} == CASES["front"]


@pytest.mark.anyio
async def test_mesh_data_for_the_viewer(runner):
    expr = ("(lambda m: [m['vertices'].dtype.name, m['triangles'].dtype.name, m['face_index'].dtype.name, "
            "len(m['face_index']) == len(m['triangles']), int(m['face_index'].max()) + 1, len(m['edges']), "
            "m['tolerance'] > 0])(__import__('instacad.worker', fromlist=['w']).mesh_part(parts['bar']))")
    out = (await server.inspect(str(FIX / "l_shape.py"), expr)).structured_content
    assert out["value"] == ["float32", "uint32", "uint32", True, 6, 12, True]


def test_too_small_for_the_drawing_is_a_render_error():
    with pytest.raises(render.RenderError, match="64x64"):
        render.render(L_PARTS[:1], "iso", (64, 64))
    many = [(f"p{i}", i, L_PARTS[0][2]) for i in range(30)]
    try:
        png, _ = render.render(many, "iso", (800, 600))
        assert png.startswith(b"\x89PNG")
    except render.RenderError as e:
        assert "parts" in str(e)


@pytest.mark.anyio
async def test_render_image_too_small_gives_params(runner):
    r = await server.render_image(str(FIX / "l_shape.py"), size="64x64")
    assert r.is_error and r.structured_content["error"]["code"] == "params"


# 030 R4: 16 distinct part colours; the first 8 keep their values; new colours far from everything (Go/no-go).
FIRST_8 = [(76, 120, 168), (245, 133, 24), (84, 162, 75), (228, 87, 86),
           (114, 183, 178), (178, 121, 162), (238, 202, 59), (157, 117, 93)]
# Viewer overlays (instacad/viewer/scene.js): pick, pick alt, pick line, reference gray, overlap; render highlight
# and reference gray (instacad/render.py).
OVERLAYS = [(0xF0, 0x8C, 0x3A), (0x7C, 0x3A, 0xED), (0xC2, 0x41, 0x0C), (0xC4, 0xC9, 0xD1), (0xFF, 0x00, 0xFF),
            render.HIGHLIGHT_COLOR, render.REFERENCE_COLOR]
DE_FLOOR = 20.0


def _lab(c):
    """sRGB (0-255) to CIE Lab, D65."""
    def lin(u):
        u /= 255
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in c)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = [t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def _de(a, b):
    return float(np.linalg.norm(np.subtract(_lab(a), _lab(b))))


def test_030_r4b_first_eight_colours_unchanged():
    assert [render.part_color(i) for i in range(8)] == FIRST_8


def test_030_r4a_sixteen_distinct_colours_far_apart():
    colors = [render.part_color(i) for i in range(16)]
    assert len(set(colors)) == 16
    worst = min(_de(colors[i], o) for i in range(8, 16)
                for o in [c for j, c in enumerate(colors) if j != i] + OVERLAYS)
    assert worst >= DE_FLOOR, worst


def test_030_r4a_viewer_and_legend_use_sixteen_colours():
    from instacad.viewer_server import _part_payload

    mesh = {**box_mesh((0, 0, 0), (1, 1, 1)), "face_hints": [], "edge_hints": []}
    viewer = {_part_payload(i, {"name": f"p{i}"}, mesh)["color"] for i in range(16)}
    assert len(viewer) == 16
    meshes = [(f"p{i}", i, box_mesh((i * 12, 0, 0), (i * 12 + 10, 10, 10))) for i in range(16)]
    img, info = draw(meshes, "front", (1200, 900))
    x0, y0, x1, y1 = info["legend_box"]
    legend = {tuple(c) for c in img[y0:y1 + 1, x0:x1 + 1].reshape(-1, 3)}
    assert all(render.part_color(i) in legend for i in range(16))
