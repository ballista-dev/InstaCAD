// Spec 016: the clickable view cube, its triangles and the Shift+1…7 view keys.
import { test, expect, type Page } from '@playwright/test';
import { join } from 'node:path';
import { call, openViewer, EXAMPLES } from './helpers';

const e = 1e-4 / Math.hypot(1e-4, 1);
// VIEW_DIRS (target to camera) and the model axes that point screen-right and screen-up (R2).
const VIEWS: Record<string, { dir: number[]; right: number[]; up: number[] }> = {
  front: { dir: [0, -1, 0], right: [1, 0, 0], up: [0, 0, 1] },
  back: { dir: [0, 1, 0], right: [-1, 0, 0], up: [0, 0, 1] },
  left: { dir: [-1, 0, 0], right: [0, -1, 0], up: [0, 0, 1] },
  right: { dir: [1, 0, 0], right: [0, 1, 0], up: [0, 0, 1] },
  top: { dir: [0, -e, 1 / Math.hypot(1e-4, 1)], right: [1, 0, 0], up: [0, 1, 0] },
  bottom: { dir: [0, -e, -1 / Math.hypot(1e-4, 1)], right: [1, 0, 0], up: [0, -1, 0] },
};
const KEYS: Record<string, string> = { front: '1', back: '2', left: '3', right: '4', top: '5', bottom: '6', iso: '7' };

const orientation = (page: Page) => page.evaluate(() => (window as any).__instacad.viewer.orientation());
// By data-value: getByRole leaves out the faces that are aria-hidden (not drawn).
const face = (page: Page, name: string) => page.locator(`.cube-face[data-value="${name}"]`);
const bar = (page: Page) => page.getByRole('toolbar', { name: 'Canvas controls' });

async function open(page: Page) {
  const out = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  await openViewer(page, out.result.generation);
}

/** The camera direction is within 0.01 rad of `dir` once the next frame has drawn the cube. */
async function expectView(page: Page, name: string) {
  await expect.poll(async () => {
    const o = await orientation(page);
    const d = VIEWS[name].dir;
    return Math.acos(Math.min(1, o.toCamera[0] * d[0] + o.toCamera[1] * d[1] + o.toCamera[2] * d[2]));
  }).toBeLessThan(0.01);
}

/** Put the camera at `dir` from the target without a preset (a stand-in for an orbit to that place). */
async function placeCamera(page: Page, dir: number[]) {
  await page.evaluate((d) => {
    const v = (window as any).__instacad.viewer;
    const t = v.controls.target;
    const n = Math.hypot(...d);
    const r = v.camera.position.distanceTo(t);
    v.camera.position.set(t.x + (d[0] / n) * r, t.y + (d[1] / n) * r, t.z + (d[2] / n) * r);
    v.controls.update();
    v.checkPreset();
    v.requestRender();
  }, dir);
}

async function orbit(page: Page, dx: number) {
  const box = (await page.locator('#viewport').boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + dx, box.y + box.height / 2 + 20, { steps: 8 });
  await page.mouse.up();
}

/** Click the middle of a face's drawn box: the box of a drawn parallelogram is centred on it. */
async function clickFace(page: Page, name: string) {
  const f = face(page, name);
  const b = (await f.boundingBox())!;
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  const hit = await page.evaluate(([px, py]) => { const el = document.elementFromPoint(px, py) as HTMLElement; return el?.dataset?.value ?? `${el?.tagName}.${el?.className}#${el?.id}`; }, [x, y]);
  expect(hit).toBe(name);
  await page.mouse.click(x, y);
}

test.beforeEach(async ({ page }) => { await page.setViewportSize({ width: 1440, height: 900 }); });

test('R2.a + R3.a: six views, screen axes, and the cube face of the view faces the viewer upright', async ({ page }) => {
  await open(page);
  for (const [name, v] of Object.entries(VIEWS)) {
    await page.keyboard.press(`Shift+Digit${KEYS[name]}`);
    await expectView(page, name);
    const o = await orientation(page);
    const dot = (a: number[], b: number[]) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    expect(dot(o.right, v.right)).toBeGreaterThan(0.999);
    expect(dot(o.up, v.up)).toBeGreaterThan(0.999);
    await expect(face(page, name)).toHaveAttribute('aria-pressed', 'true');
    // The cube is turned on the frame after the camera, so wait for it.
    await expect.poll(async () => (await faceAxes(page, name)).n[2]).toBeGreaterThan(0.999);
    const m = await faceAxes(page, name);
    expect(m.u[1]).toBeLessThan(-0.999);
  }
});

/** The face's own normal (0, 0, 1) and text up (0, -1, 0) on screen, through the cube and face transforms. */
function faceAxes(page: Page, name: string) {
  return face(page, name).evaluate((el) => {
    const M = new DOMMatrix(getComputedStyle(el.parentElement!).transform).multiply(new DOMMatrix(getComputedStyle(el).transform));
    const o0 = M.transformPoint({ x: 0, y: 0, z: 0 });
    const n = M.transformPoint({ x: 0, y: 0, z: 1 });
    const u = M.transformPoint({ x: 0, y: -1, z: 0 });
    return { n: [n.x - o0.x, n.y - o0.y, n.z - o0.z], u: [u.x - o0.x, u.y - o0.y, u.z - o0.z] };
  });
}

test('R1.a: in Iso, Front, Right and Top take clicks inside their drawn area; the others are not drawn', async ({ page }) => {
  await open(page);
  for (const name of ['front', 'right', 'top']) {
    await bar(page).getByRole('button', { name: 'Iso', exact: true }).click();
    await expect(face(page, name)).toHaveAttribute('aria-hidden', 'false');
    const before = await page.evaluate(() => ({ sel: (window as any).__instacad.page.selection, m: (window as any).__instacad.viewer.measurePts.length }));
    await clickFace(page, name);
    await expectView(page, name);
    const after = await page.evaluate(() => ({ sel: (window as any).__instacad.page.selection, m: (window as any).__instacad.viewer.measurePts.length }));
    expect(after).toEqual(before);
  }
  await bar(page).getByRole('button', { name: 'Iso', exact: true }).click();
  for (const name of ['back', 'left', 'bottom']) {
    await expect(face(page, name)).toHaveAttribute('aria-hidden', 'true');
    expect(await page.locator(`.cube-face[data-value="${name}"]`).evaluate((el) => getComputedStyle(el).pointerEvents)).toBe('none');
  }
});

test('R1.b: after an orbit the cube matrix is F · R · B from the camera, and the drawn faces follow', async ({ page }) => {
  await open(page);
  await orbit(page, 200);
  await expect.poll(async () => page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    v.camera.updateMatrixWorld();
    const w = v.camera.matrixWorld.elements; // column-major; the rotation's columns are the camera axes
    const R = [[w[0], w[1], w[2]], [w[4], w[5], w[6]], [w[8], w[9], w[10]]]; // world-to-view = transpose
    const n = (c: number[]) => { const l = Math.hypot(...c); return c.map((x) => x / l); };
    const Rn = R.map(n);
    const B = [[1, 0, 0], [0, 0, -1], [0, -1, 0]];
    const M = [0, 1, 2].map((i) => [0, 1, 2].map((j) => (i === 1 ? -1 : 1) * [0, 1, 2].reduce((s, k) => s + Rn[i][k] * B[k][j], 0)));
    const css = new DOMMatrix(getComputedStyle(document.getElementById('cube')!).transform);
    const got = [[css.m11, css.m21, css.m31], [css.m12, css.m22, css.m32], [css.m13, css.m23, css.m33]];
    let err = 0;
    for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) err = Math.max(err, Math.abs(got[i][j] - M[i][j]));
    return err;
  })).toBeLessThan(1e-5);
  const o = await orientation(page);
  const normals: Record<string, number[]> = { front: [0, -1, 0], back: [0, 1, 0], left: [-1, 0, 0], right: [1, 0, 0], top: [0, 0, 1], bottom: [0, 0, -1] };
  for (const [name, nrm] of Object.entries(normals)) {
    const drawn = nrm[0] * o.toCamera[0] + nrm[1] * o.toCamera[1] + nrm[2] * o.toCamera[2] > 0.05;
    await expect(face(page, name)).toHaveAttribute('aria-hidden', String(!drawn));
  }
});

test('R4.a: a face click presses the bar and the cube; Back has no bar button; an orbit releases both', async ({ page }) => {
  await open(page);
  await clickFace(page, 'top');
  await expectView(page, 'top');
  await expect(bar(page).getByRole('button', { name: 'Top', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(face(page, 'top')).toHaveAttribute('aria-pressed', 'true');

  await placeCamera(page, [-1, 1, -1]);
  for (const name of ['back', 'left', 'bottom']) await expect(face(page, name)).toHaveAttribute('aria-hidden', 'false');
  await clickFace(page, 'back');
  await expectView(page, 'back');
  await expect(face(page, 'back')).toHaveAttribute('aria-pressed', 'true');
  await expect(bar(page).locator('[data-group="view"] [aria-pressed="true"]')).toHaveCount(0);
  await orbit(page, 120);
  await expect(page.locator('.cube-face[aria-pressed="true"]')).toHaveCount(0);
  await expect(bar(page).locator('[data-group="view"] [aria-pressed="true"]')).toHaveCount(0);
});

test('R5.a: Tab visits the drawn faces only; focus leaves a face that stops being drawn', async ({ page }) => {
  await open(page);
  await face(page, 'front').focus();
  await page.keyboard.press('Tab');
  await expect(face(page, 'right')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(face(page, 'top')).toBeFocused();
  await page.keyboard.press('Tab');
  expect(await page.evaluate(() => !!document.activeElement?.closest('#axis-widget'))).toBe(false);

  await face(page, 'top').focus();
  await page.keyboard.press('Enter');
  await expectView(page, 'top');
  await expect(face(page, 'top')).toBeFocused();
  await expect(page.locator('.cube-face[tabindex="0"]')).toHaveCount(1);

  await bar(page).getByRole('button', { name: 'Iso', exact: true }).click();
  await expect(face(page, 'right')).toHaveAttribute('aria-hidden', 'false'); // drawn (and focusable) on the next frame
  await face(page, 'right').focus();
  await page.keyboard.press('Shift+Digit5'); // Top: Right is no longer drawn, focus goes to the pressed face
  await expectView(page, 'top');
  await expect(face(page, 'top')).toBeFocused();

  // No face is pressed (Iso, as after an orbit): focus goes to the drawn face nearest the camera. A pointer orbit
  // on the canvas would itself take focus away from the cube, so a preset with no face stands in for it.
  await page.keyboard.press('Shift+Digit6');
  await expectView(page, 'bottom');
  await expect(face(page, 'bottom')).toHaveAttribute('aria-hidden', 'false');
  await face(page, 'bottom').focus();
  await page.keyboard.press('Shift+Digit7');
  await expect(face(page, 'bottom')).toHaveAttribute('aria-hidden', 'true');
  const o = await orientation(page);
  const normals: Record<string, number[]> = { front: [0, -1, 0], back: [0, 1, 0], left: [-1, 0, 0], right: [1, 0, 0], top: [0, 0, 1], bottom: [0, 0, -1] };
  const focused = await page.evaluate(() => (document.activeElement as HTMLElement).dataset.value!);
  const score = (n: string) => normals[n][0] * o.toCamera[0] + normals[n][1] * o.toCamera[1] + normals[n][2] * o.toCamera[2];
  expect(score(focused)).toBeCloseTo(Math.max(...Object.keys(normals).map(score)), 6);
  await expect(face(page, focused)).toHaveAttribute('aria-hidden', 'false');
});

test('R6.a: in a face-on view the four triangles go to the neighbouring faces; none in Iso or after an orbit', async ({ page }) => {
  await open(page);
  await bar(page).getByRole('button', { name: 'Front', exact: true }).click();
  for (const n of ['Top view (up)', 'Bottom view (down)', 'Left view (left)', 'Right view (right)']) {
    await expect(page.getByRole('button', { name: n, exact: true })).toBeVisible();
  }
  await page.getByRole('button', { name: 'Top view (up)', exact: true }).click();
  await expectView(page, 'top');
  await page.getByRole('button', { name: 'Back view (up)', exact: true }).click();
  await expectView(page, 'back');
  await bar(page).getByRole('button', { name: 'Iso', exact: true }).click();
  await expect(page.locator('.cube-turn')).toHaveCount(4);
  for (const t of await page.locator('.cube-turn').all()) await expect(t).toBeHidden();
  await bar(page).getByRole('button', { name: 'Front', exact: true }).click();
  await orbit(page, 100);
  for (const t of await page.locator('.cube-turn').all()) await expect(t).toBeHidden();
});

test('R6.b: Shift+1…7 set the views, not in a text field and not with Ctrl', async ({ page }) => {
  await open(page);
  for (const name of ['back', 'left', 'bottom']) {
    await page.keyboard.press(`Shift+Digit${KEYS[name]}`);
    await expectView(page, name);
  }
  await page.keyboard.press('Shift+Digit7');
  await expect(bar(page).getByRole('button', { name: 'Iso', exact: true })).toHaveAttribute('aria-pressed', 'true');

  await page.getByRole('tab', { name: 'Params' }).click();
  const input = page.locator('#props input').first();
  await input.focus();
  await page.keyboard.press('Shift+Digit1');
  await expect(bar(page).getByRole('button', { name: 'Iso', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await page.evaluate(() => (document.activeElement as HTMLElement)?.blur());
  await page.keyboard.press('Control+Shift+Digit1');
  await expect(bar(page).getByRole('button', { name: 'Iso', exact: true })).toHaveAttribute('aria-pressed', 'true');
});

test('R6.c: at 960 px the View select has all seven views', async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 900 });
  await open(page);
  const sel = page.getByRole('combobox', { name: 'View' });
  expect(await sel.locator('option').allTextContents()).toEqual(['Iso', 'Front', 'Top', 'Right', 'Back', 'Left', 'Bottom']);
  await sel.selectOption('bottom');
  await expectView(page, 'bottom');
});
