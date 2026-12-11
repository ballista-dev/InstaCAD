// Layout shell (spec 002, T4): every mock region exists with its accessible name, and no request
// leaves the origin (R17). Serves instacad/viewer/ with a tiny static server, because Chromium
// does not run ES modules from file:// URLs.
import { test, expect, type Page } from '@playwright/test';
import { createServer, type Server } from 'node:http';
import { createReadStream, existsSync, statSync } from 'node:fs';
import { extname, join, normalize, sep } from 'node:path';

const root = normalize(join(__dirname, '..', 'instacad', 'viewer'));
const types: Record<string, string> = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2' };
let server: Server;
let base = '';

test.beforeAll(async () => {
  server = createServer((req, res) => {
    let file = normalize(join(root, decodeURIComponent(new URL(req.url!, 'http://x').pathname)));
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, 'index.html');
    if (!file.startsWith(root + sep) || !existsSync(file)) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { 'content-type': types[extname(file)] ?? 'application/octet-stream' });
    createReadStream(file).pipe(res);
  });
  await new Promise<void>((done) => server.listen(0, '127.0.0.1', done));
  const addr = server.address();
  base = `http://127.0.0.1:${typeof addr === 'object' && addr ? addr.port : 0}/`;
});
test.afterAll(() => new Promise<void>((done) => server.close(() => done())));

async function open(page: Page, width: number) {
  const outside: string[] = [];
  const failed: string[] = [];
  page.on('request', (r) => { if (!r.url().startsWith(base)) outside.push(r.url()); });
  page.on('requestfailed', (r) => failed.push(r.url()));
  page.on('response', (r) => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`); });
  page.on('pageerror', (e) => failed.push(`pageerror ${e.message}`));
  await page.setViewportSize({ width, height: 900 });
  await page.goto(base);
  await page.evaluate(() => document.fonts.ready);
  return { outside, failed };
}

test('wide layout has every mock region with an accessible name', async ({ page }) => {
  const { outside, failed } = await open(page, 1440);

  const top = page.getByRole('banner');
  await expect(top.getByText('InstaCAD')).toBeVisible();
  await expect(page.locator('#agent-status')).toBeVisible();
  // Export ▾ stays disabled until there is a scene; this page has no server.
  for (const name of ['Undo', 'Redo', 'Export ▾', 'Send to slicer']) {
    await expect(top.getByRole('button', { name, exact: true })).toBeDisabled();
  }

  const tools = page.getByRole('toolbar', { name: 'Tools' });
  await expect(tools.getByRole('button', { name: 'Select' })).toHaveAttribute('aria-pressed', 'true');
  for (const name of ['Move', 'Rotate', 'Scale']) {
    await expect(tools.getByRole('button', { name })).toBeDisabled();
  }
  await expect(tools.getByRole('button', { name: 'Measure' })).toBeEnabled();
  const pick = tools.getByRole('group', { name: 'Pick' });
  for (const name of ['Part', 'Face', 'Edge']) await expect(pick.getByRole('button', { name })).toBeEnabled();
  await pick.getByRole('button', { name: 'Edge' }).click();
  await expect(pick.getByRole('button', { name: 'Edge' })).toHaveAttribute('aria-pressed', 'true');
  await expect(pick.getByRole('button', { name: 'Face' })).toHaveAttribute('aria-pressed', 'false');

  const tree = page.getByRole('navigation', { name: 'Model tree' });
  await expect(tree).toBeVisible();
  for (const name of ['Parts', 'Joints', 'References', 'History']) {
    await expect(tree.getByRole('button', { name, exact: true })).toBeVisible();
  }
  const joints = tree.getByRole('button', { name: 'Joints', exact: true });
  await joints.press('Enter');
  await expect(joints).toHaveAttribute('aria-expanded', 'false');
  await expect(tree.getByText('No joints.')).toBeHidden();

  await expect(page.getByRole('main')).toBeVisible();
  await expect(page.getByRole('img', { name: /^3D view/ })).toBeVisible();
  await expect(page.getByRole('group', { name: 'View cube' })).toBeVisible(); // 016 R4.b: Iso has no cube face
  await expect(page.locator('.cube-face[aria-pressed="true"]')).toHaveCount(0);
  await expect(page.locator('#selection-card')).toBeHidden();

  const bar = page.getByRole('toolbar', { name: 'Canvas controls' });
  for (const name of ['Zoom out', 'Zoom in', 'Fit', 'Iso', 'Front', 'Top', 'Right', 'Shaded', 'Wireframe', 'X-ray', 'Grid', 'Snap 1 mm']) {
    await expect(bar.getByRole('button', { name, exact: true })).toBeVisible();
  }
  await expect(bar.locator('#zoom-label')).toHaveText('100%');
  await expect(bar.locator('#cursor')).toBeVisible();
  await bar.getByRole('button', { name: 'Top', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Top view', exact: true })).toHaveAttribute('aria-pressed', 'true');

  const props = page.getByRole('complementary', { name: 'Properties' });
  const tabs = props.getByRole('tablist', { name: 'Properties panel' });
  for (const name of ['Params', 'Part', 'Joints', 'Checks']) await expect(tabs.getByRole('tab', { name })).toBeVisible();
  // Params is the first tab, as in the mock (spec 004).
  await expect(tabs.getByRole('tab', { name: 'Params' })).toHaveAttribute('aria-selected', 'true');
  await tabs.getByRole('tab', { name: 'Params' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: 'Part' })).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: 'Joints' })).toHaveAttribute('aria-selected', 'true');
  await expect(props.getByRole('tabpanel', { name: 'Joints' })).toBeVisible();

  // Regions in the mock's order: tree left of the view, view left of the properties.
  const x = async (sel: string) => (await page.locator(sel).boundingBox())!.x;
  expect(await x('#tree')).toBeLessThan(await x('main'));
  expect(await x('main')).toBeLessThan(await x('#props'));

  // Every button has an accessible name (R15).
  const unnamed = await page.locator('button').evaluateAll((bs) =>
    bs.filter((b) => !(b.getAttribute('aria-label') || b.textContent?.trim())).length);
  expect(unnamed).toBe(0);

  expect(outside).toEqual([]);
  expect(failed).toEqual([]);
});

test('narrow layout: icon rail, properties beside the view (spec 011), dropdowns', async ({ page }) => {
  const { outside, failed } = await open(page, 760);

  const rail = page.getByRole('navigation', { name: 'Panels' });
  for (const name of ['Model tree', 'Properties', 'History']) await expect(rail.getByRole('button', { name })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Model tree' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Send to slicer' })).toContainText('Slicer'); // only the short label is visible
  await expect(page.locator('#slicer .wide-only')).toBeHidden();

  await expect(page.getByRole('combobox', { name: 'Pick' })).toHaveValue('face');
  await page.getByRole('combobox', { name: 'View' }).selectOption('front');
  await expect(page.locator('[data-group="view"] [data-value="front"]')).toHaveAttribute('aria-pressed', 'true');

  // Properties sit right of the view, not under it (spec 011 R6).
  const main = await page.getByRole('main').boundingBox();
  const props = await page.getByRole('complementary', { name: 'Properties' }).boundingBox();
  expect(props!.x).toBeGreaterThanOrEqual(main!.x + main!.width);
  expect(Math.round(props!.y - main!.y)).toBe(0);

  const treeBtn = rail.getByRole('button', { name: 'Model tree' });
  await expect(treeBtn).toHaveAttribute('aria-expanded', 'true');
  await treeBtn.click();
  await expect(treeBtn).toHaveAttribute('aria-expanded', 'false');
  await expect(page.getByRole('navigation', { name: 'Model tree' })).toBeHidden();

  expect(outside).toEqual([]);
  expect(failed).toEqual([]);
});
