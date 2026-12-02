#!/usr/bin/env node
// replay.mjs — Phase 2: record-replay golden harness (deterministic tier).
//
// Replays a recorded campaign (the model's committed decisions) through the LIVE engine with
// ZERO model calls, and asserts the engine projects it to a byte-identical STATE hash. This is
// the CI safety net: any change to foldLog/deriveLedgers/reconcile that shifts committed state
// fails here. Run: `node test/replay.mjs [golden.json]`. Regenerate the pin with PIN=1.
//
// Three tiers (plan §Phase 2):
//   - deterministic (GATES): STATE.md sha256 + nine-stage trajectory + contiguous turns.
//   - load-bearing facts (GATES): each recorded narration contains-all its required facts.
//   - tone (STUB, non-gating): an LLM judge needs a live model — left advisory, never gates
//     inside judge variance. Wire it to orchestrator/agent.mjs once a live turn driver exists.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as api from '../api.mjs';

// The canonical nine-stage loop (SKILL.md / CLAUDE.md). The golden's trajectory must equal this.
export const STAGES = ['director', 'context', 'actor', 'resolution', 'narration', 'world-sim', 'story-fronts', 'memory', 'commit'];
const here = dirname(fileURLToPath(import.meta.url));
const goldenDir = join(here, 'golden');   // co-located, tracked (validation/ is gitignored, not shipped)

export function loadGolden(name) {
  return JSON.parse(readFileSync(join(goldenDir, name), 'utf8'));
}

// Replay a golden offline: write each recorded turn, project via the live engine, hash STATE.
export function replayGolden(golden) {
  const root = mkdtempSync(join(tmpdir(), 'rpg-replay-'));
  try {
    const g = join(root, 'game');
    mkdirSync(join(g, 'TURNS'), { recursive: true });
    writeFileSync(join(g, 'STATE.md'), golden.initialState.join('\n') + '\n');

    // trajectory tier: the recorded loop shape is the canonical nine stages, in order
    assert.deepEqual(golden.stages, STAGES, 'trajectory: golden stages = canonical nine, in order');

    // write every recorded turn (the model's committed ops) — NO model call happens here
    golden.turns.forEach((t, i) => {
      assert.equal(t.id, `T${String(i + 1).padStart(4, '0')}`, `turns contiguous (expected T${String(i + 1).padStart(4, '0')}, got ${t.id})`);
      writeFileSync(join(g, 'TURNS', `${t.id}.md`), t.lines.join('\n') + '\n');
    });

    // the LIVE engine projects the recorded op log into STATE (+ disposable cache)
    const r = api.replay(g, { write: true });
    assert.notEqual(r.ok, false, 'replay projected the recorded log without malformed ops');

    const state = readFileSync(join(g, 'STATE.md'), 'utf8');
    const hash = createHash('sha256').update(state).digest('hex');

    // load-bearing facts tier (contains-all over the recorded narration)
    const factMisses = [];
    for (const t of golden.turns) for (const f of t.facts || []) {
      if (t.narration && !t.narration.toLowerCase().includes(f.toLowerCase())) factMisses.push(`${t.id}:${f}`);
    }

    // tone tier — STUB. An LLM judge is non-deterministic and needs a live model; never gate here.
    const toneTier = { skipped: true, reason: 'LLM tone judge needs a live model — advisory, non-gating (see header)' };

    return { hash, state, factMisses, toneTier };
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

// CLI / CI entry. Exits nonzero on any deterministic-tier failure (assert throws).
if (process.argv[1]?.endsWith('replay.mjs')) {
  const golden = loadGolden(process.argv[2] || 'ashes-5.json');
  const res = replayGolden(golden);

  if (process.env.PIN || !golden.expectedStateHash) {
    process.stdout.write(`computed STATE hash: ${res.hash}\n`);
    if (!golden.expectedStateHash) {
      process.stdout.write('UNPINNED — set "expectedStateHash" in the golden to the value above, then re-run.\n');
      process.exit(2);
    }
  }
  assert.equal(res.hash, golden.expectedStateHash, 'deterministic tier: STATE hash matches the pinned golden (0 model calls)');
  assert.equal(res.factMisses.length, 0, 'load-bearing facts present in recorded narration: ' + res.factMisses.join(', '));
  process.stdout.write(`replay OK — ${golden.name}: ${golden.turns.length} turns → byte-identical STATE hash, 0 model calls; tone tier skipped (advisory)\n`);
}
