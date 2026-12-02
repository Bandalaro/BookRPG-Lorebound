# State files — per-game folder layout & templates

Every campaign is one folder: `games/<campaign-slug>/`. Copy these templates exactly. Example values
are synthetic. In-world time uses a numeric `absolute_day` plus a flavor `world_date`. This file set
is the `.md` stand-in for the engine's SQLite tables + RAG layer:

> For each file's role classification and its read/write timing in the turn loop, see [§ File-set — classification, timing, and recall status](#file-set--classification-timing-and-recall-status) below.

| Engine concept | File here |
|---|---|
| GDC (locked contract) | `CAMPAIGN.md` |
| character projection | `CHARACTER.md` |
| campaign projection / checkpoint | `STATE.md` |
| world_entities + information_records | `WORLD.md` |
| world_edges (6 social axes) | `RELATIONSHIPS.md` |
| belief_records + knowledge_transfers | `KNOWLEDGE.md` |
| actor_memories (episodic recall) | `JOURNAL.md` |
| open narrative threads (never decays) | `THREADS.md` |
| live scene registry (parallel scenes) | `SCENES.md` |
| places (countries/cities) | `GAZETTEER.md` |
| factions/houses/sects + rankings | `FACTIONS.md` |
| important NPC profiles | `NPCS.md` (or `NPCS/<id>.md` for big casts); every named NPC card has a distinct `type: XXXX` (personalities.md "Cast diversity") |
| gm-secret classification + story_fronts | `GM_SECRET.md` |
| event log (append-only) | `TURNS/<NNNN>.md` |
| dice ledger (append-only) | `DICE.md` |
| entity index (id → file) | `INDEX.md` |
| reading dashboard (where to look) | `START-HERE.md` |
| book summaries (every 50 turns) | `CHRONICLE.md` |

```
games/<slug>/
  START-HERE.md      # reading dashboard — where to look for everything (written at init)
  CAMPAIGN.md        # locked GDC (content_rating, calendar, tracks, death profile)
  COMMANDS.md        # player command sheet (copied in at P6 init; player-facing cheat sheet)
  CHARACTER.md       # locked character sheet (incl. Personality block + age)
  STATE.md           # current authoritative state (rewritten each commit)
  WORLD.md           # entities + public/known facts
  GAZETTEER.md       # countries, cities, regions (named) — world genesis P5b
  FACTIONS.md        # houses/sects/orgs: major/minor + rankings + leaders + standing
  NPCS.md            # layered personality profiles (or shard as NPCS/<id>.md)
  RELATIONSHIPS.md   # directed social edges
  KNOWLEDGE.md       # who-knows-what (beliefs + provenance)
  JOURNAL.md         # hero's deed log + episodic memory (salience-ranked)
  THREADS.md         # open narrative threads — always loaded, never decays out of recall
  SCENES.md          # live scene registry — one row per open scene; created at P6 init (empty)
  DICE.md            # append-only roll ledger (auditable randomness)
  INDEX.md           # entity id -> file/section (fast lookup for big worlds)
  CHRONICLE.md       # one compact summary per 50-turn Book (long campaigns)
  GM_SECRET.md       # hidden: never shown to player
  TURNS/
    0100.md          # ACTIVE turns only (the current, not-yet-archived Book)
    0101.md
    ...
    book-01/         # archived Book 1 (T0000-T0049) — moved, NOT deleted
      _SUMMARY.md    # the Book's recap (co-located so the folder is self-describing)
      0000.md
      ...
    book-02/         # archived Book 2 (T0050-T0099)
      ...
  NPCS/              # OPTIONAL: NPCS/<id>.md per important NPC when the cast is large
```

**Book archiving (every 50 turns).** When the latest committed turn crosses a 50 boundary (T0050,
T0100, …), the Bookkeeper rolls the completed block into a **Book**:
1. Append its compact summary to `CHRONICLE.md` and copy it to `TURNS/book-NN/_SUMMARY.md`.
2. Reconcile `THREADS.md` (resolved threads retired, open threads carried forward).
3. **Archive the block's turn files** into `TURNS/book-NN/` using **copy → verify count → delete**, never
   a bare move: copy the 50 files, confirm all 50 landed, only then remove the originals. Turns are the
   source of truth; a move bug would lose them. Numbering stays monotonic; recovery globs `TURNS/` **and**
   `TURNS/book-*/`.
4. **Roll up the derived files too** (they grow unbounded otherwise, and they are what recall reads each
   turn): move this block's `JOURNAL.md` and `DICE.md` rows into `book-NN/JOURNAL.md` / `book-NN/DICE.md`,
   leaving the active files holding only the current block; and **compact** `WORLD.md` / `KNOWLEDGE.md` by
   moving rows already closed with a `valid_to` into `book-NN/` (current rows — `valid_to = —` — stay
   live). `STATE.md`, `CHARACTER.md`, `THREADS.md`, `CHRONICLE.md`, `NPCS.md`, `GAZETTEER.md`, `FACTIONS.md`
   are not rolled up (small, or always-current). The Book summary + `THREADS.md` preserve everything the
   archived rows held; nothing important is lost, only moved off the hot path.

**Table format rule:** every record-oriented file below is a GitHub-flavored markdown table — header
row, separator row, one row per record. **Appending = add one `| ... |` line** to the end of the
table; you do not need to pad columns to align. If a cell's text contains a literal `|`, escape it as
`\|`. Rewrite-in-place files (`STATE.md`, `CHARACTER.md`) are whole-file replacements each commit.

**Retrieval rule (the RAG stand-in):** you may read any file, but you may only *narrate* or *let an
NPC act on* content whose `class` is allowed for that audience (player sees `player-visible`; the
protagonist also knows `character-known`; an NPC acts on `actor-known` rows it owns in `KNOWLEDGE.md`).
`gm-secret` is engine-only. **Recall window:** each turn read a BOUNDED slice that stays the same size
no matter how long the campaign runs — read **always**: `THREADS.md` (all open threads) and
`CHRONICLE.md` (every Book summary); read **scoped**: the current scene's `present` entities, the last
~8 turns in the ACTIVE `TURNS/`, the highest-salience journal entries, and anything named by the player
— using `INDEX.md` to jump to entities. Archived `TURNS/book-*/` files are NOT scanned each turn; their
content survives in the Book summaries and in `THREADS.md`. This is what keeps continuity: `THREADS.md`
never decays out of recall, so a thread planted 60 turns ago still surfaces. Don't re-scan the whole
world every turn. Respect `valid_to` (expired facts are not current truth).

`GAZETTEER.md`, `FACTIONS.md`, and `NPCS.md` are created during **P5b world genesis**; their shapes
and genre presets are in [`world-genesis.md`](./world-genesis.md).

---


## Per-file templates were split (Phase 18) — pointer index

| State file | Template now in |
|------------|-----------------|
| CAMPAIGN.md, COMMANDS.md, CHARACTER.md, STATE.md, START-HERE.md | [`state-files/checkpoint-and-character.md`](./state-files/checkpoint-and-character.md) |
| WORLD.md, RELATIONSHIPS.md, KNOWLEDGE.md, INDEX.md | [`state-files/world-and-belief.md`](./state-files/world-and-belief.md) |
| JOURNAL.md, THREADS.md, SCENES.md, CHRONICLE.md | [`state-files/memory-and-scenes.md`](./state-files/memory-and-scenes.md) |
| GM_SECRET.md, DICE.md, TURNS/<NNNN>.md | [`state-files/engine-ledgers.md`](./state-files/engine-ledgers.md) |

## File-set — classification, timing, and recall status

This section classifies every game-folder `.md` file by role and pins its read/write timing in the
nine-stage loop. File **shapes** (templates) live above in this file; the stage fg/bg split and the
four-role table live in [`async-save.md`](./async-save.md). This section adds only what those do not:
per-file role classification, stage-level read/write timing, always-loaded-vs-scoped status, and the
minimality cross-check.

---

## Classification

Every game-folder `.md` file falls into one of four classes:

- **source-of-truth** — append-only records; never re-derived; everything else re-derives from these.
- **projection** — re-derivable from the turn log; the Bookkeeper rewrites or appends them each committed turn; if they lag or are lost, re-derive from the turn log (see [`async-save.md`](./async-save.md)).
- **derived** — convenience summaries built from projections and the turn log; rebuilt at the Book boundary.
- **contract & static** — written once or rarely; not re-derived from turns; provide the locked contract or scaffolding the turn log obeys.

The source-of-truth hierarchy: `TURNS/<NNNN>.md` (and `DICE.md`) are the durable anchors. Projections re-derive from them. Derived files summarise projections. Contract & static files precede the log — the log obeys them, not the reverse; `CAMPAIGN.md` can never be re-derived from the turn log.

| File | Class | Role |
|------|-------|------|
| `TURNS/<NNNN>.md` | **source-of-truth** | Append-only decision envelope; the only durable Director write per turn; all projections re-derive from it — see [§ TURNS/<NNNN>.md above](#turnsnnnnmd-append-only-decision-envelope--the-audit-trail) |
| `DICE.md` | **source-of-truth** | Append-only roll ledger indexed by `rng_cursor`; source of truth for randomness — see [§ DICE.md above](#dicemd-append-only-roll-ledger--auditable-randomness) |
| `STATE.md` | **projection** | Current checkpoint; rewritten whole each committed turn; P8 resume reads this for speed, but the turn log wins if they diverge — see [§ STATE.md above](#statemd-rewritten-every-commit--the-current-checkpoint) |
| `SCENES.md` | **projection** | Live scene registry; one row per open scene; focused scene = STATE.scene. Bookkeeper rewrites rows on scene-state ops. Created at P6 init (empty table). — see [§ SCENES.md above](#scenesmd-live-scene-registry--one-row-per-open-scene) |
| `CHARACTER.md` | **projection** | Character sheet; written at genesis (P4/P5 authored), then Bookkeeper-owned on progression commits at stage 9 — see [§ CHARACTER.md above](#charactermd-rewritten-in-place-when-it-changes) |
| `WORLD.md` | **projection** | Entities + facts with `valid_from`/`valid_to`; supersede-not-delete; `valid_to`-closed rows rolled to `book-NN/` at the 50-turn boundary — see [§ WORLD.md above](#worldmd-append-entities--facts-cite-the-turn) |
| `RELATIONSHIPS.md` | **projection** | Directed six-axis social edges; latest row per `source→target` pair wins — see [§ RELATIONSHIPS.md above](#relationshipsmd-directed-edges-six-axes-each--11) |
| `KNOWLEDGE.md` | **projection** | Who-knows-what belief store; an NPC may act only on a row it owns; `valid_to`-closed rows rolled to `book-NN/` at boundary — see [§ KNOWLEDGE.md above](#knowledgemd-who-knows-what--the-belief-store) |
| `THREADS.md` | **projection** (always-loaded) | Open narrative loops; read every turn by Director (stage 1) and Recall (stage 2); never decays out of recall — see [§ THREADS.md above](#threadsmd-open-narrative-threads--always-in-recall-never-decays) |
| `NPCS.md` / `NPCS/<id>.md` | **projection** | Layered NPC personality cards, each with a distinct `type:` (the apps fill a missing / taken one); sharded as `NPCS/<id>.md` when the cast is large; always-load voice exception for entities in `STATE.present` — see [§ NPCS.md above](#npcsmd-or-npcsidmd-for-big-casts) |
| `GAZETTEER.md` | **projection** | Named countries/cities/regions; created at P5b world genesis — see [§ GAZETTEER.md above](#gazetteermd) |
| `FACTIONS.md` | **projection** | Houses/sects/orgs + rankings; created at P5b world genesis — see [§ FACTIONS.md above](#factionsmd) |
| `GM_SECRET.md` | **projection** — gm-secret, engine-only | Arc objective + hidden facts + story fronts; Director-side only; **NEVER enters a context packet or narration** — see [§ GM_SECRET.md above](#gm_secretmd-never-shown-to-the-player) |
| `INDEX.md` | **projection** | Entity id → file/section; jump-lookup; created at P6 init, updated as new entities are registered — see [§ INDEX.md above](#indexmd-fast-lookup-for-large-worlds) |
| `JOURNAL.md` | **derived** (episodic) | Deed log + salience-ranked episodic memory; also the turn table-of-contents; rolled up into `book-NN/JOURNAL.md` at the 50-turn boundary. **Episodic digest tier:** every 20 committed turns a digest row (covering those 20 turns, storing source turn ids + bounded excerpts) is appended here as a marked digest row — see [§ JOURNAL.md above](#journalmd-heros-deed-log--episodic-memory--salience-ranked-recall) |
| `CHRONICLE.md` | **derived** (always-loaded) | One compact summary per 50-turn Book; always-loaded recall surface for archived turns. **Episodic digest tier:** the 20-turn digest may also be kept alongside `CHRONICLE.md` entries — see [§ CHRONICLE.md above](#chroniclemd-one-summary-per-50-turn-book--long-campaign-recall) |
| `TURNS/book-NN/_SUMMARY.md` | **derived** | Co-located copy of the Book's CHRONICLE entry; archival self-description so the archived folder is self-describing; not directly read by Recall (CHRONICLE.md is the recall surface) |
| `CAMPAIGN.md` | **contract & static** (locked GDC) | Genre, calendar, tracks, death profile, content rating; written once at P2, never mutated on a turn; the turn log obeys it, so it cannot be re-derived from the log — see [§ CAMPAIGN.md above](#campaignmd) |
| `COMMANDS.md` | **contract & static** (player-facing) | Player command sheet; written once at P6 init; not game state — see [§ COMMANDS.md above](#commandsmd-player-command-sheet--written-once-at-p6-init) |
| `START-HERE.md` | **contract & static** (player-facing) | Reading dashboard; written once at P6 init; not game state — see [§ START-HERE.md above](#start-heremd-reading-dashboard--written-once-at-p6-init-refresh-the-pointers-if-files-move) |

**Notes on the classes:**

- *Source-of-truth* records are never re-derived. Projections re-derive from the turn log ([`async-save.md`](./async-save.md) — recovery section). Derived files re-build at the 50-turn Book boundary. Contract & static files are written once or rarely, and the rest of the skill obeys them.
- `GM_SECRET.md` is classified projection because the Bookkeeper advances its `front` clocks via `front` ops in the turn envelope. It is **gm-secret, engine-only — Director-side; NEVER enters a context packet or narration.**
- `CHRONICLE.md` and `JOURNAL.md` carry the **episodic digest tier**: every 20 committed turns, a digest row covering that block is appended (source turn ids + bounded excerpts). The digest is additional recall scaffolding; the originals are not rewritten. This tier sits inside these files, not in a separate file.

### Excluded (not part of this skill's file set)

| Excluded | Reason |
|----------|--------|
| `AUDIT.md` | Owned by the `rpg-audit` companion skill (append-only player-safe audit log); not written or read by any nine-stage turn stage; schema is the companion's concern |
| `LEARNING.md` | Lens-owned: only an educational campaign in `educational_mode: classroom` keeps it (player-safe skills report, one section appended per chapter debrief); format in [`genre-lenses/educational.md`](./genre-lenses/educational.md); not part of the default file set |
| `.bookkeeper/last_projected`, `.bookkeeper/error` | Not `.md` game-state files; Bookkeeper operational sentinels for projection ordering and error signaling — referenced in [`async-save.md`](./async-save.md) but outside the game-state file set |
| Episodic digest rows | Not a separate file; rows appended inside `JOURNAL.md` (and optionally alongside `CHRONICLE.md`) — classified as part of those files' rows above |
| Skill-internal files (`SKILL.md`, `references/*.md`, `docs/*`) | These are the skill itself, not campaign state; they are not game-folder files |
| `references/subagents.md` | Skill-internal spec; not a game-folder file; documents the runner and fallback for Recall, Bookkeeper, and Verifier — see [`subagents.md`](./subagents.md) |
| `references/genre-lenses/` | Opt-in genre-lens files; loaded only when `genre_lens:` is set in `CAMPAIGN.md`; not part of the default campaign file set |

---

## Read/write by stage

Stage ownership recap is in [`async-save.md`](./async-save.md) (four-role table + fg/bg map). The table
below is keyed by **file**, adding always-loaded-vs-scoped and the second write path at the Book boundary.

| File | Read by stage(s) | Written by stage(s) | Recall |
|------|-----------------|---------------------|--------|
| `TURNS/<NNNN>.md` | 2 (last ~8 active turns); P8 resume + recovery (glob `TURNS/` and `TURNS/book-*/`) | 9 (mechanical envelope + exact shown Narration) | Scoped — last ~8 active turns only; archived `book-*` NOT scanned each turn |
| `TURNS/book-NN/<NNNN>.md` | Recovery + `/find` only | 9 (Book archive at 50-turn boundary via copy → verify → delete) | Not scanned each turn; CHRONICLE.md is the recall surface |
| `TURNS/book-NN/_SUMMARY.md` | Recovery; P8 resume orientation | 9 (Book archive at 50-turn boundary) | Not scanned each turn; CHRONICLE.md is the recall surface |
| `DICE.md` | 5 (Verifier: confirm roll recorded); acceptance tests / `rpg-audit` | 4 (append per roll); also: 9 on 50-turn boundary → active rows rolled into `book-NN/DICE.md` | Scoped (in-session; confirmed once per turn) |
| `STATE.md` | 2 (current-authority tier: scene / present / position); P8 resume | 9 (rewritten whole each committed turn) | Always in-session cache after first load; small contract |
| `SCENES.md` | 2 (Recall: determines which scenes are live, scopes the packet per scene); 1 (Director: reads focused scene before the forward beat) | P6 init (written empty); 9 (Bookkeeper: `scene-open`, `scene-set`, `scene-focus`, `scene-close` ops) | **Always-loaded** when SCENES.md is non-empty (small, like STATE.md; required context for every turn with active parallel scenes). Treat absent/empty SCENES.md as: no parallel scenes. |
| `CHARACTER.md` | 2; 4 (capability calc against T bands) | P4/P5 genesis (authored); 9 (Bookkeeper on progression commits) | Scoped (loaded on resume; reloaded on progression change) |
| `WORLD.md` | 2 (lexical route; `valid_to` filter); 6 (offscreen NPC moves read context) | P5b genesis; 9 (append + supersede-not-delete); also: 9 on 50-turn boundary → `valid_to`-closed rows rolled into `book-NN/WORLD.md` | Scoped (current rows; closed rows rolled to `book-NN/` at boundary) |
| `GAZETTEER.md` | 2 (on demand via INDEX; VIEW /map) | P5b genesis | Scoped (on demand) |
| `FACTIONS.md` | 2 (on demand; VIEW /factions) | P5b genesis | Scoped (on demand) |
| `NPCS.md` / `NPCS/<id>.md` | 2 (graph route); 3 (voice — always-load for present NPCs); 6 (offscreen NPC move context) | P5b genesis; 6/9 (new NPC rows; profile updates) | Scoped — **voice exception:** always-load for every NPC in `STATE.present` |
| `RELATIONSHIPS.md` | 2 (graph route, ≤8 hops); 3 (actor's known edges) | P6 init; 9 (edge upsert) | Scoped |
| `KNOWLEDGE.md` | 2 (lexical route; classification filter); 3 (actor-known rows for the acting NPC) | P6 init; 9 (append belief rows); also: 9 on 50-turn boundary → `valid_to`-closed rows rolled into `book-NN/KNOWLEDGE.md` | Scoped (current rows; closed rows rolled to `book-NN/` at boundary) |
| `THREADS.md` | 1 (Director: forward beat, open fronts); 2 (always-loaded) | P6 init (empty); 7 (advance/resolve thread ops via `thread` op in envelope) | **Always-loaded** — never decays out of recall |
| `JOURNAL.md` | 2 (lexical + episodic routes; salience-ranked top rows) | P6 init (empty); 8 (deed + salience rows; 20-turn episodic digest row); also: 9 on 50-turn boundary → active rows rolled into `book-NN/JOURNAL.md` | Scoped (salience-ranked top rows; rolled to `book-NN/JOURNAL.md` at boundary) |
| `INDEX.md` | 2 (jump to entity file) | P6 init; 9 (new entity registrations) | Scoped (pointer-only; not fully loaded) |
| `CHRONICLE.md` | 2 (always-loaded; every Book summary); VIEW /recap, /chapters | 9 (Book summary appended on 50-turn boundary) | **Always-loaded** — every Book summary; bounded in size (one entry per 50 turns) |
| `GM_SECRET.md` | 1 (Director: arc objective, Dramatic Question, fronts); 5 (Verifier: PROTECTED_CANARY / no-leak check) | P5b genesis; 7 (front-clock ops via `front` op in the turn envelope) | **Director-side only — never in the stage-2 Recall packet** |
| `CAMPAIGN.md` | 0 (content rating / firewall); 4 (T bands, death profile); 6 (cadence, `fronts_advance`) | P2 init (written once; `LOCKED = true`) | Always in context (small, locked; never mutated after init) |
| `COMMANDS.md` | VIEW /help | P6 init (written once) | Not part of turn recall |
| `START-HERE.md` | Human readers (orientation); not read by any turn stage | P6 init (written once) | Not part of turn recall |

**Notes on the table:**

- Stage 5 reads the stage-2 packet, not files directly. Stage 0 classifies/firewalls; it reads `CAMPAIGN.md` (content rating) but authors nothing.
- "Written at stage 9" = the Bookkeeper applying the turn envelope ops in one batched projection pass. Not all projections land at stage 9: `THREADS.md` is written at **stage 7** (story-fronts), `JOURNAL.md` at **stage 8** (memory), `GM_SECRET.md` front-clocks at **stage 7**; `STATE.md` and the remaining projections/derived files land in the **stage 9** batched pass.
- The **second write path** (50-turn Book boundary, also stage 9): `JOURNAL.md`, `DICE.md`, `WORLD.md`, `KNOWLEDGE.md` active rows are rolled into `TURNS/book-NN/` (copy → verify count → delete). This prevents unbounded growth and keeps the hot-path recall files small. See "Book archiving" above.
- For the fg/bg split per stage (which model runs which role and when), see [`async-save.md`](./async-save.md).

---

## Minimality

**The minimality rule:** a file that no stage reads or writes does not belong in the game folder and must be removed. Every file above is read by at least one stage AND written at least once (a genesis or init write counts) — no file is dead.

**Reviewer grep checks (run from the repo root):**

1. **No referenced game file omitted:** collect every uppercase `.md` reference across the skill and verify it maps to a row in the classification table or appears in the Excluded list.
   ```bash
   grep -rhoE '`[A-Z][A-Z_/-]+\.md`' skills/rpg-engine/ | sort -u
   ```
   Expected: every result is a row above, or is `AUDIT.md` (companion-owned, excluded), or is a skill-internal file (`SKILL.md`, `references/*.md`) not in the game folder.

2. **No orphan entry:** every classification row cites at least one reading stage in the "Read/write by stage" table — none is write-only-never-read.
   Scan the "Read by stage(s)" column: every row has an entry. `START-HERE.md` is read by human readers (not a turn stage); it is retained because P6 init mandates it and it actively orientates players — not dead weight.

**Audit result:** the audit found **no unused game file**. The set is already minimal; this section removes nothing. If a future file were added with no stage to read or write it, the minimality rule above requires removing it from the folder.

---

## Cross-references

- [`async-save.md`](./async-save.md) — four-role table, stage fg/bg map, envelope-is-truth framing, Bookkeeper write ownership
- [`recall-rag.md`](./recall-rag.md) — three retrieval routes, always-loaded vs scoped definitions, voice exception, token budget tiers
- [`subagents.md`](./subagents.md) — Recall, Bookkeeper, and Verifier runner spec (Claude Code, Codex, fallback)
