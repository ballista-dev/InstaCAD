// Spec 018: the docs screenshots. Same server as the e2e tests (e2e/serve.py), its own folder and project.
//   make:    npx playwright test -c playwright.shots.config.ts --update-snapshots
//   compare: npx playwright test -c playwright.shots.config.ts
// The shots compare their PNG bytes with docs/media/<id>.png (docs/media/shots/guard.ts, matchFile).
import { defineConfig, devices } from '@playwright/test';

import base from './playwright.config';

export default defineConfig({
  ...base,
  testDir: 'docs/media/shots',
  outputDir: 'test-results/shots',
  reporter: 'list',
  updateSnapshots: 'none', // R2: compare mode by default; a missing file fails and is not written
  globalSetup: './docs/media/shots/setup.ts',
  globalTeardown: './docs/media/shots/teardown.ts',
  projects: [{
    name: 'shots',
    use: {
      ...devices['Desktop Chrome'], viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1, timezoneId: 'UTC',
      trace: 'off', screenshot: 'off', video: 'off', // they would record the token URL (R7)
    },
  }],
});
