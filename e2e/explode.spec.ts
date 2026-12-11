// Spec 014: the exploded view in the viewer (R1–R6, R8).
import { expect, test, type Page } from '@playwright/test';
import { call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const v = (page: Page, fn: string, ...args: unknown[]) =>
  page.evaluate(([f, a]) => (window as any).__instacad.viewer[f as string](...(a as unknown[])), [fn, args] as const);

async function open(page: Page, name: string) {
  const model = copyModel(name);
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  return { model, out: out.result };
}

async function explode(page: Page, pct: number) {
  await page.getByRole('slider', { name: 'Explode' }).fill(String(pct));
  await expect(page.locator('#explode-value')).toHaveText(`${pct} %`);
}

/** Box centers of every part's shown mesh, and the center of their union. */
const centers = (page: Page) => page.evaluate(() => {
  const viewer = (window as any).__instacad.viewer;
  const out: Record<string, number[]> = {};
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const p of viewer.parts) {
    const b = viewer.partBox(p.name);
    out[p.name] = b.min.map((m: number, i: number) => (m + b.max[i]) / 2);
    for (let i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], b.min[i]); hi[i] = Math.max(hi[i], b.max[i]); }
  }
  return { parts: out, all: lo.map((m, i) => (m + hi[i]) / 2) };
});

test('014 R1.a: a nonzero value moves parts; 0 % puts every matrix back exactly', async ({ page }) => {
  await open(page, 'robot_arm.py');
  const before = await v(page, 'partMatrices');
  await explode(page, 60);
  const moved = await v(page, 'partMatrices');
  expect(Object.keys(moved).some((n) => JSON.stringify(moved[n]) !== JSON.stringify(before[n]))).toBe(true);
  await explode(page, 0);
  expect(await v(page, 'partMatrices')).toEqual(before);
});

test('014 R2.a: each part moves 1.5 × (its center − the center of all parts); one part never moves', async ({ page }) => {
  await open(page, 'bracket.py');
  const c0 = await centers(page);
  await explode(page, 100);
  const c1 = await centers(page);
  for (const [n, c] of Object.entries(c0.parts)) {
    for (let i = 0; i < 3; i++) {
      expect(Math.abs(c1.parts[n][i] - c[i] - 1.5 * (c[i] - c0.all[i]))).toBeLessThan(0.01);
    }
  }
  await explode(page, 0);
  await open(page, 'filleted_plate.py');
  const before = await v(page, 'partMatrices');
  await explode(page, 100);
  expect(await v(page, 'partMatrices')).toEqual(before);
});

test('014 R3.a: explode adds to the joint preview; a new scene keeps the value; the highlight follows', async ({ page }) => {
  const { model } = await open(page, 'robot_arm.py');
  await page.evaluate(() => {
    const input = document.querySelector('#jp-list input[data-joint="shoulder"]') as HTMLInputElement;
    input.value = String(Number(input.value) + 20);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await explode(page, 50);
  const check = await page.evaluate(() => {
    const viewer = (window as any).__instacad.viewer;
    return viewer.parts.map((p: any) => {
      const pre = viewer.previewMats?.[p.name]?.elements ?? [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
      const want = [...pre];
      for (let i = 0; i < 3; i++) want[12 + i] += viewer.offsets[p.name][i];
      return want.every((x: number, i: number) => Math.abs(x - p.group.matrix.elements[i]) < 1e-6);
    });
  });
  expect(check.every(Boolean)).toBe(true);
  expect(await page.evaluate(() => Object.values((window as any).__instacad.viewer.offsets).some((o: any) => o.some((x: number) => x !== 0)))).toBe(true);
  await page.evaluate(() => document.getElementById('reset-pose')!.click()); // back to the file pose: picking is allowed

  const gen = (await call('run_model', { path: model })).result.generation;
  await waitGeneration(page, gen);
  await expect(page.getByRole('slider', { name: 'Explode' })).toHaveValue('50');
  expect(await page.evaluate(() => (window as any).__instacad.viewer.explode)).toBe(0.5);

  await page.locator('#parts-list .tree-item[data-part="upper_arm"]').click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part upper_arm');
  expect(await page.evaluate(() => {
    const viewer = (window as any).__instacad.viewer;
    return viewer.highlight.parent === viewer.parts.find((p: any) => p.name === 'upper_arm').group;
  })).toBe(true);
});

test('014 R4.a: faces and edges are picked in their moved place', async ({ page }) => {
  await open(page, 'bracket.py');
  await explode(page, 100);
  await page.getByRole('button', { name: 'Fit' }).click();
  await page.getByRole('group', { name: 'Pick' }).getByRole('button', { name: 'Face' }).click();
  const face = await page.evaluate(() => {
    const p = (window as any).__instacad.viewer.parts.find((q: any) => q.name === 'upright');
    return p.data.faces.findIndex((f: any) => f.normal && f.normal[1] < -0.99 && f.area > 1000);
  });
  const pt = await v(page, 'shownFaceCenterOnScreen', 'upright', face);
  // Off the hole in the middle of the face, as in 002 R8.a; the explode moves the whole face, not its shape.
  await page.mouse.click(pt.x + 20, pt.y - 20);
  await expect.poll(async () => (await call('get_selection')).result).toMatchObject({ kind: 'face', part: 'upright', index: face });

  await page.getByRole('group', { name: 'Pick' }).getByRole('button', { name: 'Edge' }).click();
  const edge = await page.evaluate(() => {
    const p = (window as any).__instacad.viewer.parts.find((q: any) => q.name === 'upright');
    return p.data.edges.findIndex((e: any) => e.type === 'line' && Math.abs(e.length - 60) < 1e-6
      && Math.abs(e.center[2] - 45) < 1e-6 && Math.abs(e.center[1] + 5) < 1e-6);
  });
  const ept = await v(page, 'shownEdgePointOnScreen', 'upright', edge);
  await page.mouse.click(ept.x, ept.y + 2);
  await expect.poll(async () => (await call('get_selection')).result).toMatchObject({ kind: 'edge', part: 'upright', index: edge });
});

test('014 R5.a: exploded turns off Measure, the gizmo and the cursor; with the pose lock too', async ({ page }) => {
  await open(page, 'robot_arm.py');
  const tools = page.getByRole('toolbar', { name: 'Tools' });
  await tools.getByRole('button', { name: 'Measure' }).click();
  const pt = await v(page, 'faceCenterOnScreen', 'base', 0);
  await page.mouse.click(pt.x, pt.y);
  await expect.poll(() => page.evaluate(() => (window as any).__instacad.viewer.measurePts.length)).toBe(1);
  await explode(page, 20);
  await expect(tools.getByRole('button', { name: 'Select' })).toHaveAttribute('aria-pressed', 'true');
  expect(await page.evaluate(() => (window as any).__instacad.viewer.measurePts.length)).toBe(0);
  await expect(page.locator('#cursor')).toHaveText('');
  const box = await page.locator('#viewport').boundingBox();
  await page.mouse.move(box!.x + box!.width / 2, box!.y + box!.height / 2);
  await page.mouse.move(box!.x + box!.width / 2 + 5, box!.y + box!.height / 2);
  await expect(page.locator('#cursor')).toHaveText('');
  for (const name of ['Move', 'Rotate', 'Scale', 'Measure']) {
    await expect(tools.getByRole('button', { name })).toHaveAttribute('aria-disabled', 'true');
    await expect(tools.getByRole('button', { name })).toHaveAttribute('title', 'Set Explode to 0 % first');
  }
  await page.setViewportSize({ width: 760, height: 900 });
  await expect(tools.getByRole('button', { name: 'Measure' })).toHaveAttribute('aria-disabled', 'true');
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => (window as any).__instacad.setExplode(0));
  await expect(tools.getByRole('button', { name: 'Measure' })).not.toHaveAttribute('aria-disabled', 'true');

  // Pose lock and explode together: Move keeps the pose reason after Explode goes back to 0.
  await page.locator('#parts-list .tree-item[data-part="upper_arm"]').click();
  await page.evaluate(() => {
    const input = document.querySelector('#jp-list input[data-joint="shoulder"]') as HTMLInputElement;
    input.value = String(Number(input.value) + 10);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await page.evaluate(() => (window as any).__instacad.setExplode(20));
  await expect(tools.getByRole('button', { name: 'Move' })).toHaveAttribute('aria-disabled', 'true');
  await page.evaluate(() => (window as any).__instacad.setExplode(0));
  await expect(tools.getByRole('button', { name: 'Move' })).toHaveAttribute('aria-disabled', 'true');
  await expect(tools.getByRole('button', { name: 'Move' })).toHaveAttribute('title', 'Save or reset the pose first');
  await page.evaluate(() => document.getElementById('reset-pose')!.click());
});

test('014 R6.a: Fit fits the exploded parts', async ({ page }) => {
  await open(page, 'robot_arm.py');
  await explode(page, 100);
  await page.getByRole('button', { name: 'Fit' }).click();
  expect(await v(page, 'partsInView')).toBe(true);
});

test('014 R8.a: at 760 px a button opens the slider; Esc closes it and focus goes back', async ({ page }) => {
  await page.setViewportSize({ width: 760, height: 900 });
  await open(page, 'bracket.py');
  const btn = page.getByRole('button', { name: 'Explode' });
  await expect(page.getByRole('slider', { name: 'Explode' })).toBeHidden();
  await btn.click();
  await expect(btn).toHaveAttribute('aria-expanded', 'true');
  const slider = page.getByRole('slider', { name: 'Explode' });
  await expect(slider).toBeVisible();
  await expect(slider).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(slider).toBeHidden();
  await expect(btn).toBeFocused();
});
