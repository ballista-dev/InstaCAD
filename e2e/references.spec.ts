// Spec 006 T3: references in the viewer (R6.a): gray 50 % meshes, the References section, keyboard select,
// eye buttons, a hidden reference is not drawn and not pickable, and visibility stays across rebuilds.
import { expect, test, type Page } from '@playwright/test';
import { join } from 'node:path';
import { EXAMPLES, call, clearSelection, openViewer, waitGeneration } from './helpers';

const MODEL = join(EXAMPLES, 'motor_mount.py'); // the e2e copy, with its imports/ folder

const refMesh = (page: Page) => page.evaluate(() => {
  const r = (window as any).__instacad.viewer.refs[0];
  const m = r.mesh.material;
  return { visible: r.mesh.visible, opacity: m.opacity, transparent: m.transparent, color: m.color.getHex() };
});

async function clickReference(page: Page) {
  const p = await page.evaluate(() => (window as any).__instacad.viewer.referencePointOnScreen('motor'));
  await page.mouse.click(p.x, p.y);
}

test('R6.a: keyboard select, hide and show a reference; hidden is not pickable; kept across rebuilds', async ({ page }) => {
  const out = await call('run_model', { path: MODEL });
  expect(out.is_error).toBe(false);
  expect(out.result.references.map((r: any) => r.name)).toEqual(['motor']);
  await openViewer(page, out.result.generation);
  await clearSelection(page);

  expect(await refMesh(page)).toEqual({ visible: true, opacity: 0.5, transparent: true, color: 0xc4c9d1 });
  await expect(page.locator('#refs-count')).toHaveText('1');

  // Keyboard only: open the section, select the row, hide with the eye button, show again.
  const head = page.locator('#sec-refs .section-head');
  await head.focus();
  await page.keyboard.press('Enter');
  await expect(head).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Tab');
  await expect(page.locator('#refs-list .tree-item[data-ref="motor"]')).toBeFocused();
  await expect(page.locator('#refs-list .tree-item[data-ref="motor"] .note')).toHaveText('STL');
  await page.keyboard.press('Enter');
  await expect(page.locator('#sel-title')).toHaveText('Selected: reference motor');
  await expect.poll(async () => (await call('get_selection')).result).toMatchObject({ kind: 'reference', name: 'motor' });

  await page.keyboard.press('Tab');
  const eye = page.locator('#refs-list .eye[data-ref="motor"]');
  await expect(eye).toBeFocused();
  await expect(eye).toHaveAttribute('aria-label', 'Hide motor');
  await expect(eye).toHaveAttribute('aria-pressed', 'false');
  await page.keyboard.press('Enter');
  await expect(eye).toHaveAttribute('aria-label', 'Show motor');
  await expect(eye).toHaveAttribute('aria-pressed', 'true');
  expect((await refMesh(page)).visible).toBe(false);

  // Hidden: a Part-mode click where the reference is picks nothing.
  await page.locator('[data-group="pick"] [data-value="part"]').click();
  await clickReference(page);
  await expect.poll(async () => (await call('get_selection')).result.kind).toBeNull();
  await expect(page.locator('#selection-card')).toBeHidden();

  // Visibility stays across a rebuild.
  const again = await call('run_model', { path: MODEL });
  await waitGeneration(page, again.result.generation);
  expect((await refMesh(page)).visible).toBe(false);
  await expect(page.locator('#refs-list .eye[data-ref="motor"]')).toHaveAttribute('aria-pressed', 'true');

  await page.locator('#refs-list .eye[data-ref="motor"]').focus();
  await page.keyboard.press('Space');
  await expect(page.locator('#refs-list .eye[data-ref="motor"]')).toHaveAttribute('aria-label', 'Hide motor');
  expect((await refMesh(page)).visible).toBe(true);

  // Shown: the same click selects the reference.
  await clickReference(page);
  await expect.poll(async () => (await call('get_selection')).result).toMatchObject({ kind: 'reference', name: 'motor' });
  await expect(page.locator('#selection-card')).toBeVisible();
  await expect(page.locator('#sel-title')).toHaveText('Selected: reference motor');
  await clearSelection(page);
  await page.locator('[data-group="pick"] [data-value="face"]').click();
});

test('R7.a place: a move Z in the Part tab changes only that REFERENCES entry; the POST 409 is in tests/test_import.py', async ({ page }) => {
  const { copyFileSync, cpSync, mkdtempSync, readFileSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-ref-'));
  cpSync(join(EXAMPLES, 'imports'), join(dir, 'imports'), { recursive: true });
  const model = join(dir, 'motor_mount.py');
  copyFileSync(MODEL, model);
  const before = readFileSync(model, 'utf8');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#sec-refs .section-head').click();
  await page.locator('#refs-list .tree-item[data-ref="motor"]').click();
  await page.locator('#tab-part').click();
  const z = page.locator('#pl-move-z');
  await expect(z).toHaveValue('4');
  await z.fill('6');
  await z.press('Enter');
  await waitGeneration(page, out.result.generation + 1);
  const after = readFileSync(model, 'utf8');
  expect(after).toBe(before.replace('"move": [0.0, 0.0, 4.0]', '"move": [0.0, 0.0, 6.0]'));
  const nodes = (await call('history', { path: model })).result.nodes;
  expect(nodes.at(-1).label).toBe('Moved motor +2 Z');
  await expect(page.locator('#sel-title')).toHaveText('Selected: reference motor');

  await clearSelection(page);
});

test('R7 gizmo: drag the Z handle of a selected reference with Snap on; only its REFERENCES entry changes', async ({ page }) => {
  const { copyFileSync, cpSync, mkdtempSync, readFileSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-ref-'));
  cpSync(join(EXAMPLES, 'imports'), join(dir, 'imports'), { recursive: true });
  const model = join(dir, 'motor_mount.py');
  copyFileSync(MODEL, model);
  const before = readFileSync(model, 'utf8');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#snap').click();
  await page.locator('#sec-refs .section-head').click();
  await page.locator('#refs-list .tree-item[data-ref="motor"]').click();
  const move = page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' });
  await expect(move).not.toHaveAttribute('aria-disabled', 'true');
  await move.click();
  await page.waitForFunction(() => (window as any).__instacad.viewer.gizmo?.part === 'motor');
  const sent: string[] = [];
  page.on('request', (r) => { if (r.method() === 'POST' && /\/api\/(reference|placement)$/.test(r.url())) sent.push(r.url()); });

  const at = await page.evaluate(() => (window as any).__instacad.viewer.gizmoPointOnScreen([0, 0, 1], 0.45));
  await page.mouse.move(at.x, at.y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(at.x, at.y - (60 * i) / 8);
  await page.mouse.up();
  await waitGeneration(page, out.result.generation + 1);
  expect(sent.map((u) => u.split('/').pop())).toEqual(['reference']);

  const after = readFileSync(model, 'utf8');
  const z = Number(after.match(/"motor": \{[^}]*"move": \[0\.0, 0\.0, ([-\d.]+)\]/)![1]);
  expect(Number.isInteger(z) && z > 4).toBe(true);
  expect(after).toBe(before.replace('"move": [0.0, 0.0, 4.0]', `"move": [0.0, 0.0, ${z.toFixed(1)}]`));
  const nodes = (await call('history', { path: model })).result.nodes;
  expect(nodes.at(-1).label).toBe(`Moved motor +${z - 4} Z`);
  await page.waitForFunction(() => (window as any).__instacad.viewer.gizmo?.part === 'motor'); // picked again
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Select' }).click();
  await page.locator('#snap').click();
  await clearSelection(page);
});
