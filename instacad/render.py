"""Numpy rasterizer: orthographic camera, flat shading, z-buffer, depth-tested edges, legend, scale bar.

Works on the per-part meshes from worker.mesh_part (no OCP here), so the viewer can reuse the same data.
"""

import io
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BACKGROUND = (246, 246, 244)
EDGE_COLOR = (35, 35, 40)
PALETTE = [(76, 120, 168), (245, 133, 24), (84, 162, 75), (228, 87, 86),
           (114, 183, 178), (178, 121, 162), (238, 202, 59), (157, 117, 93),
           # 030 R4: 8 more, each at least CIE76 dE 26.8 from every colour above and from the pick, highlight,
           # reference and overlap colours (test_render.py, floor 20).
           (100, 70, 160), (219, 219, 141), (130, 30, 40), (160, 200, 60),
           (30, 100, 50), (0, 110, 110), (120, 50, 90), (255, 152, 150)]
# forward (camera looks along it) and nominal up. Screen right = forward x up.
VIEWS = {
    "front": ((0, 1, 0), (0, 0, 1)),
    "back": ((0, -1, 0), (0, 0, 1)),
    "left": ((1, 0, 0), (0, 0, 1)),
    "right": ((-1, 0, 0), (0, 0, 1)),
    "top": ((0, 0, -1), (0, 1, 0)),
    "bottom": ((0, 0, 1), (0, -1, 0)),
    "iso": ((-1, 1, -1), (0, 0, 1)),
}
CHUNK = 4_000_000  # candidate pixels per batch, bounds memory
SCALE_BAND = 44  # px at the bottom kept free for the scale bar
MIN_DRAW = 32  # px; a smaller drawing area is a size error


class RenderError(ValueError):
    """The image is too small for the legend, the scale bar and the model."""


def part_color(index: int) -> tuple[int, int, int]:
    return PALETTE[index % len(PALETTE)]


POLE_DEG = 5.0  # 019 R1: a direction this close to Â±Z takes Â±Y as its nominal up, like top and bottom


def _basis(view):
    """view: a VIEWS name, or a direction [x, y, z] from the model toward the eye (019 R1)."""
    if isinstance(view, str):
        f, up = (np.array(v, dtype=np.float64) for v in VIEWS[view])
    else:
        d = np.array(view, dtype=np.float64)
        d /= np.abs(d).max()  # first, so the norm cannot overflow or underflow (1e308 or 1e-300)
        f = -d / np.linalg.norm(d) + 0.0  # + 0.0: no -0.0
        eye_z = -f[2]
        if abs(eye_z) >= math.cos(math.radians(POLE_DEG)):
            up = np.array([0.0, 1.0 if eye_z > 0 else -1.0, 0.0])
        else:
            up = np.array([0.0, 0.0, 1.0])
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    return r, np.cross(r, f), f


def _nice(x: float) -> float:
    k = 10 ** math.floor(math.log10(x))
    for m in (5, 2, 1):
        if m * k <= x:
            return m * k
    return k


def _raster(W, H, sx, sy, z, colors, zbuf, rgb):
    """Fill zbuf and rgb (both flat, H*W) with triangles given in screen coords (M,3)."""
    xmin = np.clip(np.floor(sx.min(1)), 0, W - 1).astype(np.int64)
    xmax = np.clip(np.ceil(sx.max(1)), 0, W - 1).astype(np.int64)
    ymin = np.clip(np.floor(sy.min(1)), 0, H - 1).astype(np.int64)
    ymax = np.clip(np.ceil(sy.max(1)), 0, H - 1).astype(np.int64)
    w = xmax - xmin + 1
    count = w * (ymax - ymin + 1)

    # Edge functions as planes in pixel space: lambda_i = a_i*x + b_i*y + c_i, and the same for depth.
    x0, x1, x2 = sx.T
    y0, y1, y2 = sy.T
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    ok = np.abs(area) > 1e-12
    area = np.where(ok, area, 1.0)
    a1, b1 = (y2 - y0) / area, -(x2 - x0) / area
    a2, b2 = -(y1 - y0) / area, (x1 - x0) / area
    c1, c2 = -(a1 * x0 + b1 * y0), -(a2 * x0 + b2 * y0)
    za = a1 * (z[:, 1] - z[:, 0]) + a2 * (z[:, 2] - z[:, 0])
    zb = b1 * (z[:, 1] - z[:, 0]) + b2 * (z[:, 2] - z[:, 0])
    zc = z[:, 0] + c1 * (z[:, 1] - z[:, 0]) + c2 * (z[:, 2] - z[:, 0])

    ids = np.nonzero(ok)[0]
    ends = np.cumsum(count[ids])
    start = 0
    while start < len(ids):
        stop = int(np.searchsorted(ends, (ends[start - 1] if start else 0) + CHUNK, side="right"))
        stop = max(stop, start + 1)
        t = ids[start:stop]
        n = count[t]
        tri = np.repeat(t, n)
        k = np.arange(tri.size) - np.repeat(np.cumsum(n) - n, n)
        px = xmin[tri] + k % w[tri]
        py = ymin[tri] + k // w[tri]
        cx, cy = px + 0.5, py + 0.5
        l1 = a1[tri] * cx + b1[tri] * cy + c1[tri]
        l2 = a2[tri] * cx + b2[tri] * cy + c2[tri]
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
        tri, pix = tri[inside], (py * W + px)[inside]
        depth = za[tri] * cx[inside] + zb[tri] * cy[inside] + zc[tri]
        np.minimum.at(zbuf, pix, depth)
        win = depth <= zbuf[pix]  # zbuf holds the minimum over all batches so far
        rgb[pix[win]] = colors[tri[win]]
        start = stop


def _edges(W, H, segs, zbuf, rgb, bias, start=None):
    """Draw 3D segments (S,2,3 in screen x, y, depth) where they are not hidden. With `start` (the distance in px of
    each segment's start along its polyline), hidden samples are also drawn, dashed, in HIDDEN_COLOR (019 R6)."""
    if len(segs) == 0:
        return
    p0, p1 = segs[:, 0], segs[:, 1]
    length = np.hypot(p1[:, 0] - p0[:, 0], p1[:, 1] - p0[:, 1])
    n = np.ceil(length).astype(np.int64) + 1
    seg = np.repeat(np.arange(len(segs)), n)
    k = np.arange(seg.size) - np.repeat(np.cumsum(n) - n, n)
    t = (k / np.maximum(n[seg] - 1, 1))[:, None]
    p = p0[seg] + (p1[seg] - p0[seg]) * t
    px, py = np.floor(p[:, 0]).astype(np.int64), np.floor(p[:, 1]).astype(np.int64)
    keep = (px >= 0) & (px < W) & (py >= 0) & (py < H)
    pix = py[keep] * W + px[keep]
    visible = p[keep, 2] <= zbuf[pix] + bias
    if start is not None:
        dist = (start[seg] + t[:, 0] * length[seg])[keep]
        dash = (dist // DASH_PX) % 2 == 0
        rgb[pix[~visible & dash]] = HIDDEN_COLOR  # hidden first, so a visible edge wins where they cross
    rgb[pix[visible]] = EDGE_COLOR


def _polyline_starts(polys):
    """Per segment: its start distance in px along its polyline, so a dash runs on across segments (019 R6)."""
    out = []
    for p in polys:
        step = np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1]))
        out.append(np.concatenate([[0.0], np.cumsum(step)[:-1]]))
    return np.concatenate(out) if out else np.zeros(0)


REFERENCE_COLOR = (205, 208, 214)  # light gray, drawn at REFERENCE_ALPHA over the parts (006 R5)
REFERENCE_ALPHA = 0.5
TRANSPARENT_ALPHA = 0.35  # 019 R4
HIGHLIGHT_COLOR = (255, 0, 255)  # #FF00FF, 019 R5: far from every PALETTE color (an orange was too near index 1)
HIDDEN_FACE = (250, 250, 250)  # 019 R6: a hidden-line drawing has white faces, shaded
HIDDEN_COLOR = (150, 150, 155)
DASH_PX = 4
STYLES = ("shaded", "hidden", "wireframe")


def _blend(rgb, W, H, meshes, light, to_screen, zbuf, alpha, shade_of):
    """Nearest surface of `meshes` ((tri, color) pairs) per pixel in its own buffer, blended at `alpha` where it is
    nearer than zbuf."""
    oz = np.full(W * H, np.inf)
    orgb = np.empty((W * H, 3), dtype=np.uint8)
    for tri, color in meshes:
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        colors = np.clip(np.outer(shade_of(normal @ light), color), 0, 255).astype(np.uint8)
        sc = to_screen(tri)
        _raster(W, H, sc[..., 0], sc[..., 1], sc[..., 2], colors, oz, orgb)
    front = oz < zbuf
    rgb[front] = (rgb[front] * (1 - alpha) + orgb[front] * alpha).astype(np.uint8)


def render(meshes, view="iso", size=(800, 600), references=(), transparent=(), highlight=None, style="shaded"):
    """meshes: list of (name, color index, mesh dict). references: mesh dicts (vertices, triangles) drawn after the
    parts in light gray at 50 %, depth-tested, not in the legend. Returns (png bytes, info dict).
    019: view may be a direction; transparent: part names drawn at 35 %; highlight: {part: None (whole part) or a
    set of face indices}; style: shaded, hidden or wireframe."""
    W, H = size
    r, u, f = _basis(view)
    highlight = highlight or {}
    font = ImageFont.load_default(size=14)
    line_h = 20
    lines = [(f"{n} (see-through)" if n in transparent else n, part_color(ci)) for n, ci, _ in meshes]
    if highlight:
        lines.append(("highlight", HIGHLIGHT_COLOR))
    legend_h = 10 + line_h * len(lines)

    pts = np.concatenate([m["vertices"] for _, _, m in meshes] + [m["vertices"] for m in references]).astype(np.float64)
    proj = np.stack([pts @ r, pts @ u], axis=1)
    lo, hi = proj.min(0), proj.max(0)
    span = np.maximum(hi - lo, 1e-9)
    top, bottom, side = legend_h + 10, SCALE_BAND + 6, max(12, W // 25)
    avail_w, avail_h = W - 2 * side, H - top - bottom
    if avail_w < MIN_DRAW or avail_h < MIN_DRAW:
        raise RenderError(f"size {W}x{H} leaves {avail_w}x{avail_h} px for the model after the legend "
                          f"({len(meshes)} parts) and the scale bar; use a larger size or fewer parts")
    s = min(avail_w / span[0], avail_h / span[1])
    mid = (lo + hi) / 2
    ox, oy = side + avail_w / 2, top + avail_h / 2

    def to_screen(v):
        return np.stack([ox + (v @ r - mid[0]) * s, oy - (v @ u - mid[1]) * s, v @ f], axis=-1)

    light = -f + 0.6 * u - 0.4 * r
    light /= np.linalg.norm(light)
    zbuf = np.full(W * H, np.inf)
    rgb = np.empty((W * H, 3), dtype=np.uint8)
    rgb[:] = BACKGROUND
    segs, polys, see_through = [], [], []
    for name, ci, m in meshes:
        v = m["vertices"].astype(np.float64)
        tri = v[m["triangles"].astype(np.int64)]  # (M,3,3)
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        facing = normal @ f < 0  # back faces of a closed solid are always hidden
        if name in transparent:  # 019 R4: drawn after the opaque parts, no edges
            see_through.append((tri[facing], part_color(ci)))
            continue
        tri, normal = tri[facing], normal[facing]
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        shade = 0.38 + 0.62 * np.clip(normal @ light, 0, 1)
        if style != "wireframe":
            colors = np.clip(np.outer(shade, HIDDEN_FACE if style == "hidden" else part_color(ci)), 0, 255)
            if name in highlight:
                faces = highlight[name]
                lit = np.ones(len(tri), bool) if faces is None else np.isin(m["face_index"][facing], list(faces))
                colors[lit] = np.clip(np.outer(shade[lit], HIGHLIGHT_COLOR), 0, 255)
            sc = to_screen(tri)
            _raster(W, H, sc[..., 0], sc[..., 1], sc[..., 2], colors.astype(np.uint8), zbuf, rgb)
        for poly in m["edges"]:
            if len(poly) > 1:
                p = to_screen(poly.astype(np.float64))
                segs.append(np.stack([p[:-1], p[1:]], axis=1))
                polys.append(p)
    if segs:
        _edges(W, H, np.concatenate(segs), zbuf, rgb, bias=2.0 / s,
               start=_polyline_starts(polys) if style == "hidden" else None)
    if see_through:
        _blend(rgb, W, H, see_through, light, to_screen, zbuf, TRANSPARENT_ALPHA,
               lambda c: 0.38 + 0.62 * np.clip(c, 0, 1))
    if len(references):
        # The nearest reference surface per pixel in its own buffer, then one blend where it is in front of the parts.
        refs = [(m["vertices"].astype(np.float64)[m["triangles"].astype(np.int64)], REFERENCE_COLOR) for m in references]
        _blend(rgb, W, H, refs, light, to_screen, zbuf, REFERENCE_ALPHA,
               lambda c: 0.55 + 0.45 * np.abs(c))  # abs: an open mesh shows both sides

    img = Image.fromarray(rgb.reshape(H, W, 3))
    draw = ImageDraw.Draw(img)

    legend_w = 10 + 18 + max(int(draw.textlength(n, font=font)) for n, _ in lines) + 12
    draw.rectangle([6, 6, 6 + legend_w, 6 + legend_h], fill=(255, 255, 255), outline=(200, 200, 200))
    for i, (label, color) in enumerate(lines):
        y = 12 + i * line_h
        draw.rectangle([14, y + 2, 26, y + 14], fill=color)
        draw.text((32, y), label, fill=(20, 20, 20), font=font)

    bar_mm = _nice(avail_w * 0.25 / s)
    bar_px = round(bar_mm * s)
    bx, by = side, H - SCALE_BAND // 2
    draw.rectangle([bx, by - 2, bx + bar_px - 1, by + 1], fill=EDGE_COLOR)
    label = f"{bar_mm:g} mm"
    draw.text((bx + bar_px + 8, by - 9), label, fill=(20, 20, 20), font=font)

    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=3)
    info = {
        "view": view,
        "size": [W, H],
        "parts": [n for n, _, _ in meshes],
        "mm_per_px": float(1 / s),
        "scale_bar": {"mm": float(bar_mm), "px": bar_px, "x": bx, "y": by},
        "legend_box": [6, 6, 6 + legend_w, 6 + legend_h],
        # pixel = center_px + ((p - center_mm) . (right, -up)) * px_per_mm, for any world point p
        "camera": {"right": r.tolist(), "up": u.tolist(), "forward": f.tolist(), "px_per_mm": float(s),
                   "center_mm": (mid[0] * r + mid[1] * u).tolist(), "center_px": [float(ox), float(oy)]},
    }
    return buf.getvalue(), info
