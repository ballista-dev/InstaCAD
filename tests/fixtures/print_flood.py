import ctypes
import os
import sys

from build123d import Box

PARAMS = {"mb": 10}


def build(p):
    line = "x" * 1023
    for _ in range(p["mb"] * 1024):
        print(line)
    # Native-level writes: CRT fd and (on Windows) the Win32 std handle.
    os.write(1, b"FD-WRITE\n")
    if sys.platform == "win32":
        k32 = ctypes.windll.kernel32
        written = ctypes.c_ulong()
        k32.WriteFile(k32.GetStdHandle(-11), b"WIN32-WRITE\n", 12, ctypes.byref(written), None)
    return Box(1, 1, 1)
