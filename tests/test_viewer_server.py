"""Spec 002 T1/T2: viewer HTTP server, access control, publishing, selection, mesh data.

In-process tests start the real uvicorn server in the test's event loop and call the tool functions directly.
Two tests use a real stdio MCP session. Ports come from INSTACAD_VIEWER_PORTS, away from a live server.
"""

import http.client
import json
import os
import socket
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import anyio.to_thread
import numpy as np
import pytest
from mcp import Client, StdioServerParameters

from instacad import server
from instacad import viewer_server as vs

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).parent.parent
from conftest import EXAMPLES, FIX
from instacad import history as hist
BRACKET = str(EXAMPLES / "bracket.py")
PORTS = "47830-47833"


@pytest.fixture(autouse=True)
def _fresh_state(runner, monkeypatch):
    monkeypatch.setattr(vs, "state", vs.ViewerState())
    monkeypatch.setenv(vs.PORTS_ENV, PORTS)


@asynccontextmanager
async def viewer_running():
    http_server = vs.ViewerServer()
    async with anyio.create_task_group() as tg:
        tg.start_soon(http_server.serve)
        while not vs.state.running:
            assert vs.state.http_error is None, vs.state.http_error
            await anyio.sleep(0.01)
        try:
            yield vs.state
        finally:
            http_server.stop()


def _request(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}", **(headers or {})}
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = r.status, r.read()
    c.close()
    return out


async def request(port, method, path, body=None, headers=None):
    return await anyio.to_thread.run_sync(_request, port, method, path, body, headers)


def auth(state):
    return {"X-InstaCAD-Token": state.token}


async def model(state) -> dict:
    status, body = await request(state.port, "GET", "/api/model", headers=auth(state))
    assert status == 200
    return json.loads(body)


async def test_r1a_health_and_next_free_port():
    first = int(PORTS.split("-")[0])
    busy = socket.socket()
    busy.bind(("127.0.0.1", first))
    busy.listen()
    try:
        async with viewer_running() as st:
            assert st.port == first + 1
            assert await request(st.port, "GET", "/health") == (200, b'{"ok":true}')
            url = (await server.open_viewer()).structured_content["url"]
            assert url.startswith(f"http://127.0.0.1:{first + 1}/?t=")
    finally:
        busy.close()


async def test_r2a_access_control():
    async with viewer_running() as st:
        p = st.port
        assert (await request(p, "GET", "/api/model"))[0] == 403
        assert (await request(p, "GET", "/api/model", headers={"X-InstaCAD-Token": "wrong"}))[0] == 403
        assert (await request(p, "GET", "/api/model", headers={**auth(st), "Host": "evil.example"}))[0] == 421
        assert (await request(p, "GET", "/health", headers={"Host": f"evil.example:{p}"}))[0] == 421
        sel = {"kind": None, "generation": 0}
        assert (await request(p, "POST", "/api/selection", sel,
                              {**auth(st), "Origin": "http://evil.example"}))[0] == 403
        assert (await request(p, "POST", "/api/selection", sel,
                              {**auth(st), "Origin": f"http://127.0.0.1:{p}"}))[0] == 200
        assert (await request(p, "POST", "/api/selection", sel,
                              {**auth(st), "Content-Type": "text/plain"}))[0] == 415
        assert (await request(p, "GET", "/api/events?t=wrong"))[0] == 403
        assert (await request(p, "GET", "/../pyproject.toml"))[0] == 404
        assert (await request(p, "GET", "/%2e%2e/pyproject.toml"))[0] == 404
        status, body = await request(p, "GET", "/")  # static files need no token
        assert status == 200 and b"InstaCAD" in body


async def test_r4a_only_successful_builds_publish():
    async with viewer_running() as st:
        a = (await server.run_model(BRACKET)).structured_content
        assert a["generation"] == 1 and "meshes" not in a
        bad = str(FIX / "syntax_error.py")
        assert (await server.run_model(bad)).is_error
        m = await model(st)
        assert m["generation"] == 1 and m["scene"]["model_path"] == str(Path(BRACKET).resolve())
        assert m["last_error"]["model_path"] == str(Path(bad).resolve()) and m["last_error"]["code"] == "syntax"
        await server.measure(str(FIX / "box.py"))
        await server.render_image(str(FIX / "box.py"))
        m = await model(st)
        assert m["generation"] == 1 and [p["name"] for p in m["scene"]["parts"]] == ["base", "upright"]
        # A good build clears the error and bumps the generation.
        assert (await server.run_model(BRACKET)).structured_content["generation"] == 2
        assert (await model(st))["last_error"] is None


async def test_selection_generation_and_stale():
    """R8.c (old generation gets 409) and R9.a (a rebuild keeps the selection as stale, with the old hints)."""
    async with viewer_running() as st:
        await server.run_model(BRACKET)
        status, body = await request(st.port, "POST", "/api/selection",
                                     {"kind": "face", "part": "upright", "index": 1, "generation": 1}, auth(st))
        assert status == 200
        sel = (await server.get_selection()).structured_content
        assert sel["kind"] == "face" and sel["hints"]["normal"] == [0.0, -1.0, 0.0] and sel["stale"] is False

        await server.run_model(BRACKET, params={"upright_height": 50})
        stale = (await server.get_selection()).structured_content
        assert stale["stale"] is True and stale["hints"] == sel["hints"] and stale["generation"] == 1

        status, _ = await request(st.port, "POST", "/api/selection",
                                  {"kind": "part", "part": "base", "generation": 1}, auth(st))
        assert status == 409
        assert (await server.get_selection()).structured_content["part"] == "upright"
        for bad in ({"kind": "face", "part": "upright", "index": 999}, {"kind": "face", "part": "nope", "index": 0},
                    {"kind": "vertex", "part": "base"}):
            assert (await request(st.port, "POST", "/api/selection", {**bad, "generation": 2}, auth(st)))[0] == 400


def _read_events(port, token, n):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", f"/api/events?t={token}", headers={"Host": f"127.0.0.1:{port}"})
    r = c.getresponse()
    events = []
    while len(events) < n:
        line = r.fp.readline().decode().strip()
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    c.close()
    return events


async def test_r5_events_carry_only_type_and_generation():
    async with viewer_running() as st:
        async with anyio.create_task_group() as tg:
            got = []

            async def listen():
                got.extend(await anyio.to_thread.run_sync(_read_events, st.port, st.token, 2))

            tg.start_soon(listen)
            while not st._subscribers:
                await anyio.sleep(0.02)
            await server.run_model(BRACKET)
        assert got == [{"type": "hello", "generation": 0}, {"type": "scene", "generation": 1}]


async def test_r1c_http_answers_during_a_long_build():
    async with viewer_running() as st:
        async with anyio.create_task_group() as tg:
            tg.start_soon(lambda: server.run_model(str(FIX / "hang.py"), timeout=5))
            await anyio.sleep(1.5)
            t = time.perf_counter()
            assert (await request(st.port, "GET", "/health"))[0] == 200
            assert time.perf_counter() - t <= 0.5


MOVED = """from build123d import *
PARAMS = {}
def build(p):
    return {"block": Pos(10, 20, 30) * (Box(20, 20, 10) - Cylinder(4, 10))}
"""


async def test_r7a_triangles_point_to_their_faces(runner, tmp_path):
    path = tmp_path / "moved.py"
    path.write_text(MOVED, encoding="utf-8")
    out = await runner.run(path, op="build", args={"mesh": True})
    (mesh,) = out["result"]["meshes"]  # the same build as the summary: no second run (001 review, 9)
    v, tris, fidx = mesh["vertices"], mesh["triangles"], mesh["face_index"]
    assert v.dtype == np.float32 and tris.dtype == np.uint32 and len(fidx) == len(tris)
    hints = mesh["face_hints"]
    centers = v[tris.astype(np.int64)].mean(axis=1)
    for c, f in zip(centers, fidx):
        h = hints[f]
        lo, hi = np.array(h["min"]), np.array(h["min"]) + np.array(h["size"])
        assert np.all(c >= lo - 0.06) and np.all(c <= hi + 0.06)
    hole = [i for i, h in enumerate(hints) if h["type"] == "cylinder"]
    assert len(hole) == 1 and hints[hole[0]]["radius"] == pytest.approx(4)
    pts = centers[fidx == hole[0]]
    assert np.allclose(np.hypot(pts[:, 0] - 10, pts[:, 1] - 20), 4, atol=0.06)  # model mm, moved part
    assert hints[hole[0]]["center"] == pytest.approx([10, 20, 30], abs=1e-6)

    # Face and edge order match parts[...].faces() / .edges(), so the agent can use the index in inspect.
    expr = ("[[f.geom_type.name for f in parts['block'].faces()], "
            "[round(e.length, 6) for e in parts['block'].edges()]]")
    types, lengths = (await runner.run(path, op="inspect", args={"expr": expr}))["result"]["value"]
    names = {"planar": "PLANE", "cylinder": "CYLINDER"}
    assert [names[h["type"]] for h in hints] == types
    assert [round(h["length"], 6) for h in mesh["edge_hints"]] == lengths
    circles = [h for h in mesh["edge_hints"] if h["type"] == "circle"]
    assert len(circles) == 2 and all(h["radius"] == pytest.approx(4) for h in circles)
    assert sum(h["seam"] for h in mesh["edge_hints"]) == 1


def _params(**env):
    return StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                 env={**os.environ, **env})


async def test_r3a_open_viewer_in_a_real_session():
    c = Client(_params(INSTACAD_VIEWER_PORTS="47834-47835"))
    async with c:
        empty = (await c.call_tool("open_viewer", {})).structured_content
        assert empty["model_path"] is None and empty["generation"] == 0 and empty["revision"] is None
        out = (await c.call_tool("open_viewer", {"path": BRACKET})).structured_content
        assert out["generation"] == 1 and out["port"] in (47834, 47835)
        token = out["url"].split("?t=")[1]
        status, body = await anyio.to_thread.run_sync(
            _request, out["port"], "GET", "/api/model", None, {"X-InstaCAD-Token": token})
        m = json.loads(body)
        assert status == 200 and [p["name"] for p in m["scene"]["parts"]] == ["base", "upright"]
        assert m["scene"]["revision"] == out["revision"] and m["generation"] == 1
        assert m["agent"]  # the client name from initialize
        assert (await c.call_tool("get_selection", {})).structured_content == {"kind": None}
        t = time.perf_counter()
    assert time.perf_counter() - t <= 5  # stdin closed: MCP and the viewer both stop (R1)


def _open_stream(port, token):
    """An event-stream client that has read its hello; close the returned connection to disconnect."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", f"/api/events?t={token}", headers={"Host": f"127.0.0.1:{port}"})
    r = c.getresponse()
    assert r.status == 200
    for _ in range(20):  # bounded: a closed stream gives b"" and must not spin forever
        line = r.fp.readline()
        if line.startswith(b"data: "):
            return c, r
        if not line:
            break
    c.close()
    raise AssertionError("the event stream ended or sent no hello in 20 lines")


async def test_010_r1a_viewer_info_in_a_real_session():
    async with Client(_params(INSTACAD_VIEWER_PORTS="47880-47883")) as c:
        async def info(tool="open_viewer", args=None):
            return (await c.call_tool(tool, args or {})).structured_content["viewer"]

        first = await info()  # before any scene
        assert first["url"].startswith("http://127.0.0.1:") and first["connected"] is False
        assert "in-app browser" in first["hint"] and "reuse" in first["hint"]
        v = await info("run_model", {"path": BRACKET})
        assert v["url"] == first["url"] and v["connected"] is False
        bad = await c.call_tool("run_model", {"path": str(FIX / "syntax_error.py")})
        assert bad.is_error and bad.structured_content["viewer"]["url"] == first["url"]

        port, token = int(first["url"].split(":")[2].split("/")[0]), first["url"].split("?t=")[1]
        assert (await request(port, "GET", "/api/events?t=wrong"))[0] == 403
        assert (await info())["connected"] is False  # refused, not counted
        a = await anyio.to_thread.run_sync(_open_stream, port, token)
        b = await anyio.to_thread.run_sync(_open_stream, port, token)
        assert (await info("run_model", {"path": BRACKET}))["connected"] is True

        async def connected_within(want, seconds=2.0):
            end = time.monotonic() + seconds
            while (now := (await info())["connected"]) != want and time.monotonic() < end:
                await anyio.sleep(0.05)
            return now

        a[1].close(); a[0].close()
        await anyio.sleep(0.3)
        assert (await info())["connected"] is True  # the other stream is still open
        b[1].close(); b[0].close()
        assert await connected_within(False) is False
        assert (await info("run_model", {"path": BRACKET}))["connected"] is False


async def test_r1b_no_free_port_keeps_the_tools_working():
    busy = socket.socket()
    busy.bind(("127.0.0.1", 47836))
    busy.listen()
    try:
        c = Client(_params(INSTACAD_VIEWER_PORTS="47836-47836"))
        async with c:
            out = (await c.call_tool("run_model", {"path": str(FIX / "box.py")})).structured_content
            assert "parts" in out
            assert {k: out["viewer"][k] for k in ("url", "connected")} == {"url": None, "connected": False}  # 010 R1.b
            r = await c.call_tool("open_viewer", {})
            assert r.is_error and r.structured_content["error"]["code"] == "viewer"
            assert r.structured_content["viewer"]["url"] is None
            doctor = (await c.call_tool("doctor", {})).structured_content
            check = next(x for x in doctor["checks"] if x["name"] == "viewer")
            assert check["status"] == "fail" and check["fix"]
            t = time.perf_counter()
        assert time.perf_counter() - t <= 5  # stdin closed: the process is gone
    finally:
        busy.close()


async def test_http_startup_failure_is_isolated():
    """002 review, 2: a start-up error inside the HTTP task (here a bad port range) never reaches MCP."""
    async with Client(_params(INSTACAD_VIEWER_PORTS="not-a-range")) as c:
        assert "parts" in (await c.call_tool("run_model", {"path": str(FIX / "box.py")})).structured_content
        r = await c.call_tool("open_viewer", {})
        assert r.is_error and r.structured_content["error"]["code"] == "viewer"
        check = next(x for x in (await c.call_tool("doctor", {})).structured_content["checks"]
                     if x["name"] == "viewer")
        assert check["status"] == "fail" and "ValueError" in check["detail"]


def test_stdin_close_exits_cleanly_and_frees_the_port():
    """002 review, 6: after initialize, closing stdin ends the process by itself within 5 s, exit code 0,
    and the viewer port can be bound again."""
    import subprocess

    port = 47837
    proc = subprocess.Popen([sys.executable, "-m", "instacad.server"], cwd=str(ROOT),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={**os.environ, "INSTACAD_VIEWER_PORTS": f"{port}-{port}"})
    try:
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "test", "version": "1"}}}
        proc.stdin.write((json.dumps(init) + "\n").encode())
        proc.stdin.flush()
        assert json.loads(proc.stdout.readline())["id"] == 1
        proc.stdin.write(b'{"jsonrpc": "2.0", "method": "notifications/initialized"}\n')
        proc.stdin.flush()
        deadline = time.monotonic() + 30
        while True:
            try:
                if _request(port, "GET", "/health")[0] == 200:
                    break
            except OSError:
                pass
            assert time.monotonic() < deadline, "viewer did not start"
            time.sleep(0.1)

        t = time.perf_counter()
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
        assert time.perf_counter() - t <= 5
        again = socket.socket()
        if sys.platform == "win32":
            again.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        again.bind(("127.0.0.1", port))
        again.close()
    finally:
        if proc.poll() is None:
            proc.kill()


async def _post(st, op, body, headers=None):
    status, raw = await request(st.port, "POST", f"/api/{op}", body, {**auth(st), **(headers or {})})
    return status, json.loads(raw) if raw.startswith(b"{") else raw


async def test_r10a_history_routes(tmp_path):
    """003 R10.a: generation and head checks (409, file unchanged), access control, the history event, and a
    failed build's node in /api/history with the same scene generation."""
    path = tmp_path / "box.py"
    path.write_bytes((FIX / "box.py").read_bytes())
    async with viewer_running() as st:
        assert (await _post(st, "undo", {"generation": 0, "head": None}))[0] == 409  # no scene
        await server.run_model(str(path))
        for w in ("41.0", "42.0"):
            path.write_bytes(path.read_bytes().replace(b"40.0" if w == "41.0" else b"41.0", w.encode()))
            await server.run_model(str(path))
        status, body = await request(st.port, "GET", "/api/history", headers=auth(st))
        tree = json.loads(body)
        assert status == 200 and tree["model_path"] == str(path.resolve()) and len(tree["nodes"]) == 3
        ia, ib, ic = (n["id"] for n in tree["nodes"])
        gen, before = st.generation, path.read_bytes()

        assert (await _post(st, "undo", {"generation": gen - 1, "head": ic}))[0] == 409
        assert (await _post(st, "undo", {"generation": gen, "head": ib}))[0] == 409
        assert (await _post(st, "undo", {"generation": gen, "head": ic}, {"Origin": "http://evil.example"}))[0] == 403
        assert (await request(st.port, "POST", "/api/undo", {"generation": gen, "head": ic}))[0] == 403
        assert (await _post(st, "restore", {"generation": gen, "head": ic}))[0] == 400  # no id
        assert path.read_bytes() == before and len(json.loads(
            (await request(st.port, "GET", "/api/history", headers=auth(st)))[1])["nodes"]) == 3

        async with anyio.create_task_group() as tg:
            got = []

            async def listen():
                got.extend(await anyio.to_thread.run_sync(_read_events, st.port, st.token, 3))

            tg.start_soon(listen)
            while not st._subscribers:
                await anyio.sleep(0.02)
            status, out = await _post(st, "undo", {"generation": gen, "head": ic})
        assert status == 200 and out["head"] == ib and out["generation"] == gen + 1
        assert got[1] == {"type": "scene", "generation": gen + 1} and got[2]["type"] == "history"
        assert got[2]["version"] == json.loads((await request(st.port, "GET", "/api/history",
                                                              headers=auth(st)))[1])["version"]
        status, out = await _post(st, "restore", {"generation": gen + 1, "head": ib, "id": ia})
        assert status == 200 and out["head"] == ia and b"40.0" in path.read_bytes()

        # A failed build captures a node: the list shows it and the scene generation stays.
        gen = st.generation
        path.write_bytes(b"PARAMS = {\n")
        assert (await server.run_model(str(path))).is_error
        tree = json.loads((await request(st.port, "GET", "/api/history", headers=auth(st)))[1])
        assert len(tree["nodes"]) == 4 and tree["head"] == "n4" and tree["nodes"][3]["parent"] == ia
        assert (await model(st))["generation"] == gen


async def test_history_error_from_a_bad_tree(tmp_path):
    """Review 003 #6: a bad tree.json gives the `history` error on GET and 409 on a POST; the file is unchanged."""
    path = tmp_path / "box.py"
    path.write_bytes((FIX / "box.py").read_bytes())
    async with viewer_running() as st:
        await server.run_model(str(path))
        tf = tmp_path / ".instacad" / "history" / "box" / "tree.json"
        good = tf.read_bytes()
        tf.write_bytes(b'{"version": 1, "head": "n1", "nodes": [{"id": "n1", "parent": "n1", "sha": "x"}]}')
        status, body = await request(st.port, "GET", "/api/history", headers=auth(st))
        out = json.loads(body)
        assert status == 200 and out["error"]["code"] == "history" and "aside" in out["error"]["message"]
        assert out["model_path"] == str(path.resolve()) and "nodes" not in out
        status, out = await _post(st, "undo", {"generation": st.generation, "head": "n1"})
        assert status == 409 and out["error"]["code"] == "history"
        tf.write_bytes(good)
        assert len(json.loads((await request(st.port, "GET", "/api/history", headers=auth(st)))[1])["nodes"]) == 1


async def test_r11a_params_and_placement_routes(tmp_path):
    """004 R11: generation checks (409 before and under the model lock, nothing written), author `you`, labels."""
    path = tmp_path / "box_lid.py"
    path.write_bytes((EXAMPLES / "box_lid.py").read_bytes())
    async with viewer_running() as st:
        assert (await _post(st, "params", {"values": {"width": 70}, "generation": 0}))[0] == 409  # no scene
        await server.run_model(str(path))
        gen, before = st.generation, path.read_bytes()
        assert (await _post(st, "params", {"values": {"width": 70}, "generation": gen - 1}))[0] == 409
        assert (await request(st.port, "POST", "/api/params", {"values": {"width": 70}, "generation": gen}))[0] == 403
        assert path.read_bytes() == before

        # A build of another model publishes while this write waits for the lock: 409 under the lock.
        async with anyio.create_task_group() as tg:
            got = []

            async def post():
                got.append(await _post(st, "placement", {"part": "lid", "move": [0, 0, 10], "generation": gen}))

            async with hist.model_lock(path):
                tg.start_soon(post)
                await anyio.sleep(0.3)
                await server.run_model(BRACKET)
        assert got[0][0] == 409 and path.read_bytes() == before
        await server.run_model(str(path))
        gen = st.generation

        status, out = await _post(st, "params", {"values": {"width": 70}, "generation": gen})
        assert status == 200 and out["generation"] == gen + 1 and "error" not in out
        assert st.scene["source"] == "viewer" and st.scene["params"]["width"] == 70.0
        status, out = await _post(st, "placement", {"part": "lid", "move": [0, 0, 10], "generation": gen + 1})
        assert status == 200 and out["generation"] == gen + 2
        nodes = hist.tree(path)["nodes"]
        assert [(n["author"], n["label"]) for n in nodes[-2:]] == [("you", "width 60.0 → 70.0"),
                                                                   ("you", "Moved lid +10 Z")]
        status, out = await _post(st, "params", {"values": {"width": -1.0, "wall": "x"}, "generation": gen + 2})
        assert status == 200 and out["error"]["code"] == "params" and st.generation == gen + 2


async def test_008_r4_printer_and_slicer_routes(tmp_path, monkeypatch):
    """008 R4 (Tier 2): POST /api/printer (bad bed, only bed, 409 before and under the lock, other keys kept, new
    checks published) and POST /api/slicer (the shown scene's revision: a changed file gives stale_revision and no
    slicer starts). The launch is patched: nothing opens."""
    from instacad import printing

    launched = []
    monkeypatch.setattr(printing, "launch", lambda kind, path, file, **kw: launched.append(str(file)))
    fake = tmp_path / "fake slicer ñ.exe"
    fake.write_bytes(b"")
    monkeypatch.setenv("INSTACAD_SLICER", str(fake))
    path = tmp_path / "box_lid.py"
    path.write_bytes((EXAMPLES / "box_lid.py").read_bytes())
    settings = tmp_path / ".instacad" / "printer.json"
    async with viewer_running() as st:
        assert (await _post(st, "printer", {"bed": [200, 200, 200], "generation": 0}))[0] == 409  # no scene
        assert (await _post(st, "slicer", {"generation": 0}))[0] == 409
        await server.run_model(str(path))
        gen = st.generation
        assert st.scene["checks"]["bed"] == [256.0, 256.0, 256.0]
        assert (await request(st.port, "POST", "/api/printer", {"bed": [200, 200, 200], "generation": gen}))[0] == 403
        assert (await request(st.port, "POST", "/api/slicer", {"generation": gen}))[0] == 403
        for bad in ([5, 200, 200], [200, 200], ["a", 200, 200], [200, 200, 2001], [True, 200, 200]):
            status, out = await _post(st, "printer", {"bed": bad, "generation": gen})
            assert status == 400 and out["error"]["code"] == "params", (bad, out)
        status, out = await _post(st, "printer", {"bed": [200, 200, 200], "slicer": "calc.exe", "generation": gen})
        assert status == 400 and "only bed" in out["error"]["message"]
        assert (await _post(st, "printer", {"bed": [200, 200, 200], "generation": gen - 1}))[0] == 409
        assert not settings.exists() and st.generation == gen

        # A build of another model publishes while the write waits for the lock: 409 under the lock.
        async with anyio.create_task_group() as tg:
            got = []

            async def post():
                got.append(await _post(st, "printer", {"bed": [200, 200, 200], "generation": gen}))

            async with hist.model_lock(path):
                tg.start_soon(post)
                await anyio.sleep(0.3)
                await server.run_model(BRACKET)
        assert got[0][0] == 409 and not settings.exists()

        await server.run_model(str(path))
        gen = st.generation
        settings.write_text(json.dumps({"bed": [256, 256, 256], "slicer": str(fake), "nozzle": 0.4}), encoding="utf-8")
        status, out = await _post(st, "printer", {"bed": [180, 180, 180], "generation": gen})
        assert status == 200 and out["generation"] == gen + 1 and "error" not in out, out
        assert json.loads(settings.read_text(encoding="utf-8")) == {"bed": [180.0, 180.0, 180.0], "slicer": str(fake),
                                                                    "nozzle": 0.4}
        assert st.scene["checks"]["bed"] == [180.0, 180.0, 180.0] and st.scene["source"] == "viewer"

        status, out = await _post(st, "slicer", {"generation": gen + 1})
        assert status == 200 and "error" not in out, out
        assert Path(out["path"]) == tmp_path / "exports" / "box_lid.3mf" and out["slicer"] == str(fake)
        assert launched == [out["path"]]
        path.write_bytes(path.read_bytes() + b"\n# edited after the scene was shown\n")
        status, out = await _post(st, "slicer", {"generation": gen + 1})
        assert status == 200 and out["error"]["code"] == "stale_revision", out
        assert len(launched) == 1


# ---- 030 R3: a pick is cleared when another model file is shown; kept (stale) for the same file ----

def _two_revisions(tmp_path) -> Path:
    import shutil

    a = tmp_path / "a" / "bracket.py"
    a.parent.mkdir()
    shutil.copy(BRACKET, a)
    return a


async def _pick_face(st, part="upright", index=1):
    status, _ = await request(st.port, "POST", "/api/selection",
                              {"kind": "face", "part": part, "index": index, "generation": st.generation}, auth(st))
    assert status == 200


async def test_030_r3a_another_model_clears_the_pick(tmp_path):
    import shutil

    b = tmp_path / "b" / "bought_mix.py"
    shutil.copytree(FIX / "imports", b.parent / "imports")
    shutil.copy(FIX / "bought_mix.py", b)
    async with viewer_running() as st:
        await server.run_model(BRACKET)
        await _pick_face(st)
        out = (await server.run_model(str(b))).structured_content
        assert "error" not in out, out
        assert (await server.get_selection()).structured_content == {"kind": None}
        assert (await model(st))["selection"] is None


async def test_030_r3b_same_file_rebuild_and_undo_keep_a_stale_pick(tmp_path):
    a = _two_revisions(tmp_path)
    async with viewer_running() as st:
        await server.run_model(str(a))
        a.write_text(a.read_text(encoding="utf-8") + "\n# second revision\n", encoding="utf-8")
        await server.run_model(str(a))
        await _pick_face(st)
        hints = (await server.get_selection()).structured_content["hints"]
        out = (await server.undo(str(a))).structured_content
        assert "error" not in out, out
        sel = (await server.get_selection()).structured_content
        assert sel["kind"] == "face" and sel["stale"] is True and sel["hints"] == hints


async def test_030_r3c_restore_of_another_file_clears_a_reference_pick(tmp_path):
    import shutil

    a = _two_revisions(tmp_path)
    b = tmp_path / "b" / "bought_mix.py"
    shutil.copytree(FIX / "imports", b.parent / "imports")
    shutil.copy(FIX / "bought_mix.py", b)
    async with viewer_running() as st:
        await server.run_model(str(a))
        a.write_text(a.read_text(encoding="utf-8") + "\n# second revision\n", encoding="utf-8")
        await server.run_model(str(a))
        first = (await server.history(str(a))).structured_content["nodes"][0]["id"]
        await server.run_model(str(b))
        status, _ = await request(st.port, "POST", "/api/selection",
                                  {"kind": "reference", "name": "shell", "generation": st.generation}, auth(st))
        assert status == 200
        out = (await server.restore(str(a), first)).structured_content
        assert "error" not in out, out
        assert (await server.get_selection()).structured_content == {"kind": None}


@pytest.mark.skipif(sys.platform != "win32", reason="case and separator aliases are a Windows path question")
async def test_030_r3e_a_path_alias_is_the_same_file(tmp_path):
    a = _two_revisions(tmp_path)
    async with viewer_running() as st:
        await server.run_model(str(a))
        await _pick_face(st)
        alias = str(a).upper().replace("\\", "/")
        out = (await server.run_model(alias)).structured_content
        assert "error" not in out, out
        sel = (await server.get_selection()).structured_content
        assert sel["kind"] == "face" and sel["stale"] is True
