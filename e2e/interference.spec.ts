// Spec 021 R6–R9: the Interference section in the Checks tab, and a pair row that isolates the pair.
import { expect, test, type Page } from '@playwright/test';
import { copyFileSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ROOT, call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const state = (page: Page) => page.evaluate(() => (window as any).__instacad.isolateState());
const rows = (page: Page) => page.locator('#if-list .if-row');

async function openArm(page: Page) {
  const out = await call('run_model', { path: copyModel('robot_arm.py') });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.getByRole('tab', { name: 'Checks' }).click();
  return out;
}

function pairModel(): string {
  const to = join(mkdtempSync(join(tmpdir(), 'instacad-e2e-')), 'overlap_pair.py');
  copyFileSync(join(ROOT, 'tests', 'fixtures', 'overlap_pair.py'), to);
  return to;
}

async function expectAllShown(page: Page) {
  const s = await state(page);
  expect(s.parts).toEqual(['base', 'turret', 'shoulder_servo', 'upper_arm', 'elbow_servo', 'forearm', 'gripper']);
  expect(s.overlap).toBe(false);
  await expect(page.locator('#if-showing')).toBeHidden();
}

test('021 R6.a: the robot arm lists its 5 pairs, largest first', async ({ page }) => {
  await openArm(page);
  await expect(rows(page)).toHaveCount(5);
  const names = await rows(page).locator('.ck-name').allTextContents();
  expect(names).toEqual(['turret and upper_arm', 'forearm and gripper', 'upper_arm and forearm',
    'elbow_servo and forearm', 'shoulder_servo and upper_arm']);
  await expect(rows(page).first().locator('.ck-detail')).toHaveText('4310.61 mm³ shared');
  await expect(page.locator('#if-title')).toHaveText('Interference');
});

test('021 R6.b: no overlap is one pass row; a failed pair makes the list incomplete', async ({ page }) => {
  const out = await call('run_model', { path: copyModel('box_lid.py') });
  await openViewer(page, out.result.generation);
  await page.getByRole('tab', { name: 'Checks' }).click();
  const items = page.locator('#if-list li');
  await expect(items).toHaveCount(1);
  await expect(items.first()).toHaveAttribute('data-status', 'pass');
  await expect(items.first()).toHaveText('No parts overlap');
  // A boolean failure cannot be made from a model file here: the page gets a scene with one failed pair.
  await page.evaluate(() => {
    const i = (window as any).__instacad;
    i.showInterference({ ...i.page.scene, interference: { pairs: [], pairs_total: 1, pairs_tested: 1, part_warnings: [],
      failed: [{ parts: ['box', 'lid'], message: 'RuntimeError: boom' }] } });
  });
  await expect(items.first()).toHaveText('The check is incomplete');
  await expect(items.nth(1)).toContainText('Not checked: RuntimeError: boom');
});

test('021 R7.a: a row isolates the pair in every display mode; the camera stays; BOM overlay hidden', async ({ page }) => {
  await openArm(page);
  await page.locator('#parts-list .tree-item[data-part="base"]').click();
  const before = await state(page);
  await rows(page).first().click();
  await expect(rows(page).first()).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('#if-showing')).toHaveText('Showing turret and upper_arm. Show all');
  let s = await state(page);
  expect(s.parts).toEqual(['turret', 'upper_arm']);
  expect(s.references).toEqual([]);
  expect(s.opacity).toEqual({ turret: 0.35, upper_arm: 0.35 });
  expect([s.overlap, s.overlapColor]).toEqual([true, '#ff00ff']);
  expect(s.camera).toEqual(before.camera);
  for (const mode of ['xray', 'wireframe', 'shaded']) {
    await page.locator(`[data-group="display"] [data-value="${mode}"]`).click();
    s = await state(page);
    expect(s.opacity, mode).toEqual({ turret: 0.35, upper_arm: 0.35 });
  }
  await page.locator('#if-show-all').click();
  await expectAllShown(page);
  expect((await state(page)).opacity.base).toBe(1);

  // A BOM line with 2 parts: its overlay is hidden while isolated, and back after.
  await page.getByRole('tab', { name: 'BOM' }).click();
  await page.locator('#bom-body tr').filter({ hasText: 'SG90' }).click();
  await expect.poll(async () => (await state(page)).secondary).toEqual(['elbow_servo']);
  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  expect((await state(page)).secondary).toEqual([]);
  await page.locator('#if-show-all').click();
  expect((await state(page)).secondary).toEqual(['elbow_servo']);
});

test('021 R7.b: a pair with no mesh is a disabled row with the reason', async ({ page }) => {
  await openArm(page);
  await page.evaluate(() => {
    const i = (window as any).__instacad;
    const it = i.page.scene.interference;
    i.page.scene = { ...i.page.scene, interference: { ...it, pairs: it.pairs.map((p: any, k: number) =>
      (k === 0 ? { ...p, mesh: null, mesh_note: 'mesh over the size limit' } : p)) } };
    i.showInterference(i.page.scene);
  });
  const row = rows(page).first();
  await expect(row).toHaveAttribute('aria-disabled', 'true');
  await expect(row).toHaveAccessibleDescription('Shared-volume mesh not available: mesh over the size limit');
  await row.click({ force: true }); // Playwright does not click an aria-disabled button by itself
  await expect(row).toHaveAttribute('aria-pressed', 'false');
  expect((await state(page)).overlap).toBe(false);
});

test('021 R8.a: Esc ends the isolation first, then clears the selection; an open menu takes Esc before', async ({ page }) => {
  await openArm(page);
  await page.locator('#parts-list .tree-item[data-part="base"]').click();
  await expect(page.locator('#selection-card')).toBeVisible();
  await rows(page).first().click();
  await page.keyboard.press('Escape');
  await expectAllShown(page);
  await expect(page.locator('#selection-card')).toBeVisible();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part base');
  await page.keyboard.press('Escape');
  await expect(page.locator('#selection-card')).toBeHidden();

  await rows(page).first().click();
  await page.locator('#export').click();
  await expect(page.locator('#export-menu')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#export-menu')).toBeHidden();
  expect((await state(page)).parts).toEqual(['turret', 'upper_arm']);
  await page.keyboard.press('Escape');
  await expectAllShown(page);
});

test('021 R8.b: a rebuild keeps the isolation while the pair overlaps, ends it when not; another model ends it', async ({ page }) => {
  const model = pairModel();
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  expect((await state(page)).overlapBox[0]).toBeCloseTo(5, 3);

  let r = await call('set_params', { path: model, values: { offset: 8 } });
  await waitGeneration(page, r.result.generation);
  await expect(rows(page).first()).toHaveAttribute('aria-pressed', 'true');
  let s = await state(page);
  expect(s.parts).toEqual(['a', 'b']);
  expect(s.overlapBox[0]).toBeCloseTo(2, 3);
  await expect(rows(page).first()).toBeFocused();

  r = await call('set_params', { path: model, values: { offset: 12 } });
  await waitGeneration(page, r.result.generation);
  await expect(page.locator('#if-list li')).toHaveText(['No parts overlap']);
  s = await state(page);
  expect([s.parts, s.overlap]).toEqual([['a', 'b'], false]);
  await expect(page.locator('#if-title')).toBeFocused();

  r = await call('set_params', { path: model, values: { offset: 5 } });
  await waitGeneration(page, r.result.generation);
  await rows(page).first().click();
  const arm = await call('run_model', { path: copyModel('robot_arm.py') });
  await waitGeneration(page, arm.result.generation);
  await expectAllShown(page);
});

test('021 R8.c: leaving the Checks tab, or a tree click on a hidden part, ends the isolation', async ({ page }) => {
  await openArm(page);
  await rows(page).first().click();
  await page.getByRole('tab', { name: 'BOM' }).click();
  await expectAllShown(page);

  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  await page.getByRole('tab', { name: 'Checks' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Checks' })).toHaveAttribute('aria-selected', 'false');
  await expectAllShown(page);

  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  await page.locator('#parts-list .tree-item[data-part="base"]').click();
  await expectAllShown(page);
  await expect(page.locator('#sel-title')).toHaveText('Selected: part base');
});

test('021 R8.d: keyboard only: Enter and Space on a row, Show all puts focus back on the row', async ({ page }) => {
  await openArm(page);
  const first = rows(page).first();
  await first.focus();
  await page.keyboard.press('Enter');
  await expect(first).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Space');
  await expect(first).toHaveAttribute('aria-pressed', 'false');
  await page.keyboard.press('Enter');
  await expect(first).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Shift+Tab');
  await expect(page.locator('#if-show-all')).toBeFocused();
  await page.keyboard.press('Enter');
  await expectAllShown(page);
  await expect(first).toBeFocused();
});

test('021 R9.a: hidden parts cannot be picked or measured; visible ones can; Move is off', async ({ page }) => {
  await openArm(page);
  await rows(page).first().click();
  const at = (xyz: number[]) => page.evaluate((p) => (window as any).__instacad.viewer.pointOnScreen(p), xyz);
  const base = await at([0, -38, 5]); // the base's front side: nothing of the pair is in front of it
  const box = await page.evaluate(() => (window as any).__instacad.viewer.partBox('turret'));
  const turret = await at([0, box.min[1] + 0.5, box.min[2] + 2]);

  await page.mouse.click(base.x, base.y);
  await expect(page.locator('#selection-card')).toBeHidden();
  await page.mouse.click(turret.x, turret.y);
  await expect(page.locator('#sel-title')).toHaveText('Selected: face of turret');
  await page.keyboard.press('Escape'); // the isolation first
  await rows(page).first().click();

  await page.locator('[data-group="pick"] [data-value="edge"]').click();
  const edge = await page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    const base = v.parts.find((p: any) => p.name === 'base');
    for (let e = 0; e < base.data.edges.length; e++) {
      const s = v.shownEdgePointOnScreen('base', e);
      if (v.hit(s.x, s.y)?.object.userData.part !== 'turret') return s; // a base edge point with no turret in front
    }
    return null;
  });
  await page.mouse.click(edge.x, edge.y);
  await expect.poll(async () => (await call('get_selection')).result.part ?? null).not.toBe('base');
  await page.locator('[data-group="pick"] [data-value="face"]').click();

  await page.locator('[data-group="tool"] [data-value="measure"]').click();
  await page.mouse.click(base.x, base.y);
  expect(await page.evaluate(() => (window as any).__instacad.viewer.measurePts.length)).toBe(0);
  await page.locator('[data-group="tool"] [data-value="select"]').click();
  const move = page.locator('[data-group="tool"] [data-value="move"]');
  await expect(move).toHaveAttribute('aria-disabled', 'true');
  await expect(move).toHaveAttribute('title', 'Show all parts to move a part.');
});

/** Two overlapping cubes a and b, a free cube c (no joint: the gizmo can take it) and an STL reference motor. */
function freeModel(): string {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-'));
  mkdirSync(join(dir, 'imports'));
  copyFileSync(join(ROOT, 'examples', 'imports', 'nema17_ref.stl'), join(dir, 'imports', 'nema17_ref.stl'));
  const to = join(dir, 'free.py');
  writeFileSync(to, [
    'from build123d import *', '', 'PARAMS = {}', '',
    'REFERENCES = {',
    '    "motor": {"file": "imports/nema17_ref.stl", "move": [80.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},',
    '}', '', '',
    'def build(p):',
    '    return {"a": Box(10, 10, 10), "b": Pos(5, 0, 0) * Box(10, 10, 10), "c": Pos(40, 0, 0) * Box(10, 10, 10)}', '',
  ].join('\n'));
  return to;
}

async function openFree(page: Page) {
  const out = await call('run_model', { path: freeModel() });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
}

test('021 code review 2: a selected part with the gizmo, hidden by the isolation, shows no highlight', async ({ page }) => {
  await openFree(page);
  await page.locator('#parts-list .tree-item[data-part="c"]').click();
  await page.locator('[data-group="tool"] [data-value="move"]').click();
  await expect.poll(async () => (await state(page)).highlight).toBe(true);
  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  let s = await state(page);
  expect([s.parts, s.highlight]).toEqual([['a', 'b'], false]);
  await page.locator('#if-show-all').click();
  s = await state(page);
  expect([s.parts, s.highlight]).toEqual([['a', 'b', 'c'], true]);
  await expect(page.locator('#sel-title')).toHaveText('Selected: part c');
});

test('021 code review 3: a reference eye click while isolated keeps the reference highlight for after', async ({ page }) => {
  await openFree(page);
  const head = page.locator('.section-head[aria-controls="refs-body"]');
  if ((await head.getAttribute('aria-expanded')) !== 'true') await head.click(); // the section starts closed
  await page.locator('#refs-list .tree-item[data-ref="motor"]').click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: reference motor');
  await page.getByRole('tab', { name: 'Checks' }).click();
  await rows(page).first().click();
  expect((await state(page)).references).toEqual([]);
  const eye = page.locator('#refs-list .eye[data-ref="motor"]');
  await eye.click();
  await eye.click();
  expect((await state(page)).references).toEqual([]); // still hidden: the pair is isolated
  await page.locator('#if-show-all').click();
  const s = await state(page);
  expect([s.references, s.highlight]).toEqual([['motor'], true]);
});

test('021 code review 4: an open bed form takes Esc before the isolation', async ({ page }) => {
  await openFree(page);
  await page.getByRole('tab', { name: 'Checks' }).click();
  await page.locator('#edit-bed').click();
  await expect(page.locator('#bed-form')).toBeVisible();
  await rows(page).first().click();
  await expect(rows(page).first()).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.locator('#bed-form')).toBeHidden();
  expect((await state(page)).parts).toEqual(['a', 'b']);
  await page.keyboard.press('Escape');
  expect((await state(page)).parts).toEqual(['a', 'b', 'c']);
});

test('021 R9.b: rows are off during a joint preview or with explode; starting one ends the isolation', async ({ page }) => {
  await openArm(page);
  await rows(page).first().click();
  await page.evaluate(() => {
    const input = document.querySelector('#jp-list input[data-joint="elbow"]') as HTMLInputElement;
    input.value = '60';
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await expectAllShown(page);
  await expect(rows(page).first()).toHaveAttribute('aria-disabled', 'true');
  await expect(rows(page).first()).toHaveAccessibleDescription(
    'The list is for the pose of this build. Save or reset the pose, and set explode to 0, to show a pair.');
  await page.evaluate(() => document.getElementById('reset-pose')!.click()); // Reset is in the Joints tab
  await expect(rows(page).first()).not.toHaveAttribute('aria-disabled', 'true');

  await rows(page).first().click();
  await page.evaluate(() => (window as any).__instacad.setExplode(50));
  await expectAllShown(page);
  await expect(rows(page).first()).toHaveAttribute('aria-disabled', 'true');
  await page.evaluate(() => (window as any).__instacad.setExplode(0));
  await expect(rows(page).first()).not.toHaveAttribute('aria-disabled', 'true');
});
