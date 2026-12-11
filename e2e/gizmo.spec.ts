// Spec 004 T5 (Tier 2): the move / rotate / scale gizmo (R9.a) and the preview-vs-rebuild check (R6.a).
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const viewer = (page: Page, fn: string, ...args: unknown[]) =>
  page.evaluate(([f, a]) => (window as any).__instacad.viewer[f as string](...(a as unknown[])), [fn, args] as const);

async function gizmoOn(page: Page, part: string) {
  await page.waitForFunction((p) => {
    const w = (window as any).__instacad;
    return w.viewer.gizmo?.part === p && !w.page.selection?.stale;
  }, part);
}

/** Press at a screen point, move by (dx, dy) in steps, and optionally release. */
async function drag(page: Page, from: { x: number; y: number }, dx: number, dy: number, release = true) {
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(from.x + (dx * i) / 8, from.y + (dy * i) / 8);
  if (release) await page.mouse.up();
}

function placementOf(model: string) {
  const m = readFileSync(model, 'utf8').match(/"lid": (\{.*\}),\r?\n/);
  return m ? JSON.parse(m[1]) : null;
}

test('R9.a: Move and Rotate with Snap write whole mm and multiples of 15°; Esc cancels a drag', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  const tools = page.getByRole('toolbar', { name: 'Tools' });
  const move = tools.getByRole('button', { name: 'Move' });
  await expect(move).toHaveAttribute('aria-disabled', 'true');
  await expect(move).toHaveAttribute('title', 'Select a part first');

  await page.locator('#snap').click();
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await expect(move).not.toHaveAttribute('aria-disabled', 'true');
  await move.click();
  await gizmoOn(page, 'lid');
  await expect(page.locator('#parts-list .tree-item[data-part="lid"] .note')).toHaveText('moving');
  await expect(page.locator('#snap')).toHaveText('Snap 1 mm');

  // Esc during a drag: nothing is sent, the part is back and orbit is on again.
  const sent: string[] = [];
  page.on('request', (r) => { if (r.method() === 'POST' && r.url().endsWith('/api/placement')) sent.push(r.postData()!); });
  const start = await viewer(page, 'partBox', 'lid');
  await drag(page, await viewer(page, 'gizmoPointOnScreen', [0, 0, 1], 0.45), 0, -60, false);
  expect((await viewer(page, 'partBox', 'lid')).min[2]).toBeGreaterThan(start.min[2] + 1);
  expect(await page.evaluate(() => (window as any).__instacad.viewer.controls.enabled)).toBe(false);
  await page.keyboard.press('Escape');
  await page.mouse.up();
  expect(await viewer(page, 'partBox', 'lid')).toEqual(start);
  expect(await page.evaluate(() => (window as any).__instacad.viewer.controls.enabled)).toBe(true);
  await expect(page.locator('#selection-card')).toBeVisible(); // Esc did not also clear the selection
  await page.waitForTimeout(300);
  expect(sent).toHaveLength(0);

  // Drag the Z arrow up: an integer Z move, and the rebuilt lid sits at that height.
  await drag(page, await viewer(page, 'gizmoPointOnScreen', [0, 0, 1], 0.45), 0, -60);
  await expect.poll(() => sent.length).toBe(1);
  await waitGeneration(page, out.result.generation + 1);
  const dz = placementOf(model).move[2];
  expect(Number.isInteger(dz) && dz > 0).toBe(true);
  expect(placementOf(model).move.slice(0, 2)).toEqual([0, 0]);
  const lid = await page.evaluate(() => (window as any).__instacad.page.scene.parts.find((p: any) => p.name === 'lid'));
  expect(lid.bbox.min[2]).toBeCloseTo(17 + dz, 5);
  await gizmoOn(page, 'lid'); // the page picks the lid again after its own write

  // Rotate on the Z ring.
  await tools.getByRole('button', { name: 'Rotate' }).click();
  await expect(page.locator('#snap')).toHaveText('Snap 15°');
  await gizmoOn(page, 'lid');
  await drag(page, await viewer(page, 'gizmoPointOnScreen', [1, -1, 0], 0.5), 90, 0);
  await expect.poll(() => sent.length).toBe(2);
  await waitGeneration(page, out.result.generation + 2);
  const pl = placementOf(model);
  expect(pl.move[2]).toBe(dz);
  expect(pl.rotate.slice(0, 2)).toEqual([0, 0]);
  expect(pl.rotate[2] % 15).toBe(0);
  expect(pl.rotate[2]).not.toBe(0);
  await expect(page.locator('#history-list .step-label').last()).toHaveText(`Rotated lid ${pl.rotate[2]}° Z`);
});

test('R6.a: the gizmo preview and the rebuilt part have the same bbox within 0.05 mm', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
  await gizmoOn(page, 'lid');
  const placement = { move: [5, -3, 7], rotate: [30, 20, 45], scale: [1.5, 0.8, 1.2] };
  // One evaluate, so no page update can rebuild the gizmo between the preview and the measure.
  const preview = await page.evaluate((pl) => {
    const v = (window as any).__instacad.viewer;
    v.previewPlacement(pl);
    return v.partBox('lid');
  }, placement);
  expect(preview.max[2] - preview.min[2]).toBeGreaterThan(10); // the preview moved the mesh
  const r = await call('set_placement', { path: model, part: 'lid', ...placement });
  expect(r.is_error).toBe(false);
  await waitGeneration(page, r.result.generation);
  const rebuilt = await viewer(page, 'partBox', 'lid');
  for (const k of ['min', 'max'] as const) {
    for (let i = 0; i < 3; i++) expect(Math.abs(preview[k][i] - rebuilt[k][i])).toBeLessThan(0.05);
  }
});

test('004 review: Snap changes only the dragged axis; other values stay exact; Esc restores exactly', async ({ page }) => {
  const model = copyModel('box_lid.py');
  const start = { move: [0.123456, 0, 0], rotate: [0, 0, 7], scale: [1.25, 1.25, 1.25] };
  const out = await call('set_placement', { path: model, part: 'lid', ...start });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#snap').click();
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
  await gizmoOn(page, 'lid');

  await drag(page, await viewer(page, 'gizmoPointOnScreen', [0, 0, 1], 0.45), 0, -60, false);
  await page.keyboard.press('Escape');
  await page.mouse.up();
  expect(await viewer(page, 'readPlacement')).toEqual(start);

  await drag(page, await viewer(page, 'gizmoPointOnScreen', [0, 0, 1], 0.45), 0, -60);
  await waitGeneration(page, out.result.generation + 1);
  const pl = placementOf(model);
  expect(pl.move[0]).toBe(0.123456);
  expect(pl.move[1]).toBe(0);
  expect(Number.isInteger(pl.move[2]) && pl.move[2] > 0).toBe(true);
  expect(pl.rotate).toEqual([0, 0, 7]);
  expect(pl.scale).toEqual([1.25, 1.25, 1.25]);
});
