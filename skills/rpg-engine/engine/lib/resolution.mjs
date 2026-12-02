// resolution.mjs — deterministic resolution math (margin/degree, capability, harm, DP).
// Pure, no I/O. The MODEL supplies the inputs (which terms engage, the 0-5 ratings, the +/-3
// situational, the 0-1 reward factors); this computes the numbers. Mirrors the engine's
// base formula family — the 7 genre families are coefficient swaps over the same math.

// Default weights (a GDC may override per campaign).
export const DEFAULT_CAP_W = { a: 1, s: 1, x: 1, prep: 0.5, info: 0.5 };
export const DEFAULT_REWARD_W = { sig: 1, risk: 1, disc: 1, cons: 1, mastery: 1 };
export const DEFAULT_HARM_W = { harm: 1, resist: 1, pressure: 1 };

// Weighted capability sum over rated 0-5 terms. Only pass the terms that engage.
export function capability(terms = {}, w = DEFAULT_CAP_W) {
  const { a = 0, s = 0, x = 0, prep = 0, info = 0 } = terms;
  return w.a * a + w.s * s + w.x * x + w.prep * prep + w.info * info;
}

// margin = RESULT - T, where RESULT = dice + capability + situational. Returns the band too.
export function check({ dice = 0, capability: cap = 0, situational = 0, T = 0 }) {
  const result = dice + cap + situational;
  const margin = result - T;
  return { result, margin, degree: degreeOf(margin) };
}

export function degreeOf(margin) {
  if (margin >= 5) return 'exceptional';
  if (margin >= 0) return 'full';
  if (margin >= -3) return 'partial';        // success-at-cost when the fiction supports it
  return 'failure';                           // catastrophic only if the death/harm profile permits
}

// FAMINE-02 median-drift (CODE-01 OOC): the last `run` resolved degrees are all 'partial' — the
// success-at-cost median sink, where every uncertain roll collapses to the soft middle. No roll may
// resolve to 'partial' `run` turns in a row. Pre-show flag only; never rewrites a locked outcome.
export function medianDrift(degrees = [], run = 3) {
  if (degrees.length < run) return false;
  return degrees.slice(-run).every((d) => d === 'partial');
}

// Harm = max(0, w.harm*raw - w.resist*resistance + w.pressure*pressure).
export function harm({ raw = 0, resistance = 0, pressure = 0 }, w = DEFAULT_HARM_W) {
  return Math.max(0, w.harm * raw - w.resist * resistance + w.pressure * pressure);
}

// RewardDP = weighted sum of 0-1 factors. Factors come from the model's judgment.
export function rewardDP(factors = {}, w = DEFAULT_REWARD_W) {
  const { sig = 0, risk = 0, disc = 0, cons = 0, mastery = 0 } = factors;
  return w.sig * sig + w.risk * risk + w.disc * disc + w.cons * cons + w.mastery * mastery;
}

// Advancement costs (portable defaults; GDC may override). r = current rank/tier (0-based).
export function advancementCost(kind, r = 0) {
  switch (kind) {
    case 'skill': return 2 + 2 * r;
    case 'attribute': return 6 + 4 * r;
    case 'specialization': return 3 + 3 * r;
    case 'ability': return [4, 8, 14, 22][Math.min(r, 3)];
    default: throw new Error(`unknown advancement kind '${kind}'`);
  }
}

// Can the purchase happen? Returns {ok, cost, shortfall}. Prereq check stays with the model.
export function afford(kind, r, dp) {
  const cost = advancementCost(kind, r);
  return { ok: dp >= cost, cost, shortfall: Math.max(0, cost - dp) };
}
