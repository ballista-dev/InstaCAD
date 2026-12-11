// T5 smoke: the control port drives the one MCP server, and the viewer shows what run_model built.
import { test, expect } from '@playwright/test';
import { call, controlStatus, openViewer, EXAMPLES } from './helpers';
import { join } from 'node:path';

test('run_model through the control port shows the model in the viewer', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const out = await call('run_model', { path: join(EXAMPLES, 'bracket.py') });
  expect(out.is_error).toBe(false);
  expect(out.result.meshes).toBeUndefined(); // meshes go to the viewer, not into the tool reply
  const { outside } = await openViewer(page, out.result.generation);
  await expect(page.locator('#parts-list .tree-item')).toHaveText(['base', 'upright']);
  await expect(page.locator('#file-base')).toHaveText('bracket.py');
  await expect(page.locator('#file-rev')).toHaveText(`rev ${out.result.revision.slice(0, 6)}`);
  await expect(page).toHaveURL(/\/$/); // the token left the address bar
  expect(errors).toEqual([]);
  expect(outside).toEqual([]);
});

test('the control port refuses calls without its token or without JSON', async () => {
  const body = JSON.stringify({ name: 'doctor', arguments: {} });
  const token = process.env.INSTACAD_E2E_TOKEN!;
  expect(await controlStatus('/info')).toBe(403);
  expect(await controlStatus('/call', { method: 'POST', body, headers: { 'Content-Type': 'application/json' } })).toBe(403);
  expect(await controlStatus('/call', { method: 'POST', body, headers: { 'X-Control-Token': token, 'Content-Type': 'text/plain' } })).toBe(415);
  expect(await controlStatus('/info', { headers: { 'X-Control-Token': token } })).toBe(200);
});
