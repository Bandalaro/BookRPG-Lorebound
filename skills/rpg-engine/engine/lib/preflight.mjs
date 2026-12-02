// Read-only entry point: structural correctness is not evidence of good gameplay.
import { validate } from './validate.mjs';
import { compare } from './project.mjs';
import { famineScan } from './famine.mjs';
import { experienceReport } from './experience.mjs';

export function preflight(gameDir) {
  const structural = validate(gameDir);
  const projection = compare(gameDir);
  const liveness = famineScan(gameDir);
  const experience = experienceReport(gameDir);
  const blocked = structural.errors.length > 0 || projection.drift.length > 0;
  return {
    status: blocked ? 'blocked' : 'review-required',
    structuralReady: !blocked,
    structural,
    projection,
    liveness,
    experience,
    requiredReview: [
      ...experience.signals.map(item => ({ kind: 'genre', ...item })),
      ...experience.insufficient.map(reason => ({ kind: 'genre-coverage-gap', reason,
        action: 'Read original brief, current arc and actual scenes; do not infer preferred activities from content rating.' })),
      { kind: 'genre-fidelity', action: 'Compare requested experience to enacted scenes and upcoming encounters; verify tags against behavior, not labels.' },
      ...liveness.fired.map(signal => ({ kind: 'signal', signal,
        action: 'Inspect cited history; choose a causal response before locking the next outcome.' })),
      ...liveness.insufficient.map(reason => ({ kind: 'coverage-gap', reason,
        action: 'Read the relevant source rows/recent scenes; unknown is not a pass.' })),
      { kind: 'scene', action: 'Check actual NPC initiative, distinct emotion, visible advancement, and the next unchosen HERO action.' },
      { kind: 'payoff', action: 'For an earned reward, show usable benefit now and cite every restriction; a keyword hit does not prove adequacy.' },
    ],
  };
}
