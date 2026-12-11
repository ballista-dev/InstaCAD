// Spec 018 R6.a and R7.a: the guard and the output scan find a token. They use a fixed fake token, never a real one.
import { expect, test } from '@playwright/test';
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { guard, scrubTokens } from './guard';

const FAKE = 'fake-token-018-aaaaaaaaaaaaaaaaaaaa';

test('R6.a: a token in a hidden title fails the guard; the reason has no token', async ({ page }) => {
  await page.setContent('<main><p>InstaCAD</p></main>');
  expect(await guard(page, FAKE, 'C:\\Users\\nobody')).toBeNull();
  await page.evaluate((t) => {
    const s = document.createElement('span');
    s.hidden = true;
    s.title = `x?t=${t}`;
    document.body.append(s);
  }, FAKE);
  const reason = await guard(page, FAKE, 'C:\\Users\\nobody');
  expect(reason).toBe('token in page');
  expect(reason).not.toContain(FAKE);
});

test('R6: a home path in the visible text fails the guard; in a title it does not', async ({ page }) => {
  await page.setContent('<p title="C:\\Users\\nobody\\x.py">x.py</p>');
  expect(await guard(page, FAKE, 'C:\\Users\\nobody')).toBeNull();
  await page.setContent('<p>C:/Users/nobody/x.py</p>');
  expect(await guard(page, FAKE, 'C:\\Users\\nobody')).toBe('home path in page');
});

test('R7.a: the scan deletes a file with the token and counts it', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-scan-'));
  mkdirSync(join(dir, 'a'));
  writeFileSync(join(dir, 'a', 'error-context.md'), `goto http://127.0.0.1:47870/?t=${FAKE}`);
  writeFileSync(join(dir, 'clean.txt'), 'nothing');
  expect(scrubTokens([dir], [FAKE])).toBe(1);
  expect(existsSync(join(dir, 'a', 'error-context.md'))).toBe(false);
  expect(existsSync(join(dir, 'clean.txt'))).toBe(true);
});

test('R7: the scan deletes a zip or gzip file it cannot read, without a failure count', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'instacad-scan-'));
  writeFileSync(join(dir, 'trace.zip'), Buffer.from('PK\x03\x04 packed', 'latin1'));
  writeFileSync(join(dir, 'log.gz'), Buffer.from([0x1f, 0x8b, 8, 0]));
  expect(scrubTokens([dir], [FAKE])).toBe(0);
  expect(existsSync(join(dir, 'trace.zip')) || existsSync(join(dir, 'log.gz'))).toBe(false);
});
