import sys
import time
from pathlib import Path

import anyio
import pytest

from instacad.runner import LOG_LIMIT, Runner

pytestmark = pytest.mark.anyio
FIX = Path(__file__).parent / "fixtures"


def warm(r: Runner) -> None:
    """Wait until the spare has imported build123d, as it has between agent calls."""
    r.start_spare()
    assert r._spare.wait_ready(60)


def model(dir: Path, body: str, name: str = "m.py") -> Path:
    path = dir / name
    path.write_text("from build123d import *\nPARAMS = {}\n" + body, encoding="utf-8")
    return path


async def test_box_build_and_revision(runner):
    out = await runner.run(FIX / "box.py")
    assert "error" not in out, out
    (part,) = out["result"]["parts"]
    assert part["name"] == "body"
    assert part["bbox"]["size"] == pytest.approx([40, 30, 20])
    assert part["volume"] == pytest.approx(24000)
    assert (part["solids"], part["valid"], part["closed"]) == (1, True, True)
    assert out["params"] == {"width": 40.0, "depth": 30.0, "height": 20.0}

    wide = await runner.run(FIX / "box.py", params={"width": 50})
    assert wide["result"]["parts"][0]["bbox"]["size"][0] == pytest.approx(50)
    assert wide["params"]["width"] == 50.0
    assert wide["revision"] != out["revision"]


async def test_revision_follows_file_edits_and_expect_revision(tmp_path, runner):
    path = model(tmp_path, "def build(p):\n    return Box(1, 1, 1)\n")
    r = runner
    first = await r.run(path)
    assert (await r.run(path, expect_revision=first["revision"]))["revision"] == first["revision"]
    path.write_text(path.read_text() + "# edited\n", encoding="utf-8")
    second = await r.run(path, expect_revision=first["revision"])
    assert second["error"]["code"] == "stale_revision"
    assert second["revision"] != first["revision"]


async def test_syntax_error_line(runner):
    out = await runner.run(FIX / "syntax_error.py")
    assert out["error"]["code"] == "syntax" and out["error"]["line"] == 7


async def test_params_errors(runner):
    r = runner
    assert (await r.run(FIX / "box.py", params={"wide": 1}))["error"]["code"] == "params"
    assert (await r.run(FIX / "box.py", params={"width": "wide"}))["error"]["code"] == "params"
    assert (await r.run(FIX / "box.py", timeout=0))["error"]["code"] == "params"
    assert (await r.run(FIX / "box.py", timeout=601))["error"]["code"] == "params"


async def test_build_exception_has_model_line(runner):
    out = await runner.run(FIX / "raises.py")
    assert out["error"] == {"code": "build", "message": "ValueError: boom", "line": 7}


@pytest.mark.parametrize("ret, words", [
    ("None", "None"),
    ("{}", "empty dict"),
    ("Box(1, 1, 1).faces()[0]", "Face"),
    ("Solid(Shell(Box(1, 1, 1).faces()[:1]))", "zero volume"),
    ('{"bad name": Box(1, 1, 1)}', "bad name"),
    ('{"a": 3}', "int"),
])
async def test_bad_result(tmp_path, ret, words, runner):
    out = await runner.run(model(tmp_path, f"def build(p):\n    return {ret}\n"))
    assert out["error"]["code"] == "bad_result", out
    assert words in out["error"]["message"]


async def test_missing_build_function(tmp_path, runner):
    out = await runner.run(model(tmp_path, "x = 1\n"))
    assert out["error"]["code"] == "build"


async def test_missing_file(tmp_path, runner):
    assert (await runner.run(tmp_path / "nope.py"))["error"]["code"] == "path"


async def test_path_with_space_and_non_ascii(tmp_path, runner):
    d = tmp_path / "mödel dir"
    d.mkdir()
    out = await runner.run(model(d, "def build(p):\n    return Box(2, 2, 2)\n", "bóx.py"))
    assert out["result"]["parts"][0]["volume"] == pytest.approx(8)


async def test_timeout_then_next_call_works(runner):
    r = runner
    warm(r)
    t = time.perf_counter()
    out = await r.run(FIX / "hang.py", timeout=2)
    assert out["error"]["code"] == "timeout"
    assert time.perf_counter() - t <= 3
    assert "result" in await r.run(FIX / "box.py")


@pytest.mark.parametrize("name, code", [("sys_exit.py", 3), ("os_exit.py", 1)])
async def test_worker_death(name, code, runner):
    r = runner
    out = await r.run(FIX / name)
    assert out["error"]["code"] == "worker_died"
    assert f"code {code}" in out["error"]["message"]
    assert "result" in await r.run(FIX / "box.py")


async def test_print_flood_log_is_cut(runner):
    out = await runner.run(FIX / "print_flood.py")
    assert "result" in out, out
    assert len(out["log"].encode()) <= LOG_LIMIT + 100
    assert "log cut" in out["log"]


async def test_native_output_is_captured(runner):
    out = await runner.run(FIX / "native_output.py")
    for marker in ("PY-STDOUT", "PY-STDERR", "FD-WRITE") + (("WIN32-WRITE",) if sys.platform == "win32" else ()):
        assert marker in out["log"]


async def test_result_size_cap_is_a_setting():
    small = Runner(max_result_bytes=100)
    try:
        out = await small.run(FIX / "box.py")
    finally:
        small.close()
    assert out["error"]["code"] == "too_large"


async def test_one_worker_at_a_time(tmp_path, runner):
    marks = tmp_path / "marks.txt"
    body = f"""import time
def build(p):
    with open({str(marks)!r}, "a") as f:
        start = time.time()
        time.sleep(0.5)
        f.write(f"{{start}} {{time.time()}}" + chr(10))
    return Box(1, 1, 1)
"""
    path = model(tmp_path, body)
    r = runner
    results = []

    async def one():
        results.append(await r.run(path))

    async with anyio.create_task_group() as tg:
        for _ in range(3):
            tg.start_soon(one)
    assert all("result" in x for x in results), results
    spans = sorted(tuple(map(float, line.split())) for line in marks.read_text().splitlines())
    assert len(spans) == 3
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))


async def test_server_process_never_imports_ocp(runner):
    await runner.run(FIX / "box.py")
    loaded = [m for m in sys.modules if m.split(".")[0] in ("OCP", "build123d")]
    assert loaded == []


async def test_cold_and_warm_timing(runner):
    fresh = Runner()
    try:
        t = time.perf_counter()
        assert "result" in await fresh.run(FIX / "box.py")
        cold = time.perf_counter() - t
    finally:
        fresh.close()
    warm(runner)
    t = time.perf_counter()
    assert "result" in await runner.run(FIX / "box.py")
    warm_s = time.perf_counter() - t
    print(f"box build: cold {cold:.2f} s, warm {warm_s:.2f} s")
    assert warm_s < cold


async def test_broken_spare_is_replaced(runner):
    runner.start_spare()
    runner._spare.proc.kill()
    runner._spare.proc.join()
    out = await runner.run(FIX / "box.py")
    assert "result" in out, out


async def test_user_timeout_excludes_startup(runner):
    # box.py imports build123d (~3 s cold); the spare has done that, so a 2 s timeout is enough.
    warm(runner)
    out = await runner.run(FIX / "box.py", timeout=2)
    assert "result" in out, out


def test_close_kills_the_spare():
    r = Runner()
    r.start_spare()
    proc = r._spare.proc
    r.close()
    assert not proc.is_alive()


async def test_part_names_differing_by_case(tmp_path, runner):
    out = await runner.run(model(tmp_path, 'def build(p):\n    return {"body": Box(1, 1, 1), "BODY": Box(2, 2, 2)}\n'))
    assert out["error"]["code"] == "bad_result"
    assert "'body'" in out["error"]["message"] and "'BODY'" in out["error"]["message"]


async def test_endless_output_is_stopped(runner):
    t = time.perf_counter()
    out = await runner.run(FIX / "print_forever.py", timeout=120)
    assert out["error"]["code"] == "too_large" and "output" in out["error"]["message"]
    assert time.perf_counter() - t < 60
    assert "result" in await runner.run(FIX / "box.py")
