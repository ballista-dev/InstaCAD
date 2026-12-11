"""`doctor`: environment checks. The build123d checks run in a worker, so this works when that import fails."""

import sys
from importlib.metadata import PackageNotFoundError, version

SYNC_FIX = "Run `uv sync` in the InstaCAD folder, then restart the MCP server."


def _version(pkg: str) -> str | None:
    try:
        return version(pkg)
    except PackageNotFoundError:
        return None


def _check(name, status, detail, fix=None):
    c = {"name": name, "status": status, "detail": detail}
    if fix:
        c["fix"] = fix
    return c


async def doctor(runner, timeout: float, viewer=None) -> dict:
    py = sys.version.split()[0]
    checks = [_check("python", "ok" if sys.version_info[:2] == (3, 12) else "warn", py,
                     None if sys.version_info[:2] == (3, 12) else "InstaCAD is pinned to Python 3.12. " + SYNC_FIX)]
    versions = {"python": py}
    for pkg in ("mcp", "numpy", "pillow"):
        versions[pkg] = _version(pkg)
        checks.append(_check(pkg, "ok" if versions[pkg] else "fail", versions[pkg] or "not installed",
                             None if versions[pkg] else SYNC_FIX))

    leaked = sorted(m for m in sys.modules if m.split(".")[0] in ("OCP", "build123d"))
    checks.append(_check("server_isolation", "fail" if leaked else "ok",
                         f"the server process loaded {leaked[:3]}" if leaked else "OCP and build123d are not loaded "
                         "in the server process", "This is a bug in InstaCAD; restart the server." if leaked else None))

    if viewer is not None and viewer.attempted:  # not checked when the tools run without the server (tests)
        checks.append(_check("viewer", "ok", f"http://127.0.0.1:{viewer.port}/") if viewer.running else
                      _check("viewer", "fail", viewer.http_error or "the viewer HTTP server stopped",
                             "Close the program that uses ports 47800-47819, then restart the MCP server."))

    reply, log = await runner.doctor(timeout)
    if "error" in reply:
        checks.append(_check("worker", "fail", f"{reply['error']['code']}: {reply['error']['message']}", SYNC_FIX))
    elif reply["result"].get("import_error"):
        checks.append(_check("build123d", "fail", f"import failed in the worker: {reply['result']['import_error']}",
                             SYNC_FIX + " build123d 0.13 needs Python 3.12 on Windows x64 or macOS arm64."))
    else:
        res = reply["result"]
        versions.update(build123d=res["build123d"], ocp=res["ocp"], lib3mf=res["lib3mf"])
        checks.append(_check("build123d", "ok", f"build123d {res['build123d']}, OCP {res['ocp']}, "
                                                f"lib3mf {res['lib3mf']}"))
        good = abs(res["box_volume"] - 1000) < 1e-6
        checks.append(_check("worker_build", "ok" if good else "fail", f"10 mm test cube volume {res['box_volume']:g}",
                             None if good else SYNC_FIX))

    worst = "fail" if any(c["status"] == "fail" for c in checks) else \
        "warn" if any(c["status"] == "warn" for c in checks) else "ok"
    return {"status": worst, "checks": checks, "versions": versions, "log": log}
