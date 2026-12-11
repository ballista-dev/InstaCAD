"""T1 compatibility check: pinned versions, build123d round trips, one MCP stdio round trip.

Run: uv run python scripts/compat_check.py   (exits non-zero on any failure)
"""

import base64
import io
import json
import platform
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path


def serve() -> None:
    """Tiny stdio server used as the round-trip fixture (spawned by this script with --serve)."""
    from mcp.server.mcpserver import MCPServer
    from mcp.types import CallToolResult, ImageContent, TextContent
    from PIL import Image

    srv = MCPServer("compat")

    @srv.tool()
    async def probe() -> CallToolResult:
        buf = io.BytesIO()
        Image.new("RGB", (4, 3), (255, 0, 0)).save(buf, "PNG")
        return CallToolResult(
            content=[
                TextContent(type="text", text="hello"),
                ImageContent(type="image", data=base64.b64encode(buf.getvalue()).decode(), mime_type="image/png"),
            ],
            structured_content={"answer": 42},
        )

    srv.run()


def check_cad(tmp: Path) -> None:
    from build123d import Box, Mesher, Unit, export_step, export_stl, import_step

    box = Box(10, 20, 30)
    assert abs(box.volume - 6000) < 1e-6, box.volume
    verts, tris = box.tessellate(0.01, 0.1)
    print(f"tessellate: {len(verts)} vertices, {len(tris)} triangles")
    assert len(tris) == 12, len(tris)

    def check_size(name, shape, tol):
        size = shape.bounding_box().size
        assert all(abs(a - b) <= tol for a, b in zip(size, (10, 20, 30))), (name, size)

    step = tmp / "box.step"
    assert export_step(box, str(step))
    back = import_step(str(step))
    check_size("step", back, 0.05)
    assert abs(back.volume - 6000) < 6, back.volume
    print(f"step: volume {back.volume:.3f}")

    stl = tmp / "box.stl"
    assert export_stl(box, str(stl))
    solids = Mesher().read(str(stl))
    assert len(solids) == 1, solids
    check_size("stl", solids[0], 0.2)
    print(f"stl: {len(solids[0].faces())} faces read back, volume {solids[0].volume:.3f}")

    m3 = tmp / "box.3mf"
    mesher = Mesher(unit=Unit.MM)
    mesher.add_shape(box)
    mesher.write(str(m3))
    solids = Mesher().read(str(m3))
    assert len(solids) == 1, solids
    check_size("3mf", solids[0], 0.2)
    print(f"3mf: {len(solids[0].faces())} faces read back, volume {solids[0].volume:.3f}")


async def check_mcp() -> None:
    from mcp import Client, StdioServerParameters
    from PIL import Image

    # 1. The fixture tool: text + structured JSON + PNG must all reach the client.
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).resolve()), "--serve"])
    async with Client(params) as client:
        r = await client.call_tool("probe", {})
    assert not r.is_error, r
    kinds = [c.type for c in r.content]
    assert kinds == ["text", "image"], kinds
    assert r.content[0].text == "hello"
    assert r.structured_content == {"answer": 42}, r.structured_content
    img = Image.open(io.BytesIO(base64.b64decode(r.content[1].data)))
    assert img.format == "PNG" and img.size == (4, 3), (img.format, img.size)
    print(f"mcp round trip: content={kinds}, structured={json.dumps(r.structured_content)}, png={img.size}")

    # 2. The real entry point starts, answers, and exits when the client closes stdin.
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"])
    async with Client(params) as client:
        tools = await client.list_tools()
    print(f"instacad.server: started, {len(tools.tools)} tools (stub)")


def main() -> int:
    import anyio

    print(f"platform: {platform.platform()} {platform.machine()}")
    print(f"python: {sys.version.split()[0]}")
    for pkg in ("build123d", "cadquery-ocp-novtk", "lib3mf", "mcp", "numpy", "pillow"):
        print(f"{pkg}: {version(pkg)}")
    import OCP

    print(f"OCP module: {getattr(OCP, '__version__', 'n/a')}")

    def cad() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            check_cad(Path(tmp))

    failed = False
    for name, check in (("cad", cad), ("mcp", lambda: anyio.run(check_mcp))):
        try:
            check()
            print(f"[ok] {name}")
        except Exception as e:  # report every failure, then exit non-zero
            failed = True
            print(f"[FAIL] {name}: {type(e).__name__}: {e!r}")
    print("RESULT:", "FAIL" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        sys.exit(main())
