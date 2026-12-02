---
name: rpg-patchwork
description: Deep retroactive repair for a drifted play-rpg save — backfill every missing CHRONICLE Book summary and TURNS/book-NN/_SUMMARY.md from the turn log, archive un-archived turn blocks (copy → verify → delete) and roll up derived files, garden a sprawling THREADS.md (merge/retire dead logistics chains back into the table), and reconcile canon-name drift to the earliest locked genesis. Heavy, rare, one-time-per-drift; finishes by calling rpg-sync to re-project STATE.md/CHARACTER.md. Trigger on "patchwork", "repair/backfill the save", "the book summaries stopped", "canon is drifting", or the play-rpg maintenance gate when Chronicle is far behind.
---

# RPG-PATCHWORK — backfill and repair a drifted campaign

Companion to [`play-rpg`](../play-rpg/SKILL.md) and the heavy cousin of [`rpg-sync`](../rpg-sync/SKILL.md).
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
- `CHRONICLE.md` is **≥50 turns behind** `last_turn` (one or more Books never summarized).
- Any `TURNS/book-NN/` is missing `_SUMMARY.md`, or active `TURNS/` holds a full completed block (≥50 un-archived).
- `THREADS.md` lost its table / sprawled well past ~20 open rows.
- An established entity's name, title, rank, or house diverges across files (canon-name drift).
- Otherwise prefer [`rpg-sync`](../rpg-sync/SKILL.md) — patchwork is for backlogs, not routine drift.

## What it does (in order)

1. **Back up & survey.** Confirm a fresh backup of `games/<slug>/` exists (copy → verify count;  Read
   `STATE.md` `last_turn`, the last chronicled Book in `CHRONICLE.md`, the `TURNS/` + `TURNS/book-*/` layout,
   `THREADS.md`, and `CAMPAIGN.md` (`calendar`/`epoch`, locked genesis names). Compute the gap: which
   50-turn Books (T0450-T0499, …) have no summary, which blocks sit un-archived.

2. **Backfill Books, oldest gap first.** For each missing 50-turn block:
   - Read that block's turn files (envelopes + deeds); write ONE compact `## Book N (Tnnnn-Tnnnn) — <date
     span>` summary into `CHRONICLE.md`, preserving exact quantities, irreversible facts, knowledge
     provenance, open-thread ids, and pending choices (compress prose only — never drop a fact).
   - Copy that summary to `TURNS/book-NN/_SUMMARY.md`.
   - **Archive the block** (`copy → verify all 50 landed → delete originals`) into `TURNS/book-NN/`; roll up
     this block's `JOURNAL.md`/`DICE.md` rows and `valid_to`-closed `WORLD.md`/`KNOWLEDGE.md` rows into
     `book-NN/`. Numbering stays monotonic; nothing leaves the log, it only moves off the hot path.

3. **Garden `THREADS.md`.** Rebuild the canonical table (`id | status | opened | owed/payoff | last_touched`),
   **latest row per id wins**. Fold every freeform `## section` back under its thread id. Collapse finished
   logistics/procurement chains (quotes → funding → delivery → acceptance) into a single `resolved` row under
   `## Resolved`. Retire stale `open` threads that the log shows abandoned. Target ≤~20 live open rows; never
   silently drop an unpaid promise, deadline, or debt.

4. **Reconcile canon-name drift.** When one entity appears under conflicting names/ranks, the **earliest
   locked genesis** (`[T0000]`/P5b) is authoritative. Pick it, normalize later references in the always-loaded
   files, and record the normalization as a dated note (and an `rpg-audit` `canon-drift` row). Do NOT edit past
   turn files; corrections live forward, like a `/correct`.

5. **Re-project the checkpoint.** Run [`rpg-sync`](../rpg-sync/SKILL.md) to rebuild `STATE.md`/`CHARACTER.md`
   from the now-whole log (dedup keys, advance age/appearance/attributes, reconcile resources).

6. **Verify & report.** Confirm: every Book ≤ `last_turn` has a summary + `_SUMMARY.md`; archived file counts
   match; `THREADS.md` is in-table and ≤~20 open; names are consistent. Report Books backfilled, turns
   archived, threads merged/retired, names normalized, and the `rpg-audit` entries written. Advance no game
   time; narrate no turn.

## Hard rules
- Reconstruct from the committed log + locked canon only; invent nothing; never rewrite a past turn file.
- Backup before touching the save; archive by copy → verify count → delete, never a bare move.
- `CHRONICLE.md`/`_SUMMARY.md` compress prose but never drop quantities, irreversible facts, provenance,
  open-thread ids, or pending choices.
- Earliest locked genesis wins canon-name conflicts; corrections live forward; log drift to `rpg-audit`.
- Finish by running `rpg-sync`; hand routine (non-backlog) drift back to it.
