"""Fake slicer for spec 008 tests. Never a real slicer.

Run as ``python fake_slicer.py <file>`` (through a .cmd shim). It floods stdout and stderr with 1 MB each (the
launch must send them to the null device), then writes its argv as JSON to ``$FAKE_SLICER_LOG`` (default:
``argv.json`` next to this script). The record is written last, through a rename, so a poller that sees it sees
the whole record and knows the flood is done.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main() -> int:
    chunk = "x" * 1023 + "\n"
    for stream in (sys.stdout, sys.stderr):
        try:
            for _ in range(1024):
                stream.write(chunk)
            stream.flush()
        except (OSError, ValueError, AttributeError):
            pass  # no stream at all is also fine for a detached process
    log = Path(os.environ.get("FAKE_SLICER_LOG") or Path(__file__).with_name("argv.json"))
    tmp = log.with_name(log.name + ".tmp")
    tmp.write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
    os.replace(tmp, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
