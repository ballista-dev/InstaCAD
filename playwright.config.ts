import { defineConfig, devices } from '@playwright/test';

import { randomBytes } from 'node:crypto';
import { chmodSync, copyFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

// Control-port token for e2e/serve.py. Set once here; the test workers inherit it from this process.
process.env.INSTACAD_E2E_TOKEN ||= randomBytes(24).toString('base64url');

// cmd.exe does not run a relative path with forward slashes, so build a native path.
const python = process.platform === 'win32' ? join('.venv', 'Scripts', 'python.exe') : '.venv/bin/python';

// 008: every e2e run uses a fake slicer (never a real one, never the default app) at a path with a space and ñ. The
// server reads INSTACAD_SLICER when it starts; the fake writes its arguments to FAKE_SLICER_LOG.
process.env.INSTACAD_E2E_SLICER_DIR ||= mkdtempSync(join(tmpdir(), 'instacad e2e slicer ñ-'));
const slicerDir = process.env.INSTACAD_E2E_SLICER_DIR;
copyFileSync(join(__dirname, 'tests', 'fixtures', 'fake_slicer.py'), join(slicerDir, 'fake_slicer.py'));
const venvPython = resolve(__dirname, python);
const shim = join(slicerDir, process.platform === 'win32' ? 'fake slicer.cmd' : 'fake slicer');
if (process.platform === 'win32') writeFileSync(shim, `@"${venvPython}" "%~dp0fake_slicer.py" %*\r\n`);
else { writeFileSync(shim, `#!/bin/sh\nexec "${venvPython}" "$(dirname "$0")/fake_slicer.py" "$@"\n`); chmodSync(shim, 0o755); }

// e2e/serve.py is the single MCP client of instacad-mcp and opens a test-only control port (spec 002, T5).
export default defineConfig({
  testDir: 'e2e',
  reporter: 'list',
  workers: 1, // every test shares the one server process and its viewer state
  timeout: 60_000,
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
  webServer: {
    command: `${python} e2e/serve.py`,
    url: 'http://127.0.0.1:47890/info', // 403 without the token still counts as up
    env: { ...process.env, INSTACAD_E2E_TOKEN: process.env.INSTACAD_E2E_TOKEN!, INSTACAD_SLICER: shim,
      FAKE_SLICER_LOG: join(slicerDir, 'argv.json') } as Record<string, string>,
    timeout: 120_000,
    reuseExistingServer: false,
    stdout: 'pipe',
  },
});
