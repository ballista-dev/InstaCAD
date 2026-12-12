import atexit
import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Every InstaCAD call on a model writes its history next to it (spec 003), so tests use copies of the repo's
# example and fixture models in a temp folder and never write `.instacad/` into the repo.
_ROOT = Path(__file__).parent.parent
COPIES = Path(tempfile.mkdtemp(prefix="instacad-tests-"))
EXAMPLES = COPIES / "examples"
FIX = COPIES / "fixtures"
shutil.copytree(_ROOT / "examples", EXAMPLES)
shutil.copytree(_ROOT / "tests" / "fixtures", FIX)
atexit.register(shutil.rmtree, COPIES, True)


# Spec 034 R1: the fast tier (`pytest -m fast`): every test of these modules (no worker process), plus the tests named
# in fast_required.txt (what differs between Windows, Linux and macOS).
FAST_MODULES = {"test_rewrite.py", "test_params.py", "test_joints_math.py", "test_printing.py", "test_history.py",
                "test_package.py", "test_fast_tier.py",
                "test_tool_definitions.py"}
FAST_REQUIRED = Path(__file__).with_name("fast_required.txt")


def fast_required() -> list[str]:
    lines = FAST_REQUIRED.read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


@pytest.hookimpl(tryfirst=True)  # before pytest's own -m deselection reads the marks
def pytest_collection_modifyitems(config, items):
    required = set(fast_required())
    for item in items:
        if item.path.name in FAST_MODULES or item.nodeid in required:
            item.add_marker(pytest.mark.fast)


def shim(path: Path, script: Path, *args: str) -> Path:
    """Spec 034 R6: a launcher at `path` (no extension) that runs `python script *args <its own arguments>`: a .cmd on
    Windows, an executable shell script elsewhere. Returns the launcher's path."""
    if sys.platform == "win32":
        out = path.with_name(path.name + ".cmd")
        # %~dp0 (the shim's own folder): cmd.exe reads the file in the OEM code page, so a non-ASCII folder name
        # written into it would break.
        target = f"%~dp0{script.name}" if script.parent == path.parent else str(script)
        out.write_text(f'@"{sys.executable}" "{target}" {" ".join(args)} %*\r\n', encoding="utf-8", newline="")
    else:
        out = path
        out.write_text(f'#!/bin/sh\nexec {shlex.join([sys.executable, str(script), *args])} "$@"\n', encoding="utf-8")
        out.chmod(0o755)
    return out


@pytest.fixture
def anyio_backend():
    return "asyncio"


# Spec 031: build tools reply compact by default. Tests written for the full result see what detail="full" gives;
# the compact result is tested in these modules only.
COMPACT_TESTS = {"test_compact", "test_check"}


@pytest.fixture(autouse=True)
def _full_results(request, monkeypatch):
    if request.module.__name__ in COMPACT_TESTS:
        return
    from instacad import server

    monkeypatch.setattr(server, "compact", lambda out, scene: out)


@pytest.fixture(scope="session")
def runner():
    """The server's Runner, shared by the session so tests share one warm spare worker."""
    from instacad.server import runner as r

    r.start_spare()
    yield r
    r.close()
