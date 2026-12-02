// src/main.mjs + engine + sealed skill.blob -> dist/lorebound(.exe), a Node single-executable.
// Run on each target OS (SEA can't cross-compile). Needs: npm i (esbuild, postject).
import { execFileSync } from 'node:child_process';
import { copyFileSync, writeFileSync, mkdirSync, rmSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIST = join(ROOT, 'dist');
const exe = join(DIST, process.platform === 'win32' ? 'lorebound.exe' : 'lorebound');
mkdirSync(DIST, { recursive: true });

await build({
  entryPoints: [join(ROOT, 'src/main.mjs')], bundle: true, platform: 'node', format: 'cjs', target: 'node20',
  outfile: join(DIST, 'lorebound.cjs'), minify: true, legalComments: 'none', logLevel: 'error',
  define: { 'import.meta.url': '"file:///sea"' },
});

writeFileSync(join(DIST, 'sea-config.json'), JSON.stringify({
  main: join(DIST, 'lorebound.cjs'), output: join(DIST, 'sea-prep.blob'),
  disableExperimentalSEAWarning: true, useSnapshot: false, useCodeCache: true,
  assets: { 'skill.blob': join(ROOT, 'src/skill.blob') },
}));
execFileSync(process.execPath, ['--experimental-sea-config', join(DIST, 'sea-config.json')], { stdio: 'inherit' });

copyFileSync(process.execPath, exe);
if (process.platform === 'darwin') execFileSync('codesign', ['--remove-signature', exe]);
execFileSync(process.execPath, [join(ROOT, 'node_modules/postject/dist/cli.js'), exe, 'NODE_SEA_BLOB', join(DIST, 'sea-prep.blob'),
  '--sentinel-fuse', 'NODE_SEA_FUSE_fce680ab2cc467b6e072b8b5df1996b2', ...(process.platform === 'darwin' ? ['--macho-segment-name', 'NODE_SEA'] : [])], { stdio: 'inherit' });
if (process.platform === 'darwin') execFileSync('codesign', ['--sign', '-', exe]);

for (const f of ['lorebound.cjs', 'sea-prep.blob', 'sea-config.json']) rmSync(join(DIST, f));
console.log(`built ${exe} (${Math.round(statSync(exe).size / 1048576)} MB)`);
