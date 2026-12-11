"""Spec 019 R2.b: prints one line per build, so a test can count the builds of one call."""

from build123d import *

PARAMS = {}


def build(p):
    print("BUILD-MARK")
    return {"body": Box(30, 20, 10)}
