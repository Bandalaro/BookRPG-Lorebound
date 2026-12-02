// lorebound <command>
//   mcp                 run the MCP server (what Claude Code / Codex launch)
//   install [--claude] [--codex] [--opencode] [--antigravity]  machine-bind the skill, add stub skills, register the MCP server
//   uninstall [same flags]  remove stubs + registrations (keeps guard state)
//                       no flag = Claude Code + Codex; a flag limits the command to those hosts
//   status              install + lock status
//   unlock <code>       apply an owner-issued unlock code
//   trust <token>       apply an owner-issued trust token (no locks until it expires)
//   support             write lorebound-support.json to send to the owner
import { readFileSync, writeFileSync, mkdirSync, copyFileSync, existsSync, rmSync, renameSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { homedir } from 'node:os';
import { randomBytes } from 'node:crypto';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { open, rewrap, shipKey, machineKey } from './securepack.mjs';
import * as G from './guard.mjs';
import { serveStdio } from './mcp.mjs';
import { STUB_SKILL } from './stub.mjs';

const BLOB = join(G.HOME, 'skill.blob');
const isSea = () => { try { return require('node:sea').isSea(); } catch { return false; } };

function shippedBlob() {
  if (isSea()) return Buffer.from(require('node:sea').getAsset('skill.blob'));
  return readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'skill.blob'));
}

export function loadPack() {
  const blob = G.installed() ? open(readFileSync(BLOB), machineKey(readFileSync(join(G.HOME, '.install_salt')))) : open(shippedBlob(), shipKey());
  return JSON.parse(blob.toString('utf8'));
}

// How Claude Code / Codex should launch us.
function launcher() {
  if (isSea()) return { command: join(G.HOME, process.platform === 'win32' ? 'lorebound.exe' : 'lorebound'), args: ['mcp'] };
  return { command: process.execPath, args: [fileURLToPath(import.meta.url), 'mcp'] }; // dev
}

// One quoted command string (claude is a .cmd shim on Windows, which needs a shell).
const claude = (cmdline) => execSync(`claude ${cmdline}`, { stdio: 'ignore' });

// CLAUDE_CONFIG_DIR moves Claude Code's whole config dir (skills included) off ~/.claude
const CLAUDE_DIRS = [join(process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude'), 'skills/lorebound')];
const CODEX_DIRS = [join(homedir(), '.codex/skills/lorebound'), join(homedir(), '.agents/skills/lorebound')];
// Hosts wired by merging one key into their JSON config (never clobbering the rest of the file).
const JSON_HOSTS = {
  opencode: {
    name: 'OpenCode', dirs: [join(homedir(), '.config/opencode/skills/lorebound')],
    cfg: () => [join(homedir(), '.config/opencode/opencode.jsonc')].find(existsSync) || join(homedir(), '.config/opencode/opencode.json'),
    keys: ['mcp', 'servers'], entry: (command, args) => ({ type: 'local', command: [command, ...args] }),
  },
  antigravity: {
    name: 'Antigravity CLI', dirs: [join(homedir(), '.gemini/skills/lorebound')],
    cfg: () => join(homedir(), '.gemini/config/mcp_config.json'),
    keys: ['mcpServers'], entry: (command, args) => ({ command, args }),
  },
};
const skillDirs = (t) => [...(t.claude ? CLAUDE_DIRS : []), ...(t.codex ? CODEX_DIRS : []),
  ...Object.keys(JSON_HOSTS).flatMap((k) => (t[k] ? JSON_HOSTS[k].dirs : []))];

// Add (on) or remove our "lorebound" entry under h.keys. A file that isn't plain JSON (comments, JSONC) is never
// edited: we write lorebound-mcp.json next to it and say so. The old file is kept as <file>.lorebound.bak.
function wireJson(h, on) {
  const file = h.cfg();
  const { command, args } = launcher();
  let cfg = {};
  if (existsSync(file)) try { cfg = JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); } catch {
    if (!on) return `${h.name}: ${file} is not plain JSON - remove its "lorebound" entry by hand`;
    const snip = join(dirname(file), 'lorebound-mcp.json');
    writeFileSync(snip, JSON.stringify(h.keys.reduceRight((v, k) => ({ [k]: v }), { lorebound: h.entry(command, args) }), null, 2) + '\n');
    return `${h.name}: ${file} has comments, so it was not edited - merge ${snip} into it by hand`;
  }
  const parent = h.keys.reduce((o, k) => (on ? (o[k] ??= {}) : o?.[k]), cfg);
  if (on) parent.lorebound = h.entry(command, args);
  else if (parent?.lorebound) delete parent.lorebound;
  else return null;
  mkdirSync(dirname(file), { recursive: true });
  if (existsSync(file)) copyFileSync(file, `${file}.lorebound.bak`);
  writeFileSync(file, JSON.stringify(cfg, null, 2) + '\n');
  return `${h.name}: MCP server ${on ? 'registered in' : 'removed from'} ${file}`;
}
const CODEX_CFG = join(homedir(), '.codex/config.toml');
const CODEX_BEGIN = '# >>> lorebound >>>', CODEX_END = '# <<< lorebound <<<';

function install(t) {
  mkdirSync(G.HOME, { recursive: true });
  // Re-seal the rules on EVERY install so an upgrade ships its new rules (e.g. world-pack "Pack start");
  // keep the existing machine salt + guard state when already installed.
  const fresh = !G.installed();
  const salt = fresh ? randomBytes(16) : readFileSync(join(G.HOME, '.install_salt'));
  writeFileSync(BLOB, rewrap(shippedBlob(), shipKey(), machineKey(salt)));
  if (fresh) {
    writeFileSync(join(G.HOME, '.install_salt'), salt);
    G.save(G.fresh());
  }
  if (isSea()) {
    const dst = launcher().command;
    // A running MCP server (Claude Code / Codex open) locks dst; Windows still lets us rename it aside.
    if (process.execPath !== dst) try { copyFileSync(process.execPath, dst); } catch {
      try { rmSync(`${dst}.old`, { force: true }); } catch {}
      renameSync(dst, `${dst}.old`); copyFileSync(process.execPath, dst);
    }
  }
  for (const d of skillDirs(t)) { mkdirSync(d, { recursive: true }); writeFileSync(join(d, 'SKILL.md'), STUB_SKILL); }

  const { command, args } = launcher();
  const out = [];
  if (t.claude) try {
    try { claude('mcp remove -s user lorebound'); } catch {}
    claude(`mcp add -s user lorebound -- "${command}" ${args.map((a) => `"${a}"`).join(' ')}`);
    out.push('Claude Code: MCP server registered');
  } catch { out.push(`Claude Code: not found — run: claude mcp add -s user lorebound -- "${command}" ${args.join(' ')}`); }
  if (t.codex) {
    mkdirSync(dirname(CODEX_CFG), { recursive: true });
    const cfg = existsSync(CODEX_CFG) ? stripBlock(readFileSync(CODEX_CFG, 'utf8')) : '';
    const block = `${CODEX_BEGIN}\n[mcp_servers.lorebound]\ncommand = ${JSON.stringify(command)}\nargs = ${JSON.stringify(args)}\n${CODEX_END}\n`;
    writeFileSync(CODEX_CFG, cfg + (cfg && !cfg.endsWith('\n') ? '\n' : '') + block);
    out.push('Codex: MCP server registered in ~/.codex/config.toml');
  }
  for (const k of Object.keys(JSON_HOSTS)) if (t[k]) out.push(wireJson(JSON_HOSTS[k], true));
  const who = [t.claude && 'Claude Code', t.codex && 'Codex', ...Object.keys(JSON_HOSTS).map((k) => t[k] && JSON_HOSTS[k].name)]
    .filter(Boolean).join(' or ');
  console.log(['BookRPG installed.',...out, `Start ${who} and say: "let's play an RPG".`].join('\n'));
}

const stripBlock = (cfg) => cfg.replace(new RegExp(`${CODEX_BEGIN}[\\s\\S]*?${CODEX_END}\\n?`), '');

function uninstall(t) {
  for (const d of skillDirs(t)) rmSync(d, { recursive: true, force: true });
  if (t.codex && existsSync(CODEX_CFG)) writeFileSync(CODEX_CFG, stripBlock(readFileSync(CODEX_CFG, 'utf8')));
  if (t.claude) try { claude('mcp remove -s user lorebound'); } catch {}
  const notes = Object.keys(JSON_HOSTS).filter((k) => t[k]).map((k) => wireJson(JSON_HOSTS[k], false)).filter(Boolean);
  console.log(['BookRPG skill + MCP registrations removed.',...notes].join('\n'));
}

const [cmd, arg] = process.argv.slice(2);
// --claude / --codex / --opencode / --antigravity limit install/uninstall to those hosts; none = Claude Code + Codex.
const flags = process.argv.slice(3);
const picked = Object.fromEntries(['claude', 'codex', ...Object.keys(JSON_HOSTS)].map((k) => [k, flags.includes(`--${k}`)]));
const targets = Object.values(picked).some(Boolean) ? picked : { claude: true, codex: true };
switch (cmd) {
  case 'mcp': serveStdio(loadPack()); break;
  case 'install': install(targets); break;
  case 'uninstall': uninstall(targets); break;
  case 'status': {
    const s = G.load();
    const trust = G.trusted(s) ? `  trusted until ${new Date(s.trust.until).toISOString().slice(0, 10)}` : '';
    console.log([
      `installed: ${G.installed()}  home: ${G.HOME}  machine: ${G.fingerprint()}`,
      `strikes (24h): ${s.strikes.length}/${G.MAX_STRIKES}${trust}`,
      s.locked ? G.lockedText(s) : 'not locked',
    ].join('\n'));
    break;
  }
  case 'unlock': { const r = G.unlock(G.load(), arg || ''); console.log(r.msg); process.exitCode = r.ok ? 0 : 1; break; }
  case 'trust': { const r = G.applyTrust(G.load(), arg || ''); console.log(r.msg); process.exitCode = r.ok ? 0 : 1; break; }
  case 'support': {
    const out = join(process.cwd(), 'lorebound-support.json');
    writeFileSync(out, G.supportBundle(G.load()));
    console.log(`Wrote ${out}\nSend this file to ${G.SUPPORT_CONTACT}. It holds your lock status and the guard log, no story text.`);
    break;
  }
  default: console.log('usage: lorebound <install|uninstall [--claude] [--codex] [--opencode] [--antigravity]|status|support|unlock <code>|trust <token>|mcp>');
}
