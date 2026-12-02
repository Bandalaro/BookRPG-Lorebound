# Recall / RAG — the scoped retrieval (context) stage

This is stage 2 of the turn loop (`context`), done by hand in `.md` as a stand-in for the engine's
hybrid, scoped, temporally-aware retrieval (`context-assembler.ts` + the three routes). It works the
same for Claude and Codex.

**Purpose.** Hold continuity across a long campaign by retrieving a BOUNDED, scoped slice of the save
each turn instead of re-reading the whole world. The packet it produces is the ONLY state the actor
(stage 3) and narration (stage 5) passes may read — so it must carry everything they need, and nothing
they must not see. Pure: it only reads; it writes nothing.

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
  separately at stage 1 — it never rides in the retrieval slice). See `integrity.md` §2.
- **Scope:** rows for this `campaign` only.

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
- `CHRONICLE.md` — the Book summaries (one per 50-turn block; the recall surface for archived turns).

**Scoped each turn (retrieved via the three routes):**
- the present entities (`STATE.present`) and their `NPCS.md` cards,
- the last ~8 turns in the ACTIVE `TURNS/`,
- the top-salience `JOURNAL.md` rows for the scene,
- anything the player named this turn (jump via `INDEX.md`).

## Context assembly (token budget)

Mirrors `context-assembler.ts`. Place retrieved material into priority tiers, fill **required tiers
first**, and stop at a **~6000-char** narration budget. Tier order:

```
current-authority → actor-knowledge → recent-causal → active-constraint → necessary-conflict → supporting
```

When the budget forces omissions, drop from the lowest tier up, and **report public omissions** (a one-
line note that supporting detail was trimmed) so the gap is visible, never silent. `gm-secret` is never
in the packet, so it is never part of an omission report.

## Speed

- **In-session cache:** read disk only on the first turn of a session, on resume, or after `/sync`; then
  keep the packet's inputs in working context and update them from the deltas you commit each turn.
- **Bounded caps:** the graph route is hard-capped (≤8 hops, ≤100 rows); the budget caps assembly.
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
