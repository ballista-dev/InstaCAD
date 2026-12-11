"""Spec 032 R6 (and 027): install smoke check of the built wheel, as a user would start it.

    uv run --no-sync python scripts/smoke_install.py [--warm]

Builds the wheel, then from an empty folder outside the repo and with an empty uv cache (unless --warm) runs
`uvx --python 3.12 --from <wheel> instacad-mcp` over stdio: `run_model` must be listed and build box_lid.py (parts
box and lid), and the viewer from `open_viewer` must serve its files from the installed package and show the scene.
Each phase has a deadline; on failure the script names the phase. The viewer token is never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

REPO = Path(__file__).resolve().parent.parent
VIEWER_FILES = ("index.html", "app.js", "vendor/three.module.js")


class Failed(Exception):
    pass


def phase(name: str, started: float) -> None:
    print(f"ok  {name:<28} {time.monotonic() - started:7.1f} s", flush=True)


def get(url: str, headers: dict | None = None) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=30) as r:
        return r.read()


async def mcp_checks(params: StdioServerParameters, model: Path, deadline: float) -> None:
    t = time.monotonic()
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), deadline)
            phase("server start + initialize", t)

            t = time.monotonic()
            tools = {tool.name for tool in (await asyncio.wait_for(session.list_tools(), 60)).tools}
            if "run_model" not in tools:
                raise Failed(f"tools/list: run_model missing ({sorted(tools)})")
            phase("tools/list", t)

            t = time.monotonic()
            res = await asyncio.wait_for(session.call_tool("run_model", {"path": str(model)}), 300)
            data = res.structured_content or json.loads(res.content[0].text)
            if res.is_error or "error" in data:
                raise Failed(f"run_model: {data.get('error')}")
            parts = sorted(p["name"] for p in data["parts"])
            if parts != ["box", "lid"]:
                raise Failed(f"run_model: parts {parts}, want ['box', 'lid']")
            phase(f"run_model -> {parts}", t)

            t = time.monotonic()
            res = await asyncio.wait_for(session.call_tool("open_viewer", {}), 60)
            view = res.structured_content or json.loads(res.content[0].text)
            url = view["url"]
            base, token = url.split("/?t=")
            sizes = {f: len(get(f"{base}/{f}")) for f in VIEWER_FILES}
            if min(sizes.values()) == 0:
                raise Failed(f"viewer: an empty file {sizes}")
            scene = json.loads(get(f"{base}/api/model", {"X-InstaCAD-Token": token}))
            shown = sorted(p["name"] for p in scene["scene"]["parts"])
            if shown != parts:
                raise Failed(f"viewer: /api/model shows {shown}")
            phase(f"viewer files {sizes}", t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--warm", action="store_true", help="use the normal uv cache (default: an empty one)")
    ap.add_argument("--deadline", type=float, default=900, help="seconds for the server to start (default 900)")
    opts = ap.parse_args()
    uvx = shutil.which("uvx")
    if not uvx:
        print("FAILED phase setup: uvx is not on PATH", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="instacad-smoke-") as tmp:
        tmp = Path(tmp)
        env = dict(os.environ)
        if not opts.warm:
            env["UV_CACHE_DIR"] = str(tmp / "uv-cache")
        try:
            t = time.monotonic()
            subprocess.run(["uv", "build", "--wheel", "-o", str(tmp / "dist")], cwd=REPO, check=True,
                           capture_output=True, timeout=300)
            (wheel,) = (tmp / "dist").glob("*.whl")
            phase(f"build {wheel.name}", t)

            work = tmp / "work"
            work.mkdir()
            model = work / "box_lid.py"
            shutil.copy(REPO / "examples" / "box_lid.py", model)
            launcher = ["--python", "3.12", "--from", str(wheel)]

            t = time.monotonic()
            out = subprocess.run([uvx, *launcher, "instacad", "--version"], cwd=work, env=env,
                                 capture_output=True, text=True, timeout=opts.deadline)
            if out.returncode != 0:
                raise Failed(f"warm-up: {out.stderr.strip()[-500:]}")
            phase(f"warm-up ({out.stdout.strip()})", t)

            params = StdioServerParameters(command=uvx, args=[*launcher, "instacad-mcp"], cwd=work, env=env)
            asyncio.run(mcp_checks(params, model, 120))
        except Failed as e:
            print(f"FAILED {e}", file=sys.stderr)
            return 1
        except subprocess.CalledProcessError as e:
            print(f"FAILED build: {e.stderr.decode(errors='replace')[-500:]}", file=sys.stderr)
            return 1
        except (TimeoutError, subprocess.TimeoutExpired) as e:
            print(f"FAILED deadline: {e}", file=sys.stderr)
            return 1
        except BaseException as e:  # an exception group from the MCP client: name the first real error
            while isinstance(e, BaseExceptionGroup) and e.exceptions:
                e = e.exceptions[0]
            print(f"FAILED {type(e).__name__}: {e}", file=sys.stderr)
            return 1
    print("smoke install passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
