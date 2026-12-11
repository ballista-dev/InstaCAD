// Shared e2e helpers: tool calls through the e2e/serve.py control port, and opening the viewer.
import { expect, type Page } from '@playwright/test';
import { copyFileSync, cpSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

export const ROOT = resolve(__dirname, '..');
// Every InstaCAD call writes the model's history next to it (spec 003): tests use copies, never the repo files.
const COPIES = mkdtempSync(join(tmpdir(), 'instacad-e2e-models-'));
export const EXAMPLES = join(COPIES, 'examples');
export const FIXTURES = join(COPIES, 'fixtures');
cpSync(join(ROOT, 'examples'), EXAMPLES, { recursive: true });
cpSync(join(ROOT, 'tests', 'fixtures'), FIXTURES, { recursive: true });
const CONTROL = 'http://127.0.0.1:47890';
const AUTH = { 'X-Control-Token': process.env.INSTACAD_E2E_TOKEN ?? '' };

// Spec 031: build tools reply compact by default. The e2e tests check the viewer and read full fields (bbox, center
// of mass) as scaffolding, so they ask for the full result unless a test sets detail itself.
const BUILD_TOOLS = new Set(['run_model', 'open_viewer', 'set_params', 'set_placement', 'set_joints', 'set_reference',
  'import_file', 'undo', 'redo', 'restore']);

export async function call(name: string, args: Record<string, unknown> = {}) {
  if (BUILD_TOOLS.has(name) && !('detail' in args)) args = { ...args, detail: 'full' };
  const r = await fetch(`${CONTROL}/call`, {
    method: 'POST', headers: { ...AUTH, 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, arguments: args }),
  });
  if (!r.ok) throw new Error(`control port: HTTP ${r.status}`);
  return (await r.json()) as { is_error: boolean; result: any; images: string[] };
}

export async function viewerUrl(): Promise<string> {
  const r = await fetch(`${CONTROL}/info`, { headers: AUTH });
  if (!r.ok) throw new Error(`control port: HTTP ${r.status}`);
  return (await r.json()).viewer_url;
}

/** The control port refuses requests without the token, with another Host, or a POST that is not JSON. */
export async function controlStatus(path: string, init: RequestInit = {}) {
  return (await fetch(`${CONTROL}${path}`, init)).status;
}

/** Copy a model into a fresh temp folder, so a test can edit it. */
export function copyModel(name: string, dir = mkdtempSync(join(tmpdir(), 'instacad-e2e-'))): string {
  const to = join(dir, name);
  copyFileSync(join(ROOT, 'examples', name), to);
  return to;
}

/** Open the viewer and wait until it shows `generation` (or any scene). Records requests outside the origin. */
export async function openViewer(page: Page, generation?: number) {
  const url = await viewerUrl();
  const origin = new URL(url).origin;
  const outside: string[] = [];
  page.on('request', (r) => { if (!r.url().startsWith(origin)) outside.push(r.url()); });
  await page.goto(url);
  await expect(page.locator('#agent-status')).toHaveAttribute('data-state', 'connected');
  if (generation !== undefined) await waitGeneration(page, generation);
  return { origin, outside };
}

export async function shownGeneration(page: Page): Promise<number> {
  return page.evaluate(() => (window as any).__instacad.page.generation);
}

export async function waitGeneration(page: Page, generation: number, timeout = 10_000) {
  await page.waitForFunction((g) => (window as any).__instacad.page.generation >= g, generation, { timeout });
}

/** Screen point (CSS px, page coordinates) of a face center. */
export async function faceCenter(page: Page, part: string, face: number) {
  return page.evaluate(([p, f]) => (window as any).__instacad.viewer.faceCenterOnScreen(p, f), [part, face] as const);
}

/** Tests share one server: clear a selection left by an earlier test (Esc posts an empty selection). */
export async function clearSelection(page: Page) {
  await page.keyboard.press('Escape');
  await expect(page.locator('#selection-card')).toBeHidden();
  await expect.poll(async () => (await call('get_selection')).result.kind).toBeNull();
}
