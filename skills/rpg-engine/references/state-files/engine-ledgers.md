# Engine ledgers (engine-only state files)

> Split from state-files.md (Phase 18). GM_SECRET.md, DICE.md, TURNS/<NNNN>.md.

## GM_SECRET.md  (NEVER shown to the player)

```markdown
# GM_SECRET — engine only

## Arc objective  (class: gm-secret — the Director reads this at stage 1)
| field | value |
|---|---|
| dramatic_question | Will Vess expose the forged covenant before it crowns a false heir? |
| current_arc_objective | Get the real seal into the hands of someone who can act on it. |
| tension_curve | rising |
| arc_since | T0000 |
| last_transition_evidence | world genesis — covenant threat established T0000 |
| beat | fun-and-games |
# tension_curve: setup | rising | turn | climax | resolution — where the campaign sits on its curve.
# beat: the finer Save-the-Cat structural beat INSIDE the current tension_curve stage (BEAT-01). One of the
#   15: opening-image | theme-stated | setup | catalyst | debate | break-into-2 | b-story | fun-and-games |
#   midpoint | bad-guys-close-in | all-is-lost | dark-night | break-into-3 | finale | final-image. It maps
#   onto tension_curve (see living-world.md C5a) and tells the Director what THIS stretch owes (a Catalyst
#   owes a point-of-no-return; a Midpoint owes a false victory/defeat + raised stakes). gm-secret like the
#   rest of this block — never in the packet or prose (§9b / CODE-01 already cover GM_SECRET.arc.*).
# arc_since: turn ID when current_arc_objective was last set or re-aimed.
# last_transition_evidence: brief phrase + turn ID of the committed event that justified the current
#   tension_curve value. Updated whenever tension_curve or current_arc_objective changes.
#   Older saves lacking these two fields: derive arc_since from established canon (earliest known turn
#   for the current objective, or T0000); derive last_transition_evidence from TURNS/CHRONICLE evidence.
# The Director's per-turn forward beat (stage 1) advances the current arc objective. This block STEERS
# the world; it NEVER decides the hero's choices. It is gm-secret: never shown, never in the RAG packet.
# See living-world.md C5 for the full arc lifecycle (initialization, transitions, re-aiming).

## Hidden facts  (class: gm-secret)
| fact | turn |
|---|---|
| The warden already knows Vess's route; he waits at the bridge. | T0000 |

## Story fronts  (clock advances per CAMPAIGN cadence; matures at >= max)
| front | clock | goal | next | last_moved | tag | stage |
|---|---|---|---|---|---|---|
| front:warden-hunt | 2/5 | capture Vess | patrol reaches chapel at clock 3 | T0000 | — | — |
| front:tide | 1/4 | flood the nave | water rises one step per turn | T0000 | — | — |
| front:elowen-varn-match | 1/6 | betroth Elowen to House Varn's heir | houses open negotiations | T0000 | political | stage: betrothed |
| front:bren-mira-love | 3/5 | Bren wins Mira's hand | shared vigil deepens trust | T0000 | love | stage: courting |
| front:harro-vey-feud | 2/4 | Harro ruins Vey's standing | public snub at the guild hall | T0000 | rivalry | stage: feud |

> **`last_moved`, `tag`, and `stage` are committed-op fields** keyed by `[Tnnnn]` + front id (same upsert key as every other front field — see RELATIONSHIPS.md dedup-key note above; same principle applies here). No new dedup field; the key is composed from existing columns. `last_moved` is the deterministic round-robin ordering key: the front with the smallest `last_moved` turn-id moves first (least-recently-moved). `tag` names the NPC↔NPC arc type: `love` | `political` | `rivalry` | `addiction` | `vice` | `—`; at maturity the tag also types the outcome event (`love` → marriage; `political` → betrothal; `rivalry` → feud/vendetta; `addiction`/`vice` → arc-stage outcome per C2d §6 four-stage cycle — NOT a one-shot event; the outcome is whichever arc stage the clock reaches at `matures at >= max`). The `front:elowen-varn-match` row is a worked NPC-vs-NPC social front — actor and target are both NPCs/houses; no hero in it (LIVE-04).

> **`stage` — the named ladder step (D-01, D-02, D-10).** `stage` records the current named step of the front's arc for readability, written as a `stage:<step>` token so a single grep matches. The clock still gates/drives advancement (`matures at >= max`, C2b/LIVE-05); `stage` only names where on the ladder the clock currently sits. The ladder vocabulary is tag-typed:
> - **love / political fronts** → `interested` → `courting` → `betrothed` → `married`.
> - **rivalry fronts** → `competition` → `feud` → `vendetta`.
>
> **Terminal de-escalation steps (D-11, bidirectional arc).** Arcs step DOWN as well as up (see living-world.md C2e); when a down-step passes the lowest ladder rung the front reaches a terminal retired step, also written as a `stage:<step>` token: love/political → `parted`; rivalry → `reconciled`. `married` is the durable one-way exception (D-12) — it never stage-regresses and ends only via the `married_to` end-status tags above.
>
> **Transition mechanism is never instant (LOCKED, D-02/D-10):** every stage step requires BOTH (a) an axis threshold crossing — `affection` for love fronts, `rivalry` for rivalry fronts, read from `RELATIONSHIPS.md` — AND (b) a `matured clock` step. One without the other does not advance the stage. Concrete greppable per-stage gates (deterministic; axis read from the directed edge on `RELATIONSHIPS.md`):
> - **love:** `affection >= 0.3` → `interested`; `affection >= 0.5` → `courting`; `affection >= 0.65` → `betrothed`; matured clock at `betrothed` → `married`.
> - **rivalry:** `rivalry >= 0.3` → `competition`; `rivalry >= 0.55` → `feud`; `rivalry >= 0.75` → `vendetta`.
>
> **House-level gate (D-14):** when the front's actor is a house (house↔house or NPC-representing-house / arranged match), the gate reads `FACTIONS.md` allegiance/standing instead of a per-NPC axis — NOT a new column; the same `stage` field and clock apply, the actor just varies.
>
> **Convergence re-tag (D-05):** a running front that crosses the *other* path's driver threshold — a `political` front whose partners' `affection` climbs past the love-gate, or a `love` front that acquires `obligation`/`FACTIONS.allegiance` stakes — is **re-tagged** `love`↔`political` on the SAME front with `stage` **preserved**, committed by `[Tnnnn]`, bidirectional. The fiction follows the real driver; the ladder position never resets on re-tag.

## Director notes
- Raise pressure when warden-hunt >= 3. Do not manufacture counters to player success.
```

---

## DICE.md  (append-only roll ledger — auditable randomness)

```markdown
# DICE   (append-only; one row per turn's rolls; index = rng_cursor; never edit or reorder)
| turn | rolls | result |
|---|---|---|
| T0007 | d6→4, d6→2 | 2d6 = 6 |
| T0008 | d6→5, d6→5 | 2d6 = 10 |
```

Every roll appends here and is repeated in its turn file. This ledger is the source of truth for
randomness (see `resolution.md` §1). Never edit a past entry; never pick a die to force an outcome.

---

## TURNS/<NNNN>.md  (append-only decision envelope — the audit trail)

```markdown
# T0007

## Envelope
| field | value |
|---|---|
| world_date_before | "Year 312, Frost 14, 09:30" (absolute_day 8774) |
| mode | PLAY |
| player_input | "I pull the rusted lever." |
| intent | operate the lever mechanism |
| authorized_scope | interact with the lever only |
| classification_check | ok (no out-of-knowledge assertion) |

## Resolution
| field | value |
|---|---|
| uncertain | true |
| dice | rng_cursor_before=3, dice=[4,2], total=6 (also in DICE.md) |
| capability | 4 (stealth 3 + body 1) |
| situational | 0 |
| target_T | 10 |
| margin | 0 |
| degree | full success |
| harm | 0 |
| dp_reward | 1 |

## Committed deltas
| target | change | reason |
|---|---|---|
| STATE.dp | 2 -> 3 | reward |
| STATE.absolute_day | 8774 (clock 09:30 -> 09:40) | time passed |
| WORLD fact added | [player-visible] the lever is half-seized; the gate rose only partway | outcome |
| JOURNAL += | "[T0007] ... Vess pulled the rusted lever; the gate rose halfway." | deed log |
| front:tide | advanced 1 -> 2 (matured? no) | clock tick |

## Close
| field | value |
|---|---|
| world_date_after | "Year 312, Frost 14, 09:40" |
```

**Mechanical-only (narrate-first).** The turn file holds the envelope + resolution + apply-once op table
+ close — **NOT the narration prose.** The full scene is the GM's visible chat reply to the player; the
turn file persists only the machine-appliable record. The outcome is LOCKED in reasoning before the prose
(LOCK-BEFORE-PROSE), so the envelope can be written AFTER the scene is shown without the prose ever
changing the outcome. Write the ops completely — projection and recovery depend on them, not on any
narration. For a durable copy of the story text, the player has the chat transcript and the 1–3 sentence
`JOURNAL.md` deed per turn; the prose is deliberately not duplicated into the turn file (that duplication
is what let agentic harnesses hide the scene in the file and reply with a receipt).

A turn file's mechanical envelope is written each committed turn. State changed but no envelope → that is
a bug; write the missing envelope from the evidence and flag it. A turn file missing its op table is
unrecoverable state — flag it on resume (integrity.md §4).

---

