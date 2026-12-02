// validate.mjs — deterministic, READ-ONLY save validator. Node port + extension of
// scripts/rpg_validate.py. Catches the structural-drift bug class with certainty.
// Semantic rules (leaks, voice, agency) are NOT here — those stay the Verifier's job.
// Returns { errors, warnings }. Never mutates a save.
import { readdirSync, existsSync } from 'node:fs';
import { join, relative, sep, dirname, basename, resolve } from 'node:path';
import * as md from './md.mjs';

const HARD_SINGLE = new Set([
  'world_date', 'scene', 'position', 'save_revision', 'absolute_day',
  'life_state', 'engine_version', 'active_branch', 'last_turn', 'open_decision', 'equipped',
]);
const ITEM_KINDS = new Set(['armor', 'consumable', 'key', 'misc', 'outfit', 'shield', 'tool', 'trinket', 'weapon']);
const ITEM_SLOTS = new Set(['accessory', 'armor', 'body', 'both-hands', 'head', 'main-hand', 'off-hand', 'pack']);
const TREE_STATUS = new Set(['owned', 'available', 'locked']);
const NODE_ID = /^(attr|sk|ab|sp):[a-z0-9][a-z0-9-]*(@\d+)?$/;
const DESC_MAX = 120;

// Light v-next checks (inventory-and-skill-tree.md): warnings only, absent columns are fine.
function characterChecks(text, equipped, W) {
  if (text == null) return;
  const warn = (what, bad, hint) => { if (bad.length) W(`CHARACTER.md: ${bad.length} ${what} (e.g. ${bad.slice(0, 3).join(', ')}) — ${hint}`); };
  const rows = md.parseTables(text);
  const items = rows.filter((d) => 'item' in d && 'slot' in d);
  warn('item(s) with an unknown kind/slot',
    items.filter((d) => (d.kind && !ITEM_KINDS.has(d.kind.toLowerCase())) || (d.slot && !ITEM_SLOTS.has(d.slot.toLowerCase()))).map((d) => d.item),
    `kind: ${[...ITEM_KINDS].join('|')}; slot: ${[...ITEM_SLOTS].join('|')}`);
  warn('skill-tree node(s) with a bad id/status',
    rows.filter((d) => 'node' in d && 'status' in d && (!NODE_ID.test(d.node) || !TREE_STATUS.has(d.status.toLowerCase()))).map((d) => d.node),
    'id attr:/sk:/ab:/sp:<slug>[@N], status owned|available|locked');
  warn(`desc(s) over ${DESC_MAX} chars`,
    rows.filter((d) => [...(d.desc || '')].length > DESC_MAX).map((d) => md.pick(d, ['skill', 'ability', 'node', 'item']) || '?'),
    'keep desc to one short line');
  if (equipped && items.length) {
    const names = new Set(items.map((d) => d.item.toLowerCase()));
    const bad = String(equipped).split(';').filter((p) => p.includes('=')).map((p) => p.slice(p.indexOf('=') + 1).trim())
      .filter((v) => v && !names.has(v.toLowerCase()));
    if (bad.length) W(`STATE.equipped names item(s) not in CHARACTER.md Equipment (e.g. ${bad.slice(0, 3).join(', ')})`);
  }
}
const FRESHNESS_GAP = 10;
const ENGINE_VERSION = '0.11';
const PROVENANCE_FILES = [
  'KNOWLEDGE.md', 'JOURNAL.md', 'WORLD.md', 'RELATIONSHIPS.md', 'NPCS.md', 'FACTIONS.md', 'GAZETTEER.md',
];
const KNOWN_CLASS = new Set(['player-visible', 'character-known', 'actor-known', 'gm-secret']);

// every NNNN.md anywhere under the game dir (to catch files OUTSIDE TURNS/)
function allNumberedFiles(gameDir) {
  const out = [];
  const walk = (dir) => {
    let ents;
    try { ents = readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of ents) {
      const p = join(dir, e.name);
      if (e.isDirectory()) walk(p);
      else if (/^T?\d{4}\.md$/i.test(e.name)) out.push(p);
    }
  };
  walk(gameDir);
  return out;
}

const canonicalTurnPath = (gameDir, p) => {
  const rel = relative(gameDir, p).split(sep);
  // allowed: TURNS/NNNN.md  or  TURNS/book-NN/NNNN.md
  if (rel[0] !== 'TURNS') return false;
  if (rel.length === 2) return true;
  if (rel.length === 3 && /^book-/i.test(rel[1])) return true;
  return false;
};

function diceBooks(gameDir) {
  const out = [];
  const booksRoot = join(gameDir, 'TURNS');
  let ents;
  try { ents = readdirSync(booksRoot, { withFileTypes: true }); } catch { return out; }
  for (const e of ents) if (e.isDirectory() && /book-/i.test(e.name)) {
    out.push({ abs: join(booksRoot, e.name, 'DICE.md'), rel: `TURNS/${e.name}/DICE.md` });
  }
  return out;
}

export function validate(gameDir) {
  const errors = [];
  const warnings = [];
  const E = (m) => errors.push(m);
  const W = (m) => warnings.push(m);

  // --- STATE fields (colon lines OR table) ---
  const pairs = md.stateFields(gameDir);
  const counts = {};
  for (const [k] of pairs) counts[k] = (counts[k] || 0) + 1;
  for (const [k, n] of Object.entries(counts)) {
    if (n > 1 && HARD_SINGLE.has(k)) E(`STATE.md: hard-single field '${k}' appears ${n}x (one row per key)`);
  }
  const field = (name) => { const hit = pairs.find(([k]) => k === name); return hit ? hit[1] : null; };

  // --- turn files: canonical set, gaps, misfiled, last_turn, save_revision ---
  const turns = md.listTurnFiles(gameDir);
  const nums = turns.filter((t) => t.num > 0 && !t.misnamed).map((t) => t.num).sort((a, b) => a - b);
  const hi = nums.length ? nums[nums.length - 1] : 0;

  for (const t of turns) if (t.misnamed) W(`TURNS: misnamed turn-like file '${relative(gameDir, t.path)}' (expected NNNN.md)`);

  // misfiled: any NNNN.md outside TURNS/ or TURNS/book-NN/
  for (const p of allNumberedFiles(gameDir)) {
    if (!canonicalTurnPath(gameDir, p)) E(`misfiled turn file outside TURNS/: ${relative(gameDir, p)}`);
  }

  // internal numbering gaps (consecutive across TURNS + book-*)
  const seen = new Set(nums);
  const missing = [];
  for (let n = 1; n <= hi; n++) if (!seen.has(n)) missing.push(n); // turns are 1..N (T0001 genesis); start at 1 so lost early turns are caught
  if (missing.length) {
    const show = missing.slice(0, 12).map((n) => `T${String(n).padStart(4, '0')}`).join(', ');
    E(`turn numbering gaps (${missing.length}): ${show}${missing.length > 12 ? ' …' : ''}`);
  }
  // duplicate turn numbers (same N in two files)
  const dupNum = nums.filter((n, i) => nums[i - 1] === n);
  if (dupNum.length) E(`duplicate turn numbers: ${[...new Set(dupNum)].map((n) => 'T' + String(n).padStart(4, '0')).join(', ')}`);

  // --- save_revision / last_turn agreement ---
  const svRaw = field('save_revision');
  const svNumeric = svRaw != null && /^\d+$/.test(String(svRaw).trim());  // whole-field numeric, not a digit buried in a string
  if (svRaw == null) E('STATE.md: save_revision missing');
  else if (!svNumeric) E(`STATE.md: save_revision is non-numeric ('${svRaw}') — must equal the turn count`);
  const lt = md.asInt(field('last_turn'));
  if (lt != null && hi && lt < hi) E(`STATE.last_turn T${String(lt).padStart(4, '0')} lags highest turn file T${String(hi).padStart(4, '0')} (STATE stopped saving each turn)`);
  const sr = svNumeric ? md.asInt(svRaw) : null;  // null when non-numeric → no cascade warning
  if (sr != null && lt != null && sr !== lt) W(`save_revision ${sr} != last_turn ${lt} (A13: should match)`);
  if (lt != null && hi && nums.length && nums.length !== hi) W(`turn file count ${nums.length} != highest turn ${hi} (gaps/misfiles present)`);

  // --- tracks must stay numeric (game-ui-v2 §1.8: the HUD reads name=value) ---
  {
    const numericParts = (v) => String(v ?? '').split(';')[0].replace(/[{}]/g, '').split(',')
      .filter((p) => /^\s*[A-Za-z_][\w ]*\s*[=:]\s*(max\s*=\s*)?-?\d+(\.\d+)?(\s*\/\s*\d+(\.\d+)?)?\s*$/.test(p)).length;
    const camp = md.stateFields(gameDir, 'CAMPAIGN.md').find(([k]) => k === 'tracks');
    const st = field('tracks');
    if (camp && numericParts(camp[1]) > 0 && st != null && numericParts(st) === 0) {
      const s = String(st).trim();
      W(`STATE.tracks is prose ('${s.slice(0, 40)}…') — write name=value (e.g. health=4) so the HUD can show it`);
    }
  }

  // --- engine_version gate ---
  // B10: a present-but-blank/non-string engine_version is a malformed header, caught BEFORE the
  // version-mismatch compare (a blank value would otherwise read as "mismatch" with a misleading msg).
  const ev = field('engine_version');
  if (ev != null && String(ev).trim() === '') E('STATE.md: engine_version present but blank (must be a version string)');
  else if (ev != null && String(ev).trim() !== ENGINE_VERSION) E(`engine_version '${ev}' != ${ENGINE_VERSION} (RESUME-01: route to rpg-migrate, do not play)`);

  // --- B6a: active_branch must resolve to self/main or a known ancestor branch ---
  // Known branches = every branch tag seen on a turn file's header + 'main'. active_branch pointing at
  // a branch no turn ever committed on is a dangling pointer (replay would read the wrong lineage).
  {
    const ab = field('active_branch');
    if (ab != null && String(ab).trim() && String(ab).trim() !== 'main') {
      const active = String(ab).trim();
      const seen = new Set(['main']);
      for (const t of turns) {
        const text = md.read(t.path);
        if (text == null) continue;
        const m = text.match(md.TURN_BRANCH);
        if (m) seen.add(m[1]);
      }
      if (!seen.has(active)) E(`STATE.md: active_branch '${active}' points to no committed branch (known: ${[...seen].join(', ')})`);
    }
  }

  // --- B6b: no cross-branch delta contamination ---
  // A turn file whose header declares branch X must not carry a committed-delta row tagged with a
  // different branch Y (a delta leaked from a sibling branch's lineage into X's turn).
  for (const t of turns) {
    if (t.num <= 0 || t.misnamed) continue;
    const text = md.read(t.path);
    if (text == null) continue;
    const headerText = text.split(/^##\s/m)[0];   // title + any preamble before the first section
    const hm = headerText.match(md.TURN_BRANCH);
    const turnBranch = hm ? hm[1] : 'main';
    const env = md.parseTables(text);   // includes the committed-deltas table rows
    for (const d of env) {
      const bm = d._row.match(md.TURN_BRANCH);
      if (bm && bm[1] !== turnBranch) E(`${relative(gameDir, t.path)}: delta tagged branch '${bm[1]}' under turn on branch '${turnBranch}' (cross-branch contamination): ${d._row.slice(0, 60)}`);
    }
  }

  // --- provenance: every data row cites a turn id ---
  for (const name of PROVENANCE_FILES) {
    const text = md.read(join(gameDir, name));
    if (text == null) continue;
    for (const d of md.parseTables(text)) {
      if (!md.TURN.test(d._row)) E(`${name}: row without [Tnnnn] provenance: ${d._row.slice(0, 70)}`);
    }
  }

  // --- default-deny: KNOWLEDGE rows with absent/unknown class fail closed ---
  {
    const text = md.read(join(gameDir, 'KNOWLEDGE.md'));
    if (text != null) for (const d of md.parseTables(text)) {
      const holder = md.pick(d, md.HOLDER), fact = md.pick(d, md.FACT);
      if (!holder || !fact) continue;
      const cls = (md.pick(d, md.KLASS) || '').toLowerCase();
      if (!KNOWN_CLASS.has(cls)) E(`KNOWLEDGE.md: row class '${cls || '(blank)'}' not one of ${[...KNOWN_CLASS].join('/')} (default-deny → gm-secret): ${d._row.slice(0, 60)}`);
    }
  }

  // --- freshness: JOURNAL/THREADS must track recently ---
  if (lt != null) for (const name of ['JOURNAL.md', 'THREADS.md']) {
    const text = md.read(join(gameDir, name));
    if (text == null) continue;
    const nt = md.newestTag(text);
    if (nt != null && lt - nt > FRESHNESS_GAP) W(`${name}: newest tag T${String(nt).padStart(4, '0')} lags last_turn T${String(lt).padStart(4, '0')} by >${FRESHNESS_GAP} (tracking went dark)`);
  }

  // --- THREADS open cap ---
  {
    const text = md.read(join(gameDir, 'THREADS.md'));
    if (text != null) {
      const open = md.parseTables(text).filter((d) => {
        const s = (md.pick(d, ['status']) || '').toLowerCase();
        return s && !/resolved|retired|closed/.test(s);
      }).length;
      if (open > 20) W(`THREADS.md: ${open} open threads (>20 cap — merge/retire the stalest, see rpg-patchwork)`);
    }
  }

  // --- DICE consistency: boilerplate lie + ordering + rng_cursor recount ---
  {
    let rows = 0; const ids = [];
    const sources = [{ abs: join(gameDir, 'DICE.md'), rel: 'DICE.md' }, ...diceBooks(gameDir)];
    for (const s of sources) {
      const text = md.read(s.abs);
      if (text == null) continue;
      if (/no rolls committed yet/i.test(text) && /^\s*-\s*\[?T\d/mi.test(text)) W(`${s.rel}: says "No rolls committed yet" but has roll rows (stale boilerplate)`);
      for (const line of text.split(/\r?\n/)) {
        const m = line.match(/^\s*-\s*\[?T(\d{3,4})\]?/);
        if (m) { rows++; ids.push(parseInt(m[1], 10)); }
      }
    }
    const outOfOrder = ids.some((n, i) => i > 0 && n < ids[i - 1]);
    if (outOfOrder) W('DICE: roll rows are not in turn order (append-only ledger should be monotonic)');
    const cursor = md.asInt(field('rng_cursor'));
    if (cursor != null && rows && cursor !== rows) E(`rng_cursor ${cursor} != DICE row count ${rows} (determinism drift; recount = row count)`);
  }

  // --- inventory + skill tree (v-next CHARACTER/STATE columns; old saves without them pass) ---
  characterChecks(md.read(join(gameDir, 'CHARACTER.md')), field('equipped'), W);

  // --- looks (world-looks): the apps draw from kind/look; a missing one is only a warning ---
  {
    const lw = (name, what, ids, hint) => {
      if (ids.length) W(`${name}: ${ids.length} ${what} (e.g. ${ids.slice(0, 3).join(', ')}) — ${hint}`);
    };
    const ids = (name, need) => {
      const text = md.read(join(gameDir, name));
      return text == null ? [] : md.entries(text).filter((e) => !e.id.startsWith('npc:') && !need.every((k) => e.fields[k])).map((e) => e.id);
    };
    lw('GAZETTEER.md', 'place(s) without kind/look', ids('GAZETTEER.md', ['kind', 'look']), 'add kind + look so the apps can draw them');
    lw('FACTIONS.md', 'faction(s) without look', ids('FACTIONS.md', ['look']), 'add look (livery words)');
    for (const rel of md.npcFiles(gameDir)) {
      const text = md.read(join(gameDir, rel));
      if (text != null) lw(rel, 'NPC card(s) without look', md.cardIdsWithoutLook(text), 'add look (3-8 visual words)');
    }
  }

  // --- strays (misfiled-turns): turn files outside every campaign folder — a TURNS/ at the project
  // root (parent of games/), or a games/ sibling with TURNS/ but no CAMPAIGN.md (a misspelt slug) ---
  {
    const games = dirname(resolve(gameDir));
    if (basename(games).toLowerCase() === 'games') {
      const root = dirname(games);
      const dirs = [join(root, 'TURNS')];
      let ents = [];
      try { ents = readdirSync(games, { withFileTypes: true }); } catch { /* unreadable: nothing to report */ }
      for (const e of ents) {
        if (e.isDirectory() && !e.name.startsWith('.') && !existsSync(join(games, e.name, 'CAMPAIGN.md'))) dirs.push(join(games, e.name, 'TURNS'));
      }
      const stray = dirs.flatMap(allNumberedFiles).map((p) => relative(root, p).split(sep).join('/')).sort();
      if (stray.length) W(`misfiled turns: ${stray.length} turn file(s) outside any campaign folder (e.g. ${stray.slice(0, 3).join(', ')}) — written to the project root or a misspelt slug; they belong in games/<slug>/TURNS/`);
    }
  }

  return { errors, warnings };
}
