// graph.mjs — who-knows-what + relationship edges, the default-deny firewall query,
// AND the deterministic edge derivation (knows/social/mentions) the ports ride on.
// Node origin of the structure; kept in lockstep with python/rpgtui/memory/graph.py and the Rust
// port so all three agree byte-for-byte: SHA-256 content-addressed fact ids, id-token
// mention extraction, and alias/name resolution are identical across implementations.
// READ-ONLY. The deterministic half of the omniscience gate ("does this holder own a
// committed row?"); semantic/paraphrase leak detection stays the Verifier's job.
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import * as md from './md.mjs';

const KNOWN_CLASS = new Set(['player-visible', 'character-known', 'actor-known', 'gm-secret']);

// Entity id grammar. Prefix is whitelisted so prose times ("06:12", "14:00") never match.
// Mirrors graph.py _KINDS exactly. loc/room/area/zone are the position vocabulary.
const KINDS = [
  'npc', 'tower', 'thread', 'faction', 'place', 'clan', 'org', 'item', 'rune',
  'party', 'team', 'guild', 'event', 'god', 'title', 'region', 'location',
  'loc', 'room', 'area', 'zone',
];
// longest-first alternation so 'location' isn't shadowed by 'loc'
const PREFIX_ALT = [...KINDS].sort((a, b) => b.length - a.length).join('|');
const ENTITY_RE = new RegExp(`@[a-z][a-z0-9-]+|(?:${PREFIX_ALT}):[a-z0-9][a-z0-9-]*`, 'g');
const TURN_NUM = /T?(\d{3,4})/;

const PC = new Set(['protagonist', 'player']);
const PLACE_PREFIXES = new Set(['loc', 'room', 'area', 'zone', 'place', 'location', 'region']);

// Small English/role stoplist so a display-name alias can't be a common prose word.
const NAME_STOP = new Set(['the', 'and', 'for', 'you', 'his', 'her', 'him', 'she', 'was', 'are',
  'day', 'one', 'two', 'red', 'ash', 'ors', 'sae']); // last 3: too-short/ambiguous names

export function nodeKind(id) {
  if (id.startsWith('@')) return PC.has(id.slice(1)) ? 'actor' : 'place';
  const pre = id.includes(':') ? id.split(':', 1)[0] : '';
  if (pre === 'npc') return 'actor';
  if (pre === 'fact') return 'fact';
  if (pre === 'turn') return 'turn';
  if (PLACE_PREFIXES.has(pre)) return 'place';
  if (KINDS.includes(pre)) return pre;
  return 'other';
}

// B3: normalize a fact/claim for lexical matching — lowercase, strip leading articles, collapse
// whitespace. Widens the substring firewall over trivial surface variants and is the basis of the
// content-addressed fact id. Final semantic/paraphrase leak detection stays the Verifier's job.
export function normalizeQuery(fact) {
  return String(fact ?? '')
    .toLowerCase()
    .replace(/\b(the|a|an)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}
export const normalizeFact = normalizeQuery;

// Content-addressed fact node id. Identical facts owned by different actors share the node
// (a star around one fact), stable across rebuilds. SHA-256 so Node/Python/Rust agree.
export function factId(content) {
  const h = createHash('sha256').update(normalizeFact(content), 'utf8').digest('hex').slice(0, 12);
  return `fact:${h}`;
}

// Deterministic alias map from the committed save, for mention canonicalization:
//  - every npc id (so @slug -> npc:slug and name-token -> npc:slug)
//  - display names from NPCS.md `identity` field (full name + unambiguous first name)
//  - the PC's name from CHARACTER.md -> @protagonist
// Ambiguous first names (shared by 2+ cast) collapse to full-name-only.
export function loadAliases(gameDir) {
  const npcIds = new Set();
  const full = Object.create(null);      // full name -> id (always safe)
  const firstCounts = Object.create(null);
  const firstMap = Object.create(null);

  const text = md.read(join(gameDir, 'NPCS.md')) || '';
  for (const sec of text.split(/^##\s+/m).slice(1)) {
    const nid = (sec.split(/\r?\n/, 1)[0] || '').trim().split(/\s+/)[0]; // 'npc:nella-saye' (strip [T...])
    if (!nid.startsWith('npc:')) continue;
    npcIds.add(nid);
    for (const d of md.parseTables('## ' + sec)) {
      if ((d.field || '').toLowerCase() === 'identity') {
        const name = String(d.value || '').split(';')[0].trim().toLowerCase();
        if (name && !NAME_STOP.has(name)) {
          full[name] = nid;
          const tok = name.split(/\s+/)[0];
          if (tok.length >= 3 && !NAME_STOP.has(tok)) {
            firstCounts[tok] = (firstCounts[tok] || 0) + 1;
            firstMap[tok] = nid;
          }
        }
        break;
      }
    }
  }

  const names = { ...full };
  for (const [tok, cnt] of Object.entries(firstCounts)) {
    if (cnt === 1 && !(tok in full)) names[tok] = firstMap[tok]; // unambiguous, not already a full-name key
  }

  let pname = null;
  for (const d of md.parseTables(md.read(join(gameDir, 'CHARACTER.md')) || '')) {
    if ((d.field || '').toLowerCase() === 'name') { pname = String(d.value || '').trim().toLowerCase(); break; }
  }
  if (pname) {
    names[pname] = '@protagonist';
    const first = pname.split(/\s+/)[0];
    if (first.length >= 3 && !NAME_STOP.has(first)) names[first] = '@protagonist';
  }

  let nameRe = null;
  const keys = Object.keys(names);
  if (keys.length) {
    const alt = keys.sort((a, b) => b.length - a.length).map((a) => a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
    nameRe = new RegExp(`\\b(${alt})\\b`, 'gi');
  }
  return { npc_ids: npcIds, names, name_re: nameRe };
}

// Canonicalize one entity token. @protagonist/@player stay the PC; @slug that names a known npc
// merges to npc:slug; any other @slug is a place marker kept as-is.
export function canonId(tok, aliases = null) {
  if (tok.startsWith('@')) {
    const slug = tok.slice(1);
    if (PC.has(slug)) return '@protagonist';
    if (aliases && aliases.npc_ids.has('npc:' + slug)) return 'npc:' + slug;
  }
  return tok;
}

// Sorted unique canonical entity ids mentioned in text. With `aliases`, @tokens canonicalize and
// display names (Nella, Rian) resolve to ids — the coverage win, since turn prose names the cast
// but rarely writes the ids.
export function extractEntities(text, aliases = null) {
  if (!text) return [];
  const out = new Set();
  for (const m of String(text).matchAll(ENTITY_RE)) out.add(canonId(m[0], aliases));
  if (aliases && aliases.name_re) {
    for (const m of String(text).matchAll(aliases.name_re)) out.add(aliases.names[m[1].toLowerCase()]);
  }
  return [...out].sort();
}

function turnOf(rowText) {
  const m = TURN_NUM.exec(rowText || '');
  return m ? parseInt(m[1], 10) : null;
}

function edge(src, dst, type, turn = null, cls = null, attrs = null, label = null) {
  return { src, dst, type, turn, cls, attrs, label };
}

// Edge rows for one indexed file. rel is the repo-relative path; turn is its turn number (null for
// state files). High-signal sources only: KNOWLEDGE, RELATIONSHIPS, THREADS, and turn files.
// `aliases` canonicalizes @tokens and resolves display names in mention edges. Deterministic + sorted.
export function deriveEdges(rel, turn, text, aliases = null) {
  const name = rel.split('/').pop();
  const out = [];

  if (name === 'KNOWLEDGE.md') {
    for (const d of md.parseTables(text || '')) {
      let holder = md.pick(d, md.HOLDER);
      const fact = md.pick(d, md.FACT);
      if (!holder || !fact) continue;
      holder = canonId(holder, aliases);
      const fid = factId(fact);
      let cls = (md.pick(d, md.KLASS) || '').toLowerCase();
      cls = KNOWN_CLASS.has(cls) ? cls : 'gm-secret';
      const t = turnOf(d._row);
      const label = String(fact).split(/\s+/).filter(Boolean).join(' ').slice(0, 120);
      out.push(edge(holder, fid, 'knows', t, cls, null, label));
      for (const ent of extractEntities(fact, aliases)) if (ent !== holder) out.push(edge(fid, ent, 'mentions', t));
    }
  } else if (name === 'RELATIONSHIPS.md') {
    for (const d of md.parseTables(text || '')) {
      let a = md.pick(d, md.FROM);
      let b = md.pick(d, md.TO);
      if (!a || !b) continue;
      a = canonId(a, aliases); b = canonId(b, aliases);
      const skip = new Set([...md.FROM, ...md.TO, '_row', 'turn']);
      const attrs = {};
      for (const [k, v] of Object.entries(d)) if (!skip.has(k) && v !== '' && v != null) attrs[k] = v;
      out.push(edge(a, b, 'social', turnOf(d._row), null, Object.keys(attrs).length ? attrs : null));
    }
  } else if (name === 'THREADS.md') {
    for (const d of md.parseTables(text || '')) {
      const tid = d.id;
      if (!tid) continue;
      const t = turnOf(d._row);
      for (const ent of extractEntities(d._row, aliases)) if (ent !== tid) out.push(edge(tid, ent, 'mentions', t));
    }
  } else if (turn != null) {
    const src = `turn:${String(turn).padStart(4, '0')}`;
    for (const ent of extractEntities(text, aliases)) out.push(edge(src, ent, 'mentions', turn));
  }

  out.sort((x, y) => (x.type < y.type ? -1 : x.type > y.type ? 1
    : x.src < y.src ? -1 : x.src > y.src ? 1
    : x.dst < y.dst ? -1 : x.dst > y.dst ? 1
    : ((x.turn ?? -1) - (y.turn ?? -1))));
  return out;
}

// --- firewall graph (knows + relationships), alias-canonicalized to agree with the ports ---

export function buildGraph(gameDir) {
  const aliases = loadAliases(gameDir);
  const nodes = new Set();
  const knows = [];
  const relationships = [];

  for (const d of md.parseTables(md.read(join(gameDir, 'KNOWLEDGE.md')) || '')) {
    let holder = md.pick(d, md.HOLDER);
    const fact = md.pick(d, md.FACT);
    if (!holder || !fact) continue;                    // holderless (player/world-visible) -> not NPC-private
    holder = canonId(holder, aliases);
    const bm = d._row.match(md.TURN_BRANCH);
    const cls = (md.pick(d, md.KLASS) || '').toLowerCase();
    nodes.add(holder);
    knows.push({ holder, fact, class: KNOWN_CLASS.has(cls) ? cls : 'gm-secret', branch: bm ? bm[1] : 'main' });
  }

  for (const d of md.parseTables(md.read(join(gameDir, 'RELATIONSHIPS.md')) || '')) {
    let a = md.pick(d, md.FROM);
    let b = md.pick(d, md.TO);
    if (!a || !b) continue;
    a = canonId(a, aliases); b = canonId(b, aliases);
    nodes.add(a); nodes.add(b);
    const attrs = {};
    for (const [k, v] of Object.entries(d)) if (![...md.FROM, ...md.TO, '_row'].includes(k)) attrs[k] = v;
    relationships.push({ from: a, to: b, attrs });
  }

  const active = (md.stateMap(gameDir).get('active_branch') || 'main').trim() || 'main';
  return { active_branch: active, nodes: [...nodes].sort(), knows, relationships };
}

// Substring firewall lookup: does `holder` own a committed knowledge row matching `fact`?
export function knows(graph, holder, fact) {
  const f = normalizeQuery(fact);
  const h = String(holder).toLowerCase();
  return graph.knows.some((e) => e.holder.toLowerCase() === h && normalizeQuery(e.fact).includes(f));
}

export function query(gameDir, holder, fact) {
  return knows(buildGraph(gameDir), holder, fact);
}
