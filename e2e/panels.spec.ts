// Spec 011: resizable side panels, and panels beside the view at every width.
import { expect, test, type Page } from '@playwright/test';
import { call, copyModel, openViewer } from './helpers';

const KEY = 'instacad.layout.v1';

/** Widths are checked to ±1 CSS px (spec 011, Acceptance). */
function near(got: number, want: number) {
  expect(Math.abs(got - want), `got ${got}, want ${want}`).toBeLessThanOrEqual(1);
}

async function width(page: Page, sel: string) {
  return (await page.locator(sel).boundingBox())!.width;
}
async function box(page: Page, sel: string) {
  return (await page.locator(sel).boundingBox())!;
}

/** Drag a divider by dx CSS px with the mouse, from its middle. */
async function drag(page: Page, panel: 'tree' | 'props', dx: number) {
  const b = await box(page, `.splitter[data-panel="${panel}"]`);
  const x = b.x + b.width / 2;
  const y = b.y + b.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + dx / 2, y);
  await page.mouse.move(x + dx, y);
  await page.mouse.up();
}

function errors(page: Page) {
  const out: string[] = [];
  page.on('pageerror', (e) => out.push(e.message));
  return out;
}

test('R1.a, R1.b, R2.a: drag the dividers, the renderer follows, limits hold', async ({ page }) => {
  await openViewer(page);
  const view0 = await width(page, 'main');
  await drag(page, 'tree', 100);
  near(await width(page, '#tree'), 340);
  near(await width(page, 'main'), view0 - 100);
  // The drawing buffer and the camera follow the new view size, not only the CSS box.
  await expect.poll(() => page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    const c = v.renderer.domElement;
    const cam = v.camera;
    return [Math.round(c.width / devicePixelRatio), Math.round((cam.right - cam.left) / (cam.top - cam.bottom) * 1000)];
  })).toEqual(await page.evaluate(() => {
    const el = document.getElementById('viewport')!;
    return [el.clientWidth, Math.round(el.clientWidth / el.clientHeight * 1000)];
  }));

  await drag(page, 'props', -80);
  near(await width(page, '#props'), 380);

  await drag(page, 'tree', -600);
  near(await width(page, '#tree'), 180);
  await drag(page, 'tree', 600);
  near(await width(page, '#tree'), 480);
});

test('R1.c: a divider drag over the canvas does not move the camera', async ({ page }) => {
  const out = await call('run_model', { path: copyModel('bracket.py') });
  await openViewer(page, out.result.generation);
  const cam = () => page.evaluate(() => {
    const v = (window as any).__instacad.viewer;
    return [...v.camera.position.toArray(), ...v.controls.target.toArray(), v.camera.zoom];
  });
  const before = await cam();
  await drag(page, 'tree', 300);
  near(await width(page, '#tree'), 480);
  expect(await cam()).toEqual(before);
});

test('R1.d: pointercancel ends a drag', async ({ page }) => {
  await openViewer(page);
  const b = await box(page, '.splitter[data-panel="tree"]');
  const x = b.x + b.width / 2;
  const y = b.y + b.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 40, y);
  near(await width(page, '#tree'), 280);
  await page.locator('.splitter[data-panel="tree"]').dispatchEvent('pointercancel', { pointerId: 1, isPrimary: true });
  await page.mouse.move(x + 120, y);
  await page.mouse.up();
  near(await width(page, '#tree'), 280);
});

test('R1: a non-primary pointer starts no drag; lostpointercapture ends one', async ({ page }) => {
  await openViewer(page);
  const sp = page.locator('.splitter[data-panel="tree"]');
  const b = await box(page, '.splitter[data-panel="tree"]');
  const x = b.x + b.width / 2;
  const y = b.y + b.height / 2;
  await sp.dispatchEvent('pointerdown', { pointerId: 7, isPrimary: false, button: 0, clientX: x, clientY: y });
  await sp.dispatchEvent('pointermove', { pointerId: 7, isPrimary: false, clientX: x + 60, clientY: y });
  near(await width(page, '#tree'), 240);

  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 40, y);
  near(await width(page, '#tree'), 280);
  await sp.dispatchEvent('lostpointercapture', { pointerId: 1 });
  await page.mouse.move(x + 120, y);
  await page.mouse.up();
  near(await width(page, '#tree'), 280);
});

test('R2.b: a panel stops where the view would be under 160 px', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 900 });
  await openViewer(page);
  await drag(page, 'props', -400);
  near(await width(page, '#props'), 1000 - 48 - 240 - 12 - 160);
  near(await width(page, 'main'), 160);
  await drag(page, 'props', -100);
  near(await width(page, '#props'), 540);
});

test('R3.a, R4.a, R4.b: double-click, keyboard and ARIA', async ({ page }) => {
  await openViewer(page);
  await drag(page, 'tree', 160);
  near(await width(page, '#tree'), 400);
  await page.locator('.splitter[data-panel="tree"]').dblclick();
  near(await width(page, '#tree'), 240);

  const sep = page.getByRole('separator', { name: 'Resize properties' });
  await expect(sep).toHaveAttribute('aria-controls', 'props');
  await expect(sep).toHaveAttribute('aria-valuemin', '260');
  await expect(sep).toHaveAttribute('aria-valuemax', '560');
  await sep.focus();
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowLeft');
  near(await width(page, '#props'), 332);
  await expect(sep).toHaveAttribute('aria-valuenow', '332');
  for (const [key, w] of [['Enter', 300], ['Home', 260], ['End', 560]] as const) {
    await page.keyboard.press(key);
    near(await width(page, '#props'), w);
  }
  await page.keyboard.press('Enter');

  await page.setViewportSize({ width: 500, height: 900 });
  await expect(sep).toHaveAttribute('aria-valuenow', '300');
  await expect(sep).toHaveAttribute('aria-valuetext', /shown at/);
});

test('R5.a: the layout is kept after a reload', async ({ page }) => {
  await openViewer(page);
  await drag(page, 'tree', 80);
  const rail = page.getByRole('navigation', { name: 'Panels' });
  await rail.getByRole('button', { name: 'Properties' }).click();
  await openViewer(page);
  near(await width(page, '#tree'), 320);
  await expect(page.locator('#props')).toBeHidden();
  await expect(rail.getByRole('button', { name: 'Properties' })).toHaveAttribute('aria-expanded', 'false');
});

test('R5.b, R5.c: bad stored values give defaults, a failing storage is ignored', async ({ page }) => {
  const errs = errors(page);
  await page.addInitScript(([k]) => {
    if (!sessionStorage.getItem('seeded')) {
      localStorage.setItem(k, JSON.stringify({ tree: 'abc', props: 9999, treeOpen: 1 }));
      sessionStorage.setItem('seeded', '1');
    }
  }, [KEY]);
  await openViewer(page);
  near(await width(page, '#tree'), 240);
  near(await width(page, '#props'), 560);
  await expect(page.locator('#tree')).toBeVisible();

  await page.evaluate(() => { Storage.prototype.setItem = () => { throw new Error('quota'); }; });
  await drag(page, 'tree', 40);
  near(await width(page, '#tree'), 280);
  expect(errs).toEqual([]);
});

test('R6.a, R8.a: panels side by side at every width, defaults on first load', async ({ page }) => {
  await openViewer(page);
  for (const w of [1440, 961, 960, 760, 660]) {
    await page.setViewportSize({ width: w, height: 900 });
    // The panels settle after the resize event: wait for the expected width, then check everything at once.
    await expect.poll(async () => (w >= 760 ? Math.abs((await width(page, '#tree')) - 240)
      : Math.abs((await width(page, 'main')) - 160))).toBeLessThanOrEqual(1);
    const [rail, tree, view, props] = await Promise.all(
      ['.rail', '#tree', 'main', '#props'].map((s) => box(page, s)));
    expect([tree.y, view.y, props.y].map((y) => Math.round(y - rail.y))).toEqual([0, 0, 0]);
    expect(rail.x).toBeLessThan(tree.x);
    expect(tree.x).toBeLessThan(view.x);
    expect(view.x).toBeLessThan(props.x);
    if (w >= 760) {
      near(tree.width, 240);
      near(props.width, 300);
    } else {
      near(view.width, 160);
    }
  }
});

test('R6.b: a very narrow window shrinks the panels, a wide one gives them back', async ({ page }) => {
  await page.setViewportSize({ width: 500, height: 900 });
  await openViewer(page);
  near(await width(page, 'main'), 160);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await page.locator('.workspace').evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  const ratio = (await width(page, '#tree')) / (await width(page, '#props'));
  expect(Math.abs(ratio / (240 / 300) - 1)).toBeLessThan(0.02);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect.poll(() => width(page, '#tree')).toBe(240);
  near(await width(page, '#props'), 300);
});

test.describe('R6.c: 200 % zoom', () => {
  test.use({ viewport: { width: 720, height: 450 }, deviceScaleFactor: 2 });
  test('panels stay beside the view', async ({ page }) => {
    await openViewer(page);
    const [tree, view, props] = await Promise.all(['#tree', 'main', '#props'].map((s) => box(page, s)));
    expect(tree.x).toBeLessThan(view.x);
    expect(view.x).toBeLessThan(props.x);
    expect(Math.round(props.y - view.y)).toBe(0);
    near(view.width, 160); // 720 px leaves 500 px for 540 px of panels: they shrink (R6)
  });
});

test('R7.a, R7.b: the rail shows and hides each panel', async ({ page }) => {
  await openViewer(page);
  const rail = page.getByRole('navigation', { name: 'Panels' });
  const propsBtn = rail.getByRole('button', { name: 'Properties' });
  const view0 = await width(page, 'main');
  await propsBtn.click();
  await expect(page.locator('#props')).toBeHidden();
  await expect(page.locator('.splitter[data-panel="props"]')).toBeHidden();
  await expect(propsBtn).toHaveAttribute('aria-expanded', 'false');
  near(await width(page, 'main'), view0 + 306);
  await propsBtn.click();
  near(await width(page, '#props'), 300);

  await propsBtn.click();
  await rail.getByRole('button', { name: 'Model tree' }).click();
  await expect(page.locator('#tree')).toBeHidden();
  const view = await box(page, 'main');
  near(view.x, 48);
  near(view.x + view.width, 1440);
});

test('R7.c: History shows the tree, opens the section and scrolls to it', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 420 });
  const out = await call('run_model', { path: copyModel('robot_arm.py') });
  await openViewer(page, out.result.generation);
  const tree = page.getByRole('navigation', { name: 'Model tree' });
  await page.locator('#sec-history .section-head').click(); // collapse
  await expect(page.locator('#sec-history .section-head')).toHaveAttribute('aria-expanded', 'false');
  await page.locator('#tree').evaluate((el) => { el.scrollTop = 0; });
  const rail = page.getByRole('navigation', { name: 'Panels' });
  await rail.getByRole('button', { name: 'Model tree' }).click();
  await expect(page.locator('#tree')).toBeHidden();
  const history = rail.getByRole('button', { name: 'History' });
  await expect(history).not.toHaveAttribute('aria-expanded', /.*/);
  await history.click();
  await expect(page.locator('#tree')).toBeVisible();
  await expect(page.locator('#sec-history .section-head')).toHaveAttribute('aria-expanded', 'true');
  expect(await page.locator('#tree').evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  const sec = await box(page, '#sec-history');
  const t = await box(page, '#tree');
  // At the top of the tree, or as far as the tree can scroll.
  const atEnd = await page.locator('#tree').evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop <= 1);
  expect(Math.abs(sec.y - t.y) <= 4 || atEnd).toBe(true);
});

test('R10.a: the compact bars stay at 960 px, the wide bars at 961 px', async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 900 });
  await openViewer(page);
  for (const name of ['Pick', 'View', 'Display']) await expect(page.getByRole('combobox', { name })).toBeVisible();
  await expect(page.locator('#axis-widget')).toBeHidden();
  const helpDisplay = () => page.locator('.sel-help').evaluate((el) => getComputedStyle(el).display);
  expect(await helpDisplay()).toBe('none');
  await page.setViewportSize({ width: 961, height: 900 });
  expect(await helpDisplay()).not.toBe('none');
  await expect(page.getByRole('group', { name: 'Pick' })).toBeVisible();
  await expect(page.locator('#axis-widget')).toBeVisible();
});
