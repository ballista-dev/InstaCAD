// Spec 003 T4: the History section, Undo and Redo (R11, R12).
import { test, expect, type Page } from '@playwright/test';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { call, copyModel, openViewer, shownGeneration, waitGeneration } from './helpers';

function setWidth(model: string, w: number) {
  writeFileSync(model, readFileSync(model, 'utf8').replace(/"width": [\d.]+/, `"width": ${w.toFixed(1)}`));
}

/** Edit the file, then run_model with a note, so the step has a known label. */
async function step(model: string, w: number, note: string) {
  setWidth(model, w);
  const out = await call('run_model', { path: model, note });
  expect(out.is_error).toBe(false);
  return out.result.generation as number;
}

const list = (page: Page) => page.getByRole('list', { name: 'Snapshot history, newest last' });
const stepButton = (page: Page, label: string) => list(page).getByRole('button', { name: new RegExp(`^${label}`) });

test('R11.a: Undo rebuilds and marks the parent current; Ctrl+Z does the same, but not in a text field', async ({ page }) => {
  const model = copyModel('box_lid.py');
  await call('run_model', { path: model, note: 'Step A' });
  await step(model, 61, 'Step B');
  const gen = await step(model, 62, 'Step C');
  await openViewer(page, gen);

  await expect(page.locator('#sec-history .section-head')).toHaveAccessibleName('History · 3');
  await expect(list(page).getByRole('button')).toHaveCount(3);
  await expect(stepButton(page, 'Step C')).toHaveAttribute('aria-current', 'step');
  await expect(stepButton(page, 'Step C')).toContainText('Agent · now');
  await expect(page.getByRole('button', { name: 'Redo', exact: true })).toBeDisabled();

  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await waitGeneration(page, gen + 1);
  await expect(stepButton(page, 'Step B')).toHaveAttribute('aria-current', 'step');
  await expect(stepButton(page, 'Step C')).toBeVisible();
  expect(readFileSync(model, 'utf8')).toContain('"width": 61.0');
  await expect(page.getByRole('button', { name: 'Redo', exact: true })).toBeEnabled();

  await page.locator('body').click({ position: { x: 5, y: 5 } }); // focus out of the buttons
  await page.keyboard.press('Control+z');
  await waitGeneration(page, gen + 2);
  await expect(stepButton(page, 'Step A')).toHaveAttribute('aria-current', 'step');
  await expect(page.getByRole('button', { name: 'Undo', exact: true })).toBeDisabled(); // root
  await page.keyboard.press('Control+Shift+z');
  await waitGeneration(page, gen + 3);
  await expect(stepButton(page, 'Step B')).toHaveAttribute('aria-current', 'step');

  // No shortcut while focus is in a text field.
  await page.evaluate(() => {
    const i = document.createElement('input');
    i.id = 'probe';
    document.body.append(i);
  });
  await page.locator('#probe').focus();
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(1000);
  expect(await shownGeneration(page)).toBe(gen + 3);
  expect((await call('history', { path: model })).result.head).toBe(
    (await page.evaluate(() => (window as any).__instacad.page.history.head)));
  await expect(stepButton(page, 'Step B')).toHaveAttribute('aria-current', 'step');
});

test('R11.b: three branches and a nested one are listed, indented by depth, and restore with Tab and Enter', async ({ page }) => {
  test.setTimeout(120_000); // about 14 back-to-back builds, each waits for the next spare's ~4 s build123d import
  const model = copyModel('box_lid.py');
  await call('run_model', { path: model, note: 'Root' });
  await step(model, 61, 'Branch B');
  await call('undo', { path: model });
  await step(model, 62, 'Branch C');
  await call('undo', { path: model });
  await step(model, 63, 'Main D');
  const dId = (await call('history', { path: model })).result.head;
  const bId = (await call('history', { path: model })).result.nodes.find((n: any) => n.label === 'Branch B').id;
  await call('restore', { path: model, id: bId });
  await step(model, 64, 'Nested E');
  await call('undo', { path: model });
  await step(model, 65, 'Branch F');
  const out = await call('restore', { path: model, id: dId });
  expect(out.result.head).toBe(dId);
  await openViewer(page, out.result.generation);

  // Main line Root -> D; under Root its other children B (with B's line B -> F and nested E) and C.
  const rows = list(page).locator('li');
  await expect(rows).toHaveCount(6);
  const want = [['Root', 0], ['Branch B', 1], ['Nested E', 2], ['Branch F', 1], ['Branch C', 1], ['Main D', 0]] as const;
  for (const [i, [label, depth]] of want.entries()) {
    const li = rows.nth(i);
    await expect(li.locator('.step-label')).toHaveText(label);
    const pad = await li.evaluate((el) => getComputedStyle(el).paddingLeft);
    expect(pad).toBe(`${depth * 20}px`);
    if (depth > 0) await expect(li.locator('.step-meta')).toContainText('undone branch');
    else await expect(li.locator('.step-meta')).not.toContainText('undone branch');
  }
  await expect(stepButton(page, 'Main D')).toHaveAttribute('aria-current', 'step');
  await expect(page.locator('#sec-history .section-head')).toHaveAccessibleName('History · 6');

  // Each undone-branch step: Tab from the step above reaches it, Enter restores it, focus stays on it.
  // The list re-orders around each new head, so find the row each time; each is on an undone branch then.
  for (const label of ['Branch B', 'Nested E', 'Branch F', 'Branch C']) {
    const gen = await shownGeneration(page);
    const labels = await rows.locator('.step-label').allTextContents();
    const i = labels.indexOf(label);
    expect(i).toBeGreaterThan(0);
    await expect(rows.nth(i)).toHaveAttribute('data-branch', 'true');
    await rows.nth(i - 1).getByRole('button').focus();
    await page.keyboard.press('Tab');
    const target = rows.locator('.step', { hasText: label });
    await expect(target).toBeFocused();
    await page.keyboard.press('Enter');
    await waitGeneration(page, gen + 1);
    await expect(list(page).locator('.step[aria-current="step"] .step-label')).toHaveText(label);
    await expect(list(page).locator('.step', { hasText: label })).toBeFocused();
  }
  // The list is re-ordered around the new head, and nothing was deleted.
  await expect(rows).toHaveCount(6);

  // Collapsible header.
  const head = page.locator('#sec-history .section-head');
  await head.click();
  await expect(list(page)).toBeHidden();
  await head.click();
  await expect(list(page)).toBeVisible();
});

test('Cmd+Z, Cmd+Shift+Z and Ctrl+Y; a history move from the page is not "by the agent"', async ({ page }) => {
  const model = copyModel('box_lid.py');
  await call('run_model', { path: model, note: 'Step A' });
  const gen = await step(model, 63, 'Step B');
  await openViewer(page, gen);
  await page.locator('body').click({ position: { x: 5, y: 5 } });

  await page.keyboard.press('Meta+z');
  await waitGeneration(page, gen + 1);
  await expect(stepButton(page, 'Step A')).toHaveAttribute('aria-current', 'step');
  await expect(page.locator('#notice')).toHaveText(/^Model updated · rev /);

  await page.keyboard.press('Meta+Shift+z');
  await waitGeneration(page, gen + 2);
  await expect(stepButton(page, 'Step B')).toHaveAttribute('aria-current', 'step');

  await page.keyboard.press('Control+z');
  await waitGeneration(page, gen + 3);
  // The page acts on the history it shows: wait for the new head before the next shortcut.
  await expect(stepButton(page, 'Step A')).toHaveAttribute('aria-current', 'step');
  await expect(page.getByRole('button', { name: 'Redo', exact: true })).toBeEnabled();
  await page.keyboard.press('Control+y');
  await waitGeneration(page, gen + 4);
  await expect(stepButton(page, 'Step B')).toHaveAttribute('aria-current', 'step');

  // The agent's own undo still says "by the agent".
  await call('undo', { path: model });
  await waitGeneration(page, gen + 5);
  await expect(page.locator('#notice')).toContainText('Model updated by the agent');
});

test('review 003 #3: a delayed history answer for the old model is ignored after a model switch', async ({ page }) => {
  const a = copyModel('box_lid.py');
  const b = copyModel('bracket.py');
  const gen = (await call('run_model', { path: a, note: 'Model A' })).result.generation;
  await openViewer(page, gen);
  await expect(stepButton(page, 'Model A')).toBeVisible();

  // Hold the next /api/history answer (taken while A is shown) until B is on screen.
  let armed = true;
  let hit!: () => void;
  const held = new Promise<void>((r) => { hit = r; });
  let release!: () => void;
  const released = new Promise<void>((r) => { release = r; });
  await page.route('**/api/history', async (route) => {
    if (!armed) return route.continue();
    armed = false;
    const answer = await route.fetch();
    hit();
    await released;
    await route.fulfill({ response: answer });
  });
  await step(a, 61, 'A edited');
  await held;
  const genB = (await call('run_model', { path: b, note: 'Model B' })).result.generation;
  await waitGeneration(page, genB);
  await expect(stepButton(page, 'Model B')).toHaveAttribute('aria-current', 'step');
  release();
  await page.waitForTimeout(500);
  await expect(list(page).getByRole('button')).toHaveCount(1);
  await expect(stepButton(page, 'Model B')).toBeVisible();
  expect(await page.evaluate(() => (window as any).__instacad.page.history.model_path))
    .toBe(await page.evaluate(() => (window as any).__instacad.page.scene.model_path));
});

test('review 003 #6: a bad tree.json shows the history error and disables Undo, Redo and restore', async ({ page }) => {
  const model = copyModel('box_lid.py');
  await call('run_model', { path: model, note: 'Step A' });
  const gen = await step(model, 61, 'Step B');
  await openViewer(page, gen);
  const undo = page.getByRole('button', { name: 'Undo', exact: true });
  await expect(undo).toBeEnabled();

  const tf = join(dirname(model), '.instacad', 'history', 'box_lid', 'tree.json');
  const good = readFileSync(tf);
  writeFileSync(tf, '{"version": 9, "head": "n1", "nodes": [{"id": "n1", "parent": "n1", "sha": "x"}]}');
  await openViewer(page); // connect again: the page asks for the history
  await expect(page.locator('#history-error')).toContainText('History unavailable');
  await expect(page.locator('#history-error')).toContainText('aside');
  await expect(undo).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Redo', exact: true })).toBeDisabled();
  await expect(list(page).getByRole('button')).toHaveCount(0);
  await page.locator('body').click({ position: { x: 5, y: 5 } });
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(500);
  expect(readFileSync(model, 'utf8')).toContain('"width": 61.0');

  // A good tree again: the next history event brings the list and the buttons back.
  writeFileSync(tf, good);
  await step(model, 62, 'Step C');
  await expect(page.locator('#history-error')).toBeHidden();
  await expect(stepButton(page, 'Step C')).toHaveAttribute('aria-current', 'step');
  await expect(undo).toBeEnabled();
});
