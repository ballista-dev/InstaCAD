"""Spec 003 T2: R9.a, the history tools through one real stdio MCP session (R6.a and R7.a results)."""

import http.client
import json
import os
import shutil
import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

from conftest import FIX
from instacad.runner import revision_of

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent


def _get(port, token, path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers={"Host": f"127.0.0.1:{port}", "X-InstaCAD-Token": token})
    body = json.loads(c.getresponse().read())
    c.close()
    return body


def set_width(p: Path, w: str) -> bytes:
    text = p.read_text(encoding="utf-8")
    p.write_text(text.replace(text[text.index('"width": '):text.index(", \"depth\"")], f'"width": {w}'),
                 encoding="utf-8")
    return p.read_bytes()


async def test_r9a_history_tools_in_a_real_session(tmp_path):
    model = tmp_path / "box.py"
    shutil.copy(FIX / "box.py", model)
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                   env={**os.environ, "INSTACAD_VIEWER_PORTS": "47840-47843"})
    async with Client(params) as c:

        async def call(tool, **args):
            r = await c.call_tool(tool, args)
            return r.structured_content

        a = model.read_bytes()
        assert "parts" in await call("run_model", path=str(model))
        b = set_width(model, "41.0")
        assert "parts" in await call("run_model", path=str(model), note="Wider")
        set_width(model, "42.0")
        await call("run_model", path=str(model))
        t = await call("history", path=str(model))
        ia, ib, ic = (n["id"] for n in t["nodes"])
        assert t["head"] == ic and [n["label"] for n in t["nodes"]] == [
            "Opened box.py", "Wider", "width 41.0 → 42.0"]
        assert {n["author"] for n in t["nodes"]} == {"agent"}

        # R6.a: undo twice -> A; redo -> B.
        assert (await call("undo", path=str(model)))["head"] == ib
        out = await call("undo", path=str(model))
        assert out["head"] == ia and model.read_bytes() == a and "parts" in out and "revision" in out
        assert (await call("redo", path=str(model)))["head"] == ib and model.read_bytes() == b
        assert (await call("undo", path=str(model)))["head"] == ia
        assert (await call("undo", path=str(model)))["error"]["code"] == "history"  # at the root

        # R7.a: from B, an edit D starts a new branch; restore(C) brings C back.
        await call("redo", path=str(model))
        d = set_width(model, "45.0")
        await call("run_model", path=str(model))
        t = await call("history", path=str(model))
        id_ = t["head"]
        assert sorted(n["id"] for n in t["nodes"] if n["parent"] == ib) == sorted([ic, id_])
        out = await call("restore", path=str(model), id=ic)
        assert out["head"] == ic and b'"width": 42.0' in model.read_bytes()
        await call("restore", path=str(model), id=id_)
        assert model.read_bytes() == d

        # R6.a: a step with a syntax error: the restore fails with `syntax`, head and file move, the scene stays.
        info = await call("open_viewer")
        token, port = info["url"].split("?t=")[1], info["port"]
        model.write_bytes(b"PARAMS = {\n")
        assert (await call("run_model", path=str(model)))["error"]["code"] == "syntax"
        ibad = (await call("history", path=str(model)))["head"]
        shown_a = await call("restore", path=str(model), id=ia)
        out = await call("restore", path=str(model), id=ibad)
        assert out["error"]["code"] == "syntax" and out["head"] == ibad and model.read_bytes() == b"PARAMS = {\n"
        assert out["revision"] == revision_of(b"PARAMS = {\n", {})  # review 003 #4: the revision it moved to
        m = await anyio.to_thread.run_sync(_get, port, token, "/api/model")
        assert m["scene"]["revision"] == shown_a["revision"] and m["generation"] == shown_a["generation"]
        assert m["last_error"]["code"] == "syntax"
        tree = await anyio.to_thread.run_sync(_get, port, token, "/api/history")
        assert tree["head"] == ibad and len(tree["nodes"]) == 5

        # Review 003 #5: `history` alone records an edit on disk, like every model tool.
        model.write_bytes(a)
        t = await call("history", path=str(model))
        assert len(t["nodes"]) == 6 and t["nodes"][-1]["parent"] == ibad and t["head"] == t["nodes"][-1]["id"]
        assert len((await call("history", path=str(model)))["nodes"]) == 6

        # A bad note is refused by the tool schema.
        r = await c.call_tool("run_model", {"path": str(model), "note": "x" * 81})
        assert r.is_error
