// Spec 032 R7: the README demo video (docs/media/demo/demo.spec.ts). Same server as the e2e tests (e2e/serve.py).
//   npx playwright test -c playwright.demo.config.ts
//   uv run --no-sync python scripts/make_demo_gif.py
import { defineConfig, devices } from '@playwright/test';

import base from './playwright.config';

export default defineConfig({
  ...base,
  testDir: 'docs/media/demo',
  outputDir: 'test-results/demo',
  reporter: 'list',
  projects: [{
    name: 'demo',
    use: {
      ...devices['Desktop Chrome'], viewport: { width: 1440, height: 810 }, deviceScaleFactor: 1,
      trace: 'off', screenshot: 'off', video: { mode: 'on', size: { width: 1440, height: 810 } },
    },
  }],
});
