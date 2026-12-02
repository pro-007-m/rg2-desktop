import { createHash } from 'node:crypto';
import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';

const desktop = resolve(import.meta.dirname, '..');
const mobile = resolve(desktop, '../rg2-mobile');
const modules = (await readdir(join(desktop, 'data/blind'))).sort();
const tests = (await readdir(join(desktop, 'tests'))).filter(name => /^blind-.*\.test\.mjs$/.test(name));
const paths = [
  ...modules.map(name => 'data/blind/' + name),
  'data/solver/renderer.mjs',
  ...tests.map(name => 'tests/' + name),
];

const files = [];
for (const path of paths) {
  const data = await readFile(join(desktop, path));
  const target = join(mobile, path);
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, data);
  files.push({ path, sha256: createHash('sha256').update(data).digest('hex') });
}
const manifest = JSON.stringify({ schema: 'twistforge-shared-blind', version: 1, files }, null, 2) + '\n';
await writeFile(join(desktop, 'data/blind-manifest.json'), manifest);
await writeFile(join(mobile, 'data/blind-manifest.json'), manifest);
console.log(`Synchronized ${modules.length} blind modules, renderer and ${tests.length} test suites.`);
