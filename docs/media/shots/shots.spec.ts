// Spec 018: the docs screenshots of docs/media/README.md. One test per shot: fresh copy, build, a new page, the
// state with its checks, then the capture (R5). Config: playwright.shots.config.ts. A shot matches only when its PNG
// bytes equal the file (R3): stricter than Playwright's image compare, which skips antialiasing differences.
import { expect, test, type Page } from '@playwright/test';

import { call, clearSelection, faceCenter, openViewer, viewerUrl } from '../../../e2e/helpers';
import { fixHistoryTimes, freshCopy, guard, matchFile, stableShot } from './guard';

type Shot = {
  id: string;
  model: string;
  target: 'window' | `#${string}`;
  /** Tool calls after the first build; returns the last result. */
  prepare?: (model: string) => Promise<{ result: any }>;
  /** Set the state of the shot list row and check it. */
  state?: (page: Page) => Promise<void>;
};

const bar = (page: Page) => page.getByRole('toolbar', { name: 'Canvas controls' });

async function slide(page: Page, joint: string, value: number) {
  await page.evaluate(([j, v]) => {
    const input = document.querySelector(`#jp-list input[data-joint="${j}"]`) as HTMLInputElement;
    input.value = String(v);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, [joint, value] as const);
}

async function tab(page: Page, name: string) {
  await page.getByRole('tab', { name }).click();
  await expect(page.getByRole('tab', { name })).toHaveAttribute('aria-selected', 'true');
}

async function selectPart(page: Page, name: string) {
  await page.locator('#parts-list').getByRole('button', { name }).click();
  await expect(page.locator('#sel-title')).toHaveText(`Selected: part ${name}`);
}

export const SHOTS: Shot[] = [
  { id: 'viewer-overview', model: 'robot_arm.py', target: 'window',
    state: async (page) => { await expect(page.locator('#tab-params')).toHaveAttribute('aria-selected', 'true'); } },
  { id: 'pick-face', model: 'bracket.py', target: 'window',
    state: async (page) => {
      await page.getByRole('group', { name: 'Pick' }).getByRole('button', { name: 'Face' }).click();
      const face = await page.evaluate(() => {
        const faces = (window as any).__instacad.viewer.parts.find((q: any) => q.name === 'base').data.faces;
        let best = -1;
        faces.forEach((f: any, i: number) => {
          if (f.normal && f.normal[2] > 0.99 && (best < 0 || f.area > faces[best].area)) best = i;
        });
        return best;
      });
      const pt = await faceCenter(page, 'base', face);
      await page.mouse.click(pt.x, pt.y);
      await expect(page.locator('#sel-title')).toHaveText('Selected: face of base');
      await expect(page.locator('#sel-hints')).toContainText('normal +Z');
    } },
  { id: 'params-panel', model: 'box_lid.py', target: '#props',
    state: async (page) => { await expect(page.locator('#params-list input').first()).toBeVisible(); } },
  { id: 'gizmo', model: 'box_lid.py', target: 'window',
    state: async (page) => {
      await selectPart(page, 'lid');
      await page.getByRole('toolbar', { name: 'Tools' }).getByRole('button', { name: 'Move' }).click();
      await page.waitForFunction(() => (window as any).__instacad.viewer.gizmo?.part === 'lid');
    } },
  { id: 'joints', model: 'robot_arm.py', target: 'window',
    state: async (page) => {
      await slide(page, 'elbow', 60);
      await expect(page.getByLabel('elbow', { exact: true })).toHaveAttribute('aria-valuetext', '60 degrees');
    } },
  { id: 'history-tree', model: 'bracket.py', target: '#sec-history',
    prepare: async (model) => {
      for (const length of [70, 80, 90]) await call('set_params', { path: model, values: { length } });
      await call('undo', { path: model });
      return call('set_params', { path: model, values: { thickness: 6 } });
    },
    state: async (page) => {
      const steps = page.locator('#history-list .step');
      await expect(steps).toHaveCount(5);
      await expect(page.locator('#history-list')).toContainText('undone branch');
      await expect(page.locator('#history-list [aria-current="step"] .step-meta')).toContainText('now');
      for (const t of ['10:00', '10:01', '10:02', '10:03']) await expect(page.locator('#history-list')).toContainText(t);
    } },
  { id: 'display-modes', model: 'robot_arm.py', target: 'window',
    state: async (page) => {
      await bar(page).getByRole('button', { name: 'X-ray' }).click();
      await expect(bar(page).getByRole('button', { name: 'X-ray' })).toHaveAttribute('aria-pressed', 'true');
    } },
  { id: 'view-cube', model: 'robot_arm.py', target: '#axis-widget',
    state: async (page) => {
      await bar(page).getByRole('button', { name: 'Front', exact: true }).click();
      await expect(page.getByRole('button', { name: 'Front view', exact: true })).toHaveAttribute('aria-pressed', 'true');
      await expect(page.locator('#axis-widget')).toHaveAttribute('data-face', 'true'); // the four triangles show
    } },
  { id: 'explode', model: 'robot_arm.py', target: 'window',
    state: async (page) => {
      await page.getByRole('slider', { name: 'Explode' }).fill('100');
      await expect(page.locator('#explode-value')).toHaveText('100 %');
    } },
  { id: 'part-weight', model: 'robot_arm.py', target: '#props',
    state: async (page) => {
      await selectPart(page, 'shoulder_servo');
      await tab(page, 'Part');
      await expect(page.getByRole('tabpanel', { name: 'Part' }).locator('[data-field="name"]')).toHaveText('shoulder_servo');
    } },
  { id: 'bom', model: 'robot_arm.py', target: '#props',
    state: async (page) => {
      await tab(page, 'BOM');
      await expect(page.locator('#bom-body tr').first()).toBeVisible();
    } },
  { id: 'import-reference', model: 'motor_mount.py', target: 'window',
    state: async (page) => { await expect(page.locator('#refs-count')).toHaveText('1'); } },
  { id: 'print-checks', model: 'filleted_plate.py', target: '#props',
    state: async (page) => {
      await tab(page, 'Checks');
      await expect(page.locator('#checks-list li')).toHaveCount(1);
    } },
  { id: 'standard-parts', model: 'standard_parts.py', target: 'window',
    state: async (page) => { await expect(page.locator('#parts-count')).toHaveText('3'); } },
];

for (const shot of SHOTS) {
  test(shot.id, async ({ page }) => {
    expect(page.viewportSize()).toEqual({ width: 1600, height: 1000 });
    const model = freshCopy(shot.model);
    let out = await call('run_model', { path: model });
    expect(out.is_error, 'run_model').toBe(false);
    if (shot.prepare) out = await shot.prepare(model);
    if (shot.id === 'history-tree') await fixHistoryTimes(page);
    const token = new URL(await viewerUrl()).searchParams.get('t') ?? '';
    expect(token.length > 0, 'viewer token').toBe(true);

    try {
      await openViewer(page, out.result.generation);
    } catch {
      throw new Error('the viewer did not open'); // fixed text: a navigation error would contain the token URL
    }
    await expect(page.locator('#file-base')).toHaveText(shot.model);
    await clearSelection(page); // the tests share one server: no pick from an earlier shot
    await expect(page.locator('#history-list .step')).toHaveCount(shot.id === 'history-tree' ? 5 : 1);
    if (shot.state) await shot.state(page);

    await page.mouse.move(8, 8);
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await expect(page.locator('#notice')).toBeHidden({ timeout: 10_000 });
    const fonts = await page.evaluate(async () => {
      const faces = [...document.fonts];
      await Promise.all(faces.map((f) => f.load().catch(() => undefined)));
      const problems = faces.filter((f) => f.status !== 'loaded').map((f) => `${f.family} ${f.weight} ${f.status}`);
      for (const family of ['Inter', 'JetBrains Mono']) {
        if (!faces.some((f) => f.family.replaceAll('"', '') === family) || !document.fonts.check(`400 14px "${family}"`)) {
          problems.push(`${family} missing`);
        }
      }
      return problems;
    });
    expect(fonts, 'fonts not loaded').toEqual([]);
    expect(await guard(page, token), 'guard').toBeNull();

    const target = shot.target === 'window' ? page : page.locator(shot.target);
    const png = await stableShot(() => target.screenshot({ animations: 'disabled', caret: 'hide' }));
    expect(matchFile(shot.id, png, test.info()), 'shot').toBeNull();
  });
}

test('render-image', async () => {
  const out = await call('render_image', { path: freshCopy('robot_arm.py'), view: 'iso', size: '1600x1000' });
  expect(out.is_error, 'render_image').toBe(false);
  expect(out.images).toHaveLength(1);
  expect(matchFile('render-image', Buffer.from(out.images[0], 'base64'), test.info()), 'shot').toBeNull(); // R9.a
});
