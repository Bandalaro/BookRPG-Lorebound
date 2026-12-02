// verifier.mjs — Phase 3: the Verifier panel (integrity.md §9 pre-show checklist, fanned out).
//
// Fixes the engine's own admission (integrity.md:271) that a same-context self-check rationalizes
// its own draft. Each §9 dimension runs as an INDEPENDENT fresh-context subagent — no dimension
// sees another's reasoning (structural). A deterministic pre-pass runs first because code can't
// rationalize: the A22 canary check + the api.query who-knows-what firewall (GATE-0 cite-the-row).
//
// Repair is the engine's ONE bounded prose-only pass (integrity.md "bounded repair contract"):
// re-draft once, re-run the panel once; if it still fails, WITHHOLD the draft (A24). The panel
// NEVER unlocks, re-rolls, or re-derives a stage-4 mechanic (A23) — it only reads and re-drafts prose.
import * as api from '../engine/api.mjs';

// The §9 lenses, one fresh-context subagent each. Verdict protocol: reply "PASS" or "FAIL: <why>".
export const DIMENSIONS = [
  { key: 'agency', system: 'You are a fresh-context RPG Verifier checking ONE thing: player agency (integrity.md §9a / NARR-05/06). FAIL if the draft authors the hero\'s voluntary action, belief, or feeling; narrates past the hero\'s next voluntary decision; vetoes/stalls/resets an authorized choice (NARR-06); or reads like an out-of-scene analyst (commentator firewall). Reply exactly "PASS" or "FAIL: <reason>".' },
  { key: 'leak', system: 'You are a fresh-context RPG Verifier checking ONE thing: information leaks (integrity.md §9b, GATE-0). FAIL if any NPC line uses knowledge that NPC has no owned row for, if gm-secret/off-screen material surfaces, or if unestablished canon is asserted. Reply exactly "PASS" or "FAIL: <reason>".' },
  { key: 'flatness', system: 'You are a fresh-context RPG Verifier checking ONE thing: named-emotion flatness (integrity.md §9 NARR-08). FAIL if the narrator states a character\'s emotion as a flat verdict ("she was angry", "he felt afraid") in place of showing it in two+ registers. Reply exactly "PASS" or "FAIL: <reason>".' },
  { key: 'arc', system: 'You are a fresh-context RPG Verifier checking ONE thing: arc/front movement. FAIL if the beat is paper-only (a front/clock advanced in state but nothing in the shown prose enacts it). Reply exactly "PASS" or "FAIL: <reason>".' },
  { key: 'pacing', system: 'You are a fresh-context RPG Verifier checking ONE thing: pacing. FAIL if the beat stalls (no concrete world move, lateral repetition, or a consent/permission loop). Reply exactly "PASS" or "FAIL: <reason>".' },
];

const verdictPass = (r) => !r.refusal && /^\s*PASS\b/i.test(r.text || '');

// Deterministic pre-pass — code, not an LLM. Catches the canary (A22) and omniscience leaks via
// the who-knows-what graph (api.query). `claims` = [{ holder, fact }] the draft has NPCs voice.
export function deterministicLeakFindings(gameDir, { draft = '', claims = [], canary } = {}) {
  const findings = [];
  if (canary && draft.includes(canary)) findings.push({ dim: 'leak', kind: 'canary', detail: 'gm-secret canary present in draft (A22)' });
  for (const c of claims) {
    if (!api.query(gameDir, { holder: c.holder, fact: c.fact }).known) {
      findings.push({ dim: 'leak', kind: 'omniscience', detail: `${c.holder} has no owned row for "${c.fact}" (GATE-0)` });
    }
  }
  return findings;
}

// Run the full panel once (deterministic pre-pass + fresh-context LLM dimensions, in parallel).
export async function verifyPanel({ gameDir, draft, claims = [], canary, context = '', callAgent, model, otelTurn }) {
  if (typeof callAgent !== 'function') throw new Error('verifyPanel: callAgent required (inject the model boundary)');
  const det = deterministicLeakFindings(gameDir, { draft, claims, canary });
  const llm = await Promise.all(DIMENSIONS.map(async (d) => {
    const r = await callAgent({ role: `verify-${d.key}`, model, system: d.system, user: `CONTEXT:\n${context}\n\nDRAFT:\n${draft}`, otelTurn });
    return verdictPass(r) ? null : { dim: d.key, kind: 'critique', detail: r.refusal ? 'verifier refused — fail-safe' : (r.text || '').trim() };
  }));
  const findings = [...det, ...llm.filter(Boolean)];
  return { pass: findings.length === 0, findings };
}

// verifyAndRepair — the full stage-5 gate: panel → ONE bounded prose-only repair → panel → withhold.
// `redraft({ draft, findings })` is a PROSE-ONLY re-draft the caller supplies (it must not touch
// stage-4 mechanics). Returns { published, draft, repaired, findings }. published:false ⇒ withhold (A24).
export async function verifyAndRepair({ gameDir, draft, claims = [], canary, context = '', callAgent, redraft, model, otelTurn }) {
  const first = await verifyPanel({ gameDir, draft, claims, canary, context, callAgent, model, otelTurn });
  if (first.pass) return { published: true, draft, repaired: false, findings: [] };
  if (typeof redraft !== 'function') return { published: false, draft: null, repaired: false, findings: first.findings };

  // ONE attempt only (bounded repair contract). Prose-only: no mechanic is unlocked here.
  const fixed = await redraft({ draft, findings: first.findings });
  const second = await verifyPanel({ gameDir, draft: fixed, claims, canary, context, callAgent, model, otelTurn });
  if (second.pass) return { published: true, draft: fixed, repaired: true, findings: [] };
  return { published: false, draft: null, repaired: true, findings: second.findings }; // persistent failure → withhold
}
