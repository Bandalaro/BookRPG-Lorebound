# Branches — regression, rebirth, second-life, timeloop (the branch model)

Some campaigns fork a life: a reincarnation, a memory-return, a timeloop, a "what-if". A fact true
in the old life must be **superseded in the new life without being deleted**, and live play must
never retrieve the dead life's canon as if current. This file is the engine capability for that.
Single-life campaigns ignore it entirely — **absent branch tag = `main`**, so nothing changes for them.

Everything here reuses existing idioms: append-only + provenance (`integrity.md §3`), scoped
retrieval (`recall-rag.md`), pure-until-commit (`turn-loop.md` Stage 9). No new storage engine.

## Schema

- **`STATE.active_branch: <branch-id>`** — exactly one branch is active at a time. Default/absent = `main`.
- **Branch register** — a `## Branches` block in `GM_SECRET.md`:

  ```markdown
  ## Branches
  | branch | kind | forked_from | fork_point | carry | status |
  |---|---|---|---|---|---|
  | main | origin | — | — | — | preserved-inert |
  | rebirth-1 | regression | main | T1683 | hero-memory | ACTIVE |
  ```
  `kind`: origin | regression | timeloop | what-if.  `status`: ACTIVE | preserved-inert | retired.

- **Branch-tagged provenance** — a fact's `[Tnnnn]` citation may carry an optional branch tag
  `[Tnnnn @rebirth-1]`. **Absent tag = `@main`** (back-compat: every legacy fact reads as `main`).

## The rules

### BRANCH-01 — Active-branch retrieval filter (enforced in Recall + actor)
Stage 2 Recall and the Stage 3 actor pass retrieve ONLY facts whose branch is the **active branch,
or an ancestor branch up to that branch's `fork_point`**. Facts tagged to a sibling or dead branch
are **preserved-inert** — present on disk, NEVER surfaced as live canon, never voiced by an NPC,
never written into narration. This is the enforced version of the hand-written "not imported
automatically" caveat: the engine applies it instead of trusting prose. (Pointer home: `recall-rag.md`.)

**Foreknowledge is the hero's alone — NPCs never share it, even when the hero alludes to it.** The
carried `foreknowledge` rows (BRANCH-04) are `class: character-known` to the PROTAGONIST only; they are
dead-branch facts, so BRANCH-01 forbids any current-branch NPC knowing, confirming, or reacting to them.
This holds **even when the hero speaks about the prior life in dialogue**: a current-life NPC hears only
a strange or cryptic statement and answers from THEIR OWN branch-scoped knowledge — they do NOT say "the
life you remember," recognize an old promise, or recall events that never happened to them in this branch.
When the hero references a first-life bond (a red thread, a betrayal, a vow), the NPC's reply is grounded
in the *current* branch's facts only; the hero's memory stays in his head and his narration, never in the
NPC's mouth. An NPC voicing or mirroring the hero's foreknowledge is an **NPC-omniscience / information
spill** — re-draft the reply from that NPC's own knowledge and log it with
[`rpg-audit`](../../rpg-audit/SKILL.md).

### BRANCH-02 — Branch-scoped supersession (enforced at pre-commit, `integrity.md §3`)
A `valid_to`/supersede op applies **within one branch only**. The same entity may hold contradictory
facts across branches at once — `married_to: X [T0427 @main]` AND `single [T1711 @rebirth-1]` — both
valid, neither deleted. Superseding a fact in the active branch never touches the parent branch's copy.

### BRANCH-03 — Carry-over at the fork (the memory-return rule)
When a regression/timeloop branch forks, its `carry` value declares what crosses the fork — resolved
ONCE, at fork, as committed `@<new-branch>` deltas:
- **`hero-memory`** — the protagonist's KNOWLEDGE rows carry, re-tagged `foreknowledge` in the new
  branch; the **world resets to `fork_point`** — NPC relationships, deaths, marriages, factions
  re-derive from the pre-fork state, NOT from the old life's later events.
- **`nothing`** — nothing crosses; the new branch starts clean from `fork_point`.
- **`item:<id>` / `bond:<npc>`** — only the named facts cross.
Everything not carried stays in the parent branch as preserved-inert.

### BRANCH-04 — Foreknowledge: surface it and track whether it was used (regression/timeloop)
Carried `hero-memory` becomes `foreknowledge` rows (BRANCH-03). Those rows must be *used*, not left as
flavor — the regression's whole point is leverage, and a second life that silently replays the first is
the failure this rule prevents:
- **Surface** — Stage 2 Recall adds a `foreknowledge` tier: ≤3 first-life facts that echo the current
  scene (same place / NPC / deadline / dilemma), `class: character-known`. The player may act on them or
  ignore them; never forced. (Home: [`recall-rag.md`](./recall-rag.md).)
- **Offer the beat** — Stage 1 Director: when play reaches a situation a first-life fact foresaw, name
  the echo and let the PLAYER choose — *pre-empt it, let it recur, or diverge* — before resolving. The
  Director surfaces that the hero knows this is coming; it never decides the hero's response (rule 6).
- **Track divergence** — each first-life beat the branch reaches is logged as a `THREADS.md` row
  `firstlife:<slug>` with status `pre-empted` | `recurred` | `diverged`, tagged `[Tnnnn @branch]`. This
  keeps "the hero knew X was coming and did nothing" a visible state instead of silent drift.

## Commands
- `/branch new <id> kind=regression from=Tnnnn carry=hero-memory` — fork a branch and set it active.
- `/branch switch <id>` — move the active pointer (preserves both branches).
- `/branch list` — show the register.

## Migration (single-branch saves + hand-caveat saves)
Pure default forward-fill, no history rewrite:
- Absent `@branch` on any fact ⇒ `@main`. Absent `STATE.active_branch` ⇒ `main`.
- A save that faked a fork with prose caveats (e.g. NPC cards that say first-life marriages/rivalries
  are "not imported") is reconciled ONCE: retag the old-life rows `@main` (status preserved-inert) and
  the live-life rows `@<active-branch>`. After that the BRANCH-01 filter enforces the separation the
  caveat only described. This retag is a one-time operation, owned by `rpg-migrate`/`rpg-sync`.

> Parallel timelines (two tracks advancing at different rates, e.g. a 60:1 temporal field) are a
> SEPARATE capability — see the J-c phase in the design spec. Branches are about *which life is
> canon*; timelines are about *clocks advancing in parallel within one life*. Do not conflate them.
