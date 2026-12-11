// T8: keyboard and accessibility (R15).
import { test, expect } from '@playwright/test';
import { join } from 'node:path';
import { call, openViewer, EXAMPLES } from './helpers';

test('R15.a: keyboard reaches Export ▾, the tabs, the sections and the Parts tree', async ({ page }) => {
  const out = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  await openViewer(page, out.result.generation);

  // Export ▾ opens with the keyboard and closes with Escape.
  const exportBtn = page.getByRole('button', { name: 'Export ▾' });
  await exportBtn.focus();
  const outline = await exportBtn.evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(outline).not.toBe('none'); // visible focus
  await page.keyboard.press('Enter');
  await expect(exportBtn).toHaveAttribute('aria-expanded', 'true');
  await expect(page.getByRole('menuitem', { name: 'STL' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('menuitem', { name: '3MF' })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('menu')).toBeHidden();
  await expect(exportBtn).toBeFocused();

  // Properties tabs: arrows.
  await page.getByRole('tab', { name: 'Part' }).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(page.getByRole('tab', { name: 'Params' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tab', { name: 'Params' })).toBeFocused();

  // A section collapses with Enter and Space.
  const refs = page.getByRole('button', { name: 'References', exact: true });
  await refs.focus();
  await page.keyboard.press('Enter');
  await expect(refs).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Space');
  await expect(refs).toHaveAttribute('aria-expanded', 'false');

  // Parts tree: arrows move, Enter selects.
  const tree = page.locator('#parts-list');
  await tree.getByRole('button', { name: 'base' }).focus();
  await page.keyboard.press('ArrowDown');
  await expect(tree.getByRole('button', { name: 'upright' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#sel-title')).toHaveText('Selected: part upright');
  await page.keyboard.press('ArrowUp');
  await expect(tree.getByRole('button', { name: 'base' })).toBeFocused();

  // Live regions, and every button has a name.
  await expect(page.locator('.card-area')).toHaveAttribute('aria-live', 'polite');
  await expect(page.locator('#notice')).toHaveAttribute('aria-live', 'polite');
  await expect(page.locator('#error-banner')).toHaveAttribute('role', 'alert');
  const unnamed = await page.locator('button').evaluateAll((bs) =>
    bs.filter((b) => !(b.getAttribute('aria-label') || b.textContent?.trim())).map((b) => b.outerHTML));
  expect(unnamed).toEqual([]);
});
