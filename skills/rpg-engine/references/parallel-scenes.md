# Parallel scenes — scene scoping, knowledge firewall extension, and clock independence

Extends the `/meanwhile` cutaway mechanism from SKILL.md and the audience-vs-character firewall from
`integrity.md` §2 to support persistent named scenes: two or more simultaneously open scenes, each with
its own participant roster, local clock, and scoped knowledge boundary. Use this spec any turn where the
Director opens, switches, or closes a named scene alongside the primary scene.

## 1. Scene schema (the SCENES.md projection)

Each live scene is a row in the `SCENES.md` projection file in the game folder. `STATE.md`'s `scene` /
`present` / `position` keys continue to describe only the focused scene — the scene currently narrated to
the player. `SCENES.md` holds the full live-scene registry.

| id | label | location | participants | local_day | local_date | status | opened | last_turn | position |
|---|---|---|---|---|---|---|---|---|---|
| scene:chapel | A | the drowned chapel, east nave | @protagonist, npc:elowen | 8774 | "Year 312, Frost 14, 09:40" | focused | T0000 | T0007 | crouched behind the font |
| scene:gatehouse | B | the north gatehouse | npc:warden, npc:patrol-captain | 8774 | "Year 312, Frost 14, 09:38" | live | T0005 | T0006 | |

**Field notes:**
- `id`: stable slug (e.g., `scene:chapel`). Used by ops to target a specific scene.
- `label`: short human label (A, B, or a name) shown in cut headers. Must match the cut header.
- `location`: current setting for this scene's participants.
- `participants`: entity ids present in this scene — defines the knowledge boundary. Replaces `STATE.present` for non-focused scenes; `STATE.present` always reflects the focused scene.
- `local_day`: numeric, same unit as `absolute_day` (see [`state-files.md`](./state-files.md)). Advances independently per scene.
- `local_date`: flavor string derived from `local_day` using the same `CAMPAIGN.calendar` + `CAMPAIGN.epoch` formula as `STATE.world_date`, scoped to this scene's clock.
- `status`: see below.
- `opened`: turn ID when this scene was opened (Tnnnn).
- `last_turn`: last turn that touched this scene. Helps Recall filter to scene-relevant recent history.
- `position`: hero sub-location within this scene (mirrors `STATE.position`). May be empty for scenes the hero is not present in. `scene-focus` reads this cell to restore `STATE.position` on switch-back.

`status`: `focused` (currently narrated to the player) | `live` (open but not the current narration focus) | `closed` (scene ended; row kept for provenance; rolled to `book-NN/` at the 50-turn boundary like other projection rows). Exactly one row carries `status=focused` at any moment.

```
# scene / present / position in STATE.md always describe the FOCUSED scene only.
#   When SCENES.md is non-empty, the focused scene = the SCENES.md row with status=focused.
#   Non-focused live scenes are tracked in SCENES.md exclusively.
# SCENES.md is created at P6 init with an empty table (no rows). Zero rows = no parallel scenes.
#   First parallel scene appends the first data row; the Bookkeeper always has a file to check.
# The scene-focus op (§5) updates all three STATE fields atomically on every scene switch,
#   reading STATE.position FROM the focused scene's SCENES.md position cell, and writing the
#   departing scene's current STATE.position back to its SCENES.md row before switching.
# Craft advisory: prefer two live scenes at a time. More than two simultaneous scenes makes
#   cut-header management unwieldy and risks bleed checks becoming difficult to audit.
#   This is guidance, not a hard rule — the engine supports any number.
```

`SCENES.md` is a projection file — if lost, re-derive from the turn log. Its role classification and
read/write timing are registered in [`state-files.md`](./state-files.md).

## 2. No-bleed rule (knowledge firewall for parallel scenes)

A live scene is a persistent named cutaway — the same mechanism as `/meanwhile` but kept open across
multiple turns. In the existing `integrity.md` §2 firewall, everything the player witnesses during a
cutaway is `audience-known`: the hero does not know it and cannot act on it. The existing
audience-vs-character firewall already enforces the required separation; no new knowledge class is
introduced.

> Scene B's events (NPC actions, world changes, front advances) are committed with `[Tnnnn]` provenance
> and classified `actor-known` (owned by entities in scene B) or `player-visible` (world facts). They are
> shown to the player as `audience-known` during the scene B narration. They are NOT promoted to `character-known` for anyone in scene A until a real in-fiction channel connects the scenes. Recall
> (stage 2) for scene A never includes `actor-known` rows owned exclusively by scene-B participants. The
> existing `integrity.md` §2 audience-vs-character gate enforces this at the input-firewall level.

**Recall filter.** When assembling the stage-2 context packet for the focused scene, Recall excludes
`actor-known` rows in `KNOWLEDGE.md` whose owner is present only in a non-focused scene. This is the
existing classification filter (`actor_id` must own the row) applied per-scene — the same rule, sharper scope.

**Shared world facts.** Player-visible `WORLD.md` facts are global and describe the world's state. A
scene-B event that generates a `player-visible` WORLD fact does NOT automatically make that fact
`character-known` to scene-A participants. The hero in scene A may only act on it if a real in-fiction
channel delivers it (a messenger, visible smoke, an overheard rumour). The Verifier confirms that any
scene-B-derived `player-visible` WORLD fact entering the scene-A stage-2 packet has a plausible
in-fiction delivery channel, not merely a lexical keyword match.

See §9 of [`integrity.md`](./integrity.md) for the pre-show checklist extension that enforces this at every turn.

## 3. Cut header (scene-switch narration format)

Every scene switch begins its narration block with a fixed one-line header as the first line, then a blank
line, then prose. The header is orientation, not prose.

```
--- [SCENE B · North Gatehouse · Year 312, Frost 14, 09:38 · @protagonist, npc:elowen] ---
```

Fields: `SCENE <label>` (must match the `label` in `SCENES.md` for this scene) · `<location>` ·
`<local_date>` · `<participants>`. All four required. Participants are listed as a short `· <list>` tail
using the ids from the `SCENES.md` participants cell — not a verbose roster.

**Grep signal** — a scene-switch turn without this pattern on its narration block's first line is a
non-compliance:

```
grep -oE '^\-\-\- \[SCENE [A-Z]' games/<slug>/TURNS/*.md
```

**Craft note.** The header is a cut card, not a mechanical stamp. Keep it brief. Do not editorialize.
The prose immediately following carries the dramatic weight. Think of it as the chapter-number page of a
novel — one second of orientation, then the story resumes. The format becomes invisible once it is a
convention the player recognizes.

## 4. Local-clock model (per-scene absolute timestamps)

Each scene carries its own `local_day` and `local_date` in `SCENES.md`. Clocks advance independently via
explicit `scene-set` ops. No offset arithmetic; `local_day` uses the same unit and derivation as
`STATE.absolute_day`.

To advance scene A's clock after resolving a turn focused on scene:chapel:

```
scene-set scene:chapel  local_day = 8775
scene-set scene:chapel  local_date = "Year 312, Frost 15, 06:00"
```

The `scene:gatehouse` rows are untouched; scene B's clock stays at its last explicitly set value until a
turn focused on scene B emits a `scene-set` op.

**Clock sync.** Every turn that advances `STATE.absolute_day` for the focused scene MUST also emit
`scene-set <focused-scene-id> local_day = <new_value>` and `scene-set <focused-scene-id> local_date =
<new_value>`. In single-scene play (`SCENES.md` empty), this rule does not apply; the skill remains
backward compatible.

**Reconciliation on meeting.** Clocks reconcile when characters from two scenes meet through a real in-fiction channel: the
Director locks a shared time in the resolution pass. The convergence envelope sets both scenes and STATE to
the LATER of the two `local_day` values — time does not go backward:

```
scene-set scene:chapel    local_day = 8776
scene-set scene:chapel    local_date = "Year 312, Frost 16, 14:00"
scene-set scene:gatehouse local_day = 8776
scene-set scene:gatehouse local_date = "Year 312, Frost 16, 14:00"
set STATE.absolute_day = 8776
set STATE.world_date = "Year 312, Frost 16, 14:00"
```

If scene B's clock is behind scene A's at convergence, the shared time is set to scene A's later value.
The scene-B characters are treated as having experienced time-compression — narrate the gap, but
`absolute_day` is never decreased.

## 5. Scene-switch operations (turn envelope)

For the full op vocabulary see [`async-save.md`](./async-save.md); this section covers only the four scene ops.

| Op | Syntax | Effect |
|----|--------|--------|
| `scene-open` | `scene-open <id> label=<L> location=<loc> participants=<ids> local_day=<N> local_date=<str>` | Add a new row to `SCENES.md` with `status=live` |
| `scene-set` | `scene-set <id> <field> = <value>` | Update a single field on an existing `SCENES.md` row (clock advance, participant change, status change) |
| `scene-focus` | `scene-focus <id>` | Compound op: writes the departing scene's current `STATE.position` back to its `SCENES.md` row, then sets `status=focused` on `<id>`, `status=live` on the previously focused scene, and restores `STATE.scene` / `STATE.present` / `STATE.position` from the target scene's `SCENES.md` row — all three STATE fields change atomically |
| `scene-close` | `scene-close <id>` | Sets `status=closed`; participants return to the remaining scene(s) |

Scene switch decision is made at stage 1 (Director forward beat). The `scene-focus` op is locked at stage 4 (resolution). The cut header is emitted at stage 5 (narration — it is the first line of the switched-to scene). `SCENES.md` rows are written at stage 9 (Bookkeeper). `STATE.scene` / `STATE.present` / `STATE.position` are updated atomically by `scene-focus` as part of the stage-9 write.

**Atomic STATE update.** `scene-focus` is the only op that writes `STATE.md` outside the normal `set` op. On every scene switch it (1) saves the departing scene's `STATE.position` to its `SCENES.md` position cell, then (2) reads the target scene's `SCENES.md` row and restores `STATE.scene`, `STATE.present`, and `STATE.position` — all in a single write. No partial-write window. If split into separate `set` ops, apply in the order: `scene` → `present` → `position`, with no other ops interleaved.

## 6. Commands

For the full command table see [`commands.md`](./commands.md); this section lists the three commands that
involve `SCENES.md`.

| Command | Class | Effect |
|---------|-------|--------|
| `/scene-switch <id>` | CUTAWAY | Switch narrative focus to a live scene. Emits the cut header (§3) as the first narration line. Fires a `scene-focus` op; Bookkeeper updates `SCENES.md` and rewrites `STATE.scene` / `STATE.present` / `STATE.position`. |
| `/scene-close <id>` | ADVANCING | Close a named scene. Fires `scene-close` op. Participants return to the remaining scene(s). Commits with `[Tnnnn]` provenance. |
| `/meanwhile [--persist \| scene-id]` | CUTAWAY | Without `--persist` or a scene id, unchanged (transient one-off cutaway). With `--persist` or a named scene id (e.g. `/meanwhile scene:gatehouse`), opens a persistent named scene via `scene-open` op: adds a `SCENES.md` row with `status=live` and keeps it open across subsequent turns. |

## 7. Common pitfalls

**STATE drift after scene-focus.** After a `scene-focus` op, if only `STATE.present` is updated while
`STATE.scene` and `STATE.position` are left stale, `STATE.md` describes a hybrid of two scenes — a silent
violation of the ONE-row-per-key rule. Avoid this by treating `scene-focus` as a compound op that
atomically sets all three STATE fields (`scene`, `present`, `position`) from the target scene's `SCENES.md`
row in a single write.

**Clock advance without scene-set op.** The Director advances in-scene time via `set STATE.absolute_day`
without also emitting `scene-set <focused-scene> local_day`. The focused scene's `SCENES.md` row then
carries a stale `local_day`, making clock comparison at convergence unreliable. Every turn that advances
`STATE.absolute_day` must also emit the corresponding `scene-set` op for the focused scene; omitting it is
a consistency bug detectable at convergence.

**Knowledge bleed via shared WORLD facts.** Scene B's events are written as `player-visible` WORLD facts
because they are publicly observable. The hero in scene A then "discovers" the fact via a lexical retrieval
hit, since `WORLD.md`'s `player-visible` facts are not scene-scoped. The spec rule is: `player-visible`
WORLD facts are global, but acting on them is still gated by real in-fiction delivery. The Verifier must
confirm any scene-B-derived WORLD fact in the scene-A stage-2 packet has a plausible in-fiction delivery
channel, not just a lexical keyword match.

**Convergence sets time backward.** Scene A has `local_day = 8780` and scene B has `local_day = 8774`.
The Director sets `absolute_day = 8774` to "meet in the past." This violates the monotonic-time rule:
convergence always sets time to the LATER of the two scene clocks. The earlier scene's characters are
treated as having experienced time-compression — narrate the gap, keep `absolute_day` non-decreasing.

**Parallel scenes in single-scene campaigns.** The spec applies `scene-open` and `scene-set` ops
universally, but in single-scene play `SCENES.md` is empty (no rows) rather than absent. The Bookkeeper
always has a file to check; zero rows means no parallel-scene behavior. Do not skip creating `SCENES.md`
at P6 init: an absent file requires an absent-file code path everywhere; an empty table does not.

## Cross-references

- [`integrity.md`](./integrity.md) — §2 audience-vs-character gate and §9 pre-show checklist (the firewall this spec extends)
- [`state-files.md`](./state-files.md) — SCENES.md file template, STATE.md schema, absolute_day/world_date time model
- [`state-files.md`](./state-files.md) — SCENES.md classification (projection), read/write-by-stage registration, always-loaded status (see § File-set section)
- [`async-save.md`](./async-save.md) — full op vocabulary, four-role table, stage fg/bg map, Bookkeeper write ownership
- [`commands.md`](./commands.md) — full command table including /scene-switch, /scene-close, /meanwhile
- [`recall-rag.md`](./recall-rag.md) — RetrievalScope classification filter, always-loaded vs scoped definitions
