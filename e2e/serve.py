"""e2e helper (test only, not part of the product): the single stdio MCP client of `instacad-mcp`.

The viewer state lives in the one MCP server process, so the Playwright tests cannot start a second client.
This script starts the server over stdio and opens a control port on 127.0.0.1 that forwards tool calls:
    POST /call {"name": ..., "arguments": {...}} -> {"is_error": bool, "result": structured content,
                                                     "images": [base64 data of each image content]}
    GET  /info -> {"viewer_url": ..., "port": ...}
Every request needs the X-Control-Token header (INSTACAD_E2E_TOKEN, set by playwright.config.ts) and the Host
127.0.0.1:<port>; a POST needs a JSON content type. It runs on the owner's machine, so a web page in the browser
must not be able to call tools through it.
"""

import os
import secrets
import sys
from pathlib import Path

import anyio
import uvicorn
from mcp import Client, StdioServerParameters
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent.parent
CONTROL_PORT = int(os.environ.get("INSTACAD_E2E_CONTROL_PORT", "47890"))
VIEWER_PORTS = os.environ.get("INSTACAD_VIEWER_PORTS", "47870-47879")  # away from a live server on 47800
TOKEN = os.environ.get("INSTACAD_E2E_TOKEN") or secrets.token_urlsafe(24)


def guarded(app):
    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            denied = None
            if h.get("host") != f"127.0.0.1:{CONTROL_PORT}":
                denied = Response("wrong host", status_code=421)
            elif not secrets.compare_digest(h.get("x-control-token", ""), TOKEN):
                denied = Response("forbidden", status_code=403)
            elif scope["method"] == "POST" and not h.get("content-type", "").startswith("application/json"):
                denied = Response("JSON only", status_code=415)
            if denied is not None:
                await denied(scope, receive, send)
                return
        await app(scope, receive, send)
    return wrapped


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"], cwd=str(ROOT),
                                   env={**os.environ, "INSTACAD_VIEWER_PORTS": VIEWER_PORTS})
    async with Client(params) as client:
        info = (await client.call_tool("open_viewer", {})).structured_content
        lock = anyio.Lock()

        async def call(request: Request):
            body = await request.json()
            async with lock:  # one MCP call at a time, like an agent
                r = await client.call_tool(body["name"], body.get("arguments") or {})
            images = [c.data for c in r.content if c.type == "image"]  # base64 PNGs (render_image, spec 018 R9)
            return JSONResponse({"is_error": bool(r.is_error), "result": r.structured_content, "images": images})

        async def get_info(_request: Request):
            return JSONResponse({"viewer_url": info["url"], "port": info["port"]})

        app = guarded(Starlette(routes=[Route("/call", call, methods=["POST"]), Route("/info", get_info)]))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=CONTROL_PORT, log_level="warning"))
        shown = info["url"].split("?")[0] + "?t=<token>"  # never print the token (spec 010 R6, 018 code review 2)
        print(f"viewer {shown}\ncontrol http://127.0.0.1:{CONTROL_PORT}/", flush=True)
        await server.serve()


if __name__ == "__main__":
    anyio.run(main)
