// Spec 013: the BOM tab (R3.a, R6.a) and the BOM (CSV) export.
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { call, clearSelection, copyModel, openViewer } from './helpers';

async function openArm(page: Page) {
  const out = await call('run_model', { path: copyModel('robot_arm.py') });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.getByRole('tab', { name: 'BOM' }).click();
  return out.result;
}

test('013 R3.a: BOM rows with kind, qty and the total; a row selects its first part', async ({ page }) => {
  const built = await openArm(page);
  const table = page.getByRole('table', { name: 'Bill of materials' });
  const sg90 = table.getByRole('row').filter({ hasText: 'SG90' });
  await expect(sg90).toContainText('Buy');
  await expect(sg90.locator('[data-col="qty"]')).toHaveText('2');
  await expect(table.locator('tfoot')).toContainText(`Total mass ${built.mass_total_g.toFixed(1)} g`);

  const servos = built.parts.filter((p: any) => p.standard === 'SG90').map((p: any) => p.name);
  await sg90.click();
  await expect(page.locator(`#parts-list .tree-item[data-part="${servos[0]}"]`)).toHaveAttribute('aria-current', 'true');
  await expect.poll(async () => (await call('get_selection')).result.part).toBe(servos[0]);
  await expect.poll(() => page.evaluate(() => (window as any).__instacad.viewer.secondaryParts())).toEqual([servos[1]]);
  await page.keyboard.press('Escape');
  await expect.poll(() => page.evaluate(() => (window as any).__instacad.viewer.secondaryParts())).toEqual([]);
});

test('013 R6.a: arrow keys move between rows, Enter selects', async ({ page }) => {
  await openArm(page);
  const rows = page.locator('#bom-body tr');
  await rows.first().focus();
  await page.keyboard.press('ArrowDown');
  await expect(rows.nth(1)).toBeFocused();
  await page.keyboard.press('Enter');
  const first = (await rows.nth(1).getAttribute('data-parts'))!.split(';')[0];
  await expect.poll(async () => (await call('get_selection')).result.part).toBe(first);
});

test('013 R5.a: Export ▾ BOM (CSV) writes the CSV next to the other exports', async ({ page }) => {
  await openArm(page);
  await page.getByRole('button', { name: 'Export ▾' }).click();
  await page.getByRole('menuitem', { name: 'BOM (CSV)' }).click();
  const notice = page.locator('#notice');
  await expect(notice).toContainText('robot_arm_bom.csv');
  const path = (await notice.textContent())!.replace(/^.*: /, '').trim();
  expect(readFileSync(path, 'utf-8').split('\r\n')[0]).toBe('item,name,kind,qty,material,mass_each_g,mass_g,parts,note');
});
