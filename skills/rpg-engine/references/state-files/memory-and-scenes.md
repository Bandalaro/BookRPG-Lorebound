# Memory & scenes state files

> Split from state-files.md (Phase 18). JOURNAL.md, THREADS.md, SCENES.md, CHRONICLE.md.

## JOURNAL.md  (hero's deed log + episodic memory — salience-ranked recall)

The hero's chronicle: **every committed PLAY turn appends one deed row** (what the hero did + the
committed outcome) so the player can review past actions. It doubles as episodic memory for recall AND as
the **turn table-of-contents**: rows are appended in turn order and never reordered, so to find a scene
("where the hero first met the duke") you scan the deeds, read the `turn` id, and open that `TURNS/<NNNN>.md`.
Keep the on-disk rows chronological/append-only; apply the salience ranking only when *recalling*, not by
re-sorting the file.

```markdown
# JOURNAL
| turn | world_date | salience | class | deed / memory |
|---|---|---|---|---|
| T0007 | Year 312, Frost 14 | 0.5 | player-visible | Vess pulled the rusted lever; the gate rose halfway. |
| T0003 | Year 312, Frost 14 | 0.7 | player-visible | Vess barred the east door against the patrol. |
| T0000 | Year 312, Frost 14 | 0.6 | character-known | Elowen pressed the sealed letter into Vess's hand. |
```

Salience: consequential beats (decision, harm, help, promise, discovery, relationship change) start
~0.6; +0.03 per unit of impact, +0.02 per repetition, capped at 1. For recall, rank by
`salience / (1 + months_since)` and by relevance to the current scene.

> **Episodic digest (every 20 committed turns).** Beneath the 50-turn CHRONICLE Book there is a finer
> recall tier: every 20 committed turns, derive a short digest of that block that stores the **source
> memory ids** (the `turn` rows it covers) + bounded excerpts. The originals stay intact and are NOT
> rewritten — no semantic resolution, no reordering; the digest is an additional pointer the episodic
> route can recall cheaply without re-reading 20 turns. Keep digests with `CHRONICLE.md` or in
> `JOURNAL.md` as marked digest rows.

---

## THREADS.md  (open narrative threads — always in recall, never decays)

The continuity spine. A **mutable** ledger of every narrative loop that is open but not yet paid off:
promises made, debts owed, mysteries raised, foreshadowing planted, Chekhov's guns loaded, deadlines
ticking the hero knows about. Distinct from `GM_SECRET.md` fronts (hidden/director-side) and from
`JOURNAL.md` (decaying episodic memory). This file is read **every turn** and never ages out, so a
thread opened long ago still surfaces when it should pay off. Opening, advancing, and resolving a thread
are committed deltas with `[Tnnnn]` provenance like any other.

```markdown
# THREADS   (open narrative loops; always loaded; latest row per id wins)
| id | status | opened | owed / payoff (what still has to happen) | last_touched |
|---|---|---|---|---|
| thread:forged-seal | open | T0000 | Vess must clear her name before the covenant proves the seal is hers | T0007 |
| thread:elowen-debt | advancing | T0002 | Vess owes Elowen a return favor; Elowen will call it in | T0005 |

## Resolved  (retired threads — one line each, kept for continuity)
| id | opened | resolved | outcome |
|---|---|---|---|
| thread:barred-door | T0003 | T0006 | The east door was forced; patrol lost the trail. |
```

- `status`: `open` (planted, untouched) | `advancing` (moved this chapter) | `resolved` (paid off →
  move the row to `## Resolved`). A thread goes stale if `open` for many turns with no movement — the
  Director should either advance or deliberately retire it, not silently drop it.
- Keep it SMALL: only loops that still owe a payoff. Fully-resolved threads live as one line under
  `## Resolved`. **hard cap: 20 open rows.** On the 21st open, the Director must merge-or-retire the
  stalest related thread before opening a new one — do not let the file exceed 20 open rows.
  rpg-sync flags sprawl past 20; rpg-patchwork handles heavy merges.

---

## SCENES.md  (live scene registry — one row per open scene)

SCENES.md is the parallel-scene registry. It tracks every simultaneously open scene as one row. STATE.md's `scene` / `present` / `position` keys always describe only the focused scene (the scene currently narrated); SCENES.md holds the full set. See [`parallel-scenes.md`](../parallel-scenes.md) for the full spec.

```markdown
# SCENES   (live scene registry — one row per open scene; focused scene = STATE.scene)
| id | label | location | participants | local_day | local_date | status | opened | last_turn | position |
|---|---|---|---|---|---|---|---|---|---|
| scene:chapel | A | the drowned chapel, east nave | @protagonist, npc:elowen | 8774 | "Year 312, Frost 14, 09:40" | focused | T0000 | T0007 | crouched behind the font |
| scene:gatehouse | B | the north gatehouse | npc:warden, npc:patrol-captain | 8774 | "Year 312, Frost 14, 09:38" | live | T0005 | T0006 | |
# id: stable slug (e.g. scene:chapel). Used by ops to target a specific scene.
# status: focused (currently narrated) | live (open, not narrated) | closed (ended; row kept for provenance).
# local_day: numeric, same unit as absolute_day. Advances independently per scene via scene-set op.
# position: hero sub-location within this scene (mirrors STATE.position). Empty when hero is not present.
#   scene-focus reads this cell to restore STATE.position on switch-back.
# scene / present / position in STATE.md always describe the FOCUSED scene only.
#   Non-focused live scenes tracked in SCENES.md exclusively.
# scene-focus op updates all three STATE fields atomically on every scene switch.
# Zero rows = no parallel scenes = no multi-scene behavior.
```

- `status`: `focused` (currently narrated to the player) | `live` (open but not the current narration focus) | `closed` (scene ended; row kept for provenance; rolled to book-NN at the 50-turn boundary like other projection rows). Exactly one row carries status=focused at any moment.

Created at P6 init with an empty table (no rows). The Bookkeeper always has a file to check. Zero rows = no parallel scenes = no multi-scene behavior.

---

## CHRONICLE.md  (one summary per 50-turn Book — long-campaign recall)

Every time a 50-turn **Book** completes (T0049, T0099, T0149, …) the Bookkeeper appends ONE compact Book
summary here (preserving event and entity IDs) and archives that block's turn files to `TURNS/book-NN/`
(see Book archiving above). This keeps the recall window bounded without rescanning all of `TURNS/`.
Summaries compress prose only — **never drop** exact quantities, irreversible facts, active obligations,
knowledge provenance, open `THREADS.md` ids, or pending choices. Summarizing/archiving does NOT authorize
deleting the turn files (they move to `TURNS/book-NN/`).

```markdown
# CHRONICLE
## Book 1 (T0000-T0049) — Year 312, Frost → Thaw
- Vess fled the covenant with the forged seal [T0000]; barred in at the drowned chapel [T0003-T0007].
- Reached Greyhold, bought passage with the sealed letter [T0021]; Elowen named her heir [T0044].
- Standing: house:renn wary (+); warden-hunt front matured and spent [T0038].
- Open at Book close: thread:forged-seal, thread:elowen-debt (see THREADS.md).
```

Each Book summary ends with a one-line pointer to the threads still open at that Book's close, so the
through-line is never lost between Books.

---

