// clocks.mjs — deterministic world-sim counters/thresholds. Pure, no I/O.
// The model decides WHICH front to move and WHAT the fiction is; this decides WHETHER a
// counted trigger fires. Mirrors living-world C2b/C2d/C6 + timelines TIME-01/02.

import { medianDrift } from './resolution.mjs';

export const TIERS = ['low', 'med', 'high'];
const tierIdx = (t) => Math.max(0, TIERS.indexOf(String(t || 'low').toLowerCase()));

// Front/arc clock: advance one step; matures at >= max.
export function advanceClock({ clock = 0, max = 1 }) {
  const next = clock + 1;
  return { clock: next, matured: next >= max };
}

// Maturity outcome type by front tag (the narrated consequence stays the model's).
export function maturityOutcome(tag) {
  return ({ love: 'marriage', political: 'betrothal', rivalry: 'feud-or-vendetta',
    addiction: 'escalation', vice: 'escalation' })[String(tag || '').toLowerCase()] || 'resolve';
}

// NPC need-drift: an unmet axis rises one tier every `cadence` advancing turns.
export function needDrift(tier, turnsSinceMet, cadence = 4) {
  const steps = Math.floor(turnsSinceMet / cadence);
  return TIERS[Math.min(TIERS.length - 1, tierIdx(tier) + steps)];
}

// Desperation gate: need high AND dwell satisfied AND past cooldown.
export function desperationEligible({ needTiers = {}, turnsSinceLastMoved = 0, turnsSinceLastDesperate = Infinity, dwell = 3, cooldown = 5 }) {
  const needHigh = Object.values(needTiers).some((t) => tierIdx(t) >= tierIdx('high'));
  return needHigh && turnsSinceLastMoved >= dwell && turnsSinceLastDesperate >= cooldown;
}

// Close-ally test (routing input for desperate moves toward the hero's circle).
export function isCloseAlly({ affection = 0, trust = 0 }) {
  return affection >= 0.5 || trust >= 0.5;
}

// Ladder step eligible: axis threshold crossed AND clock matured (never instant), either direction.
export function ladderStep({ axis = 0, threshold = 0, clockMatured = false, dir = 'up' }) {
  if (!clockMatured) return false;
  return dir === 'up' ? axis >= threshold : axis < threshold;
}

// PACE-01 comfort-zone: curve+objective static >= window advancing turns AND no front matured/opened in it.
export function comfortZone({ curveStaticTurns = 0, arcStaticTurns = 0, frontMaturedOrOpenedInWindow = false, window = 12 }) {
  return curveStaticTurns >= window && arcStaticTurns >= window && !frontMaturedOrOpenedInWindow;
}

// Reward-famine dual: a comfort-zone window with no banked player gain.
export function rewardFamine({ comfortWindow = false, bankedGainInWindow = false }) {
  return comfortWindow && !bankedGainInWindow;
}

// PACE-02 move-variety: the forced move must differ from the prior two.
export function moveVarietyOk(category, lastTwo = []) {
  return !lastTwo.slice(-2).includes(category);
}

// Timeline per-track advancement: day_cursor += elapsed * rate (never decreases).
export function timelineAdvance({ day_cursor = 0, rate = 1, elapsed = 0 }) {
  return day_cursor + Math.max(0, elapsed) * rate;
}

// Inert-edge predicate (prunable): stale AND near-neutral on all axes.
export function isInertEdge({ turnsSinceChange = 0, axes = [], staleTurns = 30, neutral = 0.1 }) {
  return turnsSinceChange >= staleTurns && axes.every((v) => Math.abs(v) < neutral);
}

// --- Phase 20: famine-gates (CODE-01 OOC-only) — the "lazy default" detectors. ---
// Each takes counters the Director already tracks and returns WHETHER the lazy-default alarm is overdue.
// The model still decides the FIX (which reward, which NPC acts, which front to witness); code only flags.
// These act PRE-SHOW like PACE-01 — they never rewrite a locked stage-4 outcome.

// FAMINE-01 reward-famine: N advancing turns with no hero-favorable delta banked
// (DP gained, a thread resolved in the hero's favor, a relationship up, an opportunity won).
export function rewardStarved({ turnsSinceFavorable = 0, threshold = 5 }) {
  return turnsSinceFavorable >= threshold;
}

// FAMINE-03a lateral-tick streak: the same minimal C0 move-category `run` turns running
// (fires BEFORE PACE-01's ~12-turn comfort-zone window — closes the trough of cheap ticks).
export function lateralTickStreak({ recentCategories = [], run = 3 }) {
  if (recentCategories.length < run) return false;
  const tail = recentCategories.slice(-run);
  return tail.every((c) => c === tail[0]);
}

// FAMINE-03b paper-only advance: a front clock moved this turn but no front-id was cited in the
// shown scene ("advanced on paper, stalled in the chat").
export function paperOnlyAdvance({ frontMovedThisTurn = false, frontCitedInNarration = false }) {
  return frontMovedThisTurn && !frontCitedInNarration;
}

// FAMINE-04 NPC-initiative famine: a bonded (affection/trust >= 0.5), present NPC that has NOT been a
// move-subject (acted on its own goal) for `threshold` turns. Non-bonded / absent NPCs are exempt.
export function npcInitiativeFamine({ bonded = false, present = false, turnsSinceSubject = 0, threshold = 3 }) {
  return bonded && present && turnsSinceSubject >= threshold;
}

// FAMINE-05 worldsim drift: the roster produced zero committed NPC life-events
// (marriage/birth/death/post-change) for `threshold` advancing turns.
export function worldsimDrift({ turnsSinceLifeEvent = 0, threshold = 12 }) {
  return turnsSinceLifeEvent >= threshold;
}

// FAMINE-06 desperation overdue: the ceiling on the one-directional dwell/cooldown. A high need that has
// been desperation-ELIGIBLE (see desperationEligible) for `ceiling` turns without firing MUST now fire or
// de-escalate — a permanently-pending high need is the stagnation bug.
export function desperationOverdue({ eligible = false, turnsEligible = 0, ceiling = 2 }) {
  return eligible && turnsEligible >= ceiling;
}

// Aggregate: given the pre-extracted counters, return the set of fired famine signals (CODE-01 OOC).
// The one call the Director makes; the model supplies the counters (until the Bookkeeper extracts them,
// Phase 22). FAMINE-02 (median-drift) is degree-based and lives in resolution.mjs.
export function famineReport(inp = {}) {
  const fired = [];
  if (rewardStarved(inp.reward || {})) fired.push('reward-famine');
  if (medianDrift(inp.degrees || [], inp.medianRun || 3)) fired.push('median-drift');
  if (lateralTickStreak(inp.lateral || {})) fired.push('lateral-tick');
  if (paperOnlyAdvance(inp.paper || {})) fired.push('paper-only-advance');
  if (npcInitiativeFamine(inp.npc || {})) fired.push('npc-initiative-famine');
  if (worldsimDrift(inp.worldsim || {})) fired.push('worldsim-drift');
  if (desperationOverdue(inp.desperation || {})) fired.push('desperation-overdue');
  return fired;
}
