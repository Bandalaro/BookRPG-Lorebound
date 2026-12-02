// spine.mjs — the single-writer commit barrier (invariant I2).
//
// Reads and subagent proposals parallelize freely (actor fan-out, verifier panel). The WRITE
// does not: every commit funnels through one serialized chain so the next turn can't resolve
// until the prior turn is projected (integrity.md:153 "resolution may not race the save").
// The only writer is the committer here, via api.replay --write (the BOOK-01 projection trigger,
// idempotent by turn_id — re-apply after a crash is a no-op, invariant I4).
import * as api from '../engine/api.mjs';

// A process-wide serialization chain. `serialize(fn)` runs fn after every previously-queued
// write settles, so two concurrent callers never execute their critical sections at once.
let chain = Promise.resolve();
export function serialize(fn) {
  const result = chain.then(fn, fn);     // run regardless of whether the prior write resolved or rejected
  chain = result.then(() => {}, () => {}); // keep the chain alive past an error
  return result;
}

// commit — the sole writer. Serialized barrier; projects the turn log into STATE + cache.
export function commit(gameDir, { otelTurn } = {}) {
  const doCommit = () => api.replay(gameDir, { write: true });
  return serialize(() => (otelTurn ? otelTurn.tool('commit', doCommit) : doCommit()));
}
