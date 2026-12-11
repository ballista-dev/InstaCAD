// T9 (Tier 2): Measure (R11), Export ▾ (R12), and no request outside the origin in a full session (R17.a).
import { test, expect, type Page } from '@playwright/test';
import { existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { call, copyModel, openViewer, waitGeneration } from './helpers';

const CUBES = `from build123d import *
PARAMS = {"gap": 10.0}
def build(p):
    return {"a": Pos(5, 0, 5) * Box(10, 10, 10), "b": Pos(15 + p["gap"], 0, 5) * Box(10, 10, 10)}
`;

const frontCenter = (page: Page, part: string) => page.evaluate((name) => {
  const v = (window as any).__instacad.viewer;
  const p = v.parts.find((q: any) => q.name === name);
  const i = p.data.faces.findIndex((f: any) => f.normal && f.normal[1] < -0.99);
  return v.faceCenterOnScreen(name, i);
}, part);

test('R11.a + R17.a: measure two front faces 20 mm apart; nothing leaves the origin', async ({ page }) => {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-'));
  const model = join(dir, 'cubes.py');
  writeFileSync(model, CUBES);
  const out = await call('run_model', { path: model });
  const { outside } = await openViewer(page, out.result.generation);

  await page.getByRole('button', { name: 'Front', exact: true }).click();
  await page.getByRole('button', { name: 'Measure' }).click();
  const a = await frontCenter(page, 'a');
  const b = await frontCenter(page, 'b');
  await page.mouse.click(a.x, a.y);
  await expect(page.locator('#measure-label')).toBeHidden();
  await page.mouse.click(b.x, b.y);
  const label = page.locator('#measure-label');
  await expect(label).toBeVisible();
  const text = (await label.textContent())!;
  const dist = parseFloat(text);
  expect(Math.abs(dist - 20)).toBeLessThanOrEqual(0.05);
  expect(text).toContain('dX 20.00');
  await page.mouse.click(300, 160); // empty space does nothing
  await expect(label).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(label).toBeHidden();

  // The rest of a full session: rebuild, select, export.
  const next = await call('run_model', { path: model, params: { gap: 12 } });
  await waitGeneration(page, next.result.generation);
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  await page.locator('#parts-list').getByRole('button', { name: 'a' }).click();
  await page.getByRole('button', { name: 'Export ▾' }).click();
  await page.getByRole('menuitem', { name: 'STEP' }).click();
  await expect(page.locator('#notice')).toContainText('Exported 2 files');
  expect(outside).toEqual([]);
});

test('R12.a: Export ▾ STL writes one file per part; a changed file gives stale_revision', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const exports = join(model, '..', 'exports');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);

  await page.getByRole('button', { name: 'Export ▾' }).click();
  await page.getByRole('menuitem', { name: 'STL' }).click();
  await expect(page.locator('#notice')).toContainText('Exported 2 files');
  await expect(page.locator('#notice')).toContainText(join(exports, 'box_lid_box.stl'));
  expect(readdirSync(exports).sort()).toEqual(['box_lid_box.stl', 'box_lid_lid.stl']);

  writeFileSync(model, readFileSync(model, 'utf8').replace('"width": 60.0', '"width": 61.0'));
  await page.getByRole('button', { name: 'Export ▾' }).click();
  await page.getByRole('menuitem', { name: '3MF' }).click();
  await expect(page.locator('#notice')).toContainText('stale_revision');
  expect(existsSync(join(exports, 'box_lid_box.3mf'))).toBe(false);
});
