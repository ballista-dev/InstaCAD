"""R3.c numbers: raster speed on a 200k-triangle fixture, and a cold render_image call on bracket.py.

Run: uv run python scripts/bench_render.py
"""

import statistics
import sys
import time
from pathlib import Path

import anyio
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from instacad import render  # noqa: E402
from instacad.runner import Runner  # noqa: E402


def sphere_mesh(n_tri: int) -> dict:
    """A UV sphere (r = 50 mm) with about n_tri triangles, plus 24 meridian/parallel edge polylines."""
    rings = int(np.ceil(np.sqrt(n_tri / 4)))
    segs = 2 * rings
    th = np.linspace(0, np.pi, rings + 1)
    ph = np.linspace(0, 2 * np.pi, segs + 1)
    T, P = np.meshgrid(th, ph, indexing="ij")
    v = 50 * np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(rings), np.arange(segs), indexing="ij")
    a = (i * (segs + 1) + j).ravel()
    b, c, d = a + segs + 1, a + 1, a + segs + 2
    tris = np.concatenate([np.stack([a, b, c], 1), np.stack([c, b, d], 1)]).astype(np.uint32)
    edges = [v.reshape(rings + 1, segs + 1, 3)[:, k].astype(np.float32) for k in range(0, segs, segs // 12)]
    edges += [v.reshape(rings + 1, segs + 1, 3)[k].astype(np.float32) for k in range(1, rings, rings // 12)]
    return {"vertices": v.astype(np.float32), "triangles": tris, "face_index": np.zeros(len(tris), np.uint32),
            "edges": edges, "tolerance": 0.01, "angular_tolerance": 0.2}


def main() -> None:
    mesh = sphere_mesh(200_000)
    print(f"fixture: {len(mesh['triangles'])} triangles, {len(mesh['edges'])} edge polylines")
    render.render([("sphere", 0, mesh)], "iso", (1024, 768))  # warm-up
    times = []
    for _ in range(5):
        t = time.perf_counter()
        render.render([("sphere", 0, mesh)], "iso", (1024, 768))
        times.append(time.perf_counter() - t)
    med = statistics.median(times)
    print(f"raster 200k tri 1024x768 with edges: median {med:.3f} s of {[round(x, 3) for x in times]}"
          f" -> {'PASS' if med <= 1.0 else 'FAIL'} (limit 1.0 s)")

    async def cold() -> float:
        r = Runner()
        try:
            t = time.perf_counter()
            out = await r.run(ROOT / "examples" / "bracket.py", op="render", args={"view": "iso"})
            assert "error" not in out, out
            return time.perf_counter() - t
        finally:
            r.close()

    c = anyio.run(cold)
    print(f"cold render_image on bracket.py (new worker incl. spawn + import): {c:.2f} s"
          f" -> {'PASS' if c <= 5.0 else 'FAIL'} (limit 5.0 s)")


if __name__ == "__main__":
    main()
