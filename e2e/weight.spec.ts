// Spec 012 R7.a: the Part tab shows the kind, the material and the mass with its source.
import { expect, test } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

test('012 R7.a: a printed part shows Material PLA and a mass from volume (upper bound)', async ({ page }) => {
  const out = await call('run_model', { path: copyModel('robot_arm.py') });
  await openViewer(page, out.result.generation);
  await page.locator('#parts-list .tree-item[data-part="upper_arm"]').click();
  await page.getByRole('tab', { name: 'Part' }).click();
  const info = page.locator('#part-info');
  await expect(info.locator('dd[data-field="kind"]')).toHaveText('Printed');
  await expect(info.locator('dd[data-field="material"]')).toHaveText('PLA');
  const arm = out.result.parts.find((p: any) => p.name === 'upper_arm');
  await expect(info.locator('dd[data-field="mass"]')).toHaveText(`${arm.mass_g.toFixed(1)} g, from volume (upper bound)`);
});

// Spec 020 R6.a, R7.a, R7.b: center of mass and printed mass in the Part tab, and the Model list.
const PRINT = { infill_percent: 20, wall_mm: 1 };

function armWithPrinter(settings: object | null): string {
  const model = copyModel('robot_arm.py');
  if (settings) {
    mkdirSync(join(dirname(model), '.instacad'));
    writeFileSync(join(dirname(model), '.instacad', 'printer.json'), JSON.stringify(settings));
  }
  return model;
}

const centerText = (c: number[]) => `(${c.map((v) => v.toFixed(1)).join(', ')}) mm`;

test('020 R6.a: a printed part shows its center of mass and the printed mass estimate', async ({ page }) => {
  const out = await call('run_model', { path: armWithPrinter(PRINT) });
  await openViewer(page, out.result.generation);
  await page.locator('#parts-list .tree-item[data-part="upper_arm"]').click();
  await page.getByRole('tab', { name: 'Part' }).click();
  const info = page.locator('#part-info');
  const arm = out.result.parts.find((p: any) => p.name === 'upper_arm');
  await expect(info.locator('dd[data-field="center of mass"]')).toHaveText(centerText(arm.center_of_mass));
  await expect(info.locator('dd[data-field="printed mass"]'))
    .toHaveText(`${arm.printed_mass_g.toFixed(1)} g, estimate (20 % infill, 1 mm walls)`);

  const plain = await call('run_model', { path: armWithPrinter(null) });
  await waitGeneration(page, plain.result.generation);
  await page.locator('#parts-list .tree-item[data-part="upper_arm"]').click();
  await expect(info.locator('dd[data-field="printed mass"]'))
    .toHaveText('set infill_percent and wall_mm in .instacad/printer.json');
});

test('020 R7.a: with no selection the Model list shows mass, estimated mass and center of mass', async ({ page }) => {
  const out = await call('run_model', { path: armWithPrinter(PRINT) });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.getByRole('tab', { name: 'Part' }).click();
  const info = page.locator('#part-info');
  await expect(info.locator('.empty')).toHaveText('Select a part to see its details.');
  const scene = await page.evaluate(() => (window as any).__instacad.page.scene);
  await expect(info.locator('dd[data-field="mass"]')).toHaveText(`${scene.mass_total_g.toFixed(1)} g, solid`);
  await expect(info.locator('dd[data-field="estimated mass"]')).toHaveText(
    `${scene.mass_used_total_g.toFixed(1)} g, estimate (printed parts at 20 % infill, 1 mm walls; other parts as known)`);
  await expect(info.locator('dd[data-field="center of mass"]')).toHaveText(`${centerText(scene.center_of_mass)}, estimate`);

  const plain = await call('run_model', { path: armWithPrinter(null) });
  await waitGeneration(page, plain.result.generation);
  await expect(info.locator('dd[data-field="mass"]')).toBeVisible();
  await expect(info.locator('dd[data-field="estimated mass"]')).toHaveCount(0);
});

test('020 R7.b: the center of mass follows the joint preview and returns after reset', async ({ page }) => {
  const model = armWithPrinter(PRINT);
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.getByRole('tab', { name: 'Part' }).click();
  const row = page.locator('#part-info dd[data-field="center of mass"]');
  const built = await row.textContent();
  await page.evaluate(() => {
    const input = document.querySelector('#jp-list input[data-joint="elbow"]') as HTMLInputElement;
    input.value = '30';
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await expect(row).toHaveText(/\(preview pose\)$/);
  const moved = (await row.textContent())!;
  expect(moved).not.toBe(built);
  const want = (await call('mass_properties', { path: model, joints: { elbow: 30 } })).result.center_of_mass;
  const got = moved.match(/\(([-\d.]+), ([-\d.]+), ([-\d.]+)\)/)!.slice(1).map(Number);
  got.forEach((v, i) => expect(Math.abs(v - want[i])).toBeLessThanOrEqual(0.1));
  await page.getByRole('tab', { name: 'Joints' }).click(); // Reset is in the Joints tab
  await page.locator('#reset-pose').click();
  await page.getByRole('tab', { name: 'Part' }).click();
  await expect(row).toHaveText(built!);
});
