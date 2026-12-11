"""Spec 050 R4: smoke check of the Docker image, as Glama's discovery and a model build see it.

    python scripts/smoke_docker.py <image> [--phase1-timeout 120]

Phases, each with a deadline; on failure the script names the phase (and prints the native import error for
phase 2):
  1. `docker run -i --network none` with the image's default command: initialize, tools/list (the exact tool set),
     resources/list and prompts/list answer without error.
  2. In the same session, run_model on examples/box_lid.py copied into /work builds box and lid.
  3. A second short container, as the runtime user, reports tempfile.gettempdir() == /work/.tmp.
  4. `docker diff` of the stopped container shows no persisted change outside /work.
Containers are removed at the end, also after a failure or a timeout. Needs Docker and the `mcp` package.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

REPO = Path(__file__).resolve().parent.parent


def expected_tools() -> set[str]:
    """The tool set that tests/test_mcp_session.py pins (one source of truth)."""
    src = (REPO / "tests" / "test_mcp_session.py").read_text(encoding="utf-8")
    m = re.search(r"assert tools == \{(.*?)\}", src, re.S)
    return set(re.findall(r'"([a-z_]+)"', m.group(1)))


class Failed(Exception):
    def __init__(self, phase: str, why: str):
        super().__init__(f"phase {phase}: {why}")


def ok(name: str, t: float) -> None:
    print(f"ok  {name:<44} {time.monotonic() - t:6.1f} s", flush=True)


def docker(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def base_digest() -> str:
    """The pinned base image, as the Dockerfile names it."""
    for line in (REPO / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if line.startswith("FROM python:"):
            return line.split()[1]
    return "?"


async def session_phases(image: str, name: str, phase1_timeout: float) -> None:
    params = StdioServerParameters(command="docker", args=["run", "-i", "--network", "none", "--name", name, image])
    t = time.monotonic()
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            try:
                await asyncio.wait_for(s.initialize(), phase1_timeout)
                tools = {x.name for x in (await asyncio.wait_for(s.list_tools(), 60)).tools}
                await asyncio.wait_for(s.list_resources(), 60)
                await asyncio.wait_for(s.list_prompts(), 60)
            except Exception as e:  # noqa: BLE001 - name the phase, whatever the client raised
                raise Failed("1 (discovery)", f"{type(e).__name__}: {e}") from None
            want = expected_tools()
            if tools != want:
                raise Failed("1 (discovery)", f"tools differ: missing {sorted(want - tools)}, extra {sorted(tools - want)}")
            ok(f"1 discovery: {len(tools)} tools, resources, prompts", t)

            t = time.monotonic()
            try:
                cp = docker("cp", str(REPO / "examples" / "box_lid.py"), f"{name}:/work/box_lid.py", timeout=60)
            except subprocess.TimeoutExpired:
                raise Failed("2 (run_model)", "docker cp timed out") from None
            if cp.returncode != 0:
                raise Failed("2 (run_model)", f"docker cp: {cp.stderr.strip()}")
            try:
                res = await asyncio.wait_for(s.call_tool("run_model", {"path": "/work/box_lid.py"}), 300)
            except Exception as e:  # noqa: BLE001
                raise Failed("2 (run_model)", f"{type(e).__name__}: {e}") from None
            data = res.structured_content or json.loads(res.content[0].text)
            if res.is_error or "error" in data:
                err = data.get("error", {})
                log = data.get("log", "")
                raise Failed("2 (run_model)", f"{err}\n--- worker log ---\n{log[-3000:]}")
            parts = sorted(p["name"] for p in data["parts"])
            if parts != ["box", "lid"]:
                raise Failed("2 (run_model)", f"parts {parts}, want ['box', 'lid']")
            ok(f"2 run_model -> {parts}", t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--phase1-timeout", type=float, default=120, help="seconds for the server to answer initialize")
    opts = ap.parse_args()
    run_id = uuid.uuid4().hex[:8]
    name, probe = f"instacad-smoke-{run_id}", f"instacad-smoke-{run_id}-tmp"
    info = docker("image", "inspect", "--format", "{{.Os}}/{{.Architecture}} {{.Id}}", opts.image)
    print(f"image {opts.image}: {info.stdout.strip()}; base {base_digest()}", flush=True)
    code = 0
    try:
        asyncio.run(session_phases(opts.image, name, opts.phase1_timeout))

        t = time.monotonic()
        try:
            tmp = docker("run", "--name", probe, "--network", "none", opts.image, "python", "-c",
                         "import tempfile, os; print(tempfile.gettempdir(), os.getuid())", timeout=60)
        except subprocess.TimeoutExpired:
            raise Failed("3 (temp dir)", "the probe container timed out") from None
        got = tmp.stdout.split()
        if tmp.returncode != 0 or len(got) != 2 or got[0] != "/work/.tmp" or got[1] == "0":
            raise Failed("3 (temp dir)", f"got {tmp.stdout.strip()!r} {tmp.stderr.strip()[-300:]}")
        ok(f"3 temp dir {got[0]} as uid {got[1]}", t)

        t = time.monotonic()
        stop_by = time.monotonic() + 30  # the server exits when stdin closes; the container must stop first
        while True:
            state = docker("inspect", "--format", "{{.State.Running}}", name, timeout=15)
            if state.returncode == 0 and state.stdout.strip() == "false":
                break
            if time.monotonic() > stop_by:
                raise Failed("4 (docker diff)", f"container did not stop: {state.stdout.strip()} {state.stderr.strip()}")
            time.sleep(1)
        diff = docker("diff", name)
        if diff.returncode != 0:
            raise Failed("4 (docker diff)", diff.stderr.strip())
        changed = [line.split(maxsplit=1)[1] for line in diff.stdout.splitlines() if line.strip()]
        outside = [p for p in changed if p != "/work" and not p.startswith("/work/")]
        if outside:
            raise Failed("4 (docker diff)", f"changed outside /work: {outside}")
        ok(f"4 docker diff: {len(changed)} change(s), all under /work", t)
    except Failed as e:
        print(f"FAILED {e}", file=sys.stderr)
        code = 1
    except BaseException as e:  # an exception group from the MCP client: name the first real error
        while isinstance(e, BaseExceptionGroup) and e.exceptions:
            e = e.exceptions[0]
        print(f"FAILED {type(e).__name__}: {e}", file=sys.stderr)
        code = 1
    finally:
        for c in (name, probe):  # cleanup after any outcome; a failed removal fails the run, the first error stays
            try:
                rm = docker("rm", "-f", c, timeout=60)
                if rm.returncode != 0 and "No such container" not in rm.stderr:
                    print(f"FAILED cleanup: docker rm {c}: {rm.stderr.strip()}", file=sys.stderr)
                    code = 1
            except subprocess.TimeoutExpired:
                print(f"FAILED cleanup: docker rm {c} timed out", file=sys.stderr)
                code = 1
    if code == 0:
        print("docker smoke passed")
    return code


if __name__ == "__main__":
    sys.exit(main())
