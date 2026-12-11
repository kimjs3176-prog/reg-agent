// Publish only the assets the web UI needs. Never use the repository root as the static output.
import { copyFile, lstat, mkdir, readdir, rm } from 'node:fs/promises';
import { dirname, extname, join } from 'node:path';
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

// Regulations: ALIO public disclosures, served statically so the reading view
// does not go through the function (and its org gate). Only the files the
// reading view needs are published: rendered HTML, its stylesheet, and images
// the HTML/CSS reference. Originals (original.hwpx), plain text (text.txt)
// and previous versions (prev/*) are NOT staged — they keep being served by
// the function behind the org gate, and vercel.json has no 404 fallback for
// /regulations so those paths still fall through to it.
const regulationsDir = join(root, 'regulations');
const regulationPublicExts = new Set(['.html', '.css', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp']);

async function* walkRegulations(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    // Dot-folders (e.g. .backup) are never published.
    if (entry.name.startsWith('.')) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === 'prev') continue;
      yield* walkRegulations(full);
    } else if (entry.isFile()) {
      yield full;
    }
  }
}

async function collectRegulationFiles() {
  if (!(await lstat(regulationsDir)).isDirectory()) {
    throw new Error(`Missing regulations directory: ${regulationsDir}`);
  }
  const files = [];
  for await (const file of walkRegulations(regulationsDir)) {
    if (regulationPublicExts.has(extname(file).toLowerCase())) {
      files.push(file);
    }
  }
  if (files.length === 0) {
    throw new Error('No public regulation files found to stage');
  }
  return files;
}

for (const file of publicAssets) {
  if (!(await lstat(join(root, file))).isFile()) {
    throw new Error(`Not a regular public asset: ${file}`);
  }
}
const regulationFiles = await collectRegulationFiles();
await rm(output, { recursive: true, force: true });
for (const file of publicAssets) {
  const dest = join(output, file);
  await mkdir(dirname(dest), { recursive: true });
  await copyFile(join(root, file), dest);
}
for (const file of regulationFiles) {
  const dest = join(output, 'regulations', file.slice(regulationsDir.length + 1));
  await mkdir(dirname(dest), { recursive: true });
  await copyFile(file, dest);
}
