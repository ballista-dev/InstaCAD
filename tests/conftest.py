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


@pytest.fixture(scope="session")
def runner():
    """The server's Runner, shared by the session so tests share one warm spare worker."""
    from instacad.server import runner as r

    r.start_spare()
    yield r
    r.close()
