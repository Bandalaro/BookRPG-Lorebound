// prng.mjs — seeded deterministic RNG (Mulberry32), mirrors the real engine's prng.ts.
// Pure, no I/O. Reproducible: same (seed, cursor) always yields the same roll, so rolls
// are replayable and auditable. The RNG stream is a sequence of floats; each die consumes one.
// rng_cursor = number of floats drawn so far.

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Deterministic seed from a campaign string (locked into the GDC in the real engine).
export function seedFrom(str) {
  let h = 2166136261 >>> 0;
  const s = String(str);
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

// One die of `sides`, consuming one float from the stream positioned at `cursor`.
export function dieAt(seed, cursor, sides = 6) {
  const rng = mulberry32(seed);
  for (let i = 0; i < cursor; i++) rng();          // skip consumed draws (replay-safe)
  return 1 + Math.floor(rng() * sides);
}

// Roll N dice of `sides` starting at `cursor`. Returns {dice, sum, nextCursor}.
export function roll(seed, cursor, n = 2, sides = 6) {
  const rng = mulberry32(seed);
  for (let i = 0; i < cursor; i++) rng();
  const dice = [];
  for (let i = 0; i < n; i++) dice.push(1 + Math.floor(rng() * sides));
  return { dice, sum: dice.reduce((a, b) => a + b, 0), nextCursor: cursor + n };
}
