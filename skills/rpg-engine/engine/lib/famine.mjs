// famine.mjs — the EXECUTION layer for the Phase-20 famine-gates. Read-only, deterministic.
// Connects the parts: extracts the counters the detectors need from the committed op log (Phase 22
// `foldLog`/`deriveRows`), the per-turn resolution/move tags, the NPCS need tiers, and the present-cast
// packet (Phase 21 `assemble`), then runs `famineReport` (Phase 20). CODE-01: OOC Director-only.
// §7: a signal whose required tag is absent in THIS save is listed `insufficient`, never fabricated.
import { famineReport } from './clocks.mjs';
import { foldLog, parseEnvelope } from './project.mjs';
import { deriveRows } from './derive.mjs';
import { assemble } from './recall.mjs';
import { join } from 'node:path';
import * as md from './md.mjs';

const LIFE_EVENT = /marr|wed|betroth|\bbirth\b|\bchild\b|\bborn\b|died|death|funeral|widow/i;
const FAVORABLE = /\bdp\b|reward|gained|boon|opportunity|resolved|promoted|\bwon\b|ally\b|uplift/i;
const HERO = '@protagonist';

export function famineScan(gameDir, opts = {}) {
  const turns = md.listTurnFiles(gameDir).filter((t) => t.num > 0 && !t.misnamed).sort((a, b) => a.num - b.num);
  const log = [];
  for (const t of turns) { const text = md.read(t.path); if (text != null) log.push(parseEnvelope(text, t.num)); }
  const { ops, byTarget } = foldLog(log);
  const last = turns.length ? turns[turns.length - 1].num : 0;
  const packet = assemble(gameDir, opts);
  const present = packet.present || [];
  const turnOf = (o) => md.asInt(o.turn) ?? 0;
  const sinceMatch = (re) => {
    const hits = ops.filter((o) => re.test(`${o.target} ${o.value}`)).map(turnOf);
    return hits.length ? last - Math.max(...hits) : last;
  };

  // per-turn tags the model may emit (resolved degree, C0 move-category)
  const degrees = log.map((t) => String(t.resolution?.degree || '').toLowerCase()).filter(Boolean);
  const categories = log.map((t) => String(t.close?.move_category || t.env?.move_category || '').trim()).filter(Boolean);

  // bonded present NPCs (derived RELATIONSHIPS edges toward the hero)
  const rel = deriveRows(byTarget).rel;
  const bonded = new Set(rel.filter((e) => e.tgt === HERO && ((+e.axes.affection || 0) >= 0.5 || (+e.axes.trust || 0) >= 0.5)).map((e) => e.src));
  const presentBonded = present.map(p => p.startsWith('npc:') ? p.split('@')[0] : p).filter(p => bonded.has(p));
  // Mentioning someone, updating affection, or recording the hero's visit is not NPC initiative.
  // A Close tag names the NPC who ACTED on their own goal; absence means unknown history.
  const subjectTurns = (npc) => log.filter(t => String(t.close.npc_initiative || '').split(',').map(s => s.trim()).includes(npc)).map(t => t.num);
  const subjectTurn = (npc) => { const hits = subjectTurns(npc); return hits.length ? Math.max(...hits) : 0; };
  const validInitiative = t => /^(?:none|npc:[\w-]+(?:\s*,\s*npc:[\w-]+)*)$/.test(String(t.close.npc_initiative || '').trim());
  const initiativeCovered = log.length > 0 && log.slice(-3).every(validInitiative);
  const npc = presentBonded.length
    ? { bonded: true, present: initiativeCovered, turnsSinceSubject: Math.max(...presentBonded.map((p) => last - subjectTurn(p))) }
    : { bonded: false };

  // desperation eligibility (NPCS high need + no recent desperation op)
  const npcsText = md.read(join(gameDir, 'NPCS.md'));
  let desperation = {};
  if (npcsText != null) {
    const hasHigh = /need:[^\n]*high/i.test(npcsText);
    const despTurns = ops.filter((o) => /desperat/i.test(String(o.value))).map(turnOf);
    desperation = { eligible: hasHigh, turnsEligible: hasHigh ? (despTurns.length ? last - Math.max(...despTurns) : last) : 0, ceiling: 2 };
  }

  const counters = {
    reward: { turnsSinceFavorable: sinceMatch(FAVORABLE) },
    worldsim: { turnsSinceLifeEvent: sinceMatch(LIFE_EVENT) },
    degrees,
    lateral: { recentCategories: categories },
    npc,
    desperation,
  };

  const insufficient = [];
  if (!degrees.length) insufficient.push('median-drift — turns carry no resolved `degree` tag');
  if (!categories.length) insufficient.push('lateral-tick — turns carry no `move_category` tag');
  if (!rel.length) insufficient.push('npc-initiative — no RELATIONSHIPS ops to derive bonds');
  if (!initiativeCovered) insufficient.push('npc-initiative — recent turns lack explicit npc_initiative evidence; mentions do not count');
  if (log.slice(-3).some(t => !String(t.close.move_category || t.env.move_category || '').trim())) insufficient.push('lateral-tick — recent move_category coverage is partial');
  if (npcsText == null) insufficient.push('desperation-overdue — no NPCS need tiers to derive eligibility');
  insufficient.push('paper-only-advance — Verifier-side (needs the shown-scene front citation)');

  // B9: a needed source file absent on disk degrades silently otherwise — name the gaps so the
  // caller can surface "incomplete data" rather than treating a missing file as "no signal".
  const missing = [];
  for (const f of ['NPCS.md', 'THREADS.md', 'JOURNAL.md']) if (md.read(join(gameDir, f)) == null) missing.push(f);
  // paper-only is always a manual scene check; never advertise complete coverage merely because
  // files exist. Keep heuristic signals useful, but distinguish evidence from a green certificate.
  const sufficient = missing.length === 0 && insufficient.length === 0;

  return { last, present, returning: packet.returning, fired: famineReport(counters), counters, insufficient, missing, sufficient };
}
