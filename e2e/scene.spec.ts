// T6: scene, live updates and generation rules (R5, R6), error banner (R14).
import { test, expect, type Page } from '@playwright/test';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { call, copyModel, openViewer, shownGeneration, waitGeneration, EXAMPLES, FIXTURES } from './helpers';

const bounds = (page: Page) => page.evaluate(() => {
  const b = (window as any).__instacad.viewer.bounds();
  return { min: b.min, max: b.max };
});
const cameraPos = (page: Page) => page.evaluate(() => (window as any).__instacad.viewer.camera.position.toArray());

test('R6.a: a rebuild shows within 1 s, keeps the camera and shows the notice', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const first = await call('run_model', { path: model });
  await openViewer(page, first.result.generation);
  const b0 = await bounds(page);
  expect(b0.max.x - b0.min.x).toBeCloseTo(60, 1);
  await page.getByRole('button', { name: 'Zoom in' }).click(); // a camera the page must keep
  const cam = await cameraPos(page);
  const zoom = await page.locator('#zoom-label').textContent();

  writeFileSync(model, readFileSync(model, 'utf8').replace('"width": 60.0', '"width": 70.0'));
  const out = await call('run_model', { path: model });
  const t0 = Date.now();
  await waitGeneration(page, out.result.generation, 5000);
  const ms = Date.now() - t0;
  console.log(`R6 bracket-size model: scene on screen ${ms} ms after run_model returned`);
  expect(ms).toBeLessThanOrEqual(1000);

  const b1 = await bounds(page);
  expect(b1.max.x - b1.min.x).toBeCloseTo(70, 1);
  await expect(page.locator('#notice')).toContainText(`Model updated by the agent · rev ${out.result.revision.slice(0, 6)}`);
  expect(await cameraPos(page)).toEqual(cam);
  await expect(page.locator('#zoom-label')).toHaveText(zoom!);
});

test('R6: bracket.py shows within 1 s', async ({ page }) => {
  await openViewer(page);
  const out = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  const t0 = Date.now();
  await waitGeneration(page, out.result.generation, 5000);
  const ms = Date.now() - t0;
  console.log(`R6 bracket.py: scene on screen ${ms} ms after run_model returned`);
  expect(ms).toBeLessThanOrEqual(1000);
});

test('R6: a 200k-triangle model shows within 3 s', async ({ page }) => {
  await openViewer(page);
  const out = await call('run_model', { path: join(FIXTURES, 'many_triangles.py') });
  expect(out.is_error).toBe(false);
  const t0 = Date.now();
  await waitGeneration(page, out.result.generation, 10_000);
  await page.evaluate(() => new Promise(requestAnimationFrame)); // the frame is drawn
  const ms = Date.now() - t0;
  const tris = await page.evaluate(() =>
    (window as any).__instacad.viewer.parts.reduce((n: number, p: any) => n + p.faceIndex.length, 0));
  console.log(`R6 ${tris} triangles: scene on screen ${ms} ms after run_model returned`);
  expect(tris).toBeGreaterThan(195_000);
  expect(ms).toBeLessThanOrEqual(3000);
});

test('R5.a: a delayed response for an older generation is ignored', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const g0 = (await call('run_model', { path: model })).result.generation;
  await openViewer(page, g0);

  let held = 0;
  await page.route('**/api/model', async (route) => {
    const response = await route.fetch();
    if (held++ === 0) await new Promise((r) => setTimeout(r, 1500)); // the first answer arrives late
    await route.fulfill({ response });
  });
  const older = await call('run_model', { path: model, params: { width: 50 } });
  await page.waitForTimeout(150);
  const newer = await call('run_model', { path: model, params: { width: 55 } });
  expect(newer.result.generation).toBe(older.result.generation + 1);
  await waitGeneration(page, newer.result.generation);
  await page.waitForTimeout(2000); // the late answer for the older generation has arrived by now
  expect(held).toBeGreaterThanOrEqual(2);
  expect(await shownGeneration(page)).toBe(newer.result.generation);
  const b = await bounds(page);
  expect(b.max.x - b.min.x).toBeCloseTo(55, 1);
});

test('R14.a: a failed build keeps the meshes and shows the banner; the next good build removes it', async ({ page }) => {
  const model = copyModel('bracket.py');
  const good = await call('run_model', { path: model });
  await openViewer(page, good.result.generation);
  const meshes = () => page.evaluate(() => (window as any).__instacad.viewer.parts.length);
  expect(await meshes()).toBe(2);

  writeFileSync(model, readFileSync(model, 'utf8').replace('def build(p):', 'def build(p:'));
  const bad = await call('run_model', { path: model });
  expect(bad.result.error.code).toBe('syntax');
  const banner = page.getByRole('alert');
  await expect(banner).toContainText('syntax');
  await expect(banner).toContainText(`line ${bad.result.error.line}`);
  await expect(banner).toContainText('bracket.py');
  expect(await meshes()).toBe(2);
  expect(await shownGeneration(page)).toBe(good.result.generation);

  writeFileSync(model, readFileSync(model, 'utf8').replace('def build(p:', 'def build(p):'));
  const fixed = await call('run_model', { path: model });
  await waitGeneration(page, fixed.result.generation);
  await expect(banner).toBeHidden();
});
