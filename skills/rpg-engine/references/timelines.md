# Timelines — parallel tracks advancing at different rates (within one life)

Some scenes run **concurrently at different rates**: a 60:1 temporal-training field where one external
hour contains one internal year, a dream/vision, a message in transit, an off-world expedition. Each is
a **timeline**: its own clock, advancing on its own rate, reconciling at a defined join. This is
distinct from **branches** ([`branches.md`](./branches.md)) — a branch is *which life is canon*; a
timeline is *a clock running in parallel within the same life*. Single-track play ignores this file:
**absent `timeline` tag = the anchor track**, so nothing changes.

Reuses existing idioms: the front-clock lifecycle (`living-world.md` C2b — a join is a maturity),
pure-until-commit (`turn-loop.md` Stage 9), world-news surfacing (Stage 6).

## Schema
- **`STATE.live_timeline: <id>`** — the one timeline that takes player turns right now. Default/absent = anchor.
- **Timelines register** — a `## Timelines` block in `GM_SECRET.md`:

  ```markdown
  ## Timelines
  | timeline | anchor | rate | day_cursor | status | join |
  |---|---|---|---|---|---|
  | palace | — | 1:1 | 6192 | live | — |
  | temporal-yard | palace | 60:1 | 6557 | running | field-close → palace |
  ```
  `rate` is track:anchor (`60:1` = 60 track-days per anchor-day). `status`: live | running | joined | retired.

- A scene/turn is stamped `timeline: <id>` (absent = anchor).

## The rules

### TIME-01 — Independent advancement (per-track clock)
Each timeline advances **its own `day_cursor` by its own `rate`** when its scenes resolve. Aging,
`need:` drift, and front clocks tick on the timeline the event belongs to — so a year passes for the
occupants of a 60:1 yard while one hour passes at the anchor. The anchor's `absolute_day` is NOT
advanced by a non-anchor track's internal time until the join (TIME-02). Only `STATE.live_timeline`
takes player input; other `running` tracks advance in **Stage 6/7 background** at their rate and
surface via the world-news/`KNOWLEDGE.md` channel — never silently.

### TIME-02 — Join = reconcile-at-maturity
A timeline declares a `join` target + condition. When the condition fires (the field closes, the
expedition returns), the engine performs a **reconcile commit** — this IS a front maturity whose
consequence is "merge state back":
1. Carry the track's **outcomes** into the anchor as committed `[Tnnnn]` deltas — skills gained, bonds
   formed (`RELATIONSHIPS.md`), injuries, items, `need:` changes, ages advanced for the track's occupants.
2. Advance the anchor by the **anchor-equivalent** elapsed time only (one hour, not the internal year).
3. Set the track `status: joined` → `retired`; `STATE.live_timeline` returns to the anchor.
Idempotent on replay (keyed `[Tnnnn]`, like every maturity) — a replayed reconcile `set`-overwrites,
never double-merges.

## Commands
(`/track`, NOT `/timeline` — the latter is the existing chronological-spine VIEW in `commands.md`.)
- `/track new <id> rate=<n:1> join=<target>:<condition>` — open a parallel track.
- `/track switch <id>` — set which track takes player turns (`live_timeline`).
- `/track join <id>` — fire the reconcile early; `/track list` — show the register.

## Migration (single-track saves)
Pure default forward-fill: absent `timeline` tag ⇒ the single anchor track `1:1`; absent
`STATE.live_timeline` ⇒ that anchor. No history rewrite; single-track campaigns are unaffected. A save
that hand-stacked concurrent `scene`/`position`/`present` entries (the symptom) is reconciled once by
assigning each stacked scene its `timeline:` id and the anchor its `1:1` rate.
