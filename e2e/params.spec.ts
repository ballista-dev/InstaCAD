// Spec 004 T4: Params tab (R8.a), Part tab placement fields (R10.a), 409 (R11.a), a failed build and Undo (R12.a).
import { expect, test, type Page } from '@playwright/test';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const META_MODEL = `from build123d import *

PARAMS = {"width": 60.0, "kind": "a", "solid": True}
PARAMS_META = {"width": {"min": 10, "max": 200, "label": "Width"}, "kind": {"choices": ["a", "b"]}}


def build(p):
    if p["width"] > 150:
        raise ValueError("too wide")
    return {"body": Box(p["width"], 20, 10 if p["kind"] == "a" else 12)}
`;

function metaModel(): string {
  const path = join(mkdtempSync(join(tmpdir(), 'instacad-e2e-')), 'meta.py');
  writeFileSync(path, META_MODEL);
  return path;
}

function countPosts(page: Page, route: string) {
  const sent: string[] = [];
  page.on('request', (r) => { if (r.method() === 'POST' && r.url().endsWith(route)) sent.push(r.postData() ?? ''); });
  return sent;
}

const partSize = (page: Page, name: string) => page.evaluate(
  (n) => (window as any).__instacad.page.scene.parts.find((p: any) => p.name === n).bbox.size, name);

test('R8.a: Enter sends one request, the scene rebuilds and the history shows the edit by You', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  const panel = page.getByRole('tabpanel', { name: 'Params' });
  await expect(panel).toBeVisible(); // the default tab, as in the mock
  await expect(panel.getByRole('heading', { name: 'Parameters · PARAMS' })).toBeVisible();
  await expect(panel.locator('#params-note')).toHaveText('Edits rewrite PARAMS in box_lid.py and rebuild.');
  const labels = await panel.locator('#params-list label').allTextContents();
  expect(labels.slice(0, 3)).toEqual(['width', 'depth', 'height']); // file order
  const width = panel.getByLabel('width', { exact: true });
  await expect(width).toHaveValue('60.0');
  await expect(width.locator('xpath=following-sibling::span[@class="unit"]')).toHaveText('mm');

  const sent = countPosts(page, '/api/params');
  await width.fill('70');
  await width.press('Enter');
  await waitGeneration(page, out.result.generation + 1);
  await width.blur(); // leaving the field after Enter sends nothing more
  expect(sent).toHaveLength(1);
  expect(JSON.parse(sent[0]).values).toEqual({ width: 70 });
  expect((await partSize(page, 'box'))[0]).toBeCloseTo(70, 5);
  expect(readFileSync(model, 'utf8')).toContain('"width": 70.0,      # outside X');
  const last = page.locator('#history-list .step').last();
  await expect(last.locator('.step-label')).toHaveText('width 60.0 → 70.0');
  await expect(last.locator('.step-meta')).toContainText('You');

  // Overrides from the agent: the fields keep the file values and say so.
  await call('run_model', { path: model, params: { depth: 50 } });
  await expect(panel.locator('#params-trial')).toHaveText(
    'Trial values from the agent: depth = 50. Edits save the file values.');
  await expect(panel.getByLabel('depth', { exact: true })).toHaveValue('40.0');
});

test('011 R9.a: at 760 px the params keep one row per field, label left of its input', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await page.setViewportSize({ width: 760, height: 900 });
  await openViewer(page, out.result.generation);
  const panel = page.getByRole('tabpanel', { name: 'Params' });
  const width = panel.getByRole('spinbutton', { name: 'width', exact: true });
  const depth = panel.getByRole('spinbutton', { name: 'depth', exact: true });
  const a = (await width.boundingBox())!;
  const b = (await depth.boundingBox())!;
  expect(b.y).toBeGreaterThan(a.y + a.height - 1); // one field per row
  const label = (await panel.locator('#params-list label').first().boundingBox())!;
  expect(label.x + label.width).toBeLessThanOrEqual(a.x + 1); // label left of its input
  expect(Math.abs(label.y + label.height / 2 - (a.y + a.height / 2))).toBeLessThan(8); // same row
  await expect(panel.locator('#params-list .unit').first()).toBeVisible();
});

test('R8.a: a value below min shows an error and sends nothing; a select change sends one request', async ({ page }) => {
  const model = metaModel();
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  const panel = page.getByRole('tabpanel', { name: 'Params' });
  const sent = countPosts(page, '/api/params');
  const width = panel.getByLabel('Width', { exact: true });
  await expect(width).toHaveAttribute('min', '10');
  await width.fill('5');
  await width.press('Enter');
  await expect(panel.locator(`#${await width.getAttribute('aria-describedby')}`)).toHaveText('Must be at least 10.');
  await expect(width).toHaveAttribute('aria-invalid', 'true');
  await width.blur();
  expect(sent).toHaveLength(0);

  await expect(panel.getByLabel('solid', { exact: true })).toBeChecked();
  await panel.getByLabel('kind', { exact: true }).selectOption({ label: 'b' });
  await waitGeneration(page, out.result.generation + 1);
  expect(sent.map((b) => JSON.parse(b).values)).toEqual([{ kind: 'b' }]);
  expect(readFileSync(model, 'utf8')).toContain('"kind": "b"');
});

test('R11.a: a write with an old generation gets 409, writes nothing, and the page shows the server scene', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  // Keep the page on the old generation: its scene fetches fail while the agent rebuilds.
  let blocked = 0;
  await page.route('**/api/model', (route) => { blocked++; return route.abort(); });
  const next = await call('run_model', { path: model, params: { height: 30 } });
  await expect.poll(() => blocked).toBeGreaterThan(0);
  await page.unroute('**/api/model');
  const before = readFileSync(model);

  const width = page.getByRole('tabpanel', { name: 'Params' }).getByLabel('width', { exact: true });
  const answer = page.waitForResponse((r) => r.url().endsWith('/api/params'));
  await width.fill('70');
  await width.press('Enter');
  expect((await answer).status()).toBe(409);
  await waitGeneration(page, next.result.generation);
  expect(readFileSync(model).equals(before)).toBe(true);
  await expect(page.locator('#notice')).toContainText('Nothing was written');
  await expect(width).toHaveValue('60.0');
});

test('R10.a: keyboard only, move Z in the Part tab writes the placement', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#parts-list .tree-item[data-part="box"]').focus();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.locator('#sel-title')).toHaveText('Selected: part lid');
  await page.getByRole('tab', { name: 'Params' }).focus();
  await page.keyboard.press('ArrowRight');
  const panel = page.getByRole('tabpanel', { name: 'Part' });
  await expect(panel).toBeVisible();
  const z = panel.getByLabel('Move Z');
  await z.focus();
  await page.keyboard.press('Control+A');
  await page.keyboard.type('25');
  await page.keyboard.press('Enter');
  await waitGeneration(page, out.result.generation + 1);
  expect(readFileSync(model, 'utf8')).toContain('PLACEMENTS = {\n    "lid": {"move": [0.0, 0.0, 25.0]},\n}\n');
  // The page picks the same part again, so the fields show the new placement.
  await expect(panel.getByLabel('Move Z')).toHaveValue('25');
  await expect(page.locator('#history-list .step-label').last()).toHaveText('Moved lid +25 Z');
  await panel.getByLabel('Scale X').fill('0');
  await panel.getByLabel('Scale X').press('Enter');
  await expect(panel.locator('#pl-scale-msg')).toHaveText('Scale X: Must be more than 0.');
});

test('R12.a: a value that makes build raise keeps the write; the banner shows build; Undo goes back', async ({ page }) => {
  const model = metaModel();
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  const width = page.getByRole('tabpanel', { name: 'Params' }).getByLabel('Width', { exact: true });
  await width.fill('180');
  await width.press('Enter');
  await expect(page.locator('#error-banner')).toContainText('· build (line 9): ValueError: too wide');
  expect(readFileSync(model, 'utf8')).toContain('"width": 180.0');
  await expect(page.locator('#history-list .step-label').last()).toHaveText('width 60.0 → 180.0');
  await expect(width).toHaveValue('60.0'); // the shown scene is still the last good build
  await page.locator('#undo').click();
  await expect(page.locator('#error-banner')).toBeHidden();
  await waitGeneration(page, out.result.generation + 1);
  expect(readFileSync(model, 'utf8')).toContain('"width": 60.0');
});

test('004 review: a Move Z commit keeps the exact Move X = 0.123456', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('set_placement', { path: model, part: 'lid', move: [0.123456, 0, 0] });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#parts-list .tree-item[data-part="lid"]').click();
  await page.getByRole('tab', { name: 'Part' }).click();
  const panel = page.getByRole('tabpanel', { name: 'Part' });
  await expect(panel.getByLabel('Move X')).toHaveValue('0.123456');
  const z = panel.getByLabel('Move Z');
  await z.focus();
  await page.keyboard.press('Control+A');
  await page.keyboard.type('5');
  await page.keyboard.press('Enter');
  await waitGeneration(page, out.result.generation + 1);
  expect(readFileSync(model, 'utf8')).toContain('"lid": {"move": [0.123456, 0.0, 5.0]}');
});
