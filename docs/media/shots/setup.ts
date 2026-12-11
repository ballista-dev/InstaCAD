// Spec 018 R7: read the viewer token once, before the tests, so the teardown scan works even if the server dies.
// The token stays in this process's memory (an environment variable), never in a file.
import { viewerUrl } from '../../../e2e/helpers';

export default async function setup() {
  process.env.INSTACAD_SHOTS_VIEWER_TOKEN = new URL(await viewerUrl()).searchParams.get('t') ?? '';
  if (!process.env.INSTACAD_SHOTS_VIEWER_TOKEN) throw new Error('setup could not read the viewer token');
}
