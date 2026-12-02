---
name: rpg-sync
description: Reconcile an rpg-engine campaign's live checkpoint to its turn log — re-derive STATE.md and CHARACTER.md (dedup keys, latest-value-wins, advance age/appearance/attributes to the current world_date, reconcile resources), normalize THREADS.md back to its table (latest row per id, retire resolved, warn past 20 open), and verify CHRONICLE.md is current. Cheap, non-destructive, run on resume / every few books / whenever state looks off. Hands large backfills to rpg-patchwork. Trigger on "/sync", "reconcile the save", "my state/character sheet is wrong", or the rpg-engine maintenance gate (rule 14).
---

# RPG-SYNC — re-project a campaign's checkpoint from its turn log

Companion to [`rpg-engine`](../rpg-engine/SKILL.md). The turn log (`TURNS/` + `TURNS/book-*/`) is the source
of truth; the rewrite-in-place files (`STATE.md`, `CHARACTER.md`) and the always-loaded ledgers
(`THREADS.md`, `CHRONICLE.md`) are **projections** of it. Over a long campaign those projections drift —
duplicate keys accrue, the character sheet freezes at an early age, threads sprawl. `rpg-sync` **re-derives
the projections from the log as of now.** It is the cheap, frequent maintenance pass; its heavy, retroactive
cousin is [`rpg-patchwork`](../rpg-patchwork/SKILL.md).

**Hard boundary — project, never invent.** `rpg-sync` only RESTATES what the committed turns already
established. It NEVER writes a new turn, invents a major event, revives a dead NPC, grants or restores a
resource, re-rolls the character, reopens resolved canon, or changes a locked contract. If the log and a
projection disagree, **the log wins** and you set `integrity: unverified`, then tell the player what was
repaired. Back up the game folder first per [file-ops §0](references/file-ops.md) (copy → verify count; 

## When to run
- On **resume**, before narrating (rpg-engine P8 / rule 14 maintenance gate).
- Every few Books, or after heavy `/autoplay` / `/timeskip`.
- Whenever `STATE.md`/`CHARACTER.md` looks self-contradictory or stale.
- If `CHRONICLE.md` is **≥50 turns behind** `last_turn`, or `THREADS.md` lost its table, **stop and run
  [`rpg-patchwork`](../rpg-patchwork/SKILL.md) instead** — that is a backfill, not a sync.
- If the **turn log is damaged** — a numbering gap, a turn file with a missing/garbled op block, or a delta
  that won't reconcile — **stop and run [`rpg-patchwork`](../rpg-patchwork/SKILL.md)** (recovery via
  [`references/file-ops.md`](./references/file-ops.md) §D). Sync re-projects from the log; it cannot repair
  the log.

## What it does (in order)

1. **Locate & load.** Find `games/<slug>/`. Read `STATE.md`, `CHARACTER.md`, `THREADS.md`, `CHRONICLE.md`,
   `CAMPAIGN.md` (for `calendar`/`epoch`/`tracks` and `LOCKED` contract), the projection files sync
   reconciles in step 6 — `SCENES.md`, `RELATIONSHIPS.md`, `FACTIONS.md`, `GAZETTEER.md`, `NPCS.md`,
   `GM_SECRET.md` (front clocks only) — the active `DICE.md` (for the `rng_cursor` recount), and the
   **recent active turns** (the current un-archived Book + the last ~10). Do NOT re-scan every archived
   Book's turn files — the Chronicle + recent turns are the window — but DO count rows in each
   `book-*/DICE.md` for the cursor.

**RESUME-01 — version gate (blocking, before any STATE write):** Read `engine_version` from `STATE.md`. If it is not `0.11` (or is absent/blank), HARD-STOP immediately — refuse to write `STATE.md`, `CHARACTER.md`, or any projection file. Route the player to [`rpg-migrate`](../rpg-migrate/SKILL.md) to upgrade the schema first, then re-run sync. `rpg-sync` repairs PROJECTION drift only; it never upgrades a schema version and must never re-emit a non-0.11 header.

2. **Re-derive `STATE.md` (whole-file replace, ONE row per key).** Rebuild the file with exactly one value
   per field, taking the value from the **highest-numbered committed turn**. Kill every duplicate/contradictory
   key (two `world_date`, two `scene`, two `position`). Recompute `world_date` from `absolute_day` +
   `CAMPAIGN.calendar`/`epoch` and never let it move backwards. `save_revision`/`last_turn` = the highest seen.
   Reconcile `resources`/`dp`/`tracks` to the latest committed deltas. **Recompute `rng_cursor`** as the
   count of `DICE.md` rows across the active file **+ every `book-*/DICE.md`**; if it disagrees with the
   stored value, `DICE.md` wins (a frozen cursor is a silent determinism drift). Set `integrity: unverified`
   if you changed anything, `ok` if it already matched.

3. **Re-project `CHARACTER.md` forward (whole-file replace).** This is the sheet players see — it must match
   the current `world_date`:
   - `age`/`life_stage`/`born`-derived fields advance with `absolute_day`; **Appearance** reflects the
     current age (no "fifteen-year-old" on a 20-year-old).
   - `attributes`/`skills`/`abilities` reflect committed progression (training arcs, earned tiers) — a
     concealed Grandmaster is not `body: 1`, `untrained`.
   - **Weaknesses** drop early-game items the hero has outgrown ("five-year-old body", "untrained") and keep
     only still-true ones; note the turn that retired each.
   - **Equipment** is deduped (no repeated "adaptive suit" rows); `resources` match `STATE.md` exactly; `STATE.equipped` matches the CHARACTER `slot` column.
   - `LOCKED` stays `true`; this is projection of **already-earned** progression, not a reroll or a buff.

4. **Normalize `THREADS.md`.** Rebuild the canonical table (`id | status | opened | owed/payoff |
   last_touched`), **latest row per id wins**, move every `resolved` thread to `## Resolved` (one line),
   merge duplicate/freeform sections back into their thread id. If **>20 open** rows remain, flag the sprawl
   and list merge/retire candidates (logistics/procurement chains collapse to one row) — but do not silently
   drop an owed payoff. **Ownership:** sync does the *routine* table normalization (shape, latest-per-id,
   move resolved); the *heavy* merges — collapsing whole logistics chains, retiring abandoned opens — belong
   to [`rpg-patchwork`](../rpg-patchwork/SKILL.md), so don't force them here.

5. **Verify `CHRONICLE.md` currency.** Confirm a Book summary exists within 50 turns of `last_turn` and each
   archived Book has a `_SUMMARY.md`. If not, this is a backfill → hand off to
   [`rpg-patchwork`](../rpg-patchwork/SKILL.md).

6. **Reconcile cross-file contradictions.** Resources, ages, NPC `present` list, and known deaths must agree
   across `STATE`/`CHARACTER`/`THREADS`/`NPCS`/`SCENES`/`RELATIONSHIPS`/`FACTIONS`/`GAZETTEER`.
   - **Normalize `SCENES.md`** (when present): exactly one row has `status=focused`; `STATE.scene`/`present`/
     `position` must equal that focused row's location/participants/position (STATE's scene fields are a
     *projection* of the focused row); every row's `last_turn ≤ STATE.last_turn`. An absent/empty file means
     no parallel scenes — fine, leave it.
   - **Dedupe `RELATIONSHIPS.md`** to the latest row per `source→target` pair (same latest-wins mechanic as
     THREADS).
   - **Canon names:** every faction/place named in `STATE`/`CHARACTER` must match `FACTIONS`/`GAZETTEER`.
   - **`GM_SECRET.md` front clocks** must match the committed `front` ops in the log — an integrity check
     only; never surface the value.
   - **Provenance sweep** (WORLD.md, NPCS.md, KNOWLEDGE.md, RELATIONSHIPS.md, JOURNAL.md): every row in
     these files must carry a `[Tnnnn]` citation (or `[T0000]` for genesis rows). Any row missing a
     citation is a **provenance orphan** — do NOT silently carry it forward; do NOT fabricate a citation.
     Flag it: append an `rpg-audit` row with `category: provenance-gap` naming the file, the row content,
     and (if inferrable from surrounding rows) the likely turn range. Leave the orphan row in place — the
     sweep is read-only relative to orphan rows; it flags, does not repair.

   Pick the log-supported value; log any real drift (renamed entity, resource mismatch, scene disagreement)
   to [`rpg-audit`](../rpg-audit/SKILL.md) (`projection-mismatch`/`canon-drift`). See the shared
   [`references/file-ops.md`](./references/file-ops.md) for the per-file reconcile checklist.

7. **Handoff preflight.** Run `node "<resolved rpg-engine skill directory>/engine/cli.mjs" preflight
   "<game_dir>" --json` after repairs. Report remaining structural errors as unresolved blockers,
   even when they are old/legacy; do not call the save clean because project drift is zero. Missing
   liveness tags require a manual source review by the Director, not invented history. Carry fired
   signals into the next play turn using `rpg-engine/references/gm-execution.md`; sync itself must
   not enact NPC moves, grant rewards, or advance time.

8. **Report.** One compact summary: files rewritten, keys deduped, character fields advanced, threads
   retired/merged, and anything handed to `rpg-patchwork`. Then return control to play (do NOT narrate a turn —
   sync advances no game time).

## Sub-agents

Fan out when the host has a sub-agent tool (SKILL.md §Sub-agent map): one sub-agent per file to re-derive (STATE, CHARACTER, THREADS, CHRONICLE check, and any Lite file: QUESTS, TRADE, PARTY, ...), in parallel. Each gets that file + the turn rows it needs and returns the corrected rows/diff; YOU write the files, once, after checking them. No sub-agent tool → same steps inline, in order.

## Hard rules
- **RESUME-01:** engine_version != 0.11 → HARD-STOP; route to `rpg-migrate`; write nothing.
- Project from the committed log + locked canon only; invent nothing; re-derivable output only.
- Whole-file replace for `STATE.md`/`CHARACTER.md`; one row per key; never append a duplicate key.
- Never advance time, trigger an NPC action, grant/restore resources, or write a turn file.
- Log vs projection conflict → log wins → `integrity: unverified` → tell the player.
- Chronicle backfill / format collapse / canon-name drift → defer to `rpg-patchwork`; drift gets an
  `rpg-audit` row so the root cause reaches the skill.
