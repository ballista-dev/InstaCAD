// Spec 005 T3: the Joints section (R11.a), the Joint preview (R6.a, R7.a), the unsaved-pose rules (R8.a),
// Save pose and Reset (R9.a), the gizmo on jointed parts (R10.a) and keyboard use (R12.a).
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { EXAMPLES, call, clearSelection, copyModel, openViewer, waitGeneration } from './helpers';

const REASON = 'Save or reset the pose first';
const ROWS = 6; // 4 moving joints and 2 fixed servo mounts in examples/robot_arm.py

async function openArm(page: Page) {
  const model = copyModel('robot_arm.py');
  const out = await call('run_model', { path: model });
  expect(out.is_error).toBe(false);
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  return { model, out };
}

/** Move a Joint preview slider as a drag would: set the value and fire `input`. */
async function slide(page: Page, joint: string, value: number) {
  await page.evaluate(([j, v]) => {
    const input = document.querySelector(`#jp-list input[data-joint="${j}"]`) as HTMLInputElement;
    input.value = String(v);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, [joint, value] as const);
}

const shoulderValue = (model: string) =>
  Number(readFileSync(model, 'utf8').match(/"shoulder": \{[^}]*"value": ([-\d.]+)/s)![1]);

test('R11.a: the Joints section lists each joint with its type and value; empty state', async ({ page }) => {
  await openArm(page);
  const rows = page.locator('#joints-list .tree-item');
  await expect(rows).toHaveCount(ROWS);
  await expect(page.locator('#joints-count')).toHaveText(String(ROWS));
  await expect(page.locator('#joints-list .tree-item[data-joint="shoulder"] .note')).toHaveText('hinge · 30°');
  await expect(page.locator('#joints-list .tree-item[data-joint="elbow"] .note')).toHaveText('hinge · 90°');
  await expect(page.locator('#joints-list .tree-item[data-joint="grip"] .note')).toHaveText('slider · 10 mm');
  await expect(page.locator('#joints-list .tree-item[data-joint="elbow_mount"] .note')).toHaveText('fixed');
  await expect(page.locator('#jp-list input')).toHaveCount(4); // a fixed joint has no slider
  const out = await call('run_model', { path: join(EXAMPLES, 'box_lid.py') });
  await waitGeneration(page, out.result.generation);
  await expect(page.locator('#joints-empty')).toHaveText('No joints. Ask the agent to add one.');
  await expect(page.locator('#joint-preview')).toBeHidden();
});

test('R6.a: a face picked on the posed forearm equals the worker face', async ({ page }) => {
  const { model } = await openArm(page);
  // The forearm face that looks most toward the iso camera.
  const target = await page.evaluate(() => {
    const w = (window as any).__instacad;
    const faces = w.page.scene.parts.find((p: any) => p.name === 'forearm').faces;
    const dir = w.viewer.viewDirection();
    let best = -1;
    let score = -2;
    faces.forEach((f: any, i: number) => {
      const d = f.normal ? -(f.normal[0] * dir[0] + f.normal[1] * dir[1] + f.normal[2] * dir[2]) : -2;
      if (d > score) { score = d; best = i; }
    });
    return { index: best, xy: w.viewer.faceCenterOnScreen('forearm', best) };
  });
  await page.mouse.click(target.xy.x, target.xy.y);
  await expect.poll(async () => (await call('get_selection')).result.part).toBe('forearm');
  const sel = (await call('get_selection')).result;
  expect(sel.kind).toBe('face');
  const expr = `[list(parts["forearm"].faces()[${sel.index}].center(CenterOf.MASS)), ` +
    `list(parts["forearm"].faces()[${sel.index}].normal_at())]`;
  const [center, normal] = (await call('inspect', { path: model, expr })).result.value;
  for (let i = 0; i < 3; i++) {
    expect(Math.abs(sel.hints.center[i] - center[i])).toBeLessThan(0.01);
    expect(Math.abs(sel.hints.normal[i] - normal[i])).toBeLessThan(0.01);
  }
});

test('R7.a: the shoulder slider moves the forearm like the worker does, with no request', async ({ page }) => {
  const { model } = await openArm(page);
  const sent: string[] = [];
  page.on('request', (r) => sent.push(r.url()));
  await slide(page, 'shoulder', 60);
  const box = await page.evaluate(() => (window as any).__instacad.viewer.partBox('forearm'));
  await page.waitForTimeout(300);
  expect(sent).toHaveLength(0);
  const slider = page.getByLabel('shoulder', { exact: true });
  await expect(slider).toHaveAttribute('aria-valuetext', '60 degrees');
  await expect(page.locator('#jp-list .jp-value').nth(1)).toHaveText('60°');
  await expect(page.locator('#parts-list .tree-item[data-part="forearm"] .note')).toHaveText('moving');
  await expect(page.locator('#parts-list .tree-item[data-part="base"] .note')).toHaveText('');
  const m = (await call('measure', { path: model, part: 'forearm', joints: { shoulder: 60 } })).result.parts[0].bbox;
  for (const k of ['min', 'max'] as const) {
    for (let i = 0; i < 3; i++) expect(Math.abs(box[k][i] - m[k][i])).toBeLessThan(0.05);
  }
  // A joint row selects the joint and draws its axis in the preview pose.
  await page.locator('#joints-list .tree-item[data-joint="elbow"]').click();
  await expect(page.locator('#joints-list .tree-item[data-joint="elbow"]')).toHaveAttribute('aria-current', 'true');
  expect(await page.evaluate(() => !!(window as any).__instacad.viewer.jointAxis)).toBe(true);
});

test('R8.a: an unsaved pose turns off Pick, Measure, Move and Export with the reason; Reset turns them on', async ({ page }) => {
  await openArm(page);
  await page.locator('#parts-list .tree-item[data-part="gripper"]').click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part gripper');
  await slide(page, 'elbow', 45);
  await expect(page.locator('#sel-title')).toHaveText('From an older build: part gripper'); // stale on the first move
  const tools = page.getByRole('toolbar', { name: 'Tools' });
  for (const name of ['Measure', 'Move']) {
    await expect(tools.getByRole('button', { name })).toHaveAttribute('aria-disabled', 'true');
    await expect(tools.getByRole('button', { name })).toHaveAttribute('title', REASON);
  }
  const face = page.getByRole('group', { name: 'Pick' }).getByRole('button', { name: 'Face' });
  await expect(face).toHaveAttribute('title', REASON);
  await expect(page.locator('#parts-list .tree-item[data-part="base"]')).toHaveAttribute('aria-disabled', 'true');
  await expect(page.locator('#export')).toBeDisabled();
  await expect(page.locator('#export')).toHaveAttribute('title', REASON);
  await expect(page.locator('#jp-unsaved')).toBeVisible();
  // A click on the canvas or the tree picks nothing.
  await page.locator('#parts-list .tree-item[data-part="base"]').click({ force: true }); // aria-disabled
  const c = await page.evaluate(() => (window as any).__instacad.viewer.faceCenterOnScreen('base', 0));
  await page.mouse.click(c.x, c.y);
  await page.waitForTimeout(300);
  await expect(page.locator('#sel-title')).toHaveText('From an older build: part gripper');

  await page.getByRole('tab', { name: 'Joints' }).click();
  await expect(page.locator('#pose-status')).toHaveText('Unsaved pose');
  await page.getByRole('button', { name: 'Reset' }).click();
  await expect(page.locator('#pose-status')).toBeHidden();
  await expect(tools.getByRole('button', { name: 'Measure' })).not.toHaveAttribute('aria-disabled', 'true');
  await expect(face).not.toHaveAttribute('aria-disabled', 'true');
  await expect(page.locator('#export')).toBeEnabled();
  await page.locator('#parts-list .tree-item[data-part="turret"]').click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part turret');
});

test('R9.a: Save pose writes the file by You; a 409 writes nothing; an agent scene resets the preview', async ({ page }) => {
  const { model } = await openArm(page);
  await slide(page, 'shoulder', 60);
  await page.getByRole('tab', { name: 'Joints' }).click();
  const gen = await page.evaluate(() => (window as any).__instacad.page.generation);
  await page.getByRole('button', { name: 'Save pose' }).click();
  await waitGeneration(page, gen + 1);
  expect(shoulderValue(model)).toBe(60);
  expect(readFileSync(model, 'utf8')).toContain('"value": 60.0');
  const last = page.locator('#history-list .step').last();
  await expect(last.locator('.step-label')).toHaveText('shoulder 30° → 60°');
  await expect(last.locator('.step-meta')).toContainText('You');
  await expect(page.locator('#pose-status')).toBeHidden();
  await expect(page.locator('#notice')).not.toContainText('Pose preview reset');

  // Another scene is published while the save is on its way: 409, nothing written.
  await slide(page, 'shoulder', 45);
  const before = readFileSync(model);
  const nodes = (await call('history', { path: model })).result.nodes.length;
  await page.route('**/api/joints', async (route) => {
    await call('run_model', { path: model, params: { link_width: 22 } });
    await route.continue();
  });
  const answer = page.waitForResponse((r) => r.url().endsWith('/api/joints'));
  await page.getByRole('button', { name: 'Save pose' }).click();
  expect((await answer).status()).toBe(409);
  await page.unroute('**/api/joints');
  expect(readFileSync(model).equals(before)).toBe(true);
  await expect(page.locator('#notice')).toContainText('Nothing was written');
  await expect(page.getByLabel('shoulder', { exact: true })).toHaveAttribute('aria-valuetext', '45 degrees'); // kept
  expect((await call('history', { path: model })).result.nodes.length).toBe(nodes);

  // The agent writes a new value while the owner drags: the preview resets, with the notice.
  const now = await page.evaluate(() => (window as any).__instacad.page.generation);
  await slide(page, 'shoulder', 50);
  const r = await call('set_joints', { path: model, values: { shoulder: 20 } });
  await waitGeneration(page, Math.max(now + 1, r.result.generation));
  await expect(page.locator('#notice')).toHaveText('Pose preview reset: the model changed');
  await expect(page.getByLabel('shoulder', { exact: true })).toHaveValue('20');
});

test('R10.a: Move is off for a part a joint moves and for a joint parent, with the reason', async ({ page }) => {
  await openArm(page);
  const move = page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' });
  await page.locator('#parts-list .tree-item[data-part="forearm"]').click();
  await expect(move).toHaveAttribute('aria-disabled', 'true');
  await expect(move).toHaveAttribute('title', 'This part moves with joint elbow. Change the joint, or ask the agent.');
  await page.getByRole('tab', { name: 'Part' }).click();
  await expect(page.getByRole('tabpanel', { name: 'Part' }).getByLabel('Move X')).toBeDisabled();
  await page.locator('#parts-list .tree-item[data-part="base"]').click();
  await expect(move).toHaveAttribute('title', 'This part is in joint turn. Ask the agent to move it.');
});

test('R12.a: keyboard only: select a joint, move its slider, save, move again and reset', async ({ page }) => {
  const { model } = await openArm(page);
  const row = page.locator('#joints-list .tree-item[data-joint="shoulder"]');
  await row.focus();
  await page.keyboard.press('Enter');
  await expect(row).toHaveAttribute('aria-current', 'true');
  const slider = page.getByLabel('shoulder', { exact: true });
  await expect(slider).toHaveAttribute('min', '-90');
  await expect(slider).toHaveAttribute('max', '90');
  await expect(slider).toHaveAttribute('step', '1');
  await slider.focus();
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight');
  await expect(slider).toHaveAttribute('aria-valuetext', '33 degrees');

  await page.getByRole('tab', { name: 'Params' }).focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tabpanel', { name: 'Joints' })).toBeVisible();
  const gen = await page.evaluate(() => (window as any).__instacad.page.generation);
  const save = page.getByRole('button', { name: 'Save pose' });
  await save.focus();
  await page.keyboard.press('Enter');
  await waitGeneration(page, gen + 1);
  expect(shoulderValue(model)).toBe(33);
  await expect(save).toBeFocused();

  await page.getByRole('tab', { name: 'Joints' }).focus();
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowLeft');
  await slider.focus();
  await page.keyboard.press('ArrowLeft');
  await expect(slider).toHaveAttribute('aria-valuetext', '32 degrees');
  await page.getByRole('tab', { name: 'Params' }).focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowRight');
  const reset = page.getByRole('button', { name: 'Reset' });
  await reset.focus();
  await page.keyboard.press('Enter');
  await expect(slider).toHaveAttribute('aria-valuetext', '33 degrees');
  await expect(reset).toBeFocused();
});

test('007 R7.a: the Parts tree shows SG90 next to both servos; the Part tab says it is not printed', async ({ page }) => {
  await openArm(page);
  for (const n of ['shoulder_servo', 'elbow_servo']) {
    await expect(page.locator(`#parts-list .tree-item[data-part="${n}"] .note`)).toHaveText('SG90');
  }
  await expect(page.locator('#parts-list .tree-item[data-part="upper_arm"] .note')).toHaveText('');
  await page.locator('#parts-list .tree-item[data-part="elbow_servo"]').click();
  await page.getByRole('tab', { name: 'Part' }).click();
  await expect(page.locator('#part-info dd[data-field="kind"]')).toHaveText('Standard part (not printed) · SG90');
});

test('005 review 3: Save pose writes an agent trial pose without a slider move', async ({ page }) => {
  const model = copyModel('robot_arm.py');
  const out = await call('run_model', { path: model, joints: { shoulder: 45 } });
  await openViewer(page, out.result.generation);
  await expect(page.locator('#jp-trial')).toHaveText('Trial values from the agent: shoulder = 45. Save pose saves the shown values.');
  await expect(page.locator('#export')).toBeEnabled(); // the sliders show the scene, so nothing is unsaved
  await page.getByRole('tab', { name: 'Joints' }).click();
  const save = page.getByRole('button', { name: 'Save pose' });
  await expect(save).not.toHaveAttribute('aria-disabled', 'true');
  await save.click();
  await waitGeneration(page, out.result.generation + 1);
  expect(shoulderValue(model)).toBe(45);
  await expect(page.locator('#jp-trial')).toBeHidden();
  await expect(save).toHaveAttribute('aria-disabled', 'true');
});
