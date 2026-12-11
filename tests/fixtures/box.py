from build123d import *

PARAMS = {"width": 40.0, "depth": 30.0, "height": 20.0}


def build(p):
    return {"body": Box(p["width"], p["depth"], p["height"])}
