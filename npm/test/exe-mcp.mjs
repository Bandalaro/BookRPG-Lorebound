// End-to-end check of the BUILT binary: drive lorebound(.exe) over stdio MCP (newline-delimited
// JSON-RPC), exactly like Claude Code / Codex do. Complements selftest.mjs (in-process, from source).
//
//   npm run build && npm run test:exe                     # tests npm/dist/lorebound.exe
//   LOREBOUND_EXE=<path> node test/exe-mcp.mjs [<old campaign dir>]
//
// <old campaign dir> (optional, read-only, copied to temp) also exercises the old-campaign path:
// rebuild -> GENESIS-GAP request -> (gaps cleared here, the GM's job in play) -> pack -> unpack.
// Covers: tools list, Pack start rules in setup/resume, preflight snapshot timing, pack/unpack.
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, writeFileSync, existsSync, readFileSync, cpSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const HERE = dirname(fileURLToPath(import.meta.url));
const EXE = process.env.LOREBOUND_EXE || join(HERE, '../dist', process.platform === 'win32' ? 'lorebound.exe' : 'lorebound');
const OLD = process.argv[2];
assert.ok(existsSync(EXE), `binary not found: ${EXE} (run npm run build, or set LOREBOUND_EXE)`);

// a throwaway guard home: a test run must never read or write the player's real guard state
const srv = spawn(EXE, ['mcp'], { stdio: ['pipe', 'pipe', 'inherit'],
  env: { ...process.env, LOREBOUND_HOME: process.env.LOREBOUND_HOME || mkdtempSync(join(tmpdir(), 'lb-home-')) } });
const kill = setTimeout(() => { console.error('timeout'); srv.kill(); process.exit(1); }, 120_000);
let buf = '', id = 0;
const waiting = new Map();
srv.stdout.on('data', (d) => {
  buf += d;
  for (let i; (i = buf.indexOf('\n')) >= 0;) {
    const line = buf.slice(0, i); buf = buf.slice(i + 1);
    if (!line.trim()) continue;
    const m = JSON.parse(line);
    if (m.id != null && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); }
  }
});
const rpc = (method, params) => new Promise((res) => { const i = ++id; waiting.set(i, res); srv.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: i, method, params }) + '\n'); });
const call = async (name, args) => {
  const r = await rpc('tools/call', { name, arguments: args });
  if (r.error) throw new Error(JSON.stringify(r.error));
  return { text: r.result.content[0].text, isError: !!r.result.isError };
};
const engine = async (tool, args) => {
  const r = await call('lorebound_engine', { tool, args });
  assert.ok(!r.isError, `${tool} errored: ${r.text}`);
  return JSON.parse(r.text);
};

const root = mkdtempSync(join(tmpdir(), 'lb-exe-'));
try {
  const init = await rpc('initialize', { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'exe-mcp-test', version: '1' } });
  assert.equal(init.result.serverInfo.name, 'lorebound');
  srv.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  const tools = (await rpc('tools/list', {})).result.tools;
  const enumd = tools.find((t) => t.name === 'lorebound_engine').inputSchema.properties.tool.enum;
  assert.ok(enumd.includes('pack') && enumd.includes('unpack'), 'engine tools lack pack/unpack');
  console.log('ok tools:', tools.map((t) => t.name).join(', '));

  await call('lorebound_rules', { part: 'begin' });
  const setup = await call('lorebound_rules', { part: 'setup' });
  assert.ok(/New campaign from a world pack/.test(setup.text) && /FORMER_HERO\.md/.test(setup.text), 'setup rules lack Pack start');
  assert.ok(/Pack start in progress/.test((await call('lorebound_rules', { part: 'resume' })).text), 'resume rules lack the PACK.md line');
  console.log('ok rules: Pack start in setup + resume');

  // a REAL section id containing a dump word ('every') must be served, never refused/struck
  const real = await call('lorebound_topic', { id: 'rpg-engine/references/state-files/checkpoint-and-character#state-md-rewritten-every-commit-the-current-checkpoint' });
  assert.ok(!real.isError && /STATE\.md/.test(real.text), 'real section with "every" in its id was refused');
  console.log('ok guard: real section ids are never treated as dump requests');

  const games = join(root, 'games'), g = join(games, 'ember-coast');
  mkdirSync(join(g, 'TURNS'), { recursive: true });
  writeFileSync(join(g, 'CAMPAIGN.md'), '# CAMPAIGN — Ember Coast\n| content_rating | standard |\n');
  writeFileSync(join(g, 'WORLD.md'), '# WORLD\n| fact | The lighthouse is dark | T0000 |\n');
  writeFileSync(join(g, 'CHARACTER.md'), '# CHARACTER — Tamsin\n');
  writeFileSync(join(g, 'STATE.md'), '| last_turn | T0000 |\n');
  writeFileSync(join(g, 'TURNS', '0000.md'), '# T0000 — Opening\n');
  await engine('preflight', { gameDir: g });
  assert.ok(existsSync(join(g, '.genesis', 'WORLD.md')), 'preflight did not snapshot before T0001');
  writeFileSync(join(g, 'WORLD.md'), '# WORLD\n| fact | The lighthouse burns again | T0001 |\n');
  writeFileSync(join(g, 'TURNS', '0001.md'), '# T0001 — Spark\n');
  await engine('preflight', { gameDir: g });
  const p = await engine('pack', { gameDir: g });
  assert.ok(p.ok && p.path.endsWith('ember-coast.lbworld'));
  const u = await engine('unpack', { gameDir: games, pack: p.path });
  const files = readdirSync(u.gameDir);
  assert.ok(files.includes('PACK.md') && files.includes('FORMER_HERO.md') && !files.includes('CHARACTER.md'));
  assert.ok(readFileSync(join(u.gameDir, 'WORLD.md'), 'utf8').includes('lighthouse is dark'), 'pack leaked play');
  assert.ok(u.gameDir.endsWith('ember-coast-2'), 'unpack must not overwrite an existing folder');
  console.log('ok snapshot timing + pack + unpack');

  if (OLD) {
    assert.ok(existsSync(OLD), `no such campaign: ${OLD}`);
    const o = join(games, 'old-campaign');
    cpSync(OLD, o, { recursive: true, filter: (s) => !s.includes('.genesis') });
    const q = await engine('pack', { gameDir: o });
    assert.ok(q.ok === false && q.gaps > 0 && q.request.includes('old-campaign/.genesis/'));
    const gd = join(o, '.genesis');
    for (const f of readdirSync(gd)) {
      const t = readFileSync(join(gd, f), 'utf8');
      writeFileSync(join(gd, f), t.split('\n').filter((l) => !l.startsWith('<!-- GENESIS-GAP: ')).join('\n'));
    }
    const q2 = await engine('pack', { gameDir: o });
    assert.ok(q2.ok, 'pack still refused after gaps cleared');
    await engine('unpack', { gameDir: games, pack: q2.path });
    console.log(`ok old campaign: ${q.gaps} gaps -> cleared -> pack -> unpack`);
  }

  assert.ok((await call('lorebound_engine', { tool: 'nope', args: {} })).isError, 'unknown tool accepted');
  console.log('exe-mcp OK —', EXE);
} finally {
  clearTimeout(kill);
  srv.kill();
  rmSync(root, { recursive: true, force: true });
}
