// Spec 018 helpers: fresh model copies (R4), the token and path guard (R6), fixed history times (R8) and the
// token scan of the test output (R7). No message here may contain a token.
import type { Page, TestInfo } from '@playwright/test';
import {
  copyFileSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, utimesSync, writeFileSync,
} from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { join } from 'node:path';

import { ROOT } from '../../../e2e/helpers';

const FIXED_TIME = new Date('2026-01-01T00:00:00Z');
// The imports/ files each example needs: the revision hashes every file in imports/ (runner.py).
const IMPORTS: Record<string, string[]> = { 'motor_mount.py': ['nema17_ref.stl'] };

/** R4: `<temp>/examples/<model>` with only the files it needs, all with one fixed modification time. */
export function freshCopy(model: string): string {
  const dir = join(mkdtempSync(join(tmpdir(), 'instacad-shot-')), 'examples');
  mkdirSync(dir);
  const files = [model, ...(IMPORTS[model] ?? []).map((f) => join('imports', f))];
  for (const f of files) {
    mkdirSync(join(dir, f, '..'), { recursive: true });
    copyFileSync(join(ROOT, 'examples', f), join(dir, f));
    utimesSync(join(dir, f), FIXED_TIME, FIXED_TIME);
  }
  return join(dir, model);
}

const MEDIA = join(ROOT, 'docs', 'media');

/** Take screenshots until two in a row have the same bytes. */
export async function stableShot(take: () => Promise<Buffer>): Promise<Buffer> {
  let last = await take();
  for (let i = 0; i < 5; i++) {
    const next = await take();
    if (next.equals(last)) return next;
    last = next;
  }
  throw new Error('screenshot not stable');
}

/** R1/R3: null when `docs/media/<id>.png` has these bytes. Make mode (--update-snapshots) writes a missing or
 *  different file; compare mode writes nothing there and keeps the new image in the test output. */
export function matchFile(id: string, png: Buffer, info: TestInfo): string | null {
  const file = join(MEDIA, `${id}.png`);
  const old = existsSync(file) ? readFileSync(file) : null;
  if (old?.equals(png)) return null;
  const mode = info.config.updateSnapshots;
  if (mode === 'all' || mode === 'changed' || (mode === 'missing' && !old)) {
    writeFileSync(file, png);
    return null;
  }
  writeFileSync(info.outputPath(`${id}-actual.png`), png);
  return old ? `${id} differs` : `${id} is missing`;
}

/** R6: null when the page is clean, else a fixed reason. */
export async function guard(page: Page, token: string, home = homedir()): Promise<string | null> {
  return page.evaluate(([t, h]) => {
    if (document.documentElement.outerHTML.includes(t)) return 'token in page';
    const text = document.body.innerText;
    if (text.includes(h) || text.includes(h.replaceAll('\\', '/'))) return 'home path in page';
    return null;
  }, [token, home] as const);
}

/** R8: history times 10:00, 10:01, ... in node order. Nothing else in the answer changes. */
export async function fixHistoryTimes(page: Page) {
  await page.route('**/api/history', async (route) => {
    const response = await route.fetch();
    const tree = await response.json();
    (tree.nodes ?? []).forEach((n: { time: string }, i: number) => {
      n.time = new Date(Date.UTC(2026, 0, 1, 10, i)).toISOString();
    });
    await route.fulfill({ response, json: tree });
  });
}

/** R7: delete every file under `dirs` that contains one of `tokens` (return how many), and every packed file. */
export function scrubTokens(dirs: string[], tokens: string[]): number {
  let found = 0;
  const walk = (p: string) => {
    let st;
    try { st = statSync(p); } catch { return; }
    if (st.isDirectory()) { for (const f of readdirSync(p)) walk(join(p, f)); return; }
    const raw = readFileSync(p);
    // A zip (trace) or gzip file hides its text from this scan: delete it, it is only a debug aid.
    const packed = raw.subarray(0, 2).toString('latin1') === 'PK' || (raw[0] === 0x1f && raw[1] === 0x8b);
    if (packed) { rmSync(p); return; }
    if (tokens.some((t) => t && raw.toString('latin1').includes(t))) { rmSync(p); found++; }
  };
  dirs.forEach(walk);
  return found;
}
