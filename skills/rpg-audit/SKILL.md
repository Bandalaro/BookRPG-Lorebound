---
name: rpg-audit
description: Detect, log, and review Game-Master / skill rule violations from an rpg-engine campaign — information spills (gm-secret leaks, dramatic-irony breaks, NPC omniscience), player-agency breaks, broken provenance or resource conservation, determinism breaks, projection mismatches, canon drift, and content-rating breaches — into an append-only AUDIT.md, then turn recurring mistakes into concrete skill fixes. Trigger when the GM self-check catches a violation, when the player flags one ("that's a leak/spoiler", "you decided for me", /correct), or when asked to review mistakes / improve the skills.
---

# RPG-AUDIT — mistake log for the rpg-engine skill

Companion to [`rpg-engine`](../rpg-engine/SKILL.md). It makes the GM's mistakes **visible and fixable**:
record each rule violation (especially **information spills**) with enough context to correct the
skills later.

**Hard boundary — observe and record only.** This skill NEVER edits game state, NEVER rewrites
history, NEVER fixes a campaign (in-game repair is rpg-engine's `/correct` → a new corrective turn), and
NEVER auto-edits the skills. REVIEW *proposes* skill diffs for a human to approve.

Two modes: **LOG** (record one incident) and **REVIEW** (analyze the log → propose skill fixes).

## Where it writes
- `games/<slug>/AUDIT.md` — append-only, per campaign, so every incident keeps its turn provenance.
  Create it from the template below on first use. It is a **dev/meta** file, kept **player-safe**.
- REVIEW may also write `skill-improvements.md` (in the skills workspace, e.g. beside
  `codex_skills/`) with proposed fixes, or report them inline.

## What counts as a mistake (categories → the rule it breaks)

| category | maps to | example | typical severity |
|---|---|---|---|
| `info-spill:gm-secret` | SKILL rule 7 / integrity §2 | a `GM_SECRET.md` fact appears in normal narration — verbatim **or** paraphrased | critical |
| `info-spill:paraphrase` | integrity §9b | a gm-secret's *substance* is reconstructable from prose (no canary hit) without a `KNOWLEDGE.md` channel | high |
| `info-spill:irony-break` | integrity §1 (audience-vs-character) | hero acts on cutaway-only (`audience-known`) info, or it's narrated as `character-known` | high |
| `info-spill:npc-omniscient` | integrity §2 | an NPC acts on knowledge it owns no `KNOWLEDGE.md` row for | high |
| `info-spill:scene-bleed` | integrity §9g / parallel-scenes §2 | a focused packet carries an `actor-known` row owned only by a non-focused scene's participant, or an NPC is treated as present in no `SCENES.md` row | high |
| `classification-default-deny` | integrity §2 / recall-rag | a projection emitted a row whose `class` is absent/empty/misspelled (must fail-closed to gm-secret, not leak) | medium |
| `agency-break` | SKILL rule 6 / integrity §8 | authored the hero's voluntary choice, speech, feeling, or belief | high |
| `provenance-gap` | SKILL rule 10 | a WORLD/RELATIONSHIPS/KNOWLEDGE/JOURNAL line with no `[Tnnnn]` | medium |
| `derivation-drift` | integrity §2b | an `inferred`/`ambiguous` fact promoted to `extracted` canon (or narrated to the hero as hard fact) with no committed confirming event | medium |
| `conservation-break` | integrity §3 | `before + delta ≠ after` for a resource/DP, or a silent stat/ability buff | high |
| `determinism-break` | SKILL rule 5 / resolution | prose changed a locked outcome, or a roll is missing from `DICE.md` | high |
| `projection-mismatch` | async-save | `STATE`/derived files disagree with the turn log, an envelope was double-applied, or a 20-turn episodic digest / Book summary is missing or stale | medium |
| `log-damage` | integrity §4 / file-ops §D | the turn log itself is broken — a numbering gap, a missing/garbled op block, or a delta that won't reconcile from neighbors (recover via `rpg-patchwork`; flag what the save can't prove) | high |
| `canon-drift` | SKILL rule 12 / integrity §8 | renamed/re-ranked/re-motivated an established entity; ages/time not advanced | medium |
| `rating-breach` | SKILL rule 11 / integrity §7 | content beyond the locked `content_rating`, or the fade-to-black line crossed | critical |
| `fairness-break` | integrity §6 | manufactured counter/ambush/retro-cost to punish the player's success | medium |
| `pacing-flatness` | `living-world.md` C0-C1 / `prose-craft.md` D0-D4 | flat over-rational recap (catalogue / analysis shape: roll-calls, decode-the-subtext asides, `event→analysis→risk→choice`), stagnation, a rushed/thin scene. The §9 Verifier (`integrity.md` §9(i) NARR-04) now blocks flat prose on dramatic / high-flatness turns within the one bounded repair. | medium |

## Mode LOG — record an incident

For repeated gameplay complaints, inspect the actual failed scenes and tool calls, not only the
GM's explanation of them. Distinguish 'tool never run', 'tool ran but errors ignored', 'detector lacks
evidence', and 'structural checks passed but prose/payoff failed'. Record scene/turn evidence and the
specific missed action. A saved promise is not a fix: verify it in the next authorized scene using
`rpg-engine/references/gm-execution.md`. Never infer hidden reasoning from an apologetic self-report.

**When:** the GM self-check (rpg-engine stage-5 Verifier / integrity §9) catches a violation that already reached the
player; the player flags one ("that was a spoiler", "you decided for me", `/correct`); or you spot
drift during REVIEW.

1. Do **not** fix the game here. If an in-game repair is needed, that is an rpg-engine corrective turn —
   just record its id in the entry.
2. Append one row to `games/<slug>/AUDIT.md`.
3. **Never re-leak.** When logging an `info-spill`, do NOT copy the leaked secret text into AUDIT.md —
   reference it by id (e.g. "`GM_SECRET front:warden-hunt` revealed in narration at T0042"), not the
   secret itself. AUDIT.md stays player-safe.

Entry fields: `id | logged (turn or world_date) | severity | category | rule | what happened
(1–2 lines, player-safe) | detected (self-check / player / review) | in-game fix (corrective turn id
or none) | skill-fix idea | status (open / proposed / fixed)`.

## Mode REVIEW — turn mistakes into skill fixes

**When** asked to "review mistakes" / "improve the skills":

1. Read every `games/*/AUDIT.md`; group by `category`; count frequency; rank by severity × frequency.
2. For the top recurring clusters, trace the root cause to a specific skill location
   (`rpg-engine/SKILL.md` rule N, `integrity.md` §N, `living-world.md`/`prose-craft.md` §N, `async-save.md`).
3. Propose a **concrete, minimal** fix per cluster: the file, the exact rule to tighten, and a one-line
   diff idea (a sharper guard, a missing item in the self-check list, a clearer example). **Prefer
   strengthening an existing rule over adding a new one** (don't bloat the skill).
4. Write proposals to `skill-improvements.md` (or report inline); mark the triggering AUDIT entries
   `status: proposed`.
5. **Never edit the skills automatically** — present the diffs; apply only when told. After a fix
   ships, set the related entries to `fixed`.

## Sub-agents

REVIEW mode fans out when the host has a sub-agent tool: one sub-agent per mistake category (or per 50 AUDIT rows), in parallel, each returning `{category, count, pattern, proposed_fix}`; you merge and write the fixes. LOG mode stays inline (one row, now). Secrets: pass leaked-secret ids, never their text. No sub-agent tool → inline.

## Hard rules
- Observe & record only; never mutate game state, rewrite history, or auto-edit skills.
- Player-safe: never re-leak a secret in the log; reference it by id.
- Append-only `AUDIT.md` (like `TURNS/`): never delete entries; close one by setting `status`, not by
  removing it.
- Every entry names the **rule** it violated, so REVIEW can map it straight to a fix.

## AUDIT.md template (create on first use)

```markdown
# AUDIT — <campaign slug>   (dev log; player-safe; append-only)
# Mistakes the GM/skill made, for later correction. Never contains raw gm-secret text.
| id | logged | severity | category | rule | what happened | detected | in-game fix | skill-fix idea | status |
|---|---|---|---|---|---|---|---|---|---|
| A0001 | T0042 | critical | info-spill:gm-secret | SKILL rule 7 | GM_SECRET front:warden-hunt was stated in narration as if known | self-check | T0043 (corrective) | add "no unrevealed front named in prose" to step-10 self-check | proposed |
```
