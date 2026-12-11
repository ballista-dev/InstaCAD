import ctypes
import os
import sys

from build123d import Box

PARAMS = {}


def build(p):
    print("PY-STDOUT")
    print("PY-STDERR", file=sys.stderr)
    os.write(1, b"FD-WRITE\n")
    if sys.platform == "win32":
        k32 = ctypes.windll.kernel32
        written = ctypes.c_ulong()
        k32.WriteFile(k32.GetStdHandle(-11), b"WIN32-WRITE\n", 12, ctypes.byref(written), None)
    return Box(1, 1, 1)
