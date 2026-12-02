// api.mjs — in-process, structured-return tool surface over the engine lib.
//
// This is the stable surface the Tier-2 Node orchestrator (and its Claude custom-tools)
// call. Unlike cli.mjs it NEVER calls process.exit, NEVER writes to stdout, and always
// returns a plain object. cli.mjs stays the process/CLI wrapper; both share one lib.
//
// CODE-01: every return here is a DEV/OOC artifact — the Director/Verifier read it, the
// player never does. No value from this module may be relayed into player-facing prose.
//
// I2 (single-writer commit barrier): tools carry a `mutates` flag. Read-only tools may run
// freely and in parallel; a `mutates` tool must be funnelled through the sole committer.
import { existsSync, writeFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { validate as _validate } from './lib/validate.mjs';
import { compare, reconcileState, replayAll } from './lib/project.mjs';
import { buildGraph, query as _query } from './lib/graph.mjs';
import { report as archiveReport, archiveBook } from './lib/archive.mjs';
import { assemble } from './lib/recall.mjs';
import { famineScan } from './lib/famine.mjs';
import { preflight as _preflight } from './lib/preflight.mjs';
import * as prng from './lib/prng.mjs';
import * as md from './lib/md.mjs';
import { exportStory } from './lib/export.mjs';
import * as wp from './lib/worldpack.mjs';
import * as lite from './lib/lite.mjs';

// ---- read-only tools -------------------------------------------------------

export function preflight(gameDir) {
  wp.snapshotIfFresh(gameDir);                       // world packs: freeze the setup-time world once, before T0001
  const r = _preflight(gameDir);
  return { ...r, ok: r.structuralReady };            // 0-exit in cli === structuralReady
}

export function validate(gameDir) {
  const { errors, warnings } = _validate(gameDir);
  return { ok: errors.length === 0, errors, warnings };
}

export function project(gameDir) {
  const { drift, derived } = compare(gameDir);
  return { ok: drift.length === 0, drift, derived };
}

export function recall(gameDir, { prevPresent, actorId, allowed } = {}) {
  return assemble(gameDir, { prevPresent, actorId, ...(allowed ? { allowed } : {}) });
}

export function famine(gameDir) {
  return famineScan(gameDir);
}

export function graph(gameDir) {
  return buildGraph(gameDir);
}

export function query(gameDir, { holder, fact } = {}) {
  if (!holder || !fact) throw new Error('query: need { holder, fact }');
  return { known: _query(gameDir, holder, fact) };
}

export function stat(gameDir) {
  const stateM = md.stateMap(gameDir);
  const ar = archiveReport(gameDir);
  const eldestBook = ar.loose.nums.length ? Math.ceil(ar.loose.nums[0] / 50) : null;
  const threadsTxt = md.read(join(gameDir, 'THREADS.md'));
  const npcsTxt = md.read(join(gameDir, 'NPCS.md'));
  return {
    last_turn: md.highestTurn(gameDir),
    state_last_turn: md.asInt(stateM.get('last_turn')),
    arc_age: stateM.get('arc_age') ?? null,
    world_age: stateM.get('world_date') ?? stateM.get('absolute_day') ?? null,
    loose_turns: ar.loose.count,
    eldest_unarchived_book: eldestBook,
    should_archive: ar.loose.shouldArchive,
    thread_count: threadsTxt == null ? null : md.parseTables(threadsTxt).length,
    npc_count: npcsTxt == null ? null : (npcsTxt.match(/^##\s+/gm) || []).length,
  };
}

// ---- mutating tools (must pass through the single-writer commit barrier) ----

export function reconcile(gameDir, { write = false } = {}) {
  return reconcileState(gameDir, { write });
}

export function replay(gameDir, { write = false } = {}) {
  return replayAll(gameDir, { write });
}

export function archive(gameDir, { write = false } = {}) {
  return write ? archiveBook(gameDir, { write }) : archiveReport(gameDir);
}

export function sync(gameDir, { write = false } = {}) {
  const v = _validate(gameDir);
  const p = compare(gameDir);
  const rec = reconcileState(gameDir, { write });
  return {
    ok: v.errors.length === 0,
    validate: { ok: v.errors.length === 0, errors: v.errors, warnings: v.warnings },
    project: { ok: p.drift.length === 0, drift: p.drift },
    reconcile: { ok: rec.ok, changed: rec.changed, dryRun: rec.dryRun, changes: rec.changes },
  };
}

// rng: deterministic pick/shuffle, appended to DICE.md for replay (append-only ledger).
// Mirrors cli.mjs exactly; cli.mjs delegates here so there is one implementation.
export function rng(gameDir, { op, items, seed } = {}) {
  if (!['pick', 'shuffle'].includes(op)) throw new Error('rng: op must be pick|shuffle');
  const list = Array.isArray(items) ? items.map((s) => String(s).trim()).filter(Boolean)
    : String(items || '').split(',').map((s) => s.trim()).filter(Boolean);
  if (!list.length) throw new Error('rng: need a non-empty item list');
  const s = seed != null ? prng.seedFrom(String(seed)) : prng.seedFrom(`${op}:${list.join(',')}`);
  const rand = prng.mulberry32(s);
  let result;
  if (op === 'pick') result = list[Math.floor(rand() * list.length)];
  else {
    result = [...list];
    for (let i = result.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      [result[i], result[j]] = [result[j], result[i]];
    }
  }
  const row = `- [${new Date().toISOString().slice(0, 10)}] rng ${op} seed=${seed ?? '(auto)'} -> ${Array.isArray(result) ? result.join(',') : result}`;
  const dicePath = join(gameDir, 'DICE.md');
  const prior = md.read(dicePath);
  writeFileSync(dicePath, (prior == null ? '# DICE\n' : prior.replace(/\s*$/, '') + '\n') + row + '\n');
  return { op, seed: s, result };
}

// export: write the campaign as one HTML story book to <games root>/exports/<slug>.html.
// Writes outside the save (never touches canonical .md), so it is not a mutating tool.
export function exportBook(gameDir) {
  return { ok: true, path: exportStory(gameDir) };
}

// world packs (docs/features/world-packs.md): share the start-of-game world, never the playthrough.
// pack: old campaigns are rebuilt from T0000 facts first; if play rewrote facts, returns the GM request
// that restores them in .genesis/ (call pack again after). Writes only .genesis/ and <games>/packs/.
export function packWorld(gameDir) {
  const fresh = !existsSync(join(gameDir, wp.GENESIS));
  const n = fresh ? wp.rebuild(gameDir) : wp.gaps(gameDir).length;
  if (n) {
    const slug = basename(gameDir);
    return { ok: false, gaps: n, rebuilt: fresh,
      request: wp.GAP_REQUEST.replaceAll('{slug}', slug).replaceAll('{n}', String(n)) };
  }
  return { ok: true, path: wp.pack(gameDir) };
}

// unpack: a .lbworld into a NEW folder under gamesDir (never overwrites); returns it.
export function unpackWorld(gamesDir, { pack } = {}) {
  if (!pack) throw new Error('unpack: missing pack (path to a .lbworld file)');
  return { ok: true, gameDir: wp.unpack(pack, gamesDir) };
}

// ---- BookRPG Lite helpers (pure math, the apps' numbers; gameDir unused) ----
// See references/systems-*.md for when the GM calls each. Never shown to the player (CODE-01).
const pure = (fn) => (_gameDir, args = {}) => fn(args);

// ---- tool manifest (the SDK/orchestrator registration surface) -------------
// Plain data, no framework. `mutates` drives the commit-barrier (I2): read-only tools
// parallelize; mutating tools funnel through the sole committer. input_schema is JSON Schema
// for Claude custom-tool registration.
const DIR = { type: 'object', properties: { gameDir: { type: 'string', description: 'path to the per-game save folder' } }, required: ['gameDir'] };
const DIR_WRITE = { type: 'object', properties: { gameDir: DIR.properties.gameDir, write: { type: 'boolean', description: 'apply changes (default dry-run)' } }, required: ['gameDir'] };

export const TOOLS = {
  preflight: { mutates: false, handler: preflight, input_schema: DIR, description: 'Stage-0 gate: structural + semantic + coverage readiness (never certifies prose).' },
  validate: { mutates: false, handler: validate, input_schema: DIR, description: 'Structural validator over the save; returns errors + warnings.' },
  project: { mutates: false, handler: project, input_schema: DIR, description: 'Compare STATE.md against what the turn log derives; report drift.' },
  recall: { mutates: false, handler: recall, input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, prevPresent: { type: 'array', items: { type: 'string' } }, actorId: { type: 'string' } }, required: ['gameDir'] }, description: 'Assemble the scoped RAG context packet (default-deny who-knows-what firewall).' },
  famine: { mutates: false, handler: famine, input_schema: DIR, description: 'Which lazy-default famine alarms are overdue on this save (Director signal).' },
  graph: { mutates: false, handler: graph, input_schema: DIR, description: 'Who-knows-what + relationship graph (DEV artifact).' },
  query: { mutates: false, handler: query, input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, holder: { type: 'string' }, fact: { type: 'string' } }, required: ['gameDir', 'holder', 'fact'] }, description: 'Does <holder> know <fact>? The Verifier omniscience check.' },
  export: { mutates: false, handler: exportBook, input_schema: DIR, description: 'Write the campaign as one self-contained HTML story book (<games root>/exports/<slug>.html); returns its path. The path may be shown to the player.' },
  pack: { mutates: false, handler: packWorld, input_schema: DIR, description: 'World pack: seal the start-of-game world as <games root>/packs/<slug>.lbworld. If it returns a request instead (old campaign), do exactly what it says, then call pack again. The returned path may be shown to the player.' },
  unpack: { mutates: false, handler: unpackWorld, input_schema: { type: 'object', properties: { gameDir: { type: 'string', description: 'the games ROOT folder (where campaign folders live)' }, pack: { type: 'string', description: 'path to the .lbworld file' } }, required: ['gameDir', 'pack'] }, description: 'World pack: unwrap a .lbworld into a new campaign folder under the games root; returns its path. Then run the Pack start path.' },
  stat: { mutates: false, handler: stat, input_schema: DIR, description: 'Compact save stats (turns, ages, loose/archivable, thread/npc counts).' },
  reconcile: { mutates: true, handler: reconcile, input_schema: DIR_WRITE, description: 'Re-derive STATE.md from the turn log; --write backs up then applies.' },
  replay: { mutates: true, handler: replay, input_schema: DIR_WRITE, description: 'Fold the full op log and project STATE + cache; --write gated on no malformed ops.' },
  archive: { mutates: true, handler: archive, input_schema: DIR_WRITE, description: 'Report (read) or --write: copy→verify→delete the oldest completed 50-turn book block.' },
  sync: { mutates: true, handler: sync, input_schema: DIR_WRITE, description: 'validate → project → reconcile in one pass.' },
  rng: { mutates: true, handler: rng, input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, op: { type: 'string', enum: ['pick', 'shuffle'] }, items: { type: 'array', items: { type: 'string' } }, seed: { type: 'string' } }, required: ['gameDir', 'op', 'items'] }, description: 'Deterministic pick/shuffle, appended to DICE.md for replay.' },
  price: { mutates: false, handler: pure(lite.price), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, era: { type: 'string' }, size: { type: 'string', description: 'settlement size (village, town, city...)' }, class: { type: 'string' }, grade: { type: 'string', enum: ['common', 'fine', 'masterwork'] }, base: { type: 'integer' }, standing: { type: 'integer', description: '-100..100 faction standing' }, rank: { type: 'integer', description: 'merchant rank 0..5' } }, required: ['gameDir'] }, description: 'Lite: a ware price = era unit x class x grade x settlement size, then x standing (+25%..-25%), never below the merchant floor.' },
  reward: { mutates: false, handler: pure(lite.reward), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, era: { type: 'string' }, size: { type: 'string' }, rank: { type: 'integer' }, level: { type: 'string', description: 'CAMPAIGN difficulty dial' }, proposed: { type: 'integer' } }, required: ['gameDir'] }, description: 'Lite: quest reward band (day keep x rank band x size x dial) and the proposed reward clamped into it.' },
  loot: { mutates: false, handler: pure(lite.loot), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, stats: { type: 'object' }, rarity: { type: 'string' }, kind: { type: 'string' } }, required: ['gameDir'] }, description: 'Lite: clamp proposed loot stats to the rarity caps; returns the LOOT.md stats / durability cells.' },
  travel: { mutates: false, handler: pure(lite.travel), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, legs: { type: 'array', items: { type: 'object' } }, speed: { type: 'integer' }, level: { type: 'string' }, capability: { type: 'integer' }, rolls: { type: 'array', items: { type: 'integer' } } }, required: ['gameDir'] }, description: 'Lite: trip minutes per leg at a speed %, road-roll target + ambush/encounter odds per dangerous leg, the result of given 2d6 rolls, rations eaten.' },
  haggle: { mutates: false, handler: pure(lite.haggle), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, price: { type: 'integer' }, floor: { type: 'integer' }, total: { type: 'integer' }, opp: { type: 'integer' }, degree: { type: 'string' } }, required: ['gameDir'] }, description: 'Lite: one haggle round: the opposed roll (hero total vs merchant total) cuts the current price, floor-bound.' },
  power: { mutates: false, handler: pure(lite.power), input_schema: { type: 'object', properties: { gameDir: DIR.properties.gameDir, tier: { type: 'string', enum: ['mundane', 'heightened', 'supernatural', 'mythic'] }, realm: { type: 'integer', description: 'realms past Master (0 = none)' }, deed: { description: 'a tier word, or facts {quest_rank, boss, climax, depth, days, realm, test}' }, level: { type: 'string', description: 'CAMPAIGN difficulty dial' }, breakthrough: { type: 'integer', description: 'the realm being entered (1 = first past Master)' }, help: { type: 'integer', description: 'missions / insights / treasures (each -1 T, max 3)' }, capability: { type: 'integer' }, place: { type: 'string', enum: ['safe', 'wild', 'dungeon', 'deep', 'boss'] }, margin: { type: 'integer', description: 'find roll total - target' }, event: { type: 'integer', description: 'a 2d6 roll for a wildcard event size' }, kind: { description: '3-6 plain tag words (a list or one comma string) for a skill just invented -> its kind line (flavour only)' } }, required: ['gameDir'] }, description: 'Lite: power kit numbers (POWER-01..07): skill scale by tier x realm, a deed tier + reward floor, breakthrough days / DP / target / odds, a find rarity, a wildcard event size, a skill kind line (flavour). Each part only when its args are given.' },
};
