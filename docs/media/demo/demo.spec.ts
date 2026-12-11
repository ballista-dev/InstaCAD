// Spec 032 R7: the README demo. The viewer and every tool call are real (the e2e server, e2e/serve.py); the agent
// chat on the left is a reenacted script, labelled as such. Make it with:
//   npx playwright test -c playwright.demo.config.ts
//   uv run --no-sync python scripts/make_demo_gif.py      (the newest video -> docs/media/demo.gif)
import { expect, test, type Frame, type Page } from '@playwright/test';
import { copyFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { call, ROOT, viewerUrl } from '../../../e2e/helpers';

const W = 1440;
const H = 810;
const CHAT = 400;

const STAGE = `<!doctype html><html><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; }
  body { margin: 0; width: ${W}px; height: ${H}px; display: flex; font: 14px/1.45 "Segoe UI", system-ui, sans-serif;
         background: #f6f5f2; color: #1d1d1f; overflow: hidden; }
  #chat { width: ${CHAT}px; height: 100%; display: flex; flex-direction: column; border-right: 1px solid #ddd9d0; }
  #chat header { padding: 12px 16px; font-weight: 600; border-bottom: 1px solid #ddd9d0; display: flex;
                 justify-content: space-between; align-items: baseline; }
  #chat header small { font-weight: 400; color: #7a776f; font-size: 12px; }
  #log { flex: 1; padding: 14px 16px; overflow: hidden; display: flex; flex-direction: column; gap: 10px;
         justify-content: flex-end; }
  .you { align-self: flex-end; background: #1d1d1f; color: #fff; padding: 8px 12px; border-radius: 14px;
         max-width: 86%; }
  .agent { align-self: flex-start; max-width: 96%; }
  .tool { align-self: flex-start; font: 12.5px/1.4 ui-monospace, Consolas, monospace; color: #3b5bdb;
          background: #e9edfb; padding: 4px 8px; border-radius: 6px; }
  .tool b { color: #1d1d1f; font-weight: 600; }
  #compose { margin: 12px 16px 16px; padding: 10px 12px; border: 1px solid #ddd9d0; border-radius: 12px;
             background: #fff; min-height: 42px; color: #1d1d1f; }
  #compose:empty::before { content: "Ask your agent"; color: #aaa69c; }
  iframe { flex: 1; height: 100%; border: 0; background: #fff; }
</style></head><body>
  <section id="chat"><header>Agent <small>reenacted session · real viewer</small></header>
    <div id="log"></div><div id="compose"></div></section>
  <iframe id="viewer"></iframe>
</body></html>`;

async function say(page: Page, cls: 'you' | 'agent' | 'tool', html: string) {
  await page.evaluate(([c, h]) => {
    const d = document.createElement('div');
    d.className = c;
    d.innerHTML = h;
    document.getElementById('log')!.append(d);
  }, [cls, html] as const);
}

/** Type into the compose box at a human pace, then send it as the user's message. */
async function ask(page: Page, text: string) {
  for (let i = 1; i <= text.length; i += 3) {
    await page.evaluate((t) => { document.getElementById('compose')!.textContent = t; }, text.slice(0, i));
    await page.waitForTimeout(28);
  }
  await page.waitForTimeout(350);
  await page.evaluate(() => { document.getElementById('compose')!.textContent = ''; });
  await say(page, 'you', text);
  await page.waitForTimeout(500);
}

async function generation(frame: Frame, g: number) {
  await frame.waitForFunction((n) => (window as any).__instacad?.page.generation >= n, g, { timeout: 60_000 });
}

test('README demo: build a rover, check it, pick a face, change it', async ({ page }) => {
  test.setTimeout(180_000);
  const dir = mkdtempSync(join(tmpdir(), 'instacad-demo-'));
  const rover = join(dir, 'rover.py');
  copyFileSync(join(ROOT, 'docs', 'media', 'demo', 'rover.py'), rover);

  await page.setViewportSize({ width: W, height: H });
  await page.setContent(STAGE);
  await page.evaluate((u) => { (document.getElementById('viewer') as HTMLIFrameElement).src = u; }, await viewerUrl());
  const frame = (await (await page.locator('#viewer').elementHandle())!.contentFrame())!;
  await frame.waitForLoadState('load');
  await frame.waitForFunction(() => document.querySelector('#agent-status')?.getAttribute('data-state') === 'connected');
  await page.waitForTimeout(600);

  await ask(page, 'Make a small rover: chassis, 4 wheels, 2 axles, a bumper, a battery and a motor. '
    + 'The battery and the motor are bought. Build it and show me.');
  await say(page, 'agent', 'Writing <code>rover.py</code> with 10 parts.');
  await page.waitForTimeout(600);
  await say(page, 'tool', '<b>run_model</b> rover.py');
  const built = await call('run_model', { path: rover });
  expect(built.is_error).toBe(false);
  await generation(frame, built.result.generation);
  await frame.evaluate(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })));
  await say(page, 'agent', `Built: ${built.result.parts.length} parts, all valid closed solids.`);
  await page.waitForTimeout(1200);

  await say(page, 'tool', '<b>check_printable</b> rover.py');
  const checked = await call('check_printable', { path: rover });
  expect(checked.is_error).toBe(false);
  await frame.locator('#tab-checks').click();
  await say(page, 'agent', '8 printed parts fit the bed. Battery and motor are bought, so they stay out of the print.');
  await page.waitForTimeout(2200);
  await frame.locator('#tab-params').click();

  // The user picks the chassis top face in the viewer.
  // A point on the chassis top (z 24) in front of the motor, so nothing covers it.
  const top = await frame.evaluate(() => (window as any).__instacad.viewer.pointOnScreen([44, 20, 24]));
  await expect(frame.locator('[data-group="pick"] [data-value="face"]')).toHaveAttribute('aria-pressed', 'true');
  const box = (await page.locator('#viewer').boundingBox())!;
  await page.mouse.move(box.x + top.x - 60, box.y + top.y + 40, { steps: 12 });
  await page.mouse.move(box.x + top.x, box.y + top.y, { steps: 12 });
  await page.waitForTimeout(300);
  await page.mouse.click(box.x + top.x, box.y + top.y);
  await expect(frame.locator('#sel-title')).toHaveText('Selected: face of chassis');
  await page.waitForTimeout(900);

  await ask(page, 'Make this face 20 mm longer.');
  await say(page, 'tool', '<b>get_selection</b> → face of chassis, normal +Z, 100 × 60 mm');
  const sel = await call('get_selection');
  expect(sel.result.part).toBe('chassis');
  await page.waitForTimeout(700);
  await say(page, 'tool', '<b>set_params</b> chassis_length 100 → 120');
  const set = await call('set_params', { path: rover, values: { chassis_length: 120 } });
  expect(set.is_error).toBe(false);
  await generation(frame, set.result.generation);
  await say(page, 'agent', 'Done: the chassis is 120 mm long. Undo is one click in the History list.');
  await page.waitForTimeout(2500);

});
