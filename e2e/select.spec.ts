// T7: picking parts, faces and edges (R8), stale selection (R9), the Part tab and tree note (R13).
import { test, expect, type Page } from '@playwright/test';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { call, clearSelection, copyModel, faceCenter, openViewer, waitGeneration, EXAMPLES } from './helpers';

const BRACKET = join(EXAMPLES, 'bracket.py');

/** Index of the upright's big front face (normal -Y), visible in the Iso view. */
const frontFace = (page: Page) => page.evaluate(() => {
  const p = (window as any).__instacad.viewer.parts.find((q: any) => q.name === 'upright');
  return p.data.faces.findIndex((f: any) => f.normal && f.normal[1] < -0.99 && f.area > 1000);
});

async function pick(page: Page, mode: 'Part' | 'Face' | 'Edge') {
  await page.getByRole('group', { name: 'Pick' }).getByRole('button', { name: mode }).click();
}

test('R8.a: a click picks the face under the pointer; a drag does not', async ({ page }) => {
  const out = await call('run_model', { path: BRACKET });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await pick(page, 'Face');
  const face = await frontFace(page);
  const pt = await faceCenter(page, 'upright', face);
  // Off the hole in the middle of the face.
  const at = { x: pt.x + 30, y: pt.y - 30 };

  await page.mouse.move(at.x, at.y);
  await page.mouse.down();
  await page.mouse.move(at.x + 20, at.y, { steps: 5 });
  await page.mouse.up();
  await page.waitForTimeout(200);
  await expect(page.locator('#selection-card')).toBeHidden();
  expect((await call('get_selection')).result.kind).toBeNull();

  await page.getByRole('button', { name: 'Iso' }).click(); // undo the orbit from the drag
  await page.getByRole('button', { name: 'Fit' }).click();
  const pt2 = await faceCenter(page, 'upright', face);
  await page.mouse.click(pt2.x + 30, pt2.y - 30);
  await expect(page.locator('#sel-title')).toHaveText('Selected: face of upright');
  await expect(page.locator('#sel-hints')).toContainText('planar · normal -Y');
  const sel = (await call('get_selection')).result;
  expect(sel).toMatchObject({ kind: 'face', part: 'upright', index: face, stale: false, generation: out.result.generation });
  expect(sel.hints.normal).toEqual([0, -1, 0]);
  await expect(page.locator('#parts-list [aria-current="true"]')).toContainText('upright');
  await expect(page.locator('#parts-list [aria-current="true"] .note')).toHaveText('1 face');

  await page.keyboard.press('Escape');
  await expect(page.locator('#selection-card')).toBeHidden();
  await expect.poll(async () => (await call('get_selection')).result.kind).toBeNull();
});

test('R8.b: Edge mode picks the edge 3 px from the pointer, with its length', async ({ page }) => {
  const out = await call('run_model', { path: BRACKET });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await pick(page, 'Edge');
  // The upright's top front edge: a 60 mm line at z = 45, y = -5.
  const target = await page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    const p = v.parts.find((q: any) => q.name === 'upright');
    const i = p.data.edges.findIndex((e: any) => e.type === 'line' && Math.abs(e.length - 60) < 1e-6
      && Math.abs(e.center[2] - 45) < 1e-6 && Math.abs(e.center[1] + 5) < 1e-6);
    return { index: i, length: p.data.edges[i].length, s: v.pointOnScreen(p.data.edges[i].center) };
  });
  await page.mouse.click(target.s.x, target.s.y + 3);
  await expect(page.locator('#sel-title')).toHaveText('Selected: edge of upright');
  const sel = (await call('get_selection')).result;
  expect(sel).toMatchObject({ kind: 'edge', part: 'upright', index: target.index });
  expect(Math.abs(sel.hints.length - 60)).toBeLessThan(0.01);
  await expect(page.locator('#sel-hints')).toContainText('length 60.00 mm');
});

test('R8: Part mode and the Parts tree select a part; empty space clears', async ({ page }) => {
  const out = await call('run_model', { path: BRACKET });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await pick(page, 'Part');
  const pt = await faceCenter(page, 'upright', await frontFace(page));
  await page.mouse.click(pt.x + 30, pt.y - 30);
  await expect(page.locator('#sel-title')).toHaveText('Selected: part upright');
  await page.mouse.click(300, 160); // empty space near the top-left of the view
  await expect(page.locator('#selection-card')).toBeHidden();

  await page.locator('#parts-list').getByRole('button', { name: 'base' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part base');
  expect((await call('get_selection')).result).toMatchObject({ kind: 'part', part: 'base', index: null });
});

test('R9.a + R13.a: Part tab values match measure; a rebuild makes the selection stale', async ({ page }) => {
  const model = copyModel('bracket.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#parts-list').getByRole('button', { name: 'upright' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part upright');
  const measured = (await call('measure', { path: model, part: 'upright' })).result.parts[0];
  await page.getByRole('tab', { name: 'Part' }).click();
  const tab = page.getByRole('tabpanel', { name: 'Part' });
  await expect(tab.locator('[data-field="volume"]')).toHaveText(`${measured.volume.toFixed(2)} mm³`);
  await expect(tab.locator('[data-field="name"]')).toHaveText('upright');
  await expect(tab.locator('[data-field="valid"]')).toHaveText('Yes');

  const next = await call('run_model', { path: model, params: { upright_height: 50 } });
  await waitGeneration(page, next.result.generation);
  const sel = (await call('get_selection')).result;
  expect(sel.stale).toBe(true);
  expect(sel.generation).toBe(out.result.generation);
  await expect(page.locator('#sel-title')).toHaveText('From an older build: part upright');
  await expect(page.locator('#selection-card')).toHaveAttribute('data-stale', 'true');
  await expect(page.locator('#parts-list [aria-current="true"]')).toHaveCount(0);
  expect(await page.evaluate(() => (window as any).__instacad.viewer.highlight)).toBeNull();
});

test('R8.c in the page: a pick for an old generation is refused and the page asks to pick again', async ({ page }) => {
  const model = copyModel('bracket.py');
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  // Hold the event stream's effect: block /api/model so the page keeps the old generation.
  let blocked = 0;
  await page.route('**/api/model', (route) => { blocked++; return route.abort(); });
  await call('run_model', { path: model, params: { thickness: 6 } });
  await expect.poll(() => blocked).toBeGreaterThan(0); // the page saw the event and its fetch failed
  await page.unroute('**/api/model');
  await page.locator('#parts-list').getByRole('button', { name: 'base' }).click();
  await expect(page.locator('#notice')).toContainText('Pick again');
  expect((await call('get_selection')).result.kind).toBeNull();
});

test('002 review 4: an older /api/model answer does not undo a newer pick', async ({ page }) => {
  const out = await call('run_model', { path: BRACKET });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  let release!: () => void;
  const held = new Promise<void>((r) => { release = r; });
  let seen = 0;
  await page.route('**/api/model', async (route) => {
    const response = await route.fetch(); // the answer is made now: no selection, before the pick below
    seen++;
    await held;
    await route.fulfill({ response });
  });
  // An error event makes the page fetch /api/model; that answer is held.
  await call('run_model', { path: join(EXAMPLES, '..', 'fixtures', 'syntax_error.py') });
  await expect.poll(() => seen).toBe(1);
  await page.locator('#parts-list').getByRole('button', { name: 'base' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part base');
  release();
  await page.waitForTimeout(500);
  await page.unroute('**/api/model');
  await expect(page.locator('#sel-title')).toHaveText('Selected: part base');
  await expect(page.getByRole('alert')).toContainText('syntax'); // the error in that answer still shows
  expect((await call('get_selection')).result.part).toBe('base');
});

test('002 review 5: in X-ray, of two edges on the same screen line the front one wins', async ({ page }) => {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-'));
  const model = join(dir, 'rows.py');
  // Two equal boxes, one behind the other along +Y: in the Front view their edges project onto each other.
  writeFileSync(model, `from build123d import *
PARAMS = {}
def build(p):
    return {"back": Pos(0, 40, 5) * Box(20, 10, 10), "front": Pos(0, 0, 5) * Box(20, 10, 10)}
`);
  const out = await call('run_model', { path: model });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.getByRole('button', { name: 'Front', exact: true }).click();
  await page.getByRole('button', { name: 'X-ray' }).click();
  await pick(page, 'Edge');
  const s = await page.evaluate(() => (window as any).__instacad.viewer.pointOnScreen([0, -5, 10]));
  await page.mouse.click(s.x, s.y + 2);
  const sel = (await call('get_selection')).result;
  expect(sel).toMatchObject({ kind: 'edge', part: 'front' });
  expect(sel.hints.center[1]).toBeCloseTo(-5, 3); // the front box's front top edge
});

// ---- 030 R3: a pick is cleared when another model file is shown ----

async function pickUprightFace(page: Page) {
  await pick(page, 'Face');
  const face = await frontFace(page);
  const pt = await faceCenter(page, 'upright', face);
  await page.mouse.click(pt.x + 30, pt.y - 30);
  await expect(page.locator('#sel-title')).toHaveText('Selected: face of upright');
}

test('030 R3.a: building another model clears the pick in both tabs', async ({ page, context }) => {
  const a = copyModel('bracket.py');
  const out = await call('run_model', { path: a });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await pickUprightFace(page);
  const other = await context.newPage();
  await openViewer(other, out.result.generation);
  await expect(other.locator('#sel-title')).toHaveText('Selected: face of upright');
  await page.bringToFront();

  const b = copyModel('box_lid.py');
  const built = await call('run_model', { path: b });
  expect(built.is_error).toBe(false);
  for (const p of [page, other]) {
    await waitGeneration(p, built.result.generation);
    await expect(p.locator('#selection-card')).toBeHidden();
  }
  expect((await call('get_selection')).result.kind).toBeNull();
});

test('030 R3.d: a held move answer does not pick a same-named part of another model', async ({ page }) => {
  const a = copyModel('box_lid.py');
  const out = await call('run_model', { path: a });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  const dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-030-'));
  const b = join(dir, 'other.py');
  writeFileSync(b, 'from build123d import *\nPARAMS = {}\n\ndef build(p):\n    return {"lid": Box(30, 30, 4), "base": Pos(0, 50, 0) * Box(10, 10, 10)}\n');

  await page.locator('#snap').click();
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part lid');
  let bGeneration = 0;
  await page.route('**/api/placement', async (route) => {
    const response = await route.fetch(); // A is written and shown
    bGeneration = (await call('run_model', { path: b })).result.generation; // then B, before the page hears back
    await route.fulfill({ response });
  });
  const tools = page.getByRole('toolbar', { name: 'Tools' });
  await tools.getByRole('button', { name: 'Move' }).click();
  await page.waitForFunction(() => {
    const w = (window as any).__instacad;
    return w.viewer.gizmo?.part === 'lid' && !w.page.selection?.stale;
  });
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))); // gizmo drawn
  const from = await page.evaluate(() => (window as any).__instacad.viewer.gizmoPointOnScreen([0, 0, 1], 0.45));
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(from.x, from.y - (60 * i) / 8);
  await page.mouse.up();
  await expect.poll(() => bGeneration, { timeout: 30_000 }).toBeGreaterThan(0);
  await waitGeneration(page, bGeneration);
  await page.evaluate(() => (window as any).__instacad.writesDone()); // the write handler has finished
  expect((await call('get_selection')).result.kind).toBeNull();
  await expect(page.locator('#selection-card')).toBeHidden();
});

test('030 R3.d (review): A, then B, then A again before a held move answer: the old pick does not come back', async ({ page }) => {
  const a = copyModel('box_lid.py');
  const out = await call('run_model', { path: a });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  const b = copyModel('bracket.py');
  await page.locator('#snap').click();
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part lid');
  let last = 0;
  await page.route('**/api/placement', async (route) => {
    const response = await route.fetch(); // A is written and shown
    await call('run_model', { path: b }); // B clears the pick
    last = (await call('run_model', { path: a })).result.generation; // A again, a newer scene of the same file
    await route.fulfill({ response });
  });
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
  await page.waitForFunction(() => {
    const w = (window as any).__instacad;
    return w.viewer.gizmo?.part === 'lid' && !w.page.selection?.stale;
  });
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  const from = await page.evaluate(() => (window as any).__instacad.viewer.gizmoPointOnScreen([0, 0, 1], 0.45));
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(from.x, from.y - (60 * i) / 8);
  await page.mouse.up();
  await expect.poll(() => last, { timeout: 30_000 }).toBeGreaterThan(0);
  await waitGeneration(page, last);
  await page.evaluate(() => (window as any).__instacad.writesDone()); // the write handler has finished
  expect((await call('get_selection')).result.kind).toBeNull();
  await expect(page.locator('#selection-card')).toBeHidden();
});

test('030 R3.d (review 2): a same-file rebuild before a held move answer keeps the user on the part', async ({ page }) => {
  const a = copyModel('box_lid.py');
  const out = await call('run_model', { path: a });
  await openViewer(page, out.result.generation);
  await clearSelection(page);
  await page.locator('#snap').click();
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await expect(page.locator('#sel-title')).toHaveText('Selected: part lid');
  let wrote = 0;
  let last = 0;
  await page.route('**/api/placement', async (route) => {
    const response = await route.fetch(); // the move is written and published
    wrote = (await response.json()).generation;
    last = (await call('run_model', { path: a })).result.generation; // the agent rebuilds the same file
    await route.fulfill({ response });
  });
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
  await page.waitForFunction(() => {
    const w = (window as any).__instacad;
    return w.viewer.gizmo?.part === 'lid' && !w.page.selection?.stale;
  });
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  const from = await page.evaluate(() => (window as any).__instacad.viewer.gizmoPointOnScreen([0, 0, 1], 0.45));
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(from.x, from.y - (60 * i) / 8);
  await page.mouse.up();
  await expect.poll(() => last, { timeout: 30_000 }).toBeGreaterThan(0);
  expect(wrote).toBeGreaterThan(out.result.generation); // the move was written
  expect(last).toBeGreaterThan(wrote);
  await waitGeneration(page, last);
  await page.evaluate(() => (window as any).__instacad.writesDone());
  const sel = (await call('get_selection')).result;
  expect(sel.part).toBe('lid');
  expect(sel.stale).toBe(false);
  expect(sel.generation).toBe(last);
  await expect(page.locator('#sel-title')).toHaveText('Selected: part lid');
});
