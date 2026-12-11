// Spec 018 R7: after the shots, no file in the Playwright output may contain the viewer or the control token.
import { join } from 'node:path';

import { ROOT } from '../../../e2e/helpers';
import { scrubTokens } from './guard';

export default async function teardown() {
  const tokens = [process.env.INSTACAD_E2E_TOKEN ?? '', process.env.INSTACAD_SHOTS_VIEWER_TOKEN ?? ''];
  const found = scrubTokens([join(ROOT, 'test-results'), join(ROOT, 'playwright-report')], tokens);
  if (found) throw new Error('token in test output');
  if (!tokens.every(Boolean)) throw new Error('teardown has an empty token'); // the scan was blind to one
}
