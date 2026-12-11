"""031 R3: a library INFO record, the model's own warning and print."""
import logging

from build123d import Box

PARAMS = {}


def build(p):
    logging.getLogger("build123d").info("lib-info")
    logging.warning("own-warning")
    print("own-print")
    return {"box": Box(10, 10, 10)}
