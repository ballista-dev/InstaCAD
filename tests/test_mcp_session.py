"""T7: R8.a through a real stdio MCP client session, and the project .mcp.json starts the server."""

import json
import os
import shutil
import sys
import time
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
from conftest import EXAMPLES, FIX
CAP = 2_000_000  # small result cap for the test server, so `too_large` needs only a few MB


def server_params(**env) -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                 env={**os.environ, **env})


async def call(client, tool, **args) -> dict:
    r = await client.call_tool(tool, args)
    return r.structured_content


async def wait_for_spare():
    # Between agent calls the spare worker has time to import build123d; give it that time here too.
    await anyio.sleep(4)


async def test_r8a_failures_never_stop_the_server():
    box = str(FIX / "box.py")
    async with Client(server_params(INSTACAD_MAX_RESULT_BYTES=str(CAP))) as c:
        assert "parts" in await call(c, "run_model", path=box)

        await wait_for_spare()
        t = time.perf_counter()
        out = await call(c, "run_model", path=str(FIX / "hang.py"), timeout=2)
        assert out["error"]["code"] == "timeout"
        assert time.perf_counter() - t <= 3
        assert "parts" in await call(c, "run_model", path=box)

        for name in ("sys_exit.py", "os_exit.py"):
            assert (await call(c, "run_model", path=str(FIX / name)))["error"]["code"] == "worker_died"
            assert "parts" in await call(c, "run_model", path=box)

        flood = await call(c, "run_model", path=str(FIX / "print_flood.py"))
        assert "parts" in flood and len(flood["log"].encode()) <= 20_100
        assert "parts" in await call(c, "run_model", path=box)

        big = await call(c, "inspect", path=box, expr="list(range(1_000_000))")
        assert big["error"]["code"] == "too_large"
        assert "parts" in await call(c, "run_model", path=box)

        # The server process has not loaded OCP or build123d after all of that.
        doctor = await call(c, "doctor")
        isolation = next(x for x in doctor["checks"] if x["name"] == "server_isolation")
        assert isolation["status"] == "ok", isolation


async def test_tool_list_and_image_content():
    async with Client(server_params()) as c:
        tools = {t.name for t in (await c.list_tools()).tools}
        assert tools == {"run_model", "render_image", "measure", "inspect", "export", "doctor", "open_viewer",
                         "get_selection", "history", "undo", "redo", "restore", "set_params", "set_placement",
                         "set_joints", "list_standard_parts", "import_file", "set_reference",
                         "check_printable", "send_to_slicer", "bom", "mass_properties", "check_interference",
                         "check"}
        # 014 R7 through MCP: no coercion of true or "50" (code review 1).
        for bad in (True, "50"):
            r = await c.call_tool("render_image", {"path": str(EXAMPLES / "bracket.py"), "explode": bad})
            assert r.is_error and r.structured_content["error"]["code"] == "params", bad
        r = await c.call_tool("render_image", {"path": str(EXAMPLES / "bracket.py")})
        assert not r.is_error
        assert [x.type for x in r.content] == ["text", "image"] and r.content[1].mime_type == "image/png"
        assert r.structured_content["parts"] == ["base", "upright"]
        err = await c.call_tool("run_model", {"path": str(FIX / "syntax_error.py")})
        assert err.is_error and err.structured_content["error"]["line"] == 7
        for bad in (0, 601):
            doc = await c.call_tool("doctor", {"timeout": bad})
            assert doc.is_error and doc.structured_content["error"]["code"] == "params"


async def test_project_mcp_json_starts_the_server():
    cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["instacad"]
    # `uv run` sets UV to its own path; the owner's shell has `uv` on PATH.
    command = shutil.which(cfg["command"]) or os.environ.get("UV")
    if not command:
        pytest.skip("uv is not on PATH and UV is not set")
    params = StdioServerParameters(command=command, args=cfg["args"], cwd=str(ROOT), env={**os.environ})
    async with Client(params) as c:
        out = await call(c, "run_model", path=str(EXAMPLES / "box_lid.py"))
        assert [p["name"] for p in out["parts"]] == ["box", "lid"]
