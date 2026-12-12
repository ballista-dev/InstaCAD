"""Spec 051 R7: write the server's tools/list result as JSON, as a client gets it over stdio.

    uv run python scripts/dump_tools.py tools.json

Prints the UTF-8 size of the compact JSON of the tools (the number R7 limits).
"""

import json
import sys

import anyio
from mcp import Client, StdioServerParameters


async def dump(path: str) -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "instacad.server"])
    async with Client(params) as c:
        tools = (await c.list_tools()).tools
    data = {"tools": [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return len(json.dumps(data["tools"], separators=(",", ":")).encode("utf-8"))


if __name__ == "__main__":
    print(anyio.run(dump, sys.argv[1]))
