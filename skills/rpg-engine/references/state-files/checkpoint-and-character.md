# Checkpoint & character state files

> Split from state-files.md (Phase 18). CAMPAIGN.md, COMMANDS.md, CHARACTER.md, STATE.md, START-HERE.md.

## CAMPAIGN.md

```markdown
# CAMPAIGN — <Title>

## Header
| field | value |
|---|---|
| LOCKED | true |
| slug | ashfall-covenant |
| created | 2026-10-16 |
| engine_ref | universal-rpg-engine-full-v0.10 |

## Contract
| field | value |
|---|---|
| genre | dark fantasy |
| setting | <2-4 sentence premise> |
| look | canal fog, electric trams, brick, guild billboards (3-8 concrete visual words for the whole setting: materials, clothing, tech, architecture, palette — this world's own, never a genre list) |
| tone | grim, consequence-heavy |
| story_type | whydunit (optional — the Save-the-Cat transformation axis, BEAT-01/living-world.md C5a. One of: whydunit, rites-of-passage, institutionalized, superhero, dude-with-a-problem, fool-triumphant, buddy-love, out-of-the-bottle, golden-fleece, monster-in-the-house. Orthogonal to genre/genre_lens (those are the aesthetic skin; this is what KIND of change the story is about). Blank = none; the arc engine still runs on tension_curve.) |
| canon_policy | locked facts cannot be reopened; discoveries are permanent |
| formula_family | heroic_fantasy (one of the 7 families) |
| rng_seed | 1734567890 (flavor anchor; DICE.md is the authoritative roll ledger) |
| calendar | week=7, month=30, year_length=360 (days; drives /timeskip + aging) |
| epoch | "Year 312" (how absolute_day maps to the flavor date) |
| tracks | health=5, stress=5 (genre resource tracks; live values in STATE.md) |

## Resolution
Portable 2d6; ratings 0-5, situational ±3; T bands 6/8/10/12/14/16.

| field | value |
|---|---|
| thresholds | exceptional=5, success=0, partial=-3 (margin cutoffs) |
| retry_requires_change | true |

## Progression
| field | value |
|---|---|
| currency | dp |
| reward_weights | significance=0.8, risk=0.6, discovery=0.6, consequence=0.5, mastery=0.7 |
| advancement_costs | skill="2+2*r", attribute="6+4*r", specialization="3+3*r", ability_tiers=[4,8,14,22] |

## Death profile
| field | value |
|---|---|
| mortality_mode | RARE_AND_TELEGRAPHED (DISABLED \| RARE_AND_TELEGRAPHED \| STANDARD_RISK \| HIGH_LETHALITY) |
| revival | none |
| checkpoint_on_death | last committed turn |
| anti_loop_rules | true |

## GM performance
| field | value |
|---|---|
| voice | vivid, sensory, second-person present |
| scene_length | standard (brief \| standard \| cinematic \| epic — default standard; the GM auto-escalates to cinematic on dramatic beats, and the player can force "long mode" any time. Governs PLAY/CUTAWAY length, see prose-craft.md D0. Player-adjustable mid-campaign; not canon.) |
| narration_style | manga (manga \| cinematic \| literary \| noir — picked at P2 to fit the genre; governs the PROSE SKIN only (panel framing + lettered SFX in prose-craft.md Part D/D5). The craft rules D1–D4 are UNIVERSAL and apply to every style. Default manga for action/shonen/wuxia/isekai; cinematic for most live-action genres; literary for grounded/mystery/drama; noir for crime/grimdark. Player-adjustable mid-campaign; not canon.) |
| rules_visibility | hidden (hidden \| summarized \| open) |

## World simulation
| field | value |
|---|---|
| cadence | turn |
| fronts_advance | on matured clock only |

## Safety & information
| field | value |
|---|---|
| content_rating | standard (all-ages \| standard \| mature-18) |

<!-- Content rating tier table (MAT-02):
| content_rating | Violence / tone       | Affectionate touch        | Sexual content                                |
|----------------|-----------------------|---------------------------|-----------------------------------------------|
| all-ages       | Mild peril; no blood  | Sweet (hand, hug, kiss)   | Fade-to-black (fixed — independent of rating) |
| standard (teen)| Restrained; no gore   | Full craft at all tiers   | Fade-to-black (fixed — independent of rating) |
| mature-18      | Graphic; battlefield  | Full craft at all tiers   | Fade-to-black (fixed — independent of rating) |

Note: affectionate touch (kisses, hugs, embraces, cuddling) is available at full craft at every tier —
it is not a sexual-content category. The fade-to-black on sexual content is a fixed floor; content_rating
widens violence and tone, never sexual explicitness (per integrity.md §7).
-->
| genre_lens | (optional — romance \| mystery \| horror \| (blank = none). Activates the named genre-lens file. Absent or blank = standard behavior, no behavior change.) |
| boundaries | <player-entered limits / lines never to cross> |
| information_policy | facts/beliefs/rumors are distinct; public != universal NPC knowledge |

# all-ages = modest (no blood, no profanity); standard = teen (restrained; slight tasteful allure, adults only);
# mature-18 permits graphic violence/gore/bloodshed/dark themes when they serve the fiction; allure a bit bolder.
# Sexual content is ALWAYS fade-to-black regardless of rating (imply, never describe explicitly).
# genre_lens: optional — when set, the named lens file in references/genre-lenses/ is loaded for the campaign.
```

---

## COMMANDS.md  (player command sheet — written once at P6 init)

A plain player-facing cheat sheet dropped into the game folder so the player always has the commands
on hand. It is NOT game state: write it once at init, never mutate it on a turn, and never cite a turn
id in it. The authoritative command rules stay in [`commands.md`](../commands.md); this is the
player's copy. `/help` shows these.

```markdown
# COMMANDS — <Title>
Type a /command or plain English ("check my bag", "who's here"). Both work.

## Playing
- just describe what your character does — that's a normal turn
- /talk <npc>      speak to someone present
- /travel <place>  go somewhere you know
- /rest            recover (not safe everywhere)
- /use <item>      use something from your inventory

## Look around (no time passes)
- /scene           who & what is here
- /inventory       your items, resources, DP
- /character [name] your sheet, or a known NPC
- /status          date, location, condition, open decision
- /journal         what you've done
- /map  /factions  /relationships  /objectives  /knowledge  /skills
- /recap [quick|full]  story so far   /chapters  list arcs   /timeline  dated beats
- /find <topic>  (or /history <name>)  search past scenes for a person/place/event

## Let the world run (time passes; stops when you're needed)
- /observe         watch an ongoing scene without acting
- /autoplay [until <x>]  let the world play out a few beats
- /timeskip <duration>   skip ahead (e.g. "3 days")
- /meanwhile [who]  cut away to an off-screen scene — you see it, your hero doesn't
- /pov <npc>        see a moment through an NPC's eyes (you see it, your hero doesn't)

## Save & meta
- /save            confirm checkpoint    /export  portable save to paste elsewhere
- /safety          set a line/veil (takes effect now)
- /explain <x>     how a rule/outcome worked
- /correct         flag a GM/canon error  /branch <name>  alternate timeline
- /help            show this sheet
```

---

## CHARACTER.md  (rewritten in place when it changes)

```markdown
# CHARACTER — <Name>

## Header
| field | value |
|---|---|
| LOCKED | true |
| reroll_used | false |
| next_question_number | null |

# LOCKED is false during P3/P4, true after acceptance.
# next_question_number: during P3 the first unanswered (1-25); null when all 25 answered.

## Identity
| field | value |
|---|---|
| name | Vess Oren |
| pronouns | she/her |
| born | "Year 288" (age derives from CAMPAIGN.epoch / absolute_day) |
| age | 24 |
| life_stage | adult (child \| youth \| adult \| elder) |
| ancestry | human |
| profession | ex-covenant scribe |
| status | fugitive |
| married_to | npc:elowen [T0412] |
| children | [ npc:rin, npc:sol ] |

> **`married_to` / `children` (REL-03, D-06).** These two fields live canonically in `## Identity` ONLY — one home per fact, no drift; the optional `## Family` block (Plan 02) holds richer kin (guardian/house, parents, siblings) and must NOT re-list them. Both are committed `[Tnnnn]` deltas keyed by the standard upsert (latest-wins, idempotent replay). `married_to` names the partner id with provenance (`npc:elowen [T0412]`); `children` is an id list.
>
> **End-status tags (D-09) — status-tagged, kept not erased.** Death/divorce/widowhood supersedes but never deletes: `married_to: npc:elowen [widowed T0980]` / `married_to: npc:elowen [divorced T0612]`, so a widow/divorcee stays distinguishable from never-married. `children` persist; a dead child may be tagged in the list but is never removed. Mirrors C3's supersede-not-erase world-change model.
>
> **Reciprocal writes (D-08) — one committed `[Tnnnn]` op-set across ALL involved cards.** A marriage writes `married_to` on BOTH partners' cards; a child writes `children` on BOTH parents' cards AND the child's own `## Family`-block parents. Because `NPCS.md` can be sharded per-id, a one-sided record is easy to miss — the reciprocal op-set is mandatory. The marriage/childbirth world-change itself is governed by `living-world.md` C3 (cite by pointer; do not restate).

## Appearance
look: <3-8 words: hair, face, build, clothing, signature item>
<concise, portrait-ready description>

## Attributes  (0-5 scale)
| attribute | rating |
|---|---|
| body | 1 |
| mind | 4 |
| spirit | 3 |

## Skills  (0-5 scale)
| skill | rating | desc |
|---|---|---|
| stealth | 3 | moves unseen through crowds and shadow |
| lore | 5 | reads covenant script and old seals |
| persuasion | 2 | talks her way past clerks |

## Abilities (powers)  (ranks apply ONLY to listed powers)
| ability | rank | desc |
|---|---|---|
| ward-reading | 2 | senses and reads protective wards by touch |

## Weaknesses
| weakness | effect |
|---|---|
| oath-bound | cannot knowingly lie to a covenant officer |

## Equipment / resources
| item | kind | slot | qty | note |
|---|---|---|---|---|
| covenant stiletto | weapon | main-hand | 1 | thin, ink-stained grip |
| grey scholar's robe | outfit | body | 1 | ink-spotted cuffs |
| boiled-leather jerkin | armor | armor | 1 | scuffed at the shoulder |
| sealed letter | key | pack | 1 | quest item |

| resource | amount |
|---|---|
| coin | 12 |
| rations | 3 |

## Progression
| field | value |
|---|---|
| dp | 0 |
| observed_growth | 0 |

## Skill tree
| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |
|---|---|---|---|---|---|---|---|---|---|
| sk:lore | Lore | Scholar | skill | 5 | attr:mind>=3 | 12 | owned | reads covenant script and old seals | T0000 |
| ab:ward-reading@3 | Ward-Reading III | Wards | ability | 3 | ab:ward-reading>=2, sk:lore>=4 | 14 | available | reads a ward's maker and age | T0000 |
| sp:seal-forgery | Seal Forgery | Scholar | specialization | 1 | sk:lore>=5, ab:ward-reading>=3 | 6 | locked | copies any covenant seal | T0000 |

# desc (skills, abilities, tree, item note): <=120 chars, the GM's words, written when gained or first rewritten.
# kind: weapon|armor|outfit|shield|tool|consumable|trinket|key|misc. slot: main-hand|off-hand|both-hands|body|armor|head|accessory|pack
#   (pack = carried). One item per slot; both-hands empties main/off-hand. The apps may rewrite `slot` (player equip).
#   Double-edged / cursed / consumable effects live in LOOT.md `## Double-edged` (systems-quests-loot.md LOOT-08..10):
#   a worn cursed item cannot go back to `pack` until its curse is broken; a used consumable's numbers become one
#   STATE `conditions` entry `Item (might+1)` until its duration ends (`pending_after`), then `After Item (perception-1)`; an addiction is a RELATIONSHIPS.md ## Dependencies row.
#   body = the outfit/clothes; armor = worn OVER body (both can be filled). Default slot by kind: outfit body,
#   armor armor, shield off-hand, trinket/key accessory, else main-hand. Old saves without armor stay valid.
#   The apps DRAW the hero wearing body/armor/head/hand/accessory items: name them concrete and visual, in the
#   campaign's genre ("lamellar cuirass", "red qipao", "jian", "wide straw hat"), never "armor" or "gear".
# Skill tree: owned rows = what the sheet already has; plus 2-4 OFFERED nodes that fit the world at P4/P6.
#   node = attr:|sk:|ab:|sp: + slug, @N for a higher tier; requires = node ids or id>=N; cost_dp from
#   CAMPAIGN advancement_costs; status owned | available (prereqs met) | locked (prereqs not met); since = turn it appeared.
#   Grow it only when the story OFFERS a path (teacher, relic, discovery); refresh statuses at commit.
#   Buying is a committed turn (resolution.md §6) — narration never flips a node to owned.

## Personality  (see personalities.md Part B)
| field | value |
|---|---|
| traits.interpersonal | guarded, loyal-to-few |
| traits.emotional | slow to anger |
| traits.belief | duty over glory |
| type_sketch | social=introvert, info=sensing, decision=thinking, structure=judging (tendencies, not verdicts) |
| values | protect the border town; clear the family name |
| fears | the covenant's reach |
| voice | clipped, dry, speaks in facts not feelings |

## Arc  (internal-transformation block — AUTHORED AT GENESIS for the hero, ARC-01; see personalities.md Part B / living-world.md C5b)
| field | value |
|---|---|
| arc_type | positive_change (positive_change \| flat \| negative-disillusion \| negative-fall \| negative-corruption) |
| lie | "I must clear the family name alone, or I am nothing" |
| ghost | "her father was executed for a forgery he did not commit; she was made to watch" |
| want | clear the family name (the external goal — the same thing as a top `drives` entry) |
| truth | "worth is not inherited or cleared; it is chosen" (the lesson — Weiland's "Need") |
| stage | reactive (setup \| reactive \| moment-of-truth \| active \| low-point \| climax \| resolved) |

> **`## Arc` naming (ARC-01) — no collision with the `need:` pressure block.** The internal lesson is
> `truth`, NOT a second `need` (the `need:` block in `personalities.md`/`NPCS.md` is the Maslow-style
> material/safety/social pressure engine — one `need:` in the whole system). `want` is the external goal and
> is the same thing as the character's top `drives` entry; Want↔Need tension is read as `drives`/`want` vs
> `truth`. The hero's `lie`/`truth`/`stage` STEER the world's pressure (which scenes the Director pitches);
> they NEVER author the hero's choices or feelings (authority ladder — player agency outranks arc policy).
| kind | entry |
|---|---|
| relationship | npc:elowen — mentor, trusted |
| character-known | the covenant seal is forged |
```

---

## STATE.md  (rewritten every commit — the current checkpoint)

```markdown
# STATE  — maps to UNIVERSAL_RPG_SAVE v0.3 (external pack docs/custom-gpt/scribble-quest 05 & 17)

| field | value |
|---|---|
| campaign_id | ashfall-covenant |
| character_id | vess-oren |
| engine_version | 0.11 |
| save_revision | 7 |
| last_turn | T0007 |
| absolute_day | 8774 |
| world_date | "Year 312, Frost 14, 09:40" |
| hero_age | 24 |
| scene | the drowned chapel, east nave |
| present | npc:elowen@east-nave |
| position | location=drowned-chapel, standing=crouched behind the font |
| backdrop | temple |
| life_state | alive |
| dp | 3 |
| resources | coin=12, rations=2 |
| equipped | main-hand=covenant stiletto; off-hand=; body=grey scholar's robe; armor=boiled-leather jerkin; head=; accessory= |
| tracks | health=4, stress=2 |
| conditions | wet, winded, Wakeroot Pill (alertness+1) |
| pending_after | Wakeroot Pill@4980 |
| rng_cursor | 4 |
| open_decision | "pull the lever, or wait for the patrol to pass?" |
| last_event | "Pulled the rusted lever; the gate rose only partway." |
| checkpoint_reason | "Player decision boundary" |
| reroll_available | false |
| character_locked | true |
| integrity | ok |

# save_revision: MONOTONIC — +1 every advancing commit; never decreases.
# absolute_day: numeric day count; drives /timeskip + aging (CAMPAIGN.calendar). world_date derives from it.
# present: the SCENE ROSTER — entity ids perceptible now (drives /scene, /observe, /talk), each tagged
#   with its sub-location when the scene is split (e.g. `present: npc:elowen@east-nave, npc:warden@bridge`).
#   An NPC may speak/see/react ONLY consistent with its own tag — never as if co-located with someone it
#   is physically apart from. A name merely RECALLED (stage 2) is NOT scene presence; and there is no
#   pronoun-based identity inference (anti-omniscience) — presence is only what this roster lists.
# scene / present / position: these three keys always describe the FOCUSED scene only.
#   When SCENES.md is non-empty, focused scene = the SCENES.md row with status=focused.
#   Non-focused live scenes are tracked in SCENES.md exclusively.
# backdrop: the picture the apps draw for the focused scene — exactly one id from this fixed list:
#   watchtower, castle_hall, tavern, forest, mountain_pass, village, city_street, alley, docks, ship_deck, rooftop, desert, snowfield, cave, temple, throne_room, library, office, apartment, hospital, police_station, nightclub, train_station, sect_courtyard.
#   Set at P6 and on every scene/location change; pick the CLOSEST id (a chapel → temple, a bar → tavern),
#   never invent a new id. Free-text position/scene stay as they are; backdrop is only the picture.
# tracks: live values for tracks declared in CAMPAIGN.tracks, ALWAYS numeric `name=value` or `name=value/max`
#   (e.g. `health=4, stress=2`), never prose. Unknown value? keep the last known number + a CHARACTER note.
#   The apps' HUD draws gauges from these numbers; validate warns when this drifts to prose.
# equipped: mirror of CHARACTER Equipment `slot` (slots main-hand, off-hand, body, armor, head, accessory; one entry per slot, blank = empty); rewrite it every commit.
# rng_cursor: dice drawn so far (index into DICE.md). On recovery, count DICE.md rows — DICE.md wins if they disagree.
# open_decision: the EXACT unresolved voluntary choice.
# reroll_available: MUST be false once character_locked=true (else flag; no reroll).
# life_state: alive | incapacitated | dead.  integrity: ok | unverified | unverified-portable.
```

---

> **`[T0000]` — immutable genesis provenance tag.** `[T0000]` marks world-genesis facts and the opening state. It is NOT a turn file: `TURNS/0000.md` does not exist and is not required. On recovery, re-derivation starts from the committed turn files `TURNS/0001.md` onward; genesis state is recovered from the `[T0000]`-tagged rows in the projection files themselves.

## START-HERE.md  (reading dashboard — written once at P6 init; refresh the pointers if files move)

A plain orientation page so anyone opening the game folder knows where to look. Not game state: no turn
ids, no secrets, never a projection. Written at init; the only thing that changes is the "current" line.

```markdown
# START HERE — <Title>
You are reading a saved text-RPG campaign. Everything is plain markdown.

## Right now
- Current state & what's pending → STATE.md  (open_decision = the choice on the table)
- Story so far (chapter summaries) → CHRONICLE.md
- Open plot threads / unfinished business → THREADS.md

## The hero & the world
- Your character → CHARACTER.md    · Personality, stats, gear
- People → NPCS.md   · Places → GAZETTEER.md   · Powers/houses → FACTIONS.md
- Who feels what → RELATIONSHIPS.md   · Who knows what → KNOWLEDGE.md

## Finding a specific scene
- JOURNAL.md is the turn-by-turn table of contents (deed → turn id) → open TURNS/<id>.md
- Older turns are archived under TURNS/book-NN/ (each has _SUMMARY.md)

## Playing
- Commands → COMMANDS.md   (in-game: /recap, /chapters, /find, /timeline, /objectives)
```

---

