# File-ops — shared save-file procedures for rpg-sync & rpg-patchwork

The one place the risky file mechanics are stated once. Both
[`rpg-sync`](../SKILL.md) and [`rpg-patchwork`](../../rpg-patchwork/SKILL.md) link here so the
per-file reconcile keys, the archive protocol, and the 50-turn roll-up set don't drift between the two
skills. The engine's file contract is [`rpg-engine/references/state-files.md`](../../rpg-engine/references/state-files.md);
this doc is the *maintenance* view of it.

**Golden rule:** the turn log (`TURNS/` + `TURNS/book-*/`) is the source of truth. Projections re-derive
from it; the log never re-derives from a projection. On any disagreement, the log wins and `integrity`
drops to `unverified` until reconciled.

## 0. Backups (every "back up the game folder" step in sync / patchwork / migrate points here)

A backup must **never land inside the folder it copies** — otherwise the next backup copies the previous
one, which copied the one before it, and the save balloons (a real 18 MB save hit 1.5 GB this way).

1. **Destination — outside the campaign:** `games/.backups/<slug>/<skill>-<YYYYMMDD-HHMMSS>/`
   (sibling of the campaign folders; the apps' save list ignores it). Never `games/<slug>/.backups/`.
2. **Exclude** from the copy: `.backups/`, `.git/`, `.cache/` (derived, rebuildable), `TURNS.bak-*/`,
   `*.bak`. Windows: `robocopy "games\<slug>" "<dest>" /E /XD .backups .git .cache TURNS.bak-* /XF *.bak`
   (exit codes 0–7 = success). POSIX: `rsync -a --exclude=.backups --exclude=.git --exclude=.cache
   --exclude='TURNS.bak-*' --exclude='*.bak' games/<slug>/ <dest>/`.
3. **Verify:** file count in `<dest>` == file count in the source under the same exclusions. Mismatch →
   delete nothing, stop, report.
4. **Retention:** keep the newest 3 backups per campaign; prune older ones only after the new one verifies.
5. **Legacy nested backups** (a `games/<slug>/.backups/` from older skill versions): flatten once — copy the
   newest `.backups/<name>/` snapshot to `games/.backups/<slug>/<name>/` **with the same exclusions** (drops
   its nested copies), verify the count, then remove `games/<slug>/.backups/`. Nesting blows past Windows'
   260-char path limit, so delete it with `robocopy <empty-dir> "games\<slug>\.backups" /MIR` then
   `rd "games\<slug>\.backups"` (plain `rm`/`Remove-Item` fails on the deep paths).

## A. Per-file reconcile checklist

One row per projection file: its latest-wins key and the drift symptom to catch. `sync` owns the routine
pass; `patchwork` owns the heavy backlog (Book backfill, archive, deep merges).

| file | kind | latest-wins key | drift symptom to catch |
|---|---|---|---|
| `STATE.md` | rewrite-in-place | one row per field, highest-turn value | duplicate/contradictory keys; `world_date` moved backward; `last_turn`/`save_revision` disagree |
| `CHARACTER.md` | rewrite-in-place | current `world_date` projection | age/appearance frozen young; outgrown weaknesses kept; equipment dupes; `resources` ≠ STATE |
| `THREADS.md` | projection (always-loaded) | latest row per `id` | lost its table; sprawl >~20 open; resolved not moved; freeform sections |
| `SCENES.md` | projection | latest row per scene `id` | ≠1 `status=focused` row; STATE `scene/present/position` ≠ focused row; `last_turn` > STATE.last_turn; `closed` rows not archived |
| `RELATIONSHIPS.md` | projection | latest row per `source→target` pair | duplicate directed edges; stale edge after a committed change |
| `KNOWLEDGE.md` | projection | owner-scoped row; `valid_to` closes it | superseded belief still live; `valid_to`-closed rows not rolled up |
| `FACTIONS.md` / `GAZETTEER.md` | projection | genesis name is canon | a name/rank in STATE/CHARACTER that no longer matches here (canon-name drift) |
| `INDEX.md` | projection | entity-id → file/section | pointer resolves to a pre-rename name after canon normalization |
| `GM_SECRET.md` | projection — gm-secret | front clocks from committed `front` ops | clock desynced from the log. **Integrity check only — never surface the value.** |
| `DICE.md` | append-only ledger | `rng_cursor` = row count across active **+ every `book-*/DICE.md`** | frozen `rng_cursor` (silent determinism drift); DICE wins on disagreement |
| `CHRONICLE.md` | projection (always-loaded) | one Book entry per 50-turn block | a Book within 50 of `last_turn` missing; a `book-NN/` with no `_SUMMARY.md` → patchwork |

Not reconciled (deliberately): `PACKETS/` + `*-SHOWN.md` are validation-harness fixtures, not part of the
per-game contract — ignore them.

## B. Archive protocol (patchwork; the only path that can lose turn data)

Archiving a completed 50-turn block into `TURNS/book-NN/`:

1. **Back up** `games/<slug>/` first per §0 (outside the campaign folder) if no backup exists for today.
2. **Idempotency skip:** if `book-NN/` already holds all 50 turn files **and** a `_SUMMARY.md`, the block
   is done — skip it. Never re-copy, re-delete, or re-append its `CHRONICLE.md` entry (that would
   double-count).
3. **Copy** the 50 turn files into `book-NN/`.
4. **Verify count** = 50. On mismatch (fewer landed): **delete nothing** — restore the block from the
   backup, flag it, stop. A partial copy is never followed by a delete.
5. **Delete** the originals from active `TURNS/` only after the count verifies.
6. **Roll up** this block into `book-NN/`: `JOURNAL.md` + `DICE.md` rows, `valid_to`-closed `WORLD.md` +
   `KNOWLEDGE.md` rows, and `closed` `SCENES.md` rows. Current (`valid_to = —`) rows stay on the hot path.

Numbering stays monotonic; nothing leaves the log — it only moves off the hot path. Idempotent by
`[Tnnnn]`: applying the same roll-up twice must not double-count.

## C. 50-turn roll-up set (what moves to `book-NN/` at the boundary)

`JOURNAL.md`, `DICE.md`, `valid_to`-closed `WORLD.md`/`KNOWLEDGE.md` rows, `closed` `SCENES.md` rows, and
the two 20-turn **episodic digests** for the block (source turn ids + bounded excerpts; originals not
rewritten). Always-loaded files (`THREADS.md`, `CHRONICLE.md`) and current rows stay live.

## D. Damaged-turn recovery (missing / garbled turn envelopes)

When the damage is in the **log itself** — not just a projection — reconstruct only what the save can
still *prove*, flag the rest, and never invent a turn. This runs **before** any Book backfill: you cannot
summarize or archive a block that still has holes.

**Order of operations**

1. **STOP.** Do not narrate or advance on a damaged log.
2. **Back up** the game folder per §0 (outside the campaign folder) before any repair.
3. **Classify** the damage (table below) and log a `log-damage` row to
   [`rpg-audit`](../../rpg-audit/SKILL.md).
4. **Solve from redundancy**, in this priority order (first source that pins the value down wins):
   1. the turn's own **op block** (the machine-appliable truth; prose is secondary),
   2. **resource/track continuity** — `before + delta == after` chained across the two neighbors
      (`after` of N-1 and `before` of N+1 bracket a missing delta — *solved*, not guessed),
   3. **`JOURNAL.md`** deed row for that turn id (one per turn — what happened),
   4. **`DICE.md`** rows tagged with that turn id (rolls made),
   5. **`world_time_after`(N-1) == `world_time`(N+1)** bounds a lost timestamp,
   6. **`CHRONICLE.md`** / `book-NN/_SUMMARY.md` for archived blocks.
5. **Apply** the reconstructed envelope **idempotently** (keyed by `[Tnnnn]` — re-applying can't
   double-count) and set `integrity: unverified`.
6. **Report** what was restored vs. flagged. For anything the save cannot prove, offer a forward
   **`/correct`** (the player supplies what happened, recorded as a *new* turn) — never fabricate a past one.

**Damage classes**

| class | symptom | recovery |
|---|---|---|
| projection-only | turns intact, a derived/projection file is stale/missing | re-derive via [`rpg-sync`](../SKILL.md) — nothing lost |
| garbled op block | turn file has prose but no/corrupt `## Committed deltas` | reconstruct ops from the prose + both neighbors' before/after state |
| lost delta row | one resource/stat delta missing inside an otherwise-fine turn | solve `delta = after(N) − before(N)` from the neighbor chain (deterministic) |
| missing turn (gap) | numbering skips (0043 absent between 0042 and 0044) | rebuild the envelope from that id's JOURNAL deed + DICE rows + the time/resource bracket; if they pin it → restore; if not → **flag, do not fabricate** |
| content nowhere | no op, no deed, no dice, no neighbor constraint | **unrecoverable by machine** — mark the gap, keep `integrity: unverified`, tell the player, offer forward `/correct`. NEVER fabricate a past turn. NEVER invent mechanical deltas (resource changes, KNOWLEDGE edges, relationship updates) that the log cannot prove. |

**Irrecoverable deltas:** Truly irrecoverable mechanical deltas — resource changes, KNOWLEDGE rows,
RELATIONSHIPS edges from a missing turn whose op-block, JOURNAL deed, and neighbor-chain cannot pin the
delta — are acknowledged to the player as a gap in the record and handled by a forward `/correct` that the
player supplies. The game continues from a known state, gap noted. No past turn is ever written to bridge
the gap.

**Hard boundary.** Numbering stays consecutive — never renumber to paper over a gap. Never delete a damaged
original you have not both **recovered** and **backed up**. A major event that exists nowhere in the save is
not reconstructable: flag it, never invent it. All five of patchwork's archive safety rails (§B) still apply.
