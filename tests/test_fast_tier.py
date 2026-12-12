"""Spec 034 R1.c: every test named in fast_required.txt exists and is in the fast tier, so a rename or a lost mark
cannot drop a cross-platform check out of `pytest -m fast` silently."""

import subprocess
import sys
from pathlib import Path

from conftest import fast_required

ROOT = Path(__file__).parent.parent


def test_required_tests_are_in_the_fast_tier():
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "fast", "-p", "no:cacheprovider"],
                         cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    collected = {line.strip() for line in out.stdout.splitlines() if "::" in line}
    required = fast_required()
    assert required and len(required) == len(set(required))
    missing = [t for t in required if t not in collected]
    assert not missing, f"named in tests/fast_required.txt but not collected with -m fast: {missing}"
    for module in ("test_runner.py", "test_mcp_session.py", "test_viewer_server.py", "test_tools.py", "test_plugins.py"):
        assert any(t.startswith(f"tests/{module}::") for t in collected), module


def test_check_junit_finds_a_skipped_or_missing_required_test(tmp_path, monkeypatch):
    """034 R3: the CI step fails when a required test was skipped or did not run, and passes when all ran."""
    import importlib.util

    summary = tmp_path / "summary.md"  # never the real CI job summary (code review 1)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    spec = importlib.util.spec_from_file_location("check_junit", ROOT / "scripts" / "check_junit.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    required = tmp_path / "required.txt"
    required.write_text("# comment\ntests/test_a.py::test_one\ntests/test_a.py::test_two[x]\n", encoding="utf-8")

    def xml(two: str) -> str:
        path = tmp_path / "r.xml"
        path.write_text('<testsuites><testsuite><testcase classname="tests.test_a" name="test_one" time="1.5"/>'
                        f'{two}</testsuite></testsuites>', encoding="utf-8")
        return str(path)

    ran = '<testcase classname="tests.test_a" name="test_two[x]" time="0.1"/>'
    skipped = '<testcase classname="tests.test_a" name="test_two[x]" time="0"><skipped message="no node"/></testcase>'
    failed = '<testcase classname="tests.test_a" name="test_two[x]" time="0"><failure message="boom"/></testcase>'
    assert check.main([xml(ran), "--required", str(required)]) == 0
    assert check.main([xml(skipped), "--required", str(required)]) == 1
    assert check.main([xml(""), "--required", str(required)]) == 1
    assert check.main([xml(failed), "--required", str(required)]) == 0  # a failure fails the pytest step itself
    assert "`tests/test_a.py::test_two[x]`" in summary.read_text(encoding="utf-8")
    errored = '<testcase classname="tests.test_a" name="test_two[x]" time="0"><error message="fixture"/></testcase>'
    assert check.main([xml(errored), "--required", str(required)]) == 1  # a setup error: the body did not run
    assert check.main([str(tmp_path / "absent.xml"), "--required", str(required)]) == 1  # pytest never finished
