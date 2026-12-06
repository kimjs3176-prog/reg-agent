// Publish only the assets the web UI needs. Never use the repository root as the static output.
import { copyFile, lstat, mkdir, rm } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const output = join(root, 'vercel-public');
const publicAssets = [
  'assets/agent/reg_agent.css',
  'assets/agent/reg_agent.js',
  'assets/apple-touch-icon.png',
  'assets/favicon.svg',
  'assets/og.png',
  'assets/reg_agent.js',
];

for (const file of publicAssets) {
  if (!(await lstat(join(root, file))).isFile()) {
    throw new Error(`Not a regular public asset: ${file}`);
  }
}
await rm(output, { recursive: true, force: true });
for (const file of publicAssets) {
  const dest = join(output, file);
  await mkdir(dirname(dest), { recursive: true });
  await copyFile(join(root, file), dest);
}
