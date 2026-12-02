---
name: rpg-patchwork
description: Deep retroactive repair for a drifted rpg-engine save — backfill every missing CHRONICLE Book summary and TURNS/book-NN/_SUMMARY.md from the turn log, archive un-archived turn blocks (copy → verify → delete) and roll up derived files, garden a sprawling THREADS.md (merge/retire dead logistics chains back into the table), reconcile canon-name drift to the earliest locked genesis, AND repair engine-liveness drift — reconcile first-life/second-life branch contamination, fire stalled maxed-out fronts and refresh frozen ones, backfill present-but-empty driver fields (NPC plan/need, missing arc objective), and assign timelines to hand-stacked parallel scenes. Heavy, rare, one-time-per-drift; finishes by calling rpg-sync to re-project STATE.md/CHARACTER.md. Trigger on "patchwork", "repair/backfill the save", "the book summaries stopped", "canon is drifting", "the world feels dead/stalled", "first-life data is leaking", or the rpg-engine maintenance gate when Chronicle is far behind.
---

# RPG-PATCHWORK — backfill and repair a drifted campaign

Companion to [`rpg-engine`](../rpg-engine/SKILL.md) and the heavy cousin of [`rpg-sync`](../rpg-sync/SKILL.md).
Use it when a save has already rotted far: the Chronicle stopped books ago, Book folders are missing their
`_SUMMARY.md`, hundreds of turns were never archived, `THREADS.md` collapsed out of its table into dozens of
freeform sections, or an entity's name/rank drifted (e.g. a kingdom called two different names). `rpg-sync`
fixes the *current* checkpoint; `rpg-patchwork` reconstructs the *backlog* so the recall spine is whole again.

**Hard boundary — reconstruct from the log, never rewrite history.** Every summary, archive, and merge
RESTATES committed turns. NEVER invent a major event, revive a dead NPC, restore a spent resource, reopen
resolved canon, or alter a locked contract. Turn files are the source of truth: archive with **copy → verify
count → delete**, never a bare move; never delete a turn you have not confirmed copied. **Back up the game
folder first** (copy → verify file count) before touching anything, and record the repair with
[`rpg-audit`](../rpg-audit/SKILL.md) so the drift's root cause reaches the skill.

## When to run
- **Genre-promise drift:** requested play has been replaced (e.g. combat-led towers became repair
  puzzles). Audit original brief → contract → catalogue → actual scenes using
  [`genre-fidelity.md`](../rpg-engine/references/genre-fidelity.md) GENRE-04. Projection repair cannot
  redesign fiction. Prepare concrete future-content corrections and apply existing user authorization;
  preserve history and explicitly record any authorized amendment to revealed/locked content. Report
  scope honestly: updating skills alone does not repair a campaign's already-authored catalogue.
- `CHRONICLE.md` is **≥50 turns behind** `last_turn` (one or more Books never summarized).
- Any `TURNS/book-NN/` is missing `_SUMMARY.md`, or active `TURNS/` holds a full completed block (≥50 un-archived).
- `THREADS.md` lost its table / sprawled well past 20 open rows (the hard cap).
- An established entity's name, title, rank, or house diverges across files (canon-name drift).
- **The turn log itself is damaged** — a numbering gap, a turn file with a missing/garbled op block, or a
  delta that won't reconcile. Recover it (file-ops §D) before any Book backfill.
- **Engine-liveness drift** (new): the world feels dead/stalled (fronts at `clock == max` that never
  fired, or `last_moved` frozen ≳1 Book back); NPC cards carry `drives` but no `plan:`/`need:`;
  `GM_SECRET.md` has no `## Arc objective`; first-life/original-checkpoint data leaks into a
  second-life/rebirth branch; or `STATE.md` hand-stacks concurrent scenes from a parallel field. These
  are the fuel the simulation reads — repaired in steps 4b–4e.
- Otherwise prefer [`rpg-sync`](../rpg-sync/SKILL.md) — patchwork is for backlogs, not routine drift.

## What it does (in order)

1. **Back up & survey.** Confirm a fresh backup of `games/<slug>/` exists, made per
   [file-ops §0](../rpg-sync/references/file-ops.md) — to `games/.backups/<slug>/patchwork-<stamp>/`, **never
   inside the campaign folder**, excluding `.backups/ .git/ .cache/`; flatten any legacy
   `games/<slug>/.backups/` the same way. Read
   `STATE.md` `last_turn`, the last chronicled Book in `CHRONICLE.md`, the `TURNS/` + `TURNS/book-*/` layout,
   `THREADS.md`, and `CAMPAIGN.md` (`calendar`/`epoch`, locked genesis names). Compute the gap: which
   50-turn Books (T0450-T0499, …) have no summary, which blocks sit un-archived. **Also scan for a damaged
   log:** numbering gaps, turn files with a missing/garbled op block, or deltas that don't reconcile. If any
   exist, **recover or flag them FIRST** per [`../rpg-sync/references/file-ops.md`](../rpg-sync/references/file-ops.md) §D
   — you cannot summarize or archive a block that still has holes.

**RESUME-01 — version gate (blocking, before any write):** Read `engine_version` from `STATE.md`. If it is not `0.11` (or is absent/blank), HARD-STOP immediately — refuse to write `STATE.md`, `CHARACTER.md`, any projection file, or any archive. Route the player to [`rpg-migrate`](../rpg-migrate/SKILL.md) to upgrade the schema first, then re-run patchwork. `rpg-patchwork` reconstructs PROJECTION backlog only; it never upgrades a schema version and must never re-emit a non-0.11 header.

2. **Backfill Books, oldest gap first.** For each missing 50-turn block:
   - Read that block's turn files (envelopes + deeds); write ONE compact `## Book N (Tnnnn-Tnnnn) — <date
     span>` summary into `CHRONICLE.md`, preserving exact quantities, irreversible facts, knowledge
     provenance, open-thread ids, and pending choices (compress prose only — never drop a fact).
     **NARR-03:** Write the summary in craft-neutral **factual form** (what happened · who ·
     `[Tnnnn]` provenance) — never in scene-voice or the analytical flat register, so a degraded
     voice at reconstruction time is not frozen into the recall spine (see
     [`../rpg-engine/references/recall-rag.md`](../rpg-engine/references/recall-rag.md) NARR-03).
   - Copy that summary to `TURNS/book-NN/_SUMMARY.md`.
   - **Archive the block** (`copy → verify all 50 landed → delete originals`) into `TURNS/book-NN/`; roll up
     this block's `JOURNAL.md`/`DICE.md` rows, `valid_to`-closed `WORLD.md`/`KNOWLEDGE.md` rows, **and
     `closed` `SCENES.md` rows** into `book-NN/`. Numbering stays monotonic; nothing leaves the log, it only
     moves off the hot path.
   - **Idempotent:** if `TURNS/book-NN/` already holds all 50 files **and** a `_SUMMARY.md`, that block is
     already done — skip it entirely (do not re-copy, re-delete, or re-append its CHRONICLE entry). On a
     verify-count mismatch (fewer than 50 copied), **delete nothing**: restore the block from the backup,
     flag it, and stop — a partial copy must never be followed by a delete.
   - **Backfill the 20-turn episodic digests** for the block (every 20 committed turns → a digest row of
     source turn ids + bounded excerpts, appended to `JOURNAL.md`/`CHRONICLE.md` per the contract; originals
     are not rewritten). A drifted save that stopped producing Book summaries stopped producing these too.

3. **Garden `THREADS.md`.** Rebuild the canonical table (`id | status | opened | owed/payoff | last_touched`),
   **latest row per id wins**. Fold every freeform `## section` back under its thread id. Collapse finished
   logistics/procurement chains (quotes → funding → delivery → acceptance) into a single `resolved` row under
   `## Resolved`. Retire stale `open` threads that the log shows abandoned. Enforce ≤20 live open rows (the hard cap — see recall-rag.md and state-files.md THREADS sections); never
   silently drop an unpaid promise, deadline, or debt. (These heavy merges are patchwork's half; the routine
   table-shape normalization is sync's — the closing `rpg-sync` call in step 5 does the final table pass, so
   don't duplicate it here.)

4. **Reconcile canon-name drift.** When one entity appears under conflicting names/ranks, the **earliest
   locked genesis** (`[T0000]`/P5b) is authoritative. Pick it, normalize later references in the always-loaded
   files, and record the normalization as a dated note (and an `rpg-audit` `canon-drift` row). Do NOT edit past
   turn files; corrections live forward, like a `/correct`. **Refresh `INDEX.md`** after a rename so its
   entity-id → file/section pointers still resolve to the normalized names.

### Engine-liveness repair (steps 4b–4e) — the fuel the world simulates from

These repair the class of drift that stalls the *living world* (empty driver fields, dead fronts,
contaminated branches). All four obey the same boundary as the rest of patchwork: **derive from
committed state or FLAG — never fabricate a want, a plan, or an event.** Run them after canon-name
reconcile and before re-projection.

4b. **Branch contamination reconcile (BRANCH-FIX).** Scan for a save that forked a life but faked it
   with prose caveats — NPC cards or facts carrying language like "not imported automatically", "belong
   to their original checkpoint", "first life", "original death branch", or a `mode` naming a
   memory-return/rebirth/regression/timeloop branch. If found, apply the one-time reconcile from
   [`../rpg-engine/references/branches.md`](../rpg-engine/references/branches.md) *Migration*: set
   `STATE.active_branch`, add the `## Branches` register to `GM_SECRET.md`, retag old-life rows `@main`
   (`status: preserved-inert`) and live-life rows `@<active-branch>`. After this the BRANCH-01 recall
   filter enforces what the caveat only described. Retag only — **delete nothing**; both lives are kept.
   Log a `rpg-audit` `branch-contamination` row.

4c. **Stalled & frozen front repair (FRONT-FIX).** Read `GM_SECRET.md ## Story fronts`. Two defects:
   - **Maxed-but-unfired:** `clock == max` yet the front is not resolved/retired — the maturity never
     fired. Fire it now: write the front's maturity outcome as a forward committed delta (per the
     front's `tag`, [`../rpg-engine/references/living-world.md`](../rpg-engine/references/living-world.md)
     C2b), then retire/open successors. If the outcome can't be derived from committed canon, FLAG it.
   - **Frozen:** `last_moved` is ancient relative to `last_turn` (a front untouched for ≳1 Book while its
     clock sits below max). Refresh with a derived next-step or retire it if the log shows it abandoned.
   Never invent a NEW front here (that is live play / the ignition pass, not repair) — only resolve or
   retire fronts that already exist. Log each fired/retired front to `rpg-audit`.

4d. **Entity & driver backfill (DRIVER-FIX).** Repair missing *and* empty engine state, in this order.
   Everything is derived from the committed log or FLAGGED `unverified` — never invented.
   - **(i) Unregistered NPC → create the card.** An actor named, voiced, or in `STATE.present` across
     committed turns but with no `NPCS.md` card is a ghost the engine can't simulate or firewall. Create
     a card from committed appearances: id + display name, role, `first_seen [Tnnnn]`, home/faction and
     relationships the log already shows. Register it in `INDEX.md`. Fields the log can't establish →
     `unverified` + flag; never back-date a card into past turn files.
   - **(ii) Personality-less card → backfill the profile.** A card lacking the personality block
     (`values`/`drives`/`temperament`/`speaks_about`) leaves the actor voiceless and makes every NPC
     sound alike. Derive the block from how that NPC has **actually spoken and acted** across the log
     (their committed dialogue, choices, stakes). Where there is NO behavioural evidence, write the
     block `unverified` and flag — **never assign a personality the NPC has never demonstrated.**
   - **(iii) Empty plan/need → backfill drivers.** `plan:` ← the NPC's committed `drives` + role + most
     recent committed involvement. `need:` ← pressure tiers implied by committed conditions (war, debt,
     rivalry, scarcity); default `low` where the log shows none.
   - **(iv) No campaign objective → derive, or flag to genesis.** If `GM_SECRET.md` has no
     `## Arc objective`, derive the Dramatic Question / arc target from the dominant live fronts and the
     protagonist's committed trajectory. If there is **nothing to derive from** (no fronts, no trajectory
     — a save that never had an objective), DO NOT fabricate one: write a flagged `unverified` stub and
     route the player to world-genesis / the ignition pass to author it. Patchwork never invents a
     campaign objective from nothing.
   This backfill RESTATES what the save already implies; it never authors new drama. (The engine should
   also guarantee these at genesis and check them at resume — see `integrity.md` on-load checks — so a
   healthy save never reaches patchwork missing an NPC, a personality, or an objective.)

4e. **Stacked-scene timeline assignment (TIME-FIX).** If `STATE.md` hand-stacks multiple concurrent
   `scene`/`position`/`present` entries (the parallel-field symptom), assign each stacked scene a
   `timeline:` id and give the anchor a `1:1` rate per
   [`../rpg-engine/references/timelines.md`](../rpg-engine/references/timelines.md) *Migration*; add the
   `## Timelines` register. Reconcile any closed parallel track via its join. Assignment only — invent
   no new track.

5. **Re-project the checkpoint.** Run [`rpg-sync`](../rpg-sync/SKILL.md) to rebuild `STATE.md`/`CHARACTER.md`
   from the now-whole log (dedup keys, advance age/appearance/attributes, reconcile resources).

6. **Verify & report.** Confirm: no unrecovered log damage remains (every gap is either restored or flagged
   with `integrity: unverified`); every Book ≤ `last_turn` has a summary + `_SUMMARY.md`; archived file counts
   match; `THREADS.md` is in-table and ≤20 open; names are consistent. **Engine-liveness (4b–4e):** no front
   sits maxed-but-unfired or long-frozen; no NPC with `drives` is missing `plan:`/`need:` (each is backfilled
   or flagged `unverified`); `## Arc objective` exists; branch-tagging is consistent with
   `STATE.active_branch`; no raw stacked scenes remain untagged. Report turns recovered/flagged, Books
   backfilled, turns archived, threads merged/retired, names normalized, **fronts fired/retired, driver
   fields backfilled/flagged, branches reconciled, timelines assigned**, and the `rpg-audit` entries written.
   Advance no game time; narrate no turn.

## Sub-agents

Fan out when the host has a sub-agent tool: one sub-agent per backfill unit (one missing Book summary per 50-turn block, thread rebuild, canon-name sweep per file), in parallel, background where the player is not waiting. Each gets only its turns/files and returns rows or a summary; YOU verify and write. No sub-agent tool → same order inline.

## Hard rules
- **RESUME-01:** engine_version != 0.11 → HARD-STOP; route to `rpg-migrate`; write nothing.
- Reconstruct from the committed log + locked canon only; invent nothing; never rewrite a past turn file.
- A damaged/missing turn is **reconstructed from redundancy** (op block, resource continuity, JOURNAL, DICE,
  time bracket) or **flagged** — never fabricated. Content the save can't prove goes to a forward `/correct`,
  not a made-up past turn. Never renumber or delete a gap to hide it.
- Backup before touching the save; archive by copy → verify count → delete, never a bare move. Archiving is
  **idempotent** (an already-complete `book-NN/` is skipped) and **fails safe** (count mismatch → restore
  from backup, delete nothing, stop). See the shared [`../rpg-sync/references/file-ops.md`](../rpg-sync/references/file-ops.md).
- `CHRONICLE.md`/`_SUMMARY.md` compress prose but never drop quantities, irreversible facts, provenance,
  open-thread ids, or pending choices.
- Earliest locked genesis wins canon-name conflicts; corrections live forward; log drift to `rpg-audit`.
- **Engine-liveness repair derives or flags — never invents.** Firing a maxed front writes only the
  maturity its `tag`+canon already imply; backfilling `plan:`/`need:`/arc objective RESTATES what the
  committed log implies, else writes `unverified` and flags. A NEW front, a NEW motivation, or NEW drama
  is live play / the ignition pass — NOT patchwork. Branch reconcile and timeline assignment RETAG/assign
  only, delete nothing, keep every life.
- Finish by running `rpg-sync`; hand routine (non-backlog) drift back to it.
