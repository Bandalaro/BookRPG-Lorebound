# MIGRATIONS — version-delta ledger & read/resolve contract for rpg-migrate

The one place the save's version is read, the hop chain is resolved, and every HALT is named — stated
once so the pipeline never guesses a version or half-applies a transform. The engine's current file
contract is [`rpg-engine/references/state-files.md`](../../rpg-engine/references/state-files.md); that
doc is the authority for *what the current schema is* (`STATE.engine_version 0.11` →
`UNIVERSAL_RPG_SAVE v0.3`). This doc is the *migration* view of it: how to detect where a save sits
relative to that current schema and how to walk it forward.

**Golden rule:** the save is **never modified during version-detection**. Detection only *reads*
`STATE.engine_version`. Every HALT below is **backup-free** — the save is left exactly as found, no
backup taken, no field written. A backup is taken only once the chain resolves to a real applicable
hop (today: `0.10 → 0.11` — see `## Hops`).

## Contract

The ledger's read/resolve protocol. A later pipeline step runs this before touching anything.

### (a) Version-detection order

Read **`STATE.engine_version` FIRST**, before any other action — before backing up, before reading any
other file, before reconciliation. The version stamp is the sole input to detection; content is never
inferred. `CAMPAIGN.engine_ref` may be read **for confirmation only**, never as the detection source.

### (b) Chain-resolution — a numbered adjacency walk

Hops are an explicit `from → to` adjacency: each entry names its own `from` and its own `to` version.
Resolution walks the graph, it does not diff endpoints:

1. `start = STATE.engine_version`.
2. Find the entry where `from == start`.
3. Apply that entry's steps, then set `start = entry.to`.
4. Repeat from step 2 until `start == CURRENT (0.11)`.

**File order is irrelevant — this is a graph, not a list.** Resolution follows `from`/`to` adjacency,
so entries may appear in any order and a future branch resolves unambiguously.

### (c) HALT taxonomy — 5 states, every HALT backup-free

| state | condition | report reason (backup-free HALT) |
|---|---|---|
| current | `engine_version == 0.11` | clean **NO-OP** — emit report, save untouched |
| absent | `engine_version` field missing | HALT "no version stamp" |
| blank | `engine_version` present but empty | HALT "unreadable version" |
| unlisted | present, but no entry where `from == it` (older than floor) | HALT "no migration path" |
| newer | `engine_version` > 0.11 | HALT "save is from a newer engine — do not downgrade" |

Only the `current` row proceeds (to a no-op report); a version with a `## Hops` entry (`0.10`) walks the chain.
The four HALT rows leave the save exactly as found.

### (d) Idempotency-guard semantics

Each ledger step carries a **greppable guard** in the `acceptance-tests.md` A1..A26 style: a literal
`grep` an agent runs and a human reviewer can confirm without running the agent. **Guard true → the
step is already applied → it is a no-op, skip it.** This makes re-applying any entry's steps safe:
re-running the chain on an already-migrated save mutates nothing.

Affirmed example (the final engine_version stamp step):

```
grep -q 'engine_version | 0.11' STATE.md   # true → stamp already applied → skip
```

## Ledger coverage

- **Earliest supported version (genesis baseline):** `0.10`.
- **Known hops:** `0.10 → 0.11` (the power-system schema, 2026-11-30).

`0.10` is the floor: the oldest schema the ledger can resolve a path *to or from*. LEDG-05's "full known
history" resolves to `{0.10, 0.11}`. **Zero hops are fabricated**: no synthetic pre-0.10 schema evolution is
authored, because none ever happened (the skill was authored at `0.10`). Future real hops are appended to
`## Hops` as schema bumps occur.

## Entry template

A fully-worked shape for a FUTURE hop (`0.11 → 0.12` and onward; `0.10 → 0.11` below is a real one). A real entry
carries all of the fields below. Do **not** add an entry until a real schema bump exists — authoring one now would
fabricate a transform.

**Entry header:** `from: 0.11` · `to: 0.12`

**Per-file schema-delta table** (one row per file the hop touches — a hop MUST enumerate the exact
fields it changes; "migrate all fields" without enumeration is forbidden):

| file | field | change | from-shape → to-shape |
|---|---|---|---|
| STATE.md | `<field>` | add / rename / retype / remove | `<old>` → `<new>` |

**Transform steps** (ordered; each is one row of the step table):

| from | to | step | flag | guard | description |
|---|---|---|---|---|---|
| 0.11 | 0.12 | `<what the step does>` | `safe` | `grep -q '<applied-marker>' <file>` | plain-language description of the single mutation |

**Safety flags** — exactly one of:

- `safe` — mechanical, fully specified → proceed.
- `requires_review` — ambiguous or needs semantic judgment → pre-flight HALT.
- `destructive` — removes or overwrites data → pre-flight HALT unless explicitly acknowledged.

**Safety rule (stated once):** `step.flag != safe → pre-flight HALT` — the flag names the reason in the
report; the pipeline does not auto-proceed through a non-`safe` step.

**Fields a real hop MUST name:** `from`, `to`, the per-file schema-delta table (every touched field
enumerated), the ordered transform-steps list, a safety `flag` per step, and a greppable idempotency
`guard` per step.

## Hops

### `from: 0.10` · `to: 0.11` — the power-system tables (2026-11-30)

The apps run this hop on every Load (`python/rpgtui/core/migrate.py` = `rust/src/core/migrate.rs`, data
`python/rpgtui/data/migrate.json`, design `docs/features/migration-0-11.md`); an agent applies the same steps by hand.
**Backup first** (copy the whole save folder to `.backup/pre-0.11-<stamp>/`; the apps' game.db saves keep
`.backup/keep-game-<stamp>-pre-0.11.db`). **Additive only**: create what is absent, append a missing table to a file
that lacks it, never rewrite or delete a row the player made. Every new file is code-owned (the GM never writes it).

**Per-file schema delta**

| file | field | change | from-shape → to-shape |
|---|---|---|---|
| STATE.md | `engine_version` | retype value | `0.10` → `0.11` |
| SKILLFX.md | `## Kinds` table | add (whole skeleton when the file is absent) | — → `\| actor \| skill \| atoms \| kind \| line \| floor \| turn \|` |
| REWARDS.md | `## Deeds` | add file | — → `\| deed \| what \| tier \| state \| dp \| rarity \| item \| title \| skill \| turn \|` |
| ASCEND.md | `## Breakthroughs` | add file (no rows = realm 0) | — → `\| hero \| realm \| to \| result \| insight \| tribulation \| sessions \| retry_after \| turn \|` |
| TRIALS.md | `## Trials` | add file | — → `\| trial \| institution \| kind \| grade \| stages \| scores \| state \| placement \| retry_after \| turn \|` |
| FOES.md | `## Foes` | add file | — → `\| foe \| family \| role \| tier \| name \| seed \| state \| turn \|` |
| LINKS.md | table | add file | — → `\| text \| id \| turn \|` |
| KARMA.md | `## Deeds` | add file | — → `\| deed \| kind \| weight \| why \| turn \|` |
| LEARNING.md | `## Learning items`, `## Inscriptions` | add file / missing table | — → the two `learning.json` heads |
| INSTITUTIONS.md | table | add file | — → `\| id \| name \| kind \| creed \| examiners \| rivals \|` |
| MUTATIONS.md | `## Mutations`, `## Instability`, `## Species` | add file (instability 0) | — → the `mutations.json` `head` + `species_head` |
| POWER.md | stamp (field/value) | add file | — → `profile`, `tier`, `scale`, `realm`, `role_map`, `pool_roles`, `from`, `turn` |
| game.db only | `institution`, `smith_name`, `fame_deed`/`fame_rival` | add tables | fame baselines existing REWARDS/TRIALS deeds at sign 0 (old saves start with no fame) |

Exact header text = the apps' data files (`migrate.json` names each one); skills re-size with no write (sizes are
derived at every use from the POWER `tier` × `ladder_mult^realm`, user decision: the new scale for ALL saves); atom
tags are filled later by the Skill-smith, never by this hop.

**Transform steps**

| from | to | step | flag | guard | description |
|---|---|---|---|---|---|
| 0.10 | 0.11 | backup | `safe` | `ls .backup/ \| grep -q pre-0.11` | copy the save before any write |
| 0.10 | 0.11 | create each absent table file above | `safe` | `test -f <FILE>.md` (per file) | heading `# <STEM>` + its empty header(s) |
| 0.10 | 0.11 | append a missing table (SKILLFX `## Kinds`, LEARNING `## Inscriptions`, …) | `safe` | `grep -q '^## Kinds' SKILLFX.md` (per heading) | appended in the file's own line ending (CRLF kept) |
| 0.10 | 0.11 | stamp POWER.md | `safe` | `test -f POWER.md` | the profile the save now runs at (lens, scale, realm 0 unless ASCEND rows say more, role map from CHARACTER attributes, pool roles from STATE tracks) |
| 0.10 | 0.11 | stamp engine_version (LAST) | `safe` | `grep -q 'engine_version | 0.11' STATE.md` | `engine_version` → `0.11`, nothing else in STATE changes |

`CAMPAIGN.engine_ref` (LOCKED) is not touched.
