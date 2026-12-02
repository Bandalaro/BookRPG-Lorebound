# World & belief state files

> Split from state-files.md (Phase 18). WORLD.md, RELATIONSHIPS.md, KNOWLEDGE.md, INDEX.md.

## WORLD.md  (append entities & facts; cite the turn)

```markdown
# WORLD

## Entities
| id | description | since |
|---|---|---|
| @protagonist | Vess Oren | T0000 |
| npc:elowen | covenant scribe, mentor | T0000 |
| loc:drowned-chapel | flooded ruin east of the city | T0000 |

## Facts
| class | fact | valid_from | valid_to | turn |
|---|---|---|---|---|
| player-visible | The chapel floods at high tide. | T0000 | — | T0000 |
| character-known | Elowen gave Vess the sealed letter. | T0000 | — | T0000 |
| player-visible | The east door is barred from the far side. | T0003 | — | T0003 |

# class: player-visible | character-known | actor-known | gm-secret
```

> `gm-secret` facts live in `GM_SECRET.md`. Supersede a fact by adding a new row with a new `valid_from`
> and setting the old row's `valid_to=Tnnnn` (never delete it). `valid_to = —` means still current.

---

## RELATIONSHIPS.md  (directed edges; six axes, each -1..1)

```markdown
# RELATIONSHIPS
# directed edges; axes trust/respect/affection/fear/rivalry/obligation, each -1..1; blank = unchanged
| source | target | trust | respect | affection | fear | rivalry | obligation | turn |
|---|---|---|---|---|---|---|---|---|
| npc:elowen | @protagonist | 0.6 | | 0.4 | | | | T0000 |
| @protagonist | npc:elowen | 0.7 | | | | | | T0000 |
```

Edges are **directed** (A→B need not equal B→A) and change by at most ~0.15 per witnessed event, only
from a committed turn. Never infer a relationship change from prose alone. To change an axis, append a
new row (latest row for a source→target pair wins) or rewrite the pair's row with the new value and the
committing turn id.

> **Dedup key for `add`/`edge` ops:** `[Tnnnn]` + source + target + relationship kind. Same as the
> latest-wins upsert key. A re-applied op with the same key is a no-op. No new field — the key is
> composed from existing columns.

> **Inert-edge soft-cap & prune (GUARD-04, D-18/D-19/D-20).** Over hundreds of turns an NPC can accrue
> unbounded edges; this rule bounds them WITHOUT a hard cap. All of it operates on top of the existing
> edges as committed `[Tnnnn]` ops — the ~0.15/event cap and the `[Tnnnn]`+pair dedup are preserved, and
> the rule is pure-until-commit (decide in Stage 6, write at commit).
>
> **Inert predicate (D-18) — deterministic, greppable.** An edge is **inert** (prunable) when it is BOTH:
> - **stale** — its `turn` is unchanged for `N = 30` advancing turns, AND
> - **near-neutral** — `|value|` is below the near-neutral threshold `|value| < 0.1` on ALL six axes.
>
> **Never pruned (protected):** edges linked to a `married`/`children` fact, edges on an active front, and
> strong bonds (any `|axis| >= 0.5`). Protected edges NEVER count against forced pruning.
>
> **Soft per-NPC cap (D-19).** A **soft-cap** of `20` live edges per NPC (mirroring the THREADS 20-cap
> number) triggers a prune pass when exceeded: archive the **most-inert-first** (stalest + most neutral)
> until back under cap. If still over cap after protecting all protected edges, surface a warning — it
> **never blocks** recording a new legitimate edge (no hard cap — contrast the THREADS hard-20).
>
> **Archive to `book-NN/` (D-20) — copy → verify count → delete, never a bare move** (the rpg-patchwork
> archive discipline; mirrors the Book-archiving rule above). Pruned inert edges are written to `book-NN/`
> carrying their last axis values + `[Tnnnn]`; copy, confirm the count landed, only then delete the live
> rows. Nothing is lost, only moved off the hot path.
>
> **Restorable.** If the pair interacts again the edge is **re-activated** from the archive via a committed
> `[Tnnnn]` op — history preserved ("they remember each other"). Restore reads the recovery glob
> `book-*/` (same glob as turn-file recovery), so `book-NN/` and `book-*/` are both scanned.

### Dependencies

This sub-table records **directed** dependency between NPCs, factions and the hero (A-depends-on-B is stored
independently of B-depends-on-A), keyed by the same `[Tnnnn]` + source + target upsert convention as the axis edges.
`source` / `target` take any entity id: `npc:`, `faction:`, `@protagonist` (an NPC may depend on the hero, or the
hero on an NPC), or a substance / item / vice name for an addiction (`| @protagonist | Ox Draught | [ vice:med ] |`,
living-world.md C2d §7b — the row's `turn` is the last dose).

```markdown
| source | target | type:strength | turn |
|---|---|---|---|
| npc:mira | npc:calder | [ material:high, emotional:med ] | T0000 |
| npc:calder | @protagonist | [ protection:med ] | T0000 |
| @protagonist | black lotus | [ vice:low ] | T0000 |
```

Column definitions:
- `source` — the entity that depends (A in A-depends-on-B)
- `target` — the entity depended on (B)
- `type:strength` — a bracket-list of one or more `type:strength` pairs. Type ∈ { material, worship/reverence, protection, emotional, obligation, vice, informational }. Strength ∈ { low, med, high } (mirrors the `need:` tiers). Examples: `[ material:high ]` or `[ material:high, emotional:med ]`.
- `turn` — the committing turn id

> **Dedup key for dependency rows:** `[Tnnnn]` + source + target. Same-key re-application is a no-op.
> Latest row for a source→target pair wins. A-depends-on-B and B-depends-on-A are **separate rows**.

**Strongest-tier rule:** The desperation override (PART C, Plan 14-02) keys off the **strongest**
strength tier in the `type:strength` list for the relevant source→target pair. Multiple dependency
types per pair are allowed (bracket-list); the strongest governs.

**Vice pointer:** `type: vice` dependency is how the addiction arc (living-world.md C2d,
Plan 14-02) records a supplier relationship.

---

## KNOWLEDGE.md  (who knows what — the belief store)

```markdown
# KNOWLEDGE
# status: confirmed | known | suspected | rumor | false
| owner | status | content | source | class | turn |
|---|---|---|---|---|---|
| @protagonist | known | the seal is forged | elowen (testimony) | character-known | T0000 |
| npc:elowen | confirmed | the seal is forged | firsthand | actor-known | T0000 |
| npc:warden | rumor | a fugitive scribe fled east | tavern gossip | actor-known | T0005 |
```

An NPC may act on a row ONLY if it owns that row. A public fact in `WORLD.md` does NOT give every NPC
knowledge — knowledge requires an owned row here with a real source.

> **Dedup key for `add` ops:** `[Tnnnn]` + holder + fact-id (first ~40 chars of the fact text as a
> stable identifier). A re-applied `add` with the same key is a no-op; the row already exists.
> No new field — the key is composed from existing columns.

---

## INDEX.md  (fast lookup for large worlds)

```markdown
# INDEX   (entity id -> where it lives; keep current as the world grows)
| entity id | location |
|---|---|
| npc:elowen | NPCS.md#npc-elowen |
| npc:duke-aldric | NPCS/npc-duke-aldric.md |
| house:varn | FACTIONS.md#house-varn |
| city:greyhold | GAZETTEER.md#city-greyhold |
```

---

