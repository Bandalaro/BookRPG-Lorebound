// World packs — mirror of python/rpgtui/pack/worldpack.py and rust/src/pack/worldpack.rs
// (spec: docs/features/world-packs.md). Any implementation opens any other's pack; the plaintext
// JSON is byte-identical across all three. Cipher = securepack wire format (RPS2|nonce16|ct|tag32,
// HMAC-SHA256 counter mode, encrypt-then-MAC) with the shared world-pack key.
import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';

export const GENESIS = '.genesis';
const FORMAT = 'lorebound-world-pack', VERSION = 1;
const DROP = new Set(['JOURNAL.md', 'DICE.md', 'AUDIT.md', 'RETCON.md', 'SCENES.md', 'LEGACY.md',
  'REFEREE.md', 'RIPPLE.md', 'SKILLLOG.md', 'LOOK.md']);   // play logs + the run id, not world
const PLAY_LOGS = new Set([...DROP, 'STATE.md', 'THREADS.md', 'CHRONICLE.md', 'INDEX.md', 'START-HERE.md']);
const MEMORY = new Set(['KNOWLEDGE.md', 'RELATIONSHIPS.md', 'CHARACTER.md']);
export const GAP = '<!-- GENESIS-GAP: ';
const KEEP = new Set(['CAMPAIGN.md', 'CHARACTER.md']);   // rebuild keeps these even without T0000 stamps
// Unstamped lines can hide play-era facts, so every rebuild needs one GM review; pack waits on it.
const REVIEW = GAP + 'REVIEW: check every world file here for lines describing events from play and delete them; then delete this line -->';
// ponytail: embedded key keeps casual readers out of packs, not a vault (same ceiling as securepack).
const WS_A = [13, 160, 49, 50, 92, 238, 234, 151, 11, 191, 189, 180, 139, 168, 69, 13, 177, 183, 175, 20, 180, 46, 216, 119, 212, 111, 12, 53, 218, 114, 79, 104];
const WS_B = [197, 144, 139, 131, 63, 69, 226, 136, 117, 100, 108, 104, 241, 14, 74, 17, 55, 103, 53, 206, 106, 35, 186, 218, 121, 14, 168, 8, 200, 161, 157, 175];
const MAGIC = Buffer.from('RPS2');

const PACK_NOTE = `# PACK — world loaded from a pack

| field | value |
|---|---|
| status | unclaimed |
| pack_name | {name} |

This campaign folder was unwrapped from a world pack. It holds another player's world as it was at the
end of setup, with no turns played. Start a NEW hero here (rpg-engine SKILL.md, "Pack start"):
run P3-P5 for the new hero, skip P2 and P5b, then the P6 re-init. \`FORMER_HERO.md\` is the original
player's hero: make them an ordinary NPC of this world. Set \`status\` to \`claimed\` when P6 finishes.
The app cleared STATE.md's hero rows (character_id, hero_age, resources, equipped, dp, conditions,
last_event): the former hero's coin, gear and items stay in FORMER_HERO.md, with that NPC. In P5 give the
NEW hero their own starting kit and resources from their own history and role, never the former hero's.
`;
// the former hero's rows in the pack's STATE.md: cleared on unpack so the new hero never inherits their kit
const HERO_ROWS = { character_id: 'unclaimed', hero_age: 'unclaimed', resources: 'none',
  equipped: 'main-hand=; off-hand=; body=; armor=; head=; accessory=', dp: '0', conditions: 'none',
  last_event: '"World loaded from a pack; the new hero has not arrived yet."' };
// python tools._key / patch_row (existing-row case only: unpack patches only rows the pack has)
const rowKey = (ln) => (ln.trimStart().startsWith('|') ? ln.trim().replace(/^\|+|\|+$/g, '').split('|')[0].trim()
  : ln.includes(':') ? ln.split(':', 1)[0].trim() : null);
function patchRow(text, field, value) {
  let hit = false;
  return text.split('\n').flatMap((ln) => {
    if (rowKey(ln) !== field) return [ln];
    if (hit) return [];
    hit = true;
    return [ln.trimStart().startsWith('|') ? `| ${field} | ${value} |` : `${field}: ${value}`];
  }).join('\n');
}

export const GAP_REQUEST = `OOC — world pack preparation (not a turn; do not narrate, do not change any live file).
The folder \`{slug}/.genesis/\` is this campaign's world rebuilt as it stood at the START of the game, for
sharing as a world pack. {n} lines are marked \`<!-- GENESIS-GAP: … -->\`: each holds a fact as it reads
NOW, after play changed it. For every marker, edit that \`.genesis/\` file: replace the marker line with the
fact as it stood at the start of the game (turn T0000), keeping the same format and stamping it [T0000];
use nothing that happened in play. If the fact did not exist at the start, delete the line. The REVIEW
marker at the top of CAMPAIGN.md is different: unstamped lines can also describe events from play, so
read every world file in \`.genesis/\`, delete any line about something that happened in play, then delete
the REVIEW marker. Only edit
files inside \`{slug}/.genesis/\`. Reply with one line: how many gaps you filled and deleted.`;

const hmac = (key, msg) => createHmac('sha256', key).update(msg).digest();
export const packKey = () => hmac(Buffer.from(WS_A.map((a, i) => a ^ WS_B[i])), 'world-pack');

function keystream(kEnc, nonce, n) {
  const out = [];
  for (let c = 0, len = 0; len < n; c++) {
    const ctr = Buffer.alloc(4); ctr.writeUInt32BE(c);
    const blk = hmac(kEnc, Buffer.concat([nonce, ctr])); out.push(blk); len += blk.length;
  }
  return Buffer.concat(out).subarray(0, n);
}
const xor = (a, b) => { const o = Buffer.alloc(a.length); for (let i = 0; i < a.length; i++) o[i] = a[i] ^ b[i]; return o; };
export function seal(data, key) {
  const nonce = randomBytes(16), ct = xor(data, keystream(hmac(key, 'enc'), nonce, data.length));
  return Buffer.concat([MAGIC, nonce, ct, hmac(hmac(key, 'mac'), Buffer.concat([nonce, ct]))]);
}
function openBlob(blob, key) {
  if (blob.length < 52 || !blob.subarray(0, 4).equals(MAGIC)) throw new Error('bad blob');
  const nonce = blob.subarray(4, 20), ct = blob.subarray(20, -32), tag = blob.subarray(-32);
  if (!timingSafeEqual(tag, hmac(hmac(key, 'mac'), Buffer.concat([nonce, ct])))) throw new Error('bad tag');
  return xor(ct, keystream(hmac(key, 'enc'), nonce, ct.length));
}

/** 'TURNS/0001.md' | 'TURNS/book-02/0051.md' -> number, else null. */
export function turnNo(rel) {
  const m = /^TURNS\/(?:book-[0-9]+\/)?T?([0-9]+)\.md$/.exec(rel.replace(/\\/g, '/'));   // older saves: T0001.md
  return m ? Number(m[1]) : null;
}
const STAMP = /(?<![A-Za-z0-9])T([0-9]{4})(?![0-9])/g;
const stamps = (line) => [...line.matchAll(STAMP)].map((m) => Number(m[1]));
const byBytes = (a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b));
const topMd = (dir) => readdirSync(dir).filter((n) => n.endsWith('.md') && statSync(join(dir, n)).isFile()).sort(byBytes);
const readText = (p) => new TextDecoder('utf-8', { ignoreBOM: true }).decode(readFileSync(p)); // keep BOM; bad bytes -> U+FFFD

export function snapshot(game) {
  const dst = join(game, GENESIS);
  if (existsSync(dst) || !existsSync(join(game, 'CAMPAIGN.md'))) return false;
  const tmp = join(game, GENESIS + '.tmp');
  rmSync(tmp, { recursive: true, force: true }); mkdirSync(tmp);
  for (const n of topMd(game)) cpSync(join(game, n), join(tmp, n), { preserveTimestamps: true });
  renameSync(tmp, dst);
  return true;
}

/** npx path (host agent writes files, no hook): preflight calls this — snapshot once, before any turn >= 1. */
export function snapshotIfFresh(game) {
  // STATE.md is written at P6 (end of setup): a preflight earlier in setup must not freeze a half-built world
  if (existsSync(join(game, GENESIS)) || !existsSync(join(game, 'STATE.md'))) return false;
  const t = join(game, 'TURNS');
  const played = existsSync(t) && readdirSync(t, { recursive: true }).some((r) => (turnNo('TURNS/' + String(r)) ?? 0) >= 1);
  return played ? false : snapshot(game);
}

export function rebuild(game) {
  if (existsSync(join(game, GENESIS))) return gaps(game).length;
  const tmp = join(game, GENESIS + '.tmp');
  rmSync(tmp, { recursive: true, force: true }); mkdirSync(tmp);
  let n = 0;
  for (const name of topMd(game)) {
    if (PLAY_LOGS.has(name)) continue;
    const text = readText(join(game, name));
    // world files are written at setup, so they carry T0000 stamps; ops logs/recaps never do
    if (!KEEP.has(name) && !stamps(text).includes(0)) continue;
    const memory = MEMORY.has(name) || ['LOG', 'RECORD', 'REQUEST'].some((k) => name.includes(k));
    const out = [];
    if (name === 'CAMPAIGN.md') { out.push(REVIEW); n++; }
    for (const line of text.split('\n')) {
      if (stamps(line).some((t) => t > 0)) {
        if (memory) continue;
        const cr = line.endsWith('\r') ? '\r' : '', body = cr ? line.slice(0, -1) : line;
        out.push(GAP + body.replaceAll('-->', '- ->') + ' -->' + cr); n++;
      } else out.push(line);
    }
    writeFileSync(join(tmp, name), out.join('\n'));
  }
  renameSync(tmp, join(game, GENESIS));
  return n;
}

export function gaps(game) {
  const g = join(game, GENESIS);
  if (!existsSync(g)) return [];
  const out = [];
  for (const n of topMd(g)) readText(join(g, n)).split('\n').forEach((l, i) => { if (l.startsWith(GAP)) out.push([n, i + 1]); });
  return out;
}

function nameOf(files, fallback) {
  for (const line of (files['CAMPAIGN.md'] || '').split(/\r?\n/)) {
    if (line.startsWith('# ')) {
      let t = line.slice(2).trim();
      if (t.startsWith('CAMPAIGN')) t = t.slice(8);
      t = t.replace(/^[ \t—–:-]+/, '').trim();
      return t || fallback;
    }
  }
  return fallback;
}

// ghost-hero.md: GHOST_STORY.md from the LIVE save (no ghost module here: written by hand like python ghost.story_doc;
// no game.db / clock in the skill, so goal / legend are "-", days "?", quests from the QUESTS.md copy).
const txt = (v, n = 300) => (typeof v === 'string' ? v.split(/\s+/).filter(Boolean).join(' ').replaceAll('|', '/') : '').slice(0, n).trim();
const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
const readIf = (p) => (existsSync(p) ? readText(p).replace(/\r\n?/g, '\n') : '');
function cardGet(card, key) {
  for (const line of card.split('\n')) {
    const t = line.trim();
    if (t.startsWith('|')) { const c = cells(t); if (c.length >= 2 && c[0].toLowerCase() === key) return c[1]; }
    else if (t.includes(':') && t.split(':', 1)[0].trim().toLowerCase() === key) return t.slice(t.indexOf(':') + 1).trim();
  }
  return '';
}
export function storyDoc(game) {
  const first = readIf(join(game, 'CHARACTER.md')).split('\n')[0];
  const hero = (first.includes('—') && txt(first.split('—').slice(1).join('—'))) || txt(cardGet(readIf(join(game, 'STATE.md')), 'character_id')) || 'the hero';
  let out = `# Ghost story — ${hero} (built by code from a finished or exported run; ghost-hero.md)\n\n| field | value |\n|---|---|\n` +
    `| hero | ${hero} |\n| goal | - |\n| legend | - |\n| days | ? |\n`;
  out += '\n## Chronicle\n' + readIf(join(game, 'CHRONICLE.md')).trim().slice(-6000) + '\n';
  out += '\n## Quests\n';
  let head = null;
  for (const line of readIf(join(game, 'QUESTS.md')).split('\n')) {
    if (!line.trim().startsWith('|')) { head = null; continue; }
    const c = cells(line);
    if (!head) { head = c.map((k) => k.toLowerCase()); continue; }
    if (c.every((x) => /^:?-+:?$/.test(x))) continue;
    const q = Object.fromEntries(head.map((k, i) => [k, c[i] ?? '']));
    if (q.state === 'done' || q.state === 'failed') out += `- ${q.state}: ${q.title} (${q.giver || '-'}, ${q.place || '-'})\n`;
  }
  const t = join(game, 'TURNS'), moves = [];
  for (const n of (existsSync(t) ? readdirSync(t).filter((x) => statSync(join(t, x)).isFile()).sort() : [])) {
    const m = /^[Tt]?([0-9]+)\.md$/.exec(n);
    const said = m ? cardGet(readIf(join(t, n)), 'player_input').replace(/^"+|"+$/g, '') : '';
    if (said) moves.push(`- T${String(Number(m[1])).padStart(4, '0')}: ${txt(said)}\n`);
  }
  return out + '\n## Moves\n' + moves.slice(-40).join('');
}

/** Plaintext pack JSON (sorted keys, compact) — byte-identical to Python/Rust (+ GHOST_STORY.md). */
export function build(game) {
  const g = join(game, GENESIS);
  if (!existsSync(g)) throw new Error("no world snapshot: this campaign started before world packs existed, or setup hasn't finished yet");
  const left = gaps(game).length;
  if (left) throw new Error(`${left} world facts still need their start-of-game version (GENESIS-GAP)`);
  const files = {};
  for (const n of topMd(g)) if (!DROP.has(n)) files[n === 'CHARACTER.md' ? 'FORMER_HERO.md' : n] = readText(join(g, n));
  try { files['GHOST_STORY.md'] = storyDoc(game); } catch { /* no story: the pack still carries its world */ }
  // world-lineage.md: the ledger + summaries from the LIVE save (callers append this run's chapter first)
  for (const d of ['LINEAGE.md', 'SUMMARIES.md']) {
    const p = join(game, d);
    const t = existsSync(p) ? readText(p) : '';
    if (t) files[d] = t;
  }
  const sorted = Object.fromEntries(Object.keys(files).sort(byBytes).map((k) => [k, files[k]]));
  const doc = { files: sorted, format: FORMAT, name: nameOf(files, basename(game)), version: VERSION };
  return Buffer.from(JSON.stringify(doc), 'utf8');
}

export function pack(game) {
  const out = join(dirname(game), 'packs', basename(game) + '.lbworld');
  const raw = build(game);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, seal(raw, packKey()));
  return out;
}

export function read(path) {
  let doc;
  try { doc = JSON.parse(openBlob(readFileSync(path), packKey()).toString('utf8')); }
  catch { throw new Error(`not a valid world pack: ${basename(path)}`); }
  if (!doc || typeof doc !== 'object' || doc.format !== FORMAT || !doc.files || typeof doc.files !== 'object' || Array.isArray(doc.files)) throw new Error('not a world pack');
  if (doc.version !== VERSION) throw new Error(`world pack version ${doc.version} needs a newer app`);
  for (const [k, v] of Object.entries(doc.files)) {
    if (!/^[A-Za-z0-9_][A-Za-z0-9_.-]*\.md$/.test(k) || typeof v !== 'string') throw new Error(`bad file in pack: ${JSON.stringify(k)}`);
  }
  return doc;
}

export function slug(name) {
  const s = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  return [...s].slice(0, 48).join('') || 'world';
}

export function unpack(path, gamesDir) {
  const doc = read(path);
  const base = slug(String(doc.name ?? ''));
  let dst = join(gamesDir, base);
  for (let i = 2; existsSync(dst); i++) dst = join(gamesDir, `${base}-${i}`);
  mkdirSync(dst, { recursive: true });
  for (let [k, v] of Object.entries(doc.files)) {
    if (k === 'STATE.md') {   // the former hero's rows only (rows the pack has); the GM fills them in P6
      for (const [f, x] of Object.entries(HERO_ROWS)) if (new RegExp(`^\\|\\s*${f}\\s*\\|`, 'm').test(v)) v = patchRow(v, f, x);
    }
    writeFileSync(join(dst, k), v);
  }
  writeFileSync(join(dst, 'PACK.md'), PACK_NOTE.replace('{name}', doc.name || base));
  mkdirSync(join(dst, 'TURNS'), { recursive: true });
  return dst;
}

export const listPacks = (gamesDir) => {
  const d = join(gamesDir, 'packs');
  return existsSync(d) ? readdirSync(d).filter((n) => n.endsWith('.lbworld')).sort(byBytes).map((n) => join(d, n)) : [];
};
