import atexit
import shutil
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
