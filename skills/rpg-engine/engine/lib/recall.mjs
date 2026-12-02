// recall.mjs — deterministic retrieval helpers (scope filter, salience, graph walk, budget).
// Pure, no I/O. The model picks the scene nouns / tiers; this does the filtering, ranking,
// bounded graph walk, and char-budget trim. Mirrors context-assembler / memory-salience /
// world-graph-repository. gm-secret NEVER passes the class filter (default-deny).

export const DEFAULT_ALLOWED = ['player-visible', 'character-known'];
const KNOWN_CLASS = new Set(['player-visible', 'character-known', 'actor-known', 'gm-secret']);

// Class whitelist with default-deny: unknown/blank class is treated as gm-secret and dropped.
// actor-known passes only when the row's owner === actor_id.
export function classFilter(rows, { allowed = DEFAULT_ALLOWED, actorId = null } = {}) {
  const allow = new Set(allowed);
  return rows.filter((r) => {
    const cls = KNOWN_CLASS.has((r.class || '').toLowerCase()) ? r.class.toLowerCase() : 'gm-secret';
    if (cls === 'gm-secret') return false;                 // never in the packet
    if (cls === 'actor-known') return actorId != null && r.holder === actorId;
    return allow.has(cls);
  });
}

// Branch filter: keep rows on the active branch or an ancestor; absent tag = main.
export function branchFilter(rows, { active = 'main', ancestors = [] } = {}) {
  const ok = new Set([active, ...ancestors, 'main']);
  return rows.filter((r) => ok.has(r.branch || 'main'));
}

// Drop superseded facts / disproved beliefs (string markers on the row).
export function dropSuperseded(rows) {
  return rows.filter((r) => !/superseded|disproved|\bfalse\b/i.test(r._row || r.status || ''));
}

// Salience: base 0.6 + impact*0.03 + reps*0.02, capped <= 1.
export function salience({ impact = 0, reps = 0, base = 0.6 } = {}) {
  return Math.min(1, base + impact * 0.03 + reps * 0.02);
}

// Decayed recall value: salience / (1 + months_since) (+ optional text-match boost from the model).
export function decayed(sal, monthsSince = 0, boost = 0) {
  return sal / (1 + Math.max(0, monthsSince)) + boost;
}

// Bounded relationship graph walk (BFS): <= maxHops, <= maxRows reached nodes.
export function graphWalk(edges, starts, { maxHops = 8, maxRows = 100 } = {}) {
  const adj = new Map();
  for (const e of edges) {
    if (!adj.has(e.from)) adj.set(e.from, []);
    adj.get(e.from).push(e.to);
  }
  const seen = new Set(starts);
  let frontier = [...starts];
  const reached = [];
  for (let hop = 0; hop < maxHops && frontier.length && reached.length < maxRows; hop++) {
    const next = [];
    for (const n of frontier) for (const m of adj.get(n) || []) {
      if (!seen.has(m)) { seen.add(m); reached.push(m); next.push(m); if (reached.length >= maxRows) break; }
    }
    frontier = next;
  }
  return reached;
}

// Char-budget trim: tiers ordered high->low priority; drop from the lowest until <= maxChars.
// `required` tiers (by name) are never dropped. Returns {kept, omitted, chars}.
export function budgetTrim(tiers, { maxChars = 6000, required = [] } = {}) {
  const sizeOf = (t) => t.items.reduce((s, it) => s + String(it.text ?? it).length, 0);
  const kept = tiers.map((t) => ({ ...t }));
  const omitted = [];
  const total = () => kept.reduce((s, t) => s + sizeOf(t), 0);
  for (let i = kept.length - 1; i >= 0 && total() > maxChars; i--) {
    if (required.includes(kept[i].tier)) continue;
    omitted.push(kept[i].tier);
    kept.splice(i, 1);
  }
  return { kept, omitted, chars: total() };
}

// --- Phase 21: callback precision — a specific exact-match memory outranks faded/repeated generic. ---
// RECALL-02. The "narrate from faded generic memory" default dies here: an exact entity/object/promise
// match gets a boost that DOMINATES the 0..1 decayed base, so the specific earned callback always
// outranks a faded-recent or frequently-repeated generic row.
export const CALLBACK_BOOST = 2;

export function matchesNeedle(text, needles = []) {
  const lc = String(text || '').toLowerCase();
  return needles.some((n) => n && lc.includes(String(n).toLowerCase()));
}

// Rank memories so an exact match beats decay + repetition. Each memory: { text, impact?, reps?,
// monthsSince? }. Returns a NEW array sorted desc by score (match → +CALLBACK_BOOST).
export function rankMemories(memories = [], needles = []) {
  return memories
    .map((m) => {
      const match = matchesNeedle(m.text, needles);
      return { ...m, _match: match,
        _score: decayed(salience({ impact: m.impact || 0, reps: m.reps || 0 }), m.monthsSince || 0, match ? CALLBACK_BOOST : 0) };
    })
    .sort((a, b) => b._score - a._score);
}

// --- file-reading packet builder (the one thing above that does I/O) ---
// assemble() wires the pure helpers over the actual save: reads present entities + focus from
// STATE, lexical-greps the .md files for those entities, walks the who-knows graph, then runs the
// class/branch/supersede filters + salience + char-budget trim. Returns a STRUCTURED packet
// (NOT prose) for the Director; the model turns it into narration. READ-ONLY — never writes.
// gm-secret rows never survive classFilter (default-deny), so they never reach the packet.
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import * as md from './md.mjs';
import { buildGraph, loadAliases, canonId } from './graph.mjs';

// Model-authored STATE scalars. FOCUS_FIELDS name the scene locus (never split into entities);
// CAST_FIELDS name who is on stage (split into entity tokens for graph walk + lexical grep).
const FOCUS_FIELDS = ['position', 'location', 'scene', 'focus'];
const CAST_FIELDS = ['present', 'present_entities', 'on_stage', 'cast'];

function entitiesFrom(stateMap) {
  let focus = null;
  for (const f of FOCUS_FIELDS) { const v = stateMap.get(f); if (v) { focus = v; break; } }
  const present = new Set();
  for (const f of CAST_FIELDS) {
    const v = stateMap.get(f);
    if (!v) continue;
    for (const tok of String(v).split(/[,;|]+/).map((s) => s.trim()).filter(Boolean)) present.add(tok);
  }
  return { present: [...present], focus };
}

// Lexical grep: lines across the save's .md files that mention any present entity.
// Bounded by maxLines so a huge save can't blow the packet. Pure read of already-committed files.
function grepEntities(gameDir, entities, { maxLines = 200 } = {}) {
  if (!entities.length) return [];
  const needles = entities.map((e) => e.toLowerCase());
  let ents; try { ents = readdirSync(gameDir, { withFileTypes: true }); } catch { return []; }
  const hits = [];
  for (const e of ents) {
    if (!e.isFile() || !/\.md$/i.test(e.name)) continue;
    const text = md.read(join(gameDir, e.name));
    if (text == null) continue;
    for (const line of text.split(/\r?\n/)) {
      const lc = line.toLowerCase();
      if (needles.some((n) => lc.includes(n))) {
        hits.push({ file: e.name, text: line.trim() });
        if (hits.length >= maxLines) return hits;
      }
    }
  }
  return hits;
}

// RECALL-03: parse NPCS.md sectioned colon-fields into id -> sensory signature. Read-only.
// Format (personalities.md): `## npc:id [Tnnnn]` header, then colon fields incl. expression /
// speaks_about / temperament. Used to arm a returning NPC with its leitmotif (prose-craft D4.1).
function npcSignatures(gameDir) {
  const text = md.read(join(gameDir, 'NPCS.md'));
  const out = new Map();
  if (text == null) return out;
  for (const sec of text.split(/^##\s+/m).slice(1)) {
    const id = (sec.split(/\r?\n/, 1)[0] || '').trim().split(/\s+/)[0];   // "npc:duke-aldric" (strip [T...])
    if (!id) continue;
    const f = Object.fromEntries(md.colonFields(sec));
    out.set(id, { expression: f.expression || '', speaks_about: f.speaks_about || '', temperament: f.temperament || '' });
  }
  return out;
}

export function assemble(gameDir, opts = {}) {
  const { allowed = DEFAULT_ALLOWED, actorId = null, maxChars = 6000, maxHops = 8, maxRows = 100 } = opts;
  const state = md.stateMap(gameDir);
  const { present: rawPresent, focus } = entitiesFrom(state);
  // Canonicalize the scope keys the same way buildGraph canonicalizes holders/edges, so an
  // authored @player / @alias in STATE.present matches the graph nodes (agrees with the ports).
  const aliases = loadAliases(gameDir);
  const present = [...new Set(rawPresent.map((e) => canonId(e, aliases)))];
  const active = (state.get('active_branch') || 'main').trim() || 'main';

  // (RECALL-03) returning cast: a present entity that was ABSENT last turn arrives with its sensory
  // signature so narration can't default to faded generic memory. Only computed when the Director
  // supplies last turn's present set (opts.prevPresent); an NPC with no card is skipped.
  let returning = [];
  if (Array.isArray(opts.prevPresent)) {
    const prev = new Set(opts.prevPresent);
    const sigs = npcSignatures(gameDir);
    returning = present
      .filter((e) => !prev.has(e) && sigs.has(e))
      .map((e) => ({ id: e, ...sigs.get(e) }));
  }

  // (c) who-knows-what graph: relationship edges + committed knowledge rows.
  const graph = buildGraph(gameDir);
  const edges = graph.relationships.map((r) => ({ from: r.from, to: r.to }));
  const graphReached = graphWalk(edges, present, { maxHops, maxRows });

  // (d) scope filters + salience over the committed KNOWLEDGE rows the present cast owns.
  const inScope = new Set([...present, ...graphReached]);
  let known = graph.knows.filter((k) => inScope.has(k.holder));
  known = classFilter(known, { allowed, actorId });
  // B4: keep rows on the active branch, its ancestors (Director may pass the chain), and main.
  known = branchFilter(known, { active, ancestors: opts.ancestors || [] });
  known = dropSuperseded(known);
  known = known
    .map((k) => ({ ...k, _sal: salience({ impact: 0, reps: 0 }) }))
    .sort((a, b) => b._sal - a._sal);

  // (b) lexical context lines for the present cast (supporting tier), callback-ranked (RECALL-02) so a
  // line naming the focus / a called-back noun outranks a generic entity-only mention.
  const lexical = grepEntities(gameDir, present, { maxLines: opts.maxLines ?? 200 });
  const needles = [...present, ...(focus ? String(focus).split(/[\s,;|]+/).filter(Boolean) : []), ...(opts.nouns || [])];
  const supporting = rankMemories(lexical.map((h) => ({ text: `${h.file}: ${h.text}` })), needles)
    .map(({ _match, _score, ...it }) => it);

  // (e) tiered packet, char-budget trimmed. `focus` + `returning` are required (never dropped).
  const tiers = [
    { tier: 'focus', items: focus ? [{ text: focus }] : [] },
    ...(returning.length ? [{ tier: 'returning', items: returning.map((r) => ({
      text: `returning:${r.id} — ${[r.expression, r.speaks_about, r.temperament].filter(Boolean).join('; ')}`, id: r.id })) }] : []),
    { tier: 'known', items: known.map((k) => ({ text: `${k.holder} :: ${k.fact}`, class: k.class })) },
    { tier: 'relationships', items: graph.relationships.map((r) => ({ text: `${r.from} -> ${r.to}` })) },
    { tier: 'supporting', items: supporting },
  ];
  const { kept, omitted, chars } = budgetTrim(tiers, { maxChars, required: ['focus', 'returning'] });

  // B9: name absent source files so the caller can flag "incomplete data" instead of a silent
  // empty packet reading as "nothing to recall".
  const missing = [];
  for (const f of ['NPCS.md', 'KNOWLEDGE.md', 'THREADS.md', 'JOURNAL.md']) if (md.read(join(gameDir, f)) == null) missing.push(f);

  return {
    focus,
    present,
    returning: returning.map((r) => r.id),
    active_branch: active,
    graphReached,
    tiers: kept,
    omitted,
    chars,
    missing,
    sufficient: missing.length === 0,
    counts: { known: known.length, relationships: graph.relationships.length, lexical: lexical.length, returning: returning.length },
  };
}
