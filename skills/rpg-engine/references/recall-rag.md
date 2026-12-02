# Recall / RAG — the scoped retrieval (context) stage

This is stage 2 of the turn loop (`context`), done by hand in `.md` as a stand-in for the engine's
hybrid, scoped, temporally-aware retrieval (`context-assembler.ts` + the three routes). It works the
same for Claude and Codex.

**Purpose.** Hold continuity across a long campaign by retrieving a BOUNDED, scoped slice of the save
each turn instead of re-reading the whole world. The packet it produces is the ONLY state the actor
(stage 3) and narration (stage 5) passes may read — so it must carry everything they need, and nothing
they must not see. Pure: it only reads; it writes nothing.

**RAG-SA — retrieval sub-agent (crew mode).** With a sub-agent tool, Recall runs as one sub-agent: it gets the
asker (the GM for the scene, or ONE NPC id for an NPC agent), the RetrievalScope below, and the save path; it
searches the files (or `lorebound_engine` `recall` / `query`) and returns ONLY the relevant rows with their
`[Tnnnn]` tags as a short packet. The GM's own context stays small. An NPC-scoped recall returns only rows that
NPC owns or can perceive (never `gm-secret`). No sub-agent tool → build the packet inline, same rules.

## The three retrieval routes

Run all three over the live `.md` files, then merge/dedup into one packet. Each route is scope-filtered
(below) before anything enters the packet.

| route | what it does | reads |
|---|---|---|
| **lexical** | keyword / grep match on the scene's nouns (entities present, places, anything the player named) | `JOURNAL.md`, `KNOWLEDGE.md`, `CHRONICLE.md`, active `TURNS/<NNNN>.md` |
| **graph** | walk `RELATIONSHIPS.md` adjacency outward from the present entities — **≤8 hops, ≤100 rows**, direction- and visibility-filtered (follow only edges the scope allows to be seen) | `RELATIONSHIPS.md` (+ `NPCS.md` cards for reached NPCs) |
| **episodic** | salience-ranked memories relevant to the scene (recall, not chronological) | `JOURNAL.md` (salience column) |

Use `INDEX.md` to jump straight to an entity's file instead of scanning. Never scan archived
`TURNS/book-*/` — the Book summaries in `CHRONICLE.md` are their recall surface.

## RetrievalScope (applied on EVERY route)

`RetrievalScope = { campaign, actor_id, world_time, allowed_classifications }`. Before a row enters the
packet it must pass ALL of:

- **Temporal filter (always):** `valid_from ≤ world_time < valid_to` (a `valid_to` of `—` = still
  current). Exclude any fact marked **superseded** or a belief marked **disproved/false** against the
  truth.
- **Classification filter:** keep only rows whose `class` is in `allowed_classifications`.
  `player-visible` and `character-known` always allowed; `actor-known` only when `actor_id` is the NPC
  that owns the row; **`gm-secret` NEVER enters the packet** (the Director reads `GM_SECRET.md`
  separately at stage 1 — it never rides in the retrieval slice). **Default-deny:** any row whose
  `class` is absent, empty, or not one of the four known values is treated as `gm-secret` — excluded
  from the packet and flagged for repair. The filter is a whitelist; unrecognized is never public. See
  `integrity.md` §2.
- **Scope:** rows for this `campaign` only.
- **Branch filter (BRANCH-01, only when the save has branches):** keep only rows whose branch tag is
  `STATE.active_branch` or an ancestor up to that branch's `fork_point`; a row tagged to a sibling or
  dead branch is **preserved-inert** and excluded. **Absent branch tag = `main`** — single-life saves
  pass this filter unchanged (no branches ⇒ every row is `main` ⇒ nothing excluded). This is the
  enforced form of the "not imported automatically" caveat; full model in [`branches.md`](./branches.md).

## Memory salience (episodic route)

Mirrors `memory-salience.ts`. A consequential memory (decision, harm, help, promise, discovery,
relationship change) starts at **0.6**, then `+ impact * 0.03` (capped) and `+ repetitions * 0.02`
(capped), clamped to ≤ 1. For recall, rank by the **decayed** value:

```
effective = salience / (1 + months_since_formation)   (+ a boost when the scene's text matches the memory)
```

Keep the on-disk `JOURNAL.md` rows chronological/append-only; apply this ranking only when recalling,
never by re-sorting the file.

## Always-loaded vs scoped

**Always loaded (the continuity spine, never scope-filtered out, never decays):**
- `THREADS.md` — every open thread (the promises/mysteries/debts/deadlines the hero tracks).
  **hard cap: 20 open rows.** When 20 open threads already exist and a new `thread` op would open a
  21st, the Director MUST first merge-or-retire the stalest related thread (see rpg-patchwork step 3
  for the merge/retire procedure). The 21st open cannot be written until one drops to `resolved`.
  This is enforced at thread-open time (Director) and re-normalized at sync (rpg-sync step 4).
- `CHRONICLE.md` — the Book summaries (one per 50-turn block; the recall surface for archived turns).

**Scoped each turn (retrieved via the three routes):**
- the present entities (`STATE.present`) and their `NPCS.md` cards,
- the last ~8 turns in the ACTIVE `TURNS/`,
- the top-salience `JOURNAL.md` rows for the scene,
- anything the player named this turn (jump via `INDEX.md`).
- **Sensory anchors for returning NPCs and locations (RECALL-03/04):** when the scope includes a returning NPC or
  location (one absent from the previous turn or returning after an in-world gap), surface their
  sensory signature from the NPC profile (`expression`, `speaks_about`, `temperament` fields)
  alongside their factual history. This gives the Director the sensory callback material (see
  `prose-craft.md` D4.1) without a separate retrieval query. No new state — reads
  existing profile data only. No new dice, no new op type. **The engine emits this deterministically**:
  `recall.assemble(gameDir, { prevPresent })` adds a `returning:<id>` packet row for every present entity
  absent last turn (CODE-01 — the packet is OOC). **This is now enforced, not hoped for:** a turn that
  re-introduces a returning NPC whose narration leans on faded generic description instead of the NPC's
  specific sensory signature is the narrate-from-faded-memory bug — the §9 Verifier flags it (RECALL-04).
- **RECALL-01 — Established player-defined canon (required retrieval target).** When the current action
  touches a custom economy, currency system, or named power/system-ability that the player introduced or
  that was established in an earlier turn or a prior save version, the GM MUST retrieve its established
  definition from the turn log, `WORLD/`, or standing-canon files rather than forgetting it, re-deriving
  it, improvising new values, or asking the player to re-state established values. Examples: a
  player-introduced credit economy (e.g. "billions of credits" / Otherworld-Store scale), a custom
  system-ability or power economy, or any value explicitly established in an older save that is still
  canonical. Standing world and economy canon lives in [`living-world.md`](./living-world.md); retrieve
  from that file's entries and the turn log before narrating any economic or system-ability interaction.
  This is a retrieval rule only — the authority ladder is unchanged.
- **NARR-03 — Reconstructed/HANDOFF summary exclusion.** Reconstructed summaries — `CHRONICLE.md` Book
  entries, `TURNS/book-NN/_SUMMARY.md` files, and any summary written during a reconstruction or `/sync`
  pass by `rpg-patchwork` or `rpg-sync` — are used for continuity **FACTS only** (what happened, who,
  `[Tnnnn]` provenance). They are **NEVER surfaced as a style or voice exemplar.** Contrast: NPC sensory
  signatures (the D4.1 block above) ARE voice exemplars and are intentionally surfaced — this exclusion
  applies to reconstruction summaries only. A degraded or flat voice active at reconstruction time must
  not re-seed future narration via the Recall packet; this exclusion breaks the freeze-and-re-seed loop.

## Context assembly (token budget)

Mirrors `context-assembler.ts`. Place retrieved material into priority tiers, fill **required tiers
first**, and stop at a **~6000-char** narration budget. Tier order:

```
current-authority → actor-knowledge → recent-causal → active-constraint → necessary-conflict → supporting
```

When the budget forces omissions, drop from the lowest tier up, and **report public omissions** (a one-
line note that supporting detail was trimmed) so the gap is visible, never silent. **RECALL-05 — the
omission note is META / Director-internal ONLY; it is NEVER narrated in PLAY prose.** "Supporting detail
was trimmed" is a retrieval-plan status-report — surfacing it to the player is the coding-problem-framing
leak (CODE-01-adjacent). The gap is visible to the Director for the next retrieval, not to the reader of the
scene. `gm-secret` is never in the packet, so it is never part of an omission report.

**Foreknowledge tier (regression/timeloop branches only, BRANCH-04).** When `STATE.active_branch` is a
regression/timeloop branch carrying `foreknowledge` rows (see [`branches.md`](./branches.md)
BRANCH-03/04), add a `foreknowledge` tier directly after `actor-knowledge`: surface ≤3 carried first-life
facts that **echo the current scene** (same place, NPC, deadline, or dilemma). They are
`class: character-known` — the hero remembers them — so the player may act on them or ignore them; never
force their use. Single-life saves have no such rows and get no such tier (absent branch tag = `main`).

**Measure, don't estimate (enforced cap).** The ~6000-char budget is a hard ceiling, not a hint. After
assembling the tiers, **count the packet's characters**. If the count exceeds 6000, drop the
lowest-priority tier still present, re-count, and repeat until the packet is ≤ 6000 — then emit the
one-line public-omission note naming what was trimmed. The two required tiers (current-authority,
actor-knowledge) are never dropped: if they alone exceed the budget, keep them and note the overflow
rather than clipping authority or owned knowledge. A packet is never handed to stages 3–5 unmeasured —
the measurement IS the enforcement, so the budget cannot silently drift over many turns.

## Speed

- **In-session cache:** read disk only on the first turn of a session, on resume, or after `/sync`; then
  keep the packet's inputs in working context and update them from the deltas you commit each turn.
- **Bounded caps:** the graph route is hard-capped (≤8 hops, ≤100 rows); the always-loaded THREADS
  ledger is bounded by its **hard cap of 20 open rows** (see [`state-files/memory-and-scenes.md`](./state-files/memory-and-scenes.md)),
  so its contribution to every packet is bounded, not open-ended; the measured budget caps total assembly.
- A **Recall** helper may build this packet on a lighter model (it is deterministic retrieval, not
  authorship). The packet it hands up is the ONLY state the actor/narration pass may read — anything not
  in the packet does not exist for this turn's prose.

## Worked example (one turn)

Scene: the hero confronts `npc:elowen` in the drowned chapel at `world_time = "Year 312, Frost 14, 09:40"`.
`actor_id` for the actor pass = `npc:elowen`; `allowed_classifications` for narration =
`{player-visible, character-known}`.

- **lexical** (grep "elowen", "chapel", "seal"): JOURNAL `T0000` "Elowen pressed the sealed letter…"
  (0.6); WORLD fact "The chapel floods at high tide." (player-visible, current).
- **graph** (from `npc:elowen`, ≤8 hops): edge `npc:elowen → @protagonist` trust 0.6 / affection 0.4;
  one hop to `npc:warden` (rivalry) — reached, card pulled, but the warden isn't present so only the
  edge is kept.
- **episodic** (salience-ranked): `T0003` "barred the east door" (0.7) outranks `T0007` (0.5) after decay.
- **scope drops:** KNOWLEDGE row `npc:warden | rumor | …` is `actor-known` to the warden, not to Elowen →
  excluded. The `GM_SECRET.md` row "the warden waits at the bridge" is `gm-secret` → never considered.
- **always-loaded:** THREADS `thread:forged-seal` (open); CHRONICLE has no Book yet (turn < 50).
- **assembly:** current-authority (STATE present/position) → actor-knowledge (Elowen's owned
  `KNOWLEDGE.md` rows) → recent-causal (T0003, T0000) → active-constraint (chapel floods) → supporting
  (trimmed to fit 6000 chars; note: "minor chapel detail omitted").

That packet — scoped, temporally valid, leak-free — is what stages 3–5 narrate from.
