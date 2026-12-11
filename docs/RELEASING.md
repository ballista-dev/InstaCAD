# Releasing InstaCAD

A release puts one version on PyPI, points the plugin marketplaces at it, and updates the MCP Registry. The order
matters: the marketplaces read `main`, so `main` must never name a version that PyPI does not have yet.

## Steps

1. **Version.** Bump `version` in `pyproject.toml` and both `version` fields in `server.json`. Run `uv lock`.
2. **Plugin files.** `uv run python scripts/plugins.py build --public` (writes `.claude-plugin/`, `.agents/plugins/`,
   `plugins/instacad/` with `--from instacad==<version>`). Update the version in the README install lines.
3. **Checks.** `uv run --no-sync pytest -q tests/test_package.py tests/test_plugins.py`, and the full suites if code
   changed (see `docs/TESTING.md`).
4. **Commit and tag, push the tag only.** `git commit`, `git tag -a v<version>`, `git push origin refs/tags/v<version>`.
   Do not push `main` yet.
5. **Release run.** Actions → `release` → Run workflow, branch `main`, tag `v<version>`. The build job checks the tag
   against the package version and installs the wheel outside the checkout.
6. **Approve.** The publish job waits on the `pypi` environment: Review deployments → `pypi` → Approve and deploy.
7. **Check PyPI.** `uvx --refresh --python 3.12 --from instacad==<version> instacad-mcp --version` must print the new
   version. Right after the upload the index can lag a minute or two; `--refresh` and a retry fix that.
8. **Push `main`.** Now the marketplaces switch to the new version. Check one marketplace install in a throwaway config
   folder (`CLAUDE_CONFIG_DIR=<temp>` for Claude Code, `CODEX_HOME=<temp>` for Codex).
9. **MCP Registry.** `mcp-publisher publish` from the repo root (it reads `server.json`). Log in again with
   `mcp-publisher login github` if the token expired.

## Known problems

- **No "Review deployments" button, run stuck in "queued".** Seen on the first run against a new `pypi` environment:
  the deployment showed "waiting" but no approval request existed. Cancel the run and start it again; the second run
  asked for approval normally.
- **`uvx` cannot find the new version** right after the upload: PyPI's index lag. Use `--refresh`, wait, retry.
- **Plugins do not update** after a release: Claude Code and Codex refresh an installed plugin only when its version
  changes, so every release bumps the version.
- **The `docker` workflow must stay green** on `main`: Glama rebuilds the server from the Dockerfile on new commits.
