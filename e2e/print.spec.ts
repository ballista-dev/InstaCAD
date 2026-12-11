// Spec 008 T3: the Params tab Print checks section (R4, Tier 1): three lines with a pass or warn icon.
// Tier 2: the Checks tab, Edit bed, Send to slicer (R4.a) and the keyboard route (R6.a). The slicer is the fake
// slicer that playwright.config.ts puts at a path with a space and ñ (INSTACAD_SLICER); it records its arguments.
import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { EXAMPLES, FIXTURES, ROOT, call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const SLICER_LOG = join(process.env.INSTACAD_E2E_SLICER_DIR!, 'argv.json');

async function slicerGot(): Promise<string[]> {
  await expect.poll(() => existsSync(SLICER_LOG), { timeout: 30_000 }).toBe(true);
  return JSON.parse(readFileSync(SLICER_LOG, 'utf8'));
}

test('R4 Tier 1: Print checks lines for robot_arm (standard servos warn) and bracket (all pass)', async ({ page }) => {
  const out = await call('run_model', { path: join(EXAMPLES, 'robot_arm.py') });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  const lines = page.locator('#pc-list li');
  await expect(page.locator('#print-checks')).toBeVisible();
  await expect(lines).toHaveCount(3);
  await expect(lines.nth(0)).toHaveText('All 5 parts are valid closed solids');
  await expect(lines.nth(0)).toHaveAttribute('data-status', 'pass');
  await expect(lines.nth(1)).toHaveText('Each part fits the bed (256 × 256 × 256 mm)');
  await expect(lines.nth(1)).toHaveAttribute('data-status', 'pass');
  await expect(lines.nth(2)).toHaveText('2 parts are standard parts (SG90, not printed)');
  await expect(lines.nth(2)).toHaveAttribute('data-status', 'warn');

  const b = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  await page.waitForFunction((g) => (window as any).__instacad.page.generation >= g, b.result.generation);
  await expect(lines.nth(0)).toHaveText('All 2 parts are valid closed solids');
  await expect(lines.nth(2)).toHaveText('No standard parts: every part is printed');
  await expect(page.locator('#pc-list li[data-status="warn"]')).toHaveCount(0);
});

async function armInViewer(page: Page) {
  const model = copyModel('robot_arm.py');
  const out = await call('run_model', { path: model });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  return { model, generation: out.result.generation as number };
}

test('R4.a: Send to slicer shows the 3MF path and the fake slicer gets it; a changed file gives stale_revision', async ({ page }) => {
  const { model } = await armInViewer(page);
  const want = join(dirname(model), 'exports', 'robot_arm.3mf');
  const slicer = page.locator('#slicer');
  await expect(slicer).toBeEnabled();
  rmSync(SLICER_LOG, { force: true });
  await slicer.click();
  await expect(page.locator('#notice')).toContainText(`Sent ${want} to `);
  await expect(page.locator('#notice')).toContainText('fake slicer.cmd');
  expect(await slicerGot()).toEqual([want]);

  // The file changes after the scene was shown: stale_revision, and the slicer is not started.
  rmSync(SLICER_LOG, { force: true });
  writeFileSync(model, readFileSync(model, 'utf8') + '\n# edited after the scene was shown\n');
  await slicer.click();
  await expect(page.locator('#notice')).toContainText('stale_revision');
  await page.waitForTimeout(1500);
  expect(existsSync(SLICER_LOG)).toBe(false);
});

test('R4.a: Edit bed to 180 writes printer.json (other keys kept), publishes a new scene and the checks show 180', async ({ page }) => {
  const { model, generation } = await armInViewer(page);
  const settings = join(dirname(model), '.instacad', 'printer.json');
  mkdirSync(dirname(settings), { recursive: true });
  writeFileSync(settings, JSON.stringify({ nozzle: 0.4 }));
  await page.locator('#tab-checks').click();
  const rows = page.locator('#checks-list li');
  await expect(rows).toHaveCount(7);
  await expect(page.locator('#checks-list li[data-part="base"] .ck-detail')).toContainText('Valid closed solid · fits the bed');
  await expect(page.locator('#checks-list li[data-part="shoulder_servo"] .ck-detail')).toHaveText('Standard part (SG90), not printed');
  await expect(page.locator('#bed-size')).toHaveText('256 × 256 × 256 mm');

  const sent: string[] = [];
  page.on('request', (r) => { if (r.method() === 'POST' && r.url().endsWith('/api/printer')) sent.push(r.postData()!); });
  await page.getByRole('button', { name: 'Edit bed' }).click();
  await expect(page.locator('#bed-form')).toBeVisible();
  // A bad value shows the error and sends nothing.
  await page.getByLabel('X (mm)').fill('5');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.locator('#bed-msg')).toHaveText('X: Must be at least 10.');
  await expect(page.getByLabel('X (mm)')).toHaveAttribute('aria-invalid', 'true');
  expect(sent).toHaveLength(0);

  for (const axis of ['X', 'Y', 'Z']) await page.getByLabel(`${axis} (mm)`).fill('180');
  await page.getByRole('button', { name: 'Save' }).click();
  await waitGeneration(page, generation + 1);
  expect(sent.map((b) => JSON.parse(b).bed)).toEqual([[180, 180, 180]]);
  expect(JSON.parse(readFileSync(settings, 'utf8'))).toEqual({ nozzle: 0.4, bed: [180, 180, 180] });
  await expect(page.locator('#bed-size')).toHaveText('180 × 180 × 180 mm');
  await expect(page.locator('#bed-form')).toBeHidden();
  await expect(page.locator('#edit-bed')).toBeFocused();
  await page.locator('#tab-params').click();
  await expect(page.locator('#pc-list li').nth(1)).toContainText('180 × 180 × 180 mm');
});

test('R6.a: keyboard only: open Edit bed, type the sizes, save, and start Send to slicer', async ({ page }) => {
  const { model, generation } = await armInViewer(page);
  await page.locator('#tab-params').focus();
  await page.keyboard.press('End'); // the last tab: BOM (013), then one to the left: Checks
  await page.keyboard.press('ArrowLeft');
  await expect(page.locator('#tab-checks')).toBeFocused();
  await expect(page.locator('#panel-checks')).toBeVisible();
  // 021: the robot arm's 5 interference rows are buttons between the tab and Edit bed.
  for (let i = 0; i < 5; i++) {
    await page.keyboard.press('Tab');
    await expect(page.locator('#if-list .if-row').nth(i)).toBeFocused();
  }
  await page.keyboard.press('Tab');
  await expect(page.locator('#edit-bed')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#bed-x')).toBeFocused();
  for (const [i, v] of ['220', '220', '250'].entries()) {
    if (i) await page.keyboard.press('Tab');
    await page.keyboard.press('Control+A');
    await page.keyboard.type(v);
  }
  await page.keyboard.press('Enter');
  await waitGeneration(page, generation + 1);
  await expect(page.locator('#bed-size')).toHaveText('220 × 220 × 250 mm');
  await expect(page.locator('#edit-bed')).toBeFocused();
  await expect(page.locator('#notice')).toContainText('Bed saved: 220 × 220 × 250 mm');

  rmSync(SLICER_LOG, { force: true });
  // Shift+Tab back through the page until Send to slicer has focus.
  for (let i = 0; i < 80 && !(await page.locator('#slicer').evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Shift+Tab');
  }
  await expect(page.locator('#slicer')).toBeFocused();
  await page.keyboard.press('Enter');
  const want = join(dirname(model), 'exports', 'robot_arm.3mf');
  await expect(page.locator('#notice')).toContainText(`Sent ${want}`);
  expect(await slicerGot()).toEqual([want]);
});

test('008 review 2: a plain-text HTTP 500 from /api/printer or /api/slicer shows a failure, not success', async ({ page }) => {
  const { model } = await armInViewer(page);
  const settings = join(dirname(model), '.instacad', 'printer.json');
  const plain500 = { status: 500, contentType: 'text/plain', body: 'Internal Server Error' };
  await page.route('**/api/printer', (route) => route.fulfill(plain500));
  await page.route('**/api/slicer', (route) => route.fulfill(plain500));

  await page.locator('#tab-checks').click();
  await page.getByRole('button', { name: 'Edit bed' }).click();
  for (const axis of ['X', 'Y', 'Z']) await page.getByLabel(`${axis} (mm)`).fill('180');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.locator('#bed-msg')).toHaveText('Bed not saved: HTTP 500');
  await expect(page.locator('#bed-form')).toBeVisible();
  await expect(page.locator('#notice')).not.toContainText('Bed saved');
  expect(existsSync(settings)).toBe(false);

  rmSync(SLICER_LOG, { force: true });
  await page.locator('#slicer').click();
  await expect(page.locator('#notice')).toHaveText('Not sent: HTTP 500');

  // A 200 answer without path or slicer is not a success either.
  await page.unroute('**/api/slicer');
  await page.route('**/api/slicer', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: '{}' }));
  await page.locator('#slicer').click();
  await expect(page.locator('#notice')).toHaveText('Not sent: the InstaCAD server gave no 3MF path or slicer.');
  await expect(page.locator('#notice')).not.toContainText('undefined');
  expect(existsSync(SLICER_LOG)).toBe(false);
});

// ---- 030 R2: bought parts (PART_INFO kind) are named as bought, and Send to slicer leaves them out ----

function boughtMix() {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-030-'));
  cpSync(join(FIXTURES, 'bought_mix.py'), join(dir, 'bought_mix.py'));
  cpSync(join(FIXTURES, 'imports'), join(dir, 'imports'), { recursive: true });
  return join(dir, 'bought_mix.py');
}

function objects3mf(path: string): string[] {
  // The 3MF is a zip; the object names are in 3D/3dmodel.model. Read them with Python's zipfile (no zip package here).
  const out = execFileSync(join(ROOT, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'), ['-I', '-c',
    'import sys,zipfile,re;print("\\n".join(sorted(re.findall(r\'<object [^>]*name="([^"]+)"\',zipfile.ZipFile(sys.argv[1]).read("3D/3dmodel.model").decode()))))',
    path], { encoding: 'utf8' });
  return out.split(/\r?\n/).filter(Boolean);
}

test('030 R2.a + R2.b: Checks rows say Bought part; the summary names bought parts; Send to slicer sends body and servo_a', async ({ page }) => {
  const model = boughtMix();
  const out = await call('run_model', { path: model });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await expect(page.locator('#pc-list li').nth(2)).toHaveText('3 parts are bought (battery, motor, SG90, not printed)');
  await page.locator('#tab-checks').click();
  for (const n of ['battery', 'motor']) {
    await expect(page.locator(`#checks-list li[data-part="${n}"] .ck-detail`)).toHaveText('Bought part, not printed');
  }
  await expect(page.locator('#checks-list li[data-part="servo_b"] .ck-detail')).toHaveText('Standard part (SG90), not printed');
  await expect(page.locator('#panel-checks')).not.toContainText('undefined');

  rmSync(SLICER_LOG, { force: true });
  await page.locator('#slicer').click();
  const want = join(dirname(model), 'exports', 'bought_mix.3mf');
  await expect(page.locator('#notice')).toContainText(`Sent ${want}`);
  expect(await slicerGot()).toEqual([want]);
  expect(objects3mf(want)).toEqual(['body', 'servo_a']);
});

test('030 R2.c: every part bought: Send to slicer is off, with the reason', async ({ page }) => {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-030-'));
  const model = join(dir, 'all_bought.py');
  writeFileSync(model, 'from build123d import *\nPARAMS = {}\nPART_INFO = {"a": {"kind": "bought"}}\n\n'
    + 'def build(p):\n    return {"a": Box(10, 10, 10)}\n');
  const out = await call('run_model', { path: model });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await expect(page.locator('#slicer')).toBeDisabled();
  await expect(page.locator('#slicer')).toHaveAttribute('title', 'Nothing to print: every part is bought');
  await expect(page.locator('#pc-list li').nth(0)).toHaveText('Nothing to print: every part is bought');
});
