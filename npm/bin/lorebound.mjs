#!/usr/bin/env node
// `npx lorebound [install|status|unlock <code>|uninstall]` — the only JS that ships in the npm
// package. It fetches the compiled binary for this platform, checks its hash, and runs it.
// Rules + engine live inside the binary, never in this package.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync, chmodSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

// PLACEHOLDER — set at release time (see docs/features/skill-hardening.md "Release").
const RELEASE_BASE = 'https://example.invalid/lorebound/releases/v1.0.0';
const SHA256 = { 'win32-x64': '', 'darwin-arm64': '', 'darwin-x64': '', 'linux-x64': '' };

const plat = `${process.platform}-${process.arch}`;
const name = `lorebound-${plat}${process.platform === 'win32' ? '.exe' : ''}`;
const args = process.argv.slice(2).length ? process.argv.slice(2) : ['install'];

async function binary() {
  const dev = join(dirname(fileURLToPath(import.meta.url)), '../dist', process.platform === 'win32' ? 'lorebound.exe' : 'lorebound');
  if (existsSync(dev)) return dev;
  if (!(plat in SHA256)) throw new Error(`BookRPG has no build for ${plat} yet.`);
  const dst = join(tmpdir(), 'lorebound-npx', name);
  const ok = (buf) => !SHA256[plat] || createHash('sha256').update(buf).digest('hex') === SHA256[plat];
  if (existsSync(dst) && ok(readFileSync(dst))) return dst;
  const res = await fetch(`${RELEASE_BASE}/${name}`);
  if (!res.ok) throw new Error(`download failed: ${res.status} ${res.statusText}`);
  const buf = Buffer.from(await res.arrayBuffer());
  if (!ok(buf)) throw new Error('downloaded binary failed its checksum — not running it.');
  mkdirSync(dirname(dst), { recursive: true });
  writeFileSync(dst, buf);
  if (process.platform !== 'win32') chmodSync(dst, 0o755);
  return dst;
}

try {
  const r = spawnSync(await binary(), args, { stdio: 'inherit' });
  process.exit(r.status ?? 1);
} catch (e) {
  console.error(`BookRPG: ${e.message}`);
  process.exit(1);
}
