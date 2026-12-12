"""Spec 034 R3, R4: read pytest JUnit XML from a CI run.

    python scripts/check_junit.py results.xml [--required tests/fast_required.txt]

Writes the failed tests and the 15 slowest to the job summary ($GITHUB_STEP_SUMMARY, else stdout). With --required,
exits 1 when a named test did not run or was skipped (so the fast tier cannot lose a cross-platform check silently).
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def node_id(case: ET.Element) -> str:
    """tests.test_runner + test_x[a] -> tests/test_runner.py::test_x[a] (module-level tests, as in this repo)."""
    return case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "")


def read(path: Path) -> list[dict]:
    rows = []
    for case in ET.parse(path).getroot().iter("testcase"):
        state = "passed"
        for tag in ("failure", "error", "skipped"):
            if case.find(tag) is not None:
                state = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
        rows.append({"id": node_id(case), "time": float(case.get("time") or 0), "state": state})
    return rows


def required_ids(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("xml", type=Path)
    ap.add_argument("--required", type=Path)
    args = ap.parse_args(argv)
    if not args.xml.is_file():  # pytest did not finish: a setup step failed or the job hit its time limit
        print(f"{args.xml}: no JUnit XML (pytest did not finish)")
        return 1
    rows = read(args.xml)
    by_id = {r["id"]: r for r in rows}
    bad = [r for r in rows if r["state"] in ("failed", "error")]
    lines = [f"### {args.xml.name}: {len(rows)} tests, {len(bad)} failed, "
             f"{sum(r['state'] == 'skipped' for r in rows)} skipped", ""]
    if bad:
        lines += ["Failed:", ""] + [f"- `{r['id']}`" for r in bad] + [""]
    lines += ["Slowest:", ""] + [f"- {r['time']:.1f} s `{r['id']}`"
                                 for r in sorted(rows, key=lambda r: -r["time"])[:15]]
    missing = []
    if args.required:
        # skipped, absent, or an error (a setup error: the test body did not run); a failure did run and fails pytest
        missing = [t for t in required_ids(args.required)
                   if by_id.get(t, {}).get("state") in (None, "skipped", "error")]
        if missing:
            lines += ["", "Required tests that did not run or were skipped:", ""] + [f"- `{t}`" for t in missing]
    text = "\n".join(lines) + "\n"
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
