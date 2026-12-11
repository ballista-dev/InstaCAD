// T8: view controls (R10).
import { test, expect, type Page } from '@playwright/test';
import { join } from 'node:path';
import { call, openViewer, EXAMPLES } from './helpers';

// Camera forward directions of spec 001 (render.py VIEWS): front looks along +Y, Z is up.
const s3 = 1 / Math.sqrt(3);
const FORWARD: Record<string, number[]> = { Iso: [-s3, s3, -s3], Front: [0, 1, 0], Top: [0, 0, -1], Right: [-1, 0, 0] };

const viewDir = (page: Page) => page.evaluate(() => (window as any).__instacad.viewer.viewDirection());

test('R10.a: presets, Fit = 100 %, zoom buttons, display modes, grid, cursor', async ({ page }) => {
  const out = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  await openViewer(page, out.result.generation);
  const bar = page.getByRole('toolbar', { name: 'Canvas controls' });

  for (const [name, f] of Object.entries(FORWARD)) {
    await bar.getByRole('button', { name, exact: true }).click();
    await expect(bar.getByRole('button', { name, exact: true })).toHaveAttribute('aria-pressed', 'true');
    const d = await viewDir(page);
    for (let i = 0; i < 3; i++) expect(d[i]).toBeCloseTo(f[i], 3);
    // 016 R4.b: the cube presses the face of the view; Iso has no face.
    await expect(page.locator('.cube-face[aria-pressed="true"]')).toHaveCount(name === 'Iso' ? 0 : 1);
    if (name !== 'Iso') await expect(page.getByRole('button', { name: `${name} view`, exact: true })).toHaveAttribute('aria-pressed', 'true');
  }

  await bar.getByRole('button', { name: 'Zoom in' }).click();
  await expect(page.locator('#zoom-label')).toHaveText('125%');
  await bar.getByRole('button', { name: 'Fit' }).click();
  await expect(page.locator('#zoom-label')).toHaveText('100%');
  await bar.getByRole('button', { name: 'Zoom out' }).click();
  expect(parseInt((await page.locator('#zoom-label').textContent())!)).toBeLessThan(100);

  const material = () => page.evaluate(() => {
    const m = (window as any).__instacad.viewer.parts[0].mesh.material;
    return { visible: m.visible, opacity: m.opacity };
  });
  await bar.getByRole('button', { name: 'Wireframe' }).click();
  expect((await material()).visible).toBe(false);
  await bar.getByRole('button', { name: 'X-ray' }).click();
  expect(await material()).toEqual({ visible: true, opacity: 0.25 });
  await bar.getByRole('button', { name: 'Shaded' }).click();
  expect(await material()).toEqual({ visible: true, opacity: 1 });

  const grid = () => page.evaluate(() => (window as any).__instacad.viewer.grid.visible);
  expect(await grid()).toBe(true);
  await bar.getByRole('button', { name: 'Grid' }).click();
  await expect(bar.getByRole('button', { name: 'Grid' })).toHaveAttribute('aria-pressed', 'false');
  expect(await grid()).toBe(false);

  // Cursor position: mm on the surface under the pointer, blank over empty space.
  await bar.getByRole('button', { name: 'Iso', exact: true }).click();
  await bar.getByRole('button', { name: 'Fit' }).click();
  const top = await page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    const p = v.parts.find((q: any) => q.name === 'base');
    const i = p.data.faces.findIndex((f: any) => f.normal && f.normal[2] > 0.99);
    return { s: v.pointOnScreen([10, -30, 5]), i };
  });
  await page.mouse.move(top.s.x, top.s.y);
  await expect(page.locator('#cursor')).toHaveText(/X 10\.\d\s+Y -30\.\d\s+Z 5\.0 mm/);
  await page.mouse.move(300, 160);
  await expect(page.locator('#cursor')).toHaveText('');

  // A user orbit releases the preset button.
  const box = (await page.locator('#viewport').boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 80, box.y + box.height / 2 + 30, { steps: 8 });
  await page.mouse.up();
  await expect(bar.locator('[aria-pressed="true"][data-value="iso"]')).toHaveCount(0);
  await expect(page.locator('.cube-face[aria-pressed="true"]')).toHaveCount(0);
});
