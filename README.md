# InstaCAD

[![ballista-dev/InstaCAD MCP server](https://glama.ai/mcp/servers/ballista-dev/InstaCAD/badges/score.svg)](https://glama.ai/mcp/servers/ballista-dev/InstaCAD)

An AI-native mini-CAD. You ask your agent (Claude Code or Codex) for a part. The agent writes a
[build123d](https://build123d.readthedocs.io/) model through the InstaCAD MCP server, checks it, and shows it in a 3D
viewer on your machine. You point at a face, drag a slider or move a part, and the agent sees what you did.

<!-- mcp-name: io.github.ballista-dev/instacad -->

![InstaCAD: the agent builds a rover, you pick a face, the agent reads it](https://raw.githubusercontent.com/ballista-dev/InstaCAD/main/docs/media/demo.gif)

- Real CAD: build123d on OpenCascade. Exact sizes, valid closed solids, STEP, STL and 3MF export.
- A shared view: your pick (part, face or edge) goes to the agent with `get_selection`; the agent's changes show up
  live. Every change is a snapshot you can undo or restore.
- Ready to print: print checks per part, bought parts (motors, batteries) kept out of the print, one click to your
  slicer.
- Open source, [MIT License](https://github.com/ballista-dev/InstaCAD/blob/main/LICENSE). Tested on Windows. macOS and
  Ubuntu run the full test suite in CI; Linux is best effort.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) on PATH. uv gets Python 3.12 and InstaCAD
from [PyPI](https://pypi.org/project/instacad/) for you.

**1. Warm up (once).** The first start downloads build123d and OpenCascade (about 300 MB). Run it once in a terminal
so you see the progress, and your agent does not time out waiting for it:

```sh
uvx --python 3.12 --from instacad==0.4.0 instacad-mcp --version
```

**2. Add it to your agent.**

<details open>
<summary><b>Claude Code</b> (plugin: the server and the InstaCAD skill)</summary>

```sh
claude plugin marketplace add ballista-dev/InstaCAD
claude plugin install instacad@instacad
```

Start a new Claude Code session (restart it if uv was installed while it was open). Approve the InstaCAD tools
when Claude Code asks.
</details>

<details>
<summary><b>Codex</b> (desktop app, CLI or IDE extension)</summary>

```sh
codex plugin marketplace add ballista-dev/InstaCAD
codex plugin add instacad@instacad
```

Restart Codex (the app or the CLI) after you install uv or the plugin, so it finds `uvx`. To let the InstaCAD
tools run without a prompt each time, set `default_tools_approval_mode = "approve"` under
`[plugins."instacad@instacad".mcp_servers.instacad]` in `~/.codex/config.toml`, or approve them in the app.

Or add only the server, without the skill, and give it time to start (`startup_timeout_sec = 60` under
`[mcp_servers.instacad]` in `~/.codex/config.toml`):

```sh
codex mcp add instacad -- uvx --python 3.12 --from instacad==0.4.0 instacad-mcp
```

`codex exec` (non-interactive) cannot approve tool calls yet.
</details>

<details>
<summary><b>Any other MCP client</b> (stdio)</summary>

The command is `uvx --python 3.12 --from instacad==0.4.0 instacad-mcp`. For example,
in a client that reads `mcpServers`:

```json
{
  "mcpServers": {
    "instacad": {
      "command": "uvx",
      "args": ["--python", "3.12", "--from", "instacad==0.4.0", "instacad-mcp"]
    }
  }
}
```

Give model files as absolute paths. Ask the agent to call `open_viewer`, then open the URL it returns.
</details>

## Try it

Open your agent in an empty folder and ask:

> Use InstaCAD. Make rover.py: a small rover with a chassis, 4 wheels, 2 axles, a bumper, a battery and a motor.
> Mark the battery and the motor as bought. Build it, check it for printing, and show me the viewer.

Then pick a face in the viewer and ask: *"Make this face 10 mm longer."*

In the Codex desktop app the viewer opens by itself in the in-app browser. In Claude Code and the Codex CLI the agent
gives you a URL like `http://127.0.0.1:47800/?t=<token>`; open it in a browser.

## The viewer

![The InstaCAD viewer with the robot arm example](https://raw.githubusercontent.com/ballista-dev/InstaCAD/main/docs/media/viewer-overview.png)

- **Left:** Parts, Joints, References and the History tree (undo, redo, restore any step, also undone branches).
- **Right:** Params (edit sizes, joint preview sliders), Part, Joints, Checks, BOM.
- **Top:** Select, Move, Rotate, Scale, Measure, and Pick Part / Face / Edge.
- **Bottom:** zoom, Fit, view presets, Shaded / Wireframe / X-ray, Grid, Snap, Explode, Fullscreen.

The URL holds a random token. The server listens on 127.0.0.1 only.

## Tools

| Tool | What it does |
|---|---|
| `run_model` | Build a model file; parts with size, volume, valid, closed, kind and mass |
| `render_image` | A PNG in one of 7 views, with a legend and a scale bar |
| `measure`, `inspect` | Sizes, volume, area, distance; any build123d expression on the parts |
| `export` | STL, 3MF or STEP, one file per part; or the bill of materials as CSV |
| `bom`, `mass_properties` | Bill of materials; mass, center of mass and inertia |
| `open_viewer`, `get_selection` | The viewer URL; your current pick |
| `set_params`, `set_placement`, `set_joints` | Change sizes, part positions and joint values in the file |
| `history`, `undo`, `redo`, `restore` | The snapshot tree of every change |
| `list_standard_parts` | SG90, MG996R, NEMA17 and bd_warehouse parts |
| `import_file`, `set_reference` | STEP as editable solids, STL as a placed reference |
| `check`, `check_printable`, `check_interference`, `send_to_slicer` | Print checks and overlapping parts in one call (or each alone); a 3MF of the printed parts in your slicer |
| `doctor` | Checks the environment and the viewer |

The model file format: [`docs/MODEL_FORMAT.md`](https://github.com/ballista-dev/InstaCAD/blob/main/docs/MODEL_FORMAT.md).
All features: [`docs/FEATURES.md`](https://github.com/ballista-dev/InstaCAD/blob/main/docs/FEATURES.md). How it works:
[`docs/ARCHITECTURE.md`](https://github.com/ballista-dev/InstaCAD/blob/main/docs/ARCHITECTURE.md).

## Safety

Model files are Python. They run with your permissions, in a separate worker process. The worker keeps crashes and
hangs away from the server; it is not a security sandbox. Only open model files you trust.

## Develop

Clone the repo and see [`CONTRIBUTING.md`](https://github.com/ballista-dev/InstaCAD/blob/main/CONTRIBUTING.md): `uv sync`,
the tests, and the local plugin build (`scripts/plugins.py`). Every change follows a spec in `docs/specs/`.
