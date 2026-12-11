// Copies the viewer's third-party files from node_modules into instacad/viewer/vendor/,
// so the viewer loads nothing from the internet (spec 002, R17). Run after `npm ci`.
import { cpSync, mkdirSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const nm = join(root, 'node_modules');
const out = join(root, 'instacad', 'viewer', 'vendor');

// [source under node_modules, destination under vendor/]
const files = [
  // three.module.js imports ./three.core.js, so both are needed side by side.
  ['three/build/three.module.js', 'three.module.js'],
  ['three/build/three.core.js', 'three.core.js'],
  ['three/examples/jsm/controls/OrbitControls.js', 'controls/OrbitControls.js'],
  ['three/examples/jsm/controls/TransformControls.js', 'controls/TransformControls.js'],
  ['three/LICENSE', 'LICENSE-three.txt'],
  ['@fontsource/inter/LICENSE', 'fonts/LICENSE-inter.txt'],
  ['@fontsource/jetbrains-mono/LICENSE', 'fonts/LICENSE-jetbrains-mono.txt'],
];
for (const w of [400, 500, 600, 700]) {
  files.push([`@fontsource/inter/files/inter-latin-${w}-normal.woff2`, `fonts/inter-latin-${w}-normal.woff2`]);
}
for (const w of [400, 500]) {
  files.push([`@fontsource/jetbrains-mono/files/jetbrains-mono-latin-${w}-normal.woff2`, `fonts/jetbrains-mono-latin-${w}-normal.woff2`]);
}

rmSync(out, { recursive: true, force: true });
for (const [src, dst] of files) {
  const to = join(out, dst);
  mkdirSync(dirname(to), { recursive: true });
  cpSync(join(nm, src), to);
  console.log(`vendor/${dst}`);
}
