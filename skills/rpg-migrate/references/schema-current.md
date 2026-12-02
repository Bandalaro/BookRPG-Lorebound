# schema-current — point-in-time save-schema snapshot

The engine's file contract is [`rpg-engine/references/state-files.md`](../../rpg-engine/references/state-files.md);
this doc is the *reconciliation* view of it — a terse, self-contained snapshot the migration
reconciliation pass diffs against WITHOUT parsing `state-files.md` at runtime. Duplication of structure
is the accepted price of runtime-independence; the `sync-check` below makes drift detectable.

```
derived-from: state-files/*.md @ 0.11  # post-Phase-18 split: field templates live in the state-files/ domain files; state-files.md is now the thin index
schema-version: UNIVERSAL_RPG_SAVE v0.3
engine_ref: universal-rpg-engine-full-v0.10
engine_version: 0.11  # 0.10 saves hop via MIGRATIONS.md ## Hops (0.10 -> 0.11)
sync-check: rg -o '^\| [A-Za-z_]+ \|' ../../rpg-engine/references/state-files/*.md | sort -u  # field-name inventory across the state-files/ domain files MUST equal the ## Field templates inventory below; any diff = snapshot is stale, re-derive before trusting it
```

STATE marker (verbatim from source): `# STATE — maps to UNIVERSAL_RPG_SAVE v0.3`

## Required file-set

Every file in `state-files.md`'s four-class table (§ "File-set — classification, timing, and recall status") appears below with exactly one
mutation class. `read-only` = never touched by reconciliation (SAFE-05); `writable` = re-derivable /
Bookkeeper-owned, migration may rewrite; `LOCKED` = read for confirmation only, never mutated.

| file | mutation-class | field-template ref | key invariant |
|---|---|---|---|
| `TURNS/<NNNN>.md` | read-only | append-only decision envelope | source-of-truth; durable anchor, never mutated [state-files.md §source-of-truth] |
| `DICE.md` | read-only | append-only roll ledger (`rng_cursor`) | source-of-truth for randomness; DICE.md wins on disagreement [state-files.md] |
| `TURNS/book-NN/` | read-only | sealed Book archive (`_SUMMARY.md`, archived `JOURNAL.md`, closed WORLD/KNOWLEDGE rows) | sealed archive; reconciliation diffs but never rewrites [state-files.md] |
| `TURNS/book-NN/_SUMMARY.md` | read-only | co-located copy of the Book's CHRONICLE entry | archival self-description; sealed with its Book [state-files.md] |
| `STATE.md` | writable | see ## Field templates → STATE | `last_turn == highest turn file == save_revision` [integrity.md §3b] |
| `SCENES.md` | writable | row per open scene; focused = STATE.scene | focused scene = STATE.scene [state-files.md] |
| `CHARACTER.md` | writable | character sheet | Bookkeeper-owned on progression commits [state-files.md] |
| `WORLD.md` | writable | see ## Field templates → WORLD | supersede-not-delete; `valid_to`-closed rows roll to book-NN [state-files.md] |
| `RELATIONSHIPS.md` | writable | directed six-axis edges | latest row per `source→target` wins [state-files.md] |
| `KNOWLEDGE.md` | writable | see ## Field templates → KNOWLEDGE | NPC may act only on a row it owns [state-files.md] |
| `THREADS.md` | writable | see ## Field templates → THREADS | `THREADS open <= 20` [integrity.md §9g] |
| `NPCS.md` / `NPCS/<id>.md` | writable | layered NPC cards; shards as `NPCS/<id>.md` | always-load voice for entities in `STATE.present` [state-files.md] |
| `GAZETTEER.md` | writable | named countries/cities/regions | created at P5b world genesis [state-files.md] |
| `FACTIONS.md` | writable | houses/sects/orgs + rankings | created at P5b world genesis [state-files.md] |
| `GM_SECRET.md` | writable | arc objective + hidden facts + story fronts | writable projection; gm-secret, engine-only (visibility, not mutation class) — NEVER enters a packet [state-files.md] |
| `INDEX.md` | writable | entity id → file/section | jump-lookup; updated as entities register [state-files.md] |
| `JOURNAL.md` | writable | deed log + salience-ranked episodic memory | rolls up into book-NN/JOURNAL.md at 50-turn boundary [state-files.md] |
| `CHRONICLE.md` | writable | one summary per 50-turn Book | always-loaded recall surface for archived turns [state-files.md] |
| `SKILLFX.md` | writable | code-owned (app); `## Kinds` added at 0.11 | rows only via app ops [MIGRATIONS.md 0.10→0.11] |
| `REWARDS.md` / `ASCEND.md` / `TRIALS.md` / `FOES.md` | writable | code-owned deed / realm / trial / foe ledgers (0.11) | created empty at 0.11; no ASCEND rows = realm 0 |
| `KARMA.md` / `LEARNING.md` / `INSTITUTIONS.md` / `MUTATIONS.md` / `LINKS.md` | writable | code-owned ledgers (0.11) | created empty at 0.11; no MUTATIONS rows = instability 0 |
| `POWER.md` | writable | stamp: `profile` · `tier` · `scale` · `realm` · `role_map` · `pool_roles` · `from` · `turn` | written once by the 0.11 hop; code-owned, never by the GM |
| `CAMPAIGN.md` | LOCKED | genre/calendar/tracks/death/rating; `engine_ref` stamp | written once at P2; read `engine_ref` for confirmation only, never mutated [state-files.md] |
| `COMMANDS.md` | LOCKED | player command sheet | written once at P6 init; not game state [state-files.md] |
| `START-HERE.md` | LOCKED | reading dashboard | written once at P6 init; not game state [state-files.md] |

## Field templates

Field NAMES + TYPES only (prose annotations live in `state-files.md`).

**CAMPAIGN** (header): `LOCKED: bool` · `slug: str` · `created: date` · `engine_ref: str`

**STATE** (maps to UNIVERSAL_RPG_SAVE v0.3): `campaign_id: str` · `character_id: str` · `engine_version: str` · `save_revision: int` · `last_turn: Tnnnn` · `absolute_day: int` · `world_date: str` · `hero_age: int` · `scene: str` · `present: roster` · `position: str` · `life_state: enum(alive|incapacitated|dead)` · `dp: int` · `resources: kv` · `tracks: kv` · `conditions: list` · `rng_cursor: int` · `open_decision: str` · `last_event: str` · `checkpoint_reason: str` · `reroll_available: bool` · `character_locked: bool` · `integrity: enum(ok|unverified|unverified-portable)`

**WORLD** — Entities: `id: str` · `description: str` · `since: Tnnnn`.  Facts: `class: enum(player-visible|character-known|actor-known|gm-secret)` · `fact: str` · `valid_from: Tnnnn` · `valid_to: Tnnnn|—` · `turn: Tnnnn`

**KNOWLEDGE**: `owner: str` · `status: enum(confirmed|known|suspected|rumor|false)` · `content: str` · `source: str` · `class: enum(...)` · `turn: Tnnnn`

**THREADS** — open: `id: str` · `status: enum(open|advancing|resolved)` · `opened: Tnnnn` · `owed/payoff: str` · `last_touched: Tnnnn`.  Resolved: `id` · `opened` · `resolved` · `outcome`

## Invariants

Reconciliation flags violations, never auto-fixes; authority stays single-sourced in integrity.md.

- `save_revision monotonic [integrity.md §3b]`
- `last_turn == highest turn file == save_revision [integrity.md §3b]`
- `THREADS open <= 20 [integrity.md §9g]`
- `unrecognized class -> gm-secret [integrity.md §2]`
- `TURNS/ + DICE.md + book-NN archives read-only — never mutated [state-files.md]`
