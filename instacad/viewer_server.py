"""Viewer HTTP server (spec 002): serves instacad/viewer/ and a small JSON API on 127.0.0.1, next to stdio MCP.

It runs in the MCP server's event loop. `ViewerState` holds the shown scene; only a successful run_model or
open_viewer publishes one (R4). The browser gets live updates through server-sent events that carry only
{type, generation}; it then fetches /api/model (R5). History changes (spec 003) send {type: "history", version};
the page then fetches /api/history.
"""

import base64
import contextlib
import json
import os
import secrets
import socket
import sys
import traceback
from pathlib import Path

import anyio
import numpy as np
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from instacad import history as hist
from instacad import printing
from instacad.params import ModelError
from instacad.render import part_color

VIEWER_DIR = Path(__file__).parent / "viewer"
PORTS = range(47800, 47820)
PORTS_ENV = "INSTACAD_VIEWER_PORTS"  # "first-last"; tests use their own range so they never meet a live server
PING = 15.0  # s between keep-alive comments on the event stream


def _ports() -> range:
    spec = os.environ.get(PORTS_ENV)
    if not spec:
        return PORTS
    first, last = (int(x) for x in spec.split("-"))
    return range(first, last + 1)


def _b64(a) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def _part_payload(i: int, summary: dict, mesh: dict) -> dict:
    edges = mesh["edges"]
    counts = np.array([len(e) for e in edges], dtype=np.uint32)
    offsets = np.concatenate([[0], np.cumsum(counts)]).astype(np.uint32)  # edge k = points[offsets[k]:offsets[k+1]]
    points = np.concatenate(edges).astype(np.float32) if edges else np.zeros((0, 3), np.float32)
    return {
        **summary,
        "color": "#%02x%02x%02x" % part_color(i),
        "mesh": {
            "vertices": _b64(mesh["vertices"].astype(np.float32)),
            "triangles": _b64(mesh["triangles"].astype(np.uint32)),
            "face_index": _b64(mesh["face_index"].astype(np.uint32)),
            "edge_points": _b64(points),
            "edge_offsets": _b64(offsets),
        },
        "faces": mesh["face_hints"],
        "edges": mesh["edge_hints"],
    }


def _reference_payload(r: dict) -> dict:
    out = {k: v for k, v in r.items() if k != "mesh"}
    if "mesh" in r:
        out["mesh"] = {"vertices": _b64(r["mesh"]["vertices"].astype(np.float32)),
                       "triangles": _b64(r["mesh"]["triangles"].astype(np.uint32))}
    return out


def _interference_payload(info: dict | None, meshes: bool = True) -> dict | None:
    """021 R4: the shared-volume meshes encoded as reference meshes are (meshes=False: left out, for the summary)."""
    it = (info or {}).get("interference")
    if not it or "pairs" not in it:
        return info
    pairs = [{**p, "mesh": _reference_payload({"mesh": p["mesh"]})["mesh"] if meshes and p.get("mesh") else None}
             for p in it["pairs"]]
    return {**info, "interference": {**it, "pairs": pairs}}


def _encode_parts(parts: list, meshes: list, references: list = ()) -> tuple[list, str, str]:
    payload = [_part_payload(i, s, m) for i, (s, m) in enumerate(zip(parts, meshes))]
    refs = [_reference_payload(r) for r in references]
    return payload, json.dumps(payload, separators=(",", ":")), json.dumps(refs, separators=(",", ":"))


class ViewerState:
    """Everything the viewer shows. One per server process."""

    def __init__(self):
        self.token = secrets.token_urlsafe(24)
        self.port: int | None = None
        self.running = False
        self.attempted = False  # False when the tools are used as a library (tests) without the HTTP server
        self.http_error: str | None = None
        self.client_name: str | None = None
        self.generation = 0
        self.scene: dict | None = None  # summary without the arrays (for tools)
        self.scene_json = "null"  # the full scene, encoded once per publish
        self.last_error: dict | None = None
        self.selection: dict | None = None
        # Order of selection and error changes, separate from the scene generation: the page drops a /api/model
        # answer whose selection or error is older than one it already has (002 review, 4).
        self.seq = 0
        self.selection_seq = 0
        self.error_seq = 0
        self.history_version: int | None = None  # last history version sent for the shown model
        self._subscribers: set = set()  # one per open authenticated event stream (only those reach _events)

    @property
    def connected(self) -> bool:
        """010 R1: at least one page has its event stream open. Only advice: another browser also counts."""
        return bool(self._subscribers)

    @property
    def url(self) -> str | None:
        return f"http://127.0.0.1:{self.port}/?t={self.token}" if self.running else None

    def _bump(self, *fields: str) -> None:
        self.seq += 1
        for f in fields:
            setattr(self, f, self.seq)

    async def publish(self, model_path: str, params: dict, revision: str, parts: list, meshes: list,
                      source: str = "agent", info: dict | None = None, references: list = ()) -> int:
        """source: "agent" (a tool call) or "viewer" (a write or history move from the page). info: the 004
        scene fields of this same build (file_params, param_order, param_types, params_meta, placements, warnings,
        centers)."""
        # Arrays to base64 to JSON can take a while for a big model: do it off the event loop (002 review, 3).
        payload, parts_json, refs_json = await anyio.to_thread.run_sync(_encode_parts, parts, meshes, references)
        generation = self.generation + 1
        base = {"model_path": model_path, "params": params, "revision": revision, "generation": generation,
                "source": source}
        head = {**base, **(_interference_payload(info) or {})}
        scene = {**base, **(_interference_payload(info, meshes=False) or {}),
                 "parts": [{**p, "mesh": None} for p in payload],
                 "references": [{k: v for k, v in r.items() if k != "mesh"} for r in references]}
        scene_json = (json.dumps(head, separators=(",", ":"))[:-1] + ',"parts":' + parts_json
                      + ',"references":' + refs_json + '}')
        # One assignment group with no await in between: readers never see half a scene.
        self.generation, self.scene, self.scene_json, self.last_error = generation, scene, scene_json, None
        if self.selection is not None:
            # 030 R3: a pick from another model file is cleared; on the same file it stays, stale (002 R9).
            if self.selection.get("model_path") != model_path:
                self.selection = None
            else:
                self.selection["stale"] = True
        self._bump("selection_seq", "error_seq")
        self.notify("scene")
        return generation

    def set_error(self, model_path: str, error: dict) -> None:
        self.last_error = {"model_path": model_path, **error}
        self._bump("error_seq")
        self.notify("error")

    def select(self, body: dict) -> tuple[int, dict]:
        """Validate a selection from the page. Returns (HTTP status, JSON body)."""
        if body.get("generation") != self.generation:
            return 409, {"error": "stale_generation", "generation": self.generation}
        kind = body.get("kind")
        if kind is None:
            self.selection = None
            self._bump("selection_seq")
            self.notify("selection")
            return 200, {"kind": None, "seq": self.selection_seq}
        if kind == "reference":  # 006 R6: a whole reference, no faces or edges
            ref = next((r for r in (self.scene or {}).get("references", []) if r["name"] == body.get("name")), None)
            if ref is None:
                return 400, {"error": "unknown reference"}
            hints = {k: ref[k] for k in ("file", "bbox", "triangles", "closed") if k in ref}
            self.selection = {"kind": "reference", "name": ref["name"], "part": None, "index": None, "hints": hints,
                              "model_path": self.scene["model_path"], "revision": self.scene["revision"],
                              "generation": self.generation, "stale": False}
            self._bump("selection_seq")
            self.notify("selection")
            return 200, {**self.selection, "seq": self.selection_seq}
        part = next((p for p in (self.scene or {}).get("parts", []) if p["name"] == body.get("part")), None)
        if kind not in ("part", "face", "edge") or part is None:
            return 400, {"error": "unknown kind or part"}
        index = body.get("index")
        if kind == "part":
            index = None
            hints = {k: part[k] for k in ("bbox", "volume", "solids", "valid", "closed")}
        else:
            items = part["faces" if kind == "face" else "edges"]
            if not isinstance(index, int) or not 0 <= index < len(items):
                return 400, {"error": f"{kind} index out of range"}
            hints = items[index]
        self.selection = {"kind": kind, "part": part["name"], "index": index, "hints": hints,
                          "model_path": self.scene["model_path"], "revision": self.scene["revision"],
                          "generation": self.generation, "stale": False}
        self._bump("selection_seq")
        self.notify("selection")
        return 200, {**self.selection, "seq": self.selection_seq}

    def get_selection(self) -> dict:
        return dict(self.selection) if self.selection else {"kind": None}

    def model_json(self) -> str:
        rest = json.dumps({"last_error": self.last_error, "error_seq": self.error_seq, "selection": self.selection,
                           "selection_seq": self.selection_seq, "agent": self.client_name}, separators=(",", ":"))
        return f'{{"generation":{self.generation},"scene":{self.scene_json},{rest[1:]}'

    def notify(self, kind: str) -> None:
        self._send(json.dumps({"type": kind, "generation": self.generation}))

    def _send(self, event: str) -> None:
        for send in list(self._subscribers):
            try:
                send.send_nowait(event)
            except anyio.WouldBlock:
                pass  # a slow page fetches the latest scene anyway
            except (anyio.ClosedResourceError, anyio.BrokenResourceError):
                self._subscribers.discard(send)

    def notify_history(self, version: int) -> None:
        if version == self.history_version:
            return
        self.history_version = version
        self._send(json.dumps({"type": "history", "version": version}))

    def close_streams(self) -> None:
        for send in list(self._subscribers):
            send.close()
        self._subscribers.clear()


state = ViewerState()
# server.py sets this: async (format, model_path, params, revision) -> dict (the export tool's result)
export_fn = None
# server.py sets this: async (path, op, node_id, async guard, source) -> dict (server.move_history)
history_fn = None
# server.py sets these (004): server.write_params and server.write_placement
params_fn = None
placement_fn = None
joints_fn = None  # 005: server.write_joints
reference_fn = None  # 006: server.write_reference
printer_fn = None  # 008: server.write_printer_bed
slicer_fn = None  # 008: server.send_to_slicer_run


class Conflict(Exception):
    """The page acted on a scene or history head that is no longer current (409)."""


def _allowed_hosts() -> set:
    return {f"127.0.0.1:{state.port}", f"localhost:{state.port}"}


def _guard(scope) -> Response | None:
    """Access control (R2). Returns an error response, or None when the request may pass."""
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
    if headers.get("host") not in _allowed_hosts():
        return Response("wrong host", status_code=421)
    path = scope["path"]
    if path.startswith("/api/"):
        token = headers.get("x-instacad-token")
        if path == "/api/events":  # EventSource cannot send headers
            from urllib.parse import parse_qs
            token = (parse_qs(scope.get("query_string", b"").decode()).get("t") or [None])[0]
        if not token or not secrets.compare_digest(token, state.token):
            return Response("forbidden", status_code=403)
    if scope["method"] == "POST":
        origin = headers.get("origin")
        if origin is not None and origin not in {f"http://{h}" for h in _allowed_hosts()}:
            return Response("forbidden origin", status_code=403)
        if not headers.get("content-type", "").startswith("application/json"):
            return Response("JSON only", status_code=415)
    return None


async def _health(_request: Request):
    return JSONResponse({"ok": True})


async def _model(_request: Request):
    return Response(state.model_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


async def _events(_request: Request):
    send, receive = anyio.create_memory_object_stream[str](32)

    async def stream():
        # Added here, not in the handler: a response that never starts streaming would never reach `finally`.
        state._subscribers.add(send)
        try:
            yield f"data: {json.dumps({'type': 'hello', 'generation': state.generation})}\n\n"
            while True:
                event = None
                with anyio.move_on_after(PING):  # no yield inside a cancel scope
                    event = await receive.receive()
                yield f"data: {event}\n\n" if event else ": ping\n\n"
        except (anyio.EndOfStream, anyio.ClosedResourceError):
            return
        finally:
            state._subscribers.discard(send)
            send.close()
            receive.close()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def _json_body(request: Request) -> dict | None:
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


async def _selection(request: Request):
    body = await _json_body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
    status, out = state.select(body)
    return JSONResponse(out, status_code=status)


async def _export(request: Request):
    body = await _json_body(request)
    if body is None or body.get("format") not in ("stl", "3mf", "step", "bom_csv"):
        return JSONResponse({"error": "format must be stl, 3mf, step or bom_csv"}, status_code=400)
    if state.scene is None or body.get("generation") != state.generation:
        return JSONResponse({"error": "stale_generation", "generation": state.generation}, status_code=409)
    s = state.scene
    return JSONResponse(await export_fn(body["format"], s["model_path"], s["params"], s["revision"]))


async def _history(_request: Request):
    scene = state.scene
    if scene is None:
        return JSONResponse({"model_path": None, "version": 0, "head": None, "nodes": []})
    try:
        tree = await anyio.to_thread.run_sync(hist.tree, scene["model_path"])
    except ModelError as e:
        return JSONResponse({"model_path": scene["model_path"], "error": e.to_dict()})
    return JSONResponse({"model_path": scene["model_path"], **tree}, headers={"Cache-Control": "no-store"})


def _history_route(op: str):
    async def route(request: Request):
        body = await _json_body(request)
        if body is None:
            return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
        node_id = body.get("id")
        if op == "restore" and not isinstance(node_id, str):
            return JSONResponse({"error": "id must be a history node id"}, status_code=400)
        scene = state.scene
        if scene is None or body.get("generation") != state.generation:
            return JSONResponse({"error": "stale_generation", "generation": state.generation}, status_code=409)
        model_path = scene["model_path"]

        async def guard():
            # Under the model lock, before the capture (003 R10). The generation check comes after the awaited
            # read: a build of another model may publish while the tree is read.
            tree = await anyio.to_thread.run_sync(hist.tree, model_path)
            if state.scene is None or state.scene["model_path"] != model_path or body["generation"] != state.generation:
                raise Conflict("stale_generation")
            if body.get("head") != tree["head"]:
                raise Conflict("stale_head")

        try:
            out = await history_fn(model_path, op, node_id, guard, source="viewer")
        except Conflict as e:
            return JSONResponse({"error": str(e), "generation": state.generation}, status_code=409)
        except ModelError as e:
            return JSONResponse({"error": e.to_dict()}, status_code=409)
        keep = ("head", "revision", "generation", "error")
        return JSONResponse({k: out[k] for k in keep if k in out})

    return route


def _write_route(kind: str):
    """004 R11: POST /api/params {values, generation} and /api/placement {part, move, rotate, scale, generation};
    005 R9: POST /api/joints {values, generation}.
    The generation is checked again under the model lock, so a build that published meanwhile gives 409 and
    nothing is written."""

    async def route(request: Request):
        body = await _json_body(request)
        if body is None:
            return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
        scene = state.scene
        if scene is None or body.get("generation") != state.generation:
            return JSONResponse({"error": "stale_generation", "generation": state.generation}, status_code=409)
        model_path = scene["model_path"]

        async def guard():
            if state.scene is None or state.scene["model_path"] != model_path or body["generation"] != state.generation:
                raise Conflict("stale_generation")

        try:
            if kind == "params":
                out = await params_fn(model_path, body.get("values"), "you", guard=guard, source="viewer")
            elif kind == "joints":
                out = await joints_fn(model_path, body.get("values"), "you", guard=guard, source="viewer")
            elif kind == "reference":
                out = await reference_fn(model_path, body.get("name"), body.get("move"), body.get("rotate"),
                                         body.get("scale"), "you", guard=guard, source="viewer")
            else:
                out = await placement_fn(model_path, body.get("part"), body.get("move"), body.get("rotate"),
                                         body.get("scale"), "you", guard=guard, source="viewer")
        except Conflict as e:
            return JSONResponse({"error": str(e), "generation": state.generation}, status_code=409)
        keep = ("head", "revision", "generation", "error")
        return JSONResponse({k: out[k] for k in keep if k in out})

    return route


async def _printer(request: Request):
    """008 R4: POST /api/printer {bed, generation}. Only `bed` can be set from the browser (not the slicer path).
    The generation is checked again under the model lock; the rebuild publishes the new checks (R5)."""
    body = await _json_body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
    extra = set(body) - {"bed", "generation"}
    if extra:
        why = f"only bed can be set here, not {', '.join(sorted(extra))}"
        return JSONResponse({"error": {"code": "params", "message": why}}, status_code=400)
    try:
        bed = printing._check_bed(body.get("bed"))
    except ValueError as e:
        return JSONResponse({"error": {"code": "params", "message": str(e)}}, status_code=400)
    scene = state.scene
    if scene is None or body.get("generation") != state.generation:
        return JSONResponse({"error": "stale_generation", "generation": state.generation}, status_code=409)
    model_path = scene["model_path"]

    async def guard():
        if state.scene is None or state.scene["model_path"] != model_path or body["generation"] != state.generation:
            raise Conflict("stale_generation")

    try:
        out = await printer_fn(model_path, bed, guard=guard)
    except Conflict as e:
        return JSONResponse({"error": str(e), "generation": state.generation}, status_code=409)
    keep = ("head", "revision", "generation", "error")
    return JSONResponse({"bed": bed, **{k: out[k] for k in keep if k in out}})


async def _slicer(request: Request):
    """008 R4: POST /api/slicer {generation}: the shown scene's file and params, its revision as expect_revision,
    so a file changed since the scene was built gives stale_revision and no slicer starts."""
    body = await _json_body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
    s = state.scene
    if s is None or body.get("generation") != state.generation:
        return JSONResponse({"error": "stale_generation", "generation": state.generation}, status_code=409)
    out = await slicer_fn(s["model_path"], s["params"], expect_revision=s["revision"])
    keep = ("path", "slicer", "message", "warnings", "error")
    return JSONResponse({k: out[k] for k in keep if k in out})


app_routes = [
    Route("/health", _health),
    Route("/api/model", _model),
    Route("/api/events", _events),
    Route("/api/selection", _selection, methods=["POST"]),
    Route("/api/export", _export, methods=["POST"]),
    Route("/api/history", _history),
    *(Route(f"/api/{op}", _history_route(op), methods=["POST"]) for op in ("undo", "redo", "restore")),
    Route("/api/params", _write_route("params"), methods=["POST"]),
    Route("/api/placement", _write_route("placement"), methods=["POST"]),
    Route("/api/joints", _write_route("joints"), methods=["POST"]),
    Route("/api/reference", _write_route("reference"), methods=["POST"]),
    Route("/api/printer", _printer, methods=["POST"]),
    Route("/api/slicer", _slicer, methods=["POST"]),
    Mount("/", StaticFiles(directory=VIEWER_DIR, html=True)),
]
_starlette = Starlette(routes=app_routes)


async def app(scope, receive, send):
    if scope["type"] == "http":
        denied = _guard(scope)
        if denied is not None:
            await denied(scope, receive, send)
            return
    await _starlette(scope, receive, send)


class ViewerServer:
    """Binds a port in 47800-47819 and runs uvicorn, all inside serve(). A failure here never reaches the MCP
    tools (R1): it is recorded in state.http_error and doctor reports it."""

    def __init__(self):
        self._sock: socket.socket | None = None
        self._server = None
        self._stopping = False

    def _bind(self) -> None:
        ports = _ports()
        for port in ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if sys.platform == "win32":
                    # Without this, Windows lets a second socket bind a port that another program uses.
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind(("127.0.0.1", port))
                sock.listen(64)
            except OSError:
                sock.close()
                continue
            self._sock, state.port = sock, port
            return
        raise OSError(f"no free port in {ports.start}-{ports.stop - 1}")

    async def serve(self) -> None:
        state.attempted = True
        try:
            self._bind()
            import uvicorn

            config = uvicorn.Config(app, log_config=None, log_level="warning", access_log=False, lifespan="off",
                                    timeout_graceful_shutdown=1)
            self._server = uvicorn.Server(config)
            # The MCP process owns the signals; stdin closing is what stops us.
            self._server.capture_signals = contextlib.nullcontext
            self._server.should_exit = self._stopping
            state.running = True
            await self._server.serve(sockets=[self._sock])
        except (Exception, SystemExit) as e:  # uvicorn exits with SystemExit on start-up errors; cancel passes
            state.http_error = f"{type(e).__name__}: {e}"
            print(f"instacad: viewer stopped: {state.http_error}", file=sys.stderr)
            if not isinstance(e, OSError):
                traceback.print_exc(file=sys.stderr)
        finally:
            state.running = False
            state.close_streams()
            if self._sock is not None:
                self._sock.close()
                self._sock = None

    def stop(self) -> None:
        self._stopping = True
        state.close_streams()
        if self._server is not None:
            self._server.should_exit = True
