// md.mjs — shared .md parsing core for the RPG-Engine Node tools.
// Ports the proven scripts/rpg_validate.py parser and adds a colon-field parser
// (real STATE.md uses `key: value` lines, NOT a table — the Python version missed this).
// Pure stdlib. Read-only. The .md files remain the source of truth.
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

export const TURN = /T(\d{3,4})\b/;                     // [T0007] or bare T0007
export const TURN_G = /T(\d{3,4})\b/g;
export const TURN_BRANCH = /T\d{3,4}\s*@([a-z0-9-]+)/;  // branch tag via the turn token only

// column-header synonyms -> canonical role (mirrors the Python tool)
export const HOLDER = ['owner', 'holder', 'entity', 'who'];
export const FACT = ['content', 'fact', 'claim', 'belief', 'statement'];
export const KLASS = ['class', 'visibility'];
export const FROM = ['source', 'from', 'subject'];
export const TO = ['target', 'to', 'object'];
export const KEY = ['field', 'key'];
export const VALUE = ['value', 'val'];

export function read(path) {
  try { return readFileSync(path, 'utf8'); } catch { return null; }
}

const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
const isSep = (line) => {
  const s = line.trim();
  if (!s.startsWith('|')) return false;
  const cs = s.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
  return cs.length > 0 && cs.every((c) => /^:?-{1,}:?$/.test(c)); // every cell is a dashes rule, not a data cell like `-`
};

// Every markdown table row as an object keyed by lowercased header; raw line under _row.
export function parseTables(text) {
  const rows = [];
  const lines = (text || '').split(/\r?\n/);
  let i = 0;
  while (i < lines.length) {
    if (!lines[i].trim().startsWith('|')) { i++; continue; }
    const block = [];
    while (i < lines.length && lines[i].trim().startsWith('|')) { block.push(lines[i]); i++; }
    let sep = block.findIndex(isSep);
    let header, data;
    if (sep === -1) { header = cells(block[0]); data = block.slice(1); }
    else { header = cells(block[sep >= 1 ? sep - 1 : 0]); data = block.slice(sep + 1); }
    const hdr = header.map((h) => h.toLowerCase());
    for (const l of data) {
      if (isSep(l)) continue;
      const c = cells(l);
      const d = {};
      for (let k = 0; k < c.length; k++) d[k < hdr.length ? hdr[k] : `col${k}`] = c[k];
      d._row = l.trim();
      rows.push(d);
    }
  }
  return rows;
}

// --- looks (world-looks): id-keyed GAZETTEER/FACTIONS entries + NPC cards, for the validator ---
export const isId = (s) => /^[a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*$/.test(s);
const bare = (s) => String(s || '').replace(/^[`*]+|[`*]+$/g, '');

// Every id-keyed entry in file order, from BOTH shapes: table rows with an `id` column and
// `- prefix:slug — text | key: value | ...` bullets. -> [{ id, fields }]
export function entries(text) {
  const out = [];
  let block = [];
  const flush = () => {
    for (const d of parseTables(block.join('\n'))) { const id = bare(d.id); if (isId(id)) out.push({ id, fields: d }); }
    block = [];
  };
  for (const raw of (text || '').split(/\r?\n/)) {
    const s = raw.trim();
    if (s.startsWith('|')) { block.push(raw); continue; }
    if (block.length) flush();
    if (!(s.startsWith('- ') || s.startsWith('* '))) continue;
    const rest = s.slice(2).trim();
    const tok = rest.split(/[ \t\r\n]+/)[0] || '';
    const id = bare(tok);
    if (!isId(id)) continue;
    const fields = Object.create(null);
    for (const seg of rest.slice(tok.length).split('|').slice(1)) {
      const p = seg.indexOf(':');
      if (p < 1) continue;
      const k = seg.slice(0, p).trim();
      if (k && k.length <= 24 && /^[A-Za-z0-9_ -]+$/.test(k) && !(k.toLowerCase() in fields)) fields[k.toLowerCase()] = seg.slice(p + 1).trim();
    }
    out.push({ id, fields });
  }
  if (block.length) flush();
  return out;
}

// Ids of `## npc:<id>` cards with no `look` (a `look: ...` line or a field|value table row).
export function cardIdsWithoutLook(text) {
  const out = [];
  let head = null, body = [];
  const close = () => {
    if (head === null) return;
    const id = head.split(/[ \t\r\n]+/).filter(Boolean)[0] || '';
    if (!id.startsWith('npc:') || !isId(id)) return;
    const b = body.join('\n');
    const has = colonFields(b).some(([k, v]) => k === 'look' && v)
      || parseTables(b).some((d) => (pick(d, KEY) || '').toLowerCase() === 'look' && pick(d, VALUE));
    if (!has) out.push(id);
  };
  for (const raw of (text || '').split(/\r?\n/)) {
    if (raw.startsWith('## ')) { close(); head = raw.slice(3).trim(); body = []; } else if (head !== null) body.push(raw);
  }
  close();
  return out;
}

// NPC card files, relative: NPCS.md, NPCS_*.md, NPCS/*.md (sorted within each group).
export function npcFiles(gameDir) {
  const names = (dir) => {
    try { return readdirSync(dir, { withFileTypes: true }).filter((e) => e.isFile()).map((e) => e.name).sort(); } catch { return []; }
  };
  const top = names(gameDir);
  return [
    ...top.filter((n) => n === 'NPCS.md'),
    ...top.filter((n) => n.startsWith('NPCS_') && n.endsWith('.md')),
    ...names(join(gameDir, 'NPCS')).filter((n) => n.endsWith('.md')).map((n) => `NPCS/${n}`),
  ];
}

export function pick(d, names) {
  for (const n of names) if (d[n]) return d[n];
  return null;
}

// Colon-style `key: value` lines outside of tables/code fences (STATE.md, SYNC.md, CHARACTER headers).
export function colonFields(text) {
  const out = [];
  let fenced = false;
  for (const raw of (text || '').split(/\r?\n/)) {
    const line = raw.trim();
    if (line.startsWith('```')) { fenced = !fenced; continue; }
    if (fenced || line.startsWith('|') || line.startsWith('#') || line.startsWith('-') || line.startsWith('>')) continue;
    const m = line.match(/^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.+?)\s*$/);
    if (m) out.push([m[1].toLowerCase(), m[2]]);
  }
  return out;
}

// STATE fields from BOTH shapes: colon lines (real saves) and a field/value table (template).
export function stateFields(gameDir, file = 'STATE.md') {
  const text = read(join(gameDir, file)) || '';
  const out = colonFields(text);
  for (const d of parseTables(text)) {
    const k = pick(d, KEY), v = pick(d, VALUE);
    if (k && v != null) out.push([k.toLowerCase(), v]);
  }
  return out;
}

export function stateMap(gameDir) {
  const m = new Map();
  for (const [k, v] of stateFields(gameDir)) if (!m.has(k)) m.set(k, v); // first wins (top of file)
  return m;
}

// All turn files under TURNS/ (incl. book-*/), structurally. num=-1 for misfiled/misnamed turn-like files.
export function listTurnFiles(gameDir) {
  const base = join(gameDir, 'TURNS');
  const out = [];
  const walk = (dir, inBook) => {
    let ents;
    try { ents = readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of ents) {
      const p = join(dir, e.name);
      if (e.isDirectory()) { walk(p, inBook || /book-/i.test(e.name)); continue; }
      const canon = e.name.match(/^T?(\d{4})\.md$/i);        // T0001.md (real saves) or 0001.md (template)
      if (canon) out.push({ num: parseInt(canon[1], 10), path: p, inBook });
      else if (/\.md$/i.test(e.name) && /\d{3,4}/.test(e.name) && !/_SUMMARY/i.test(e.name)) {
        const m = e.name.match(/(\d{3,4})/);
        out.push({ num: m ? parseInt(m[1], 10) : -1, path: p, inBook, misnamed: true });
      }
    }
  };
  walk(base, false);
  return out;
}

export function highestTurn(gameDir) {
  return listTurnFiles(gameDir).reduce((hi, t) => (t.num > hi ? t.num : hi), 0);
}

export function turnNums(text) {
  const nums = [];
  for (const m of (text || '').matchAll(TURN_G)) nums.push(parseInt(m[1], 10));
  return nums;
}

export function newestTag(text) {
  const n = turnNums(text);
  return n.length ? Math.max(...n) : null;
}

export function asInt(s) {
  const m = String(s ?? '').match(/\d+/);
  return m ? parseInt(m[0], 10) : null;
}

export function isDir(p) {
  try { return statSync(p).isDirectory(); } catch { return false; }
}
