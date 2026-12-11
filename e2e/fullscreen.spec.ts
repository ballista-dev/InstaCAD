// Spec 017: the Fullscreen button (native fullscreen of the view region, or "fill the window" as fallback).
import { test, expect, type Page } from '@playwright/test';
import { join } from 'node:path';
import { call, copyModel, openViewer, EXAMPLES } from './helpers';

const btn = (page: Page) => page.getByRole('button', { name: 'Fullscreen', exact: true });
const mode = (page: Page) => page.evaluate(() => (window as any).__instacad.fullscreenMode());

async function open(page: Page, example = 'bracket.py') {
  const out = await call('run_model', { path: join(EXAMPLES, example) });
  await openViewer(page, out.result.generation);
}

/** Make requestFullscreen refuse (or be missing), as an embedded browser can. */
async function refuseFullscreen(page: Page, how: 'reject' | 'missing') {
  await page.evaluate((h) => {
    if (h === 'missing') (Element.prototype as any).requestFullscreen = undefined;
    else Element.prototype.requestFullscreen = () => Promise.reject(new TypeError('refused'));
  }, how);
}

/** Camera, zoom, measure, gizmo, preview and explode: what entering and leaving must keep (R5). */
const viewState = (page: Page) => page.evaluate(() => {
  const w = (window as any).__instacad;
  const v = w.viewer;
  return {
    pos: v.camera.position.toArray().map((x: number) => +x.toFixed(6)),
    target: v.controls.target.toArray().map((x: number) => +x.toFixed(6)),
    zoom: v.camera.zoom,
    measure: v.measurePts.map((p: any) => p.toArray ? p.toArray() : p),
    gizmo: v.gizmo?.part ?? null,
    groups: v.parts.map((p: any) => p.mesh.parent.matrix.elements.map((x: number) => +x.toFixed(6))),
    explode: v.explode,
    selection: w.page.selection ? { part: w.page.selection.part, kind: w.page.selection.kind } : null,
  };
});

test('R1.a: the Fullscreen button is in the canvas bar at 1440, 760 and 360 px', async ({ page }) => {
  for (const [width, height] of [[1440, 900], [760, 900], [360, 640]]) {
    await page.setViewportSize({ width, height });
    await open(page);
    const bar = page.getByRole('toolbar', { name: 'Canvas controls' });
    await expect(bar.getByRole('button', { name: 'Fullscreen', exact: true })).toBeVisible();
    await expect(btn(page)).toHaveAttribute('aria-pressed', 'false');
    const b = (await btn(page).boundingBox())!;
    expect(b.x).toBeGreaterThanOrEqual(0);
    expect(b.x + b.width).toBeLessThanOrEqual(width);
    expect(b.y + b.height).toBeLessThanOrEqual(height);
  }
});

test('R2.a: native fullscreen of the view region, sized to it; leaving gives focus back', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page);
  // Record what the browser itself answers, so only a real refusal can skip this test (code review 3).
  await page.evaluate(() => {
    const real = Element.prototype.requestFullscreen;
    (window as any).__fsAnswer = null;
    Element.prototype.requestFullscreen = function (this: Element, ...a: any[]) {
      return real.apply(this, a as any).then(
        (v: unknown) => { (window as any).__fsAnswer = 'ok'; return v; },
        (err: unknown) => { (window as any).__fsAnswer = 'refused'; throw err; });
    };
  });
  await btn(page).click();
  await expect.poll(() => page.evaluate(() => (window as any).__fsAnswer)).not.toBeNull();
  test.skip(await page.evaluate(() => (window as any).__fsAnswer) === 'refused', 'This Chromium refused requestFullscreen: native mode stays Unverified');
  expect(await mode(page)).toBe('native');
  expect(await page.evaluate(() => document.fullscreenElement === document.querySelector('main.main'))).toBe(true);
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'true');
  await expect.poll(() => page.evaluate(() => {
    const c = (window as any).__instacad.viewer.renderer.domElement.getBoundingClientRect();
    const v = document.querySelector('.view')!.getBoundingClientRect();
    return Math.max(Math.abs(c.width - v.width), Math.abs(c.height - v.height));
  })).toBeLessThanOrEqual(1);
  await page.evaluate(() => document.exitFullscreen());
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'false');
  await expect(btn(page)).toBeFocused();
});

test('R2: clicks while a request is on its way start no second request', async ({ page }) => {
  await open(page);
  await page.evaluate(() => {
    (window as any).__fsCalls = 0;
    Element.prototype.requestFullscreen = () => {
      (window as any).__fsCalls++;
      return new Promise((_, reject) => setTimeout(() => reject(new TypeError('refused')), 150));
    };
  });
  await btn(page).click();
  await btn(page).click();
  await btn(page).click();
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'true');
  expect(await mode(page)).toBe('fill');
  expect(await page.evaluate(() => (window as any).__fsCalls)).toBe(1);
});

for (const how of ['reject', 'missing'] as const) {
  test(`R2.b: when the browser refuses (${how}), the button fills the window and a second click leaves`, async ({ page }) => {
    await open(page);
    await refuseFullscreen(page, how);
    await btn(page).click();
    await expect(btn(page)).toHaveAttribute('aria-pressed', 'true');
    expect(await mode(page)).toBe('fill');
    await btn(page).click();
    await expect(btn(page)).toHaveAttribute('aria-pressed', 'false');
    expect(await mode(page)).toBe('off');
  });
}

test('R3.a + R6.a: fill covers the window, the rest is inert, and the 011 layout comes back exactly', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page);
  await page.evaluate(() => localStorage.setItem('instacad.layout.v1', JSON.stringify({ tree: 300, props: 360, treeOpen: true, propsOpen: false })));
  await openViewer(page); // load again with the seeded layout
  const layout = () => page.evaluate(() => ({
    stored: localStorage.getItem('instacad.layout.v1'),
    tree: document.getElementById('tree')!.getBoundingClientRect().width,
    propsHidden: getComputedStyle(document.getElementById('props')!).display === 'none' || document.getElementById('props')!.getBoundingClientRect().width === 0,
    rail: [...document.querySelectorAll('.rail-btn')].map((b) => b.getAttribute('aria-expanded')),
  }));
  const before = await layout();
  expect(before.tree).toBe(300);
  expect(before.propsHidden).toBe(true);

  await page.locator('#parts-list').getByRole('button', { name: 'base' }).click();
  await expect(page.locator('#selection-card')).toBeVisible();
  await refuseFullscreen(page, 'reject');
  await btn(page).click();
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'true');
  const r = await page.evaluate(() => {
    const m = document.querySelector('main.main')!.getBoundingClientRect();
    const se = document.scrollingElement!;
    return {
      main: [m.x, m.y, m.width, m.height],
      win: [innerWidth, innerHeight],
      overflow: se.scrollWidth > se.clientWidth || se.scrollHeight > se.clientHeight,
      inert: ['.topbar', '.toolbar', '.rail', '#tree', '#props'].map((q) => (document.querySelector(q) as HTMLElement).inert),
    };
  });
  expect(Math.abs(r.main[0])).toBeLessThanOrEqual(1);
  expect(Math.abs(r.main[1])).toBeLessThanOrEqual(1);
  expect(Math.abs(r.main[2] - r.win[0])).toBeLessThanOrEqual(1);
  expect(Math.abs(r.main[3] - r.win[1])).toBeLessThanOrEqual(1);
  expect(r.overflow).toBe(false);
  expect(r.inert).toEqual([true, true, true, true, true]);
  // R6.a: the overlays stay inside the view.
  const inside = await page.evaluate(() => {
    const v = document.getElementById('viewport')!.getBoundingClientRect();
    return ['#selection-card', '#axis-widget'].map((q) => {
      const b = document.querySelector(q)!.getBoundingClientRect();
      return b.left >= v.left && b.right <= v.right && b.top >= v.top && b.bottom <= v.bottom;
    });
  });
  expect(inside).toEqual([true, true]);

  await btn(page).click();
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'false');
  expect(await layout()).toEqual(before);
});

test('R4.a: Esc leaves fill and keeps the selection; an open Explode popover takes the first Esc', async ({ page }) => {
  await page.setViewportSize({ width: 760, height: 900 });
  await open(page);
  await page.locator('#parts-list').getByRole('button', { name: 'base' }).click();
  await expect(page.locator('#selection-card')).toBeVisible();
  await refuseFullscreen(page, 'reject');

  await btn(page).click();
  expect(await mode(page)).toBe('fill');
  await page.keyboard.press('Escape');
  expect(await mode(page)).toBe('off');
  await expect(page.locator('#selection-card')).toBeVisible();

  await btn(page).click();
  await page.getByRole('button', { name: 'Explode', exact: true }).click();
  await expect(page.locator('#explode-wrap')).toHaveAttribute('data-open', 'true');
  await page.keyboard.press('Escape');
  await expect(page.locator('#explode-wrap')).toHaveAttribute('data-open', 'false');
  expect(await mode(page)).toBe('fill');
  await page.keyboard.press('Escape');
  expect(await mode(page)).toBe('off');
  await expect(page.locator('#selection-card')).toBeVisible();

  // Focus left the open popover (Tab): Esc still closes the popover first (code review 1).
  await btn(page).click();
  await page.getByRole('button', { name: 'Explode', exact: true }).click();
  await page.keyboard.press('Tab');
  expect(await page.evaluate(() => !!document.activeElement?.closest('#explode-wrap'))).toBe(false);
  await page.keyboard.press('Escape');
  await expect(page.locator('#explode-wrap')).toHaveAttribute('data-open', 'false');
  expect(await mode(page)).toBe('fill');
  await page.keyboard.press('Escape');
  expect(await mode(page)).toBe('off');
});

/** Enter and leave fill (and native, when this Chromium allows it); the view state must not change. */
async function roundTrip(page: Page) {
  const before = await viewState(page);
  await btn(page).click();
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'true');
  await btn(page).click();
  await expect(btn(page)).toHaveAttribute('aria-pressed', 'false');
  expect(await viewState(page)).toEqual(before);
  await refuseFullscreen(page, 'reject');
  await btn(page).click();
  expect(await mode(page)).toBe('fill');
  expect(await viewState(page)).toEqual(before);
  await btn(page).click();
  expect(await viewState(page)).toEqual(before);
}

test('R5.a (1): Top view, zoom 200 %, two measure points', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page);
  await page.getByRole('button', { name: 'Top', exact: true }).click();
  await page.evaluate(() => (window as any).__instacad.viewer.zoomBy(2));
  await page.getByRole('button', { name: 'Measure' }).click();
  const vp = (await page.locator('#viewport').boundingBox())!;
  await page.mouse.click(vp.x + vp.width / 2 - 20, vp.y + vp.height / 2);
  await page.mouse.click(vp.x + vp.width / 2 + 20, vp.y + vp.height / 2);
  await expect.poll(() => page.evaluate(() => (window as any).__instacad.viewer.measurePts.length)).toBe(2);
  await roundTrip(page);
});

test('R5.a (2): an attached Move gizmo', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const out = await call('run_model', { path: copyModel('box_lid.py') });
  await openViewer(page, out.result.generation);
  await page.locator('#parts-list').getByRole('button', { name: 'lid' }).click();
  await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
  await page.waitForFunction(() => (window as any).__instacad.viewer.gizmo?.part === 'lid');
  await roundTrip(page);
});

test('R5.a (3): an unsaved joint preview with Explode 40 %', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const out = await call('run_model', { path: copyModel('robot_arm.py') });
  await openViewer(page, out.result.generation);
  await page.evaluate(() => {
    const input = document.querySelector('#jp-list input[data-joint="shoulder"]') as HTMLInputElement;
    input.value = '60'; // the model's shoulder is at 30°
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await expect.poll(() => page.evaluate(() => (window as any).__instacad.poseDirty())).toBe(true);
  await page.evaluate(() => (window as any).__instacad.setExplode(40));
  await roundTrip(page);
});
