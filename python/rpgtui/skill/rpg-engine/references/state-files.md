# State files — per-game folder layout & templates

Every campaign is one folder: `games/<campaign-slug>/`. Copy these templates exactly. Example values
are synthetic. In-world time uses a numeric `absolute_day` plus a flavor `world_date`. This file set
is the `.md` stand-in for the engine's SQLite tables + RAG layer:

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
| places (countries/cities) | `GAZETTEER.md` |
| factions/houses/sects + rankings | `FACTIONS.md` |
| important NPC profiles | `NPCS.md` (or `NPCS/<id>.md` for big casts); every named NPC card has a distinct `type: XXXX` (world-and-characters.md "Cast diversity") |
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
and genre presets are in [`world-and-characters.md`](./world-and-characters.md).

---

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
| scene_length | standard (brief \| standard \| cinematic \| epic — default standard; the GM auto-escalates to cinematic on dramatic beats, and the player can force "long mode" any time. Governs PLAY/CUTAWAY length, see world-and-characters.md D0. Player-adjustable mid-campaign; not canon.) |
| narration_style | manga (manga \| cinematic \| literary \| noir — picked at P2 to fit the genre; governs the PROSE SKIN only (panel framing + lettered SFX in world-and-characters.md Part D/D5). The craft rules D1–D4 are UNIVERSAL and apply to every style. Default manga for action/shonen/wuxia/isekai; cinematic for most live-action genres; literary for grounded/mystery/drama; noir for crime/grimdark. Player-adjustable mid-campaign; not canon.) |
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
| boundaries | <player-entered limits / lines never to cross> |
| information_policy | facts/beliefs/rumors are distinct; public != universal NPC knowledge |

# all-ages = modest (no blood, no profanity); standard = teen (restrained; slight tasteful allure, adults only);
# mature-18 permits graphic violence/gore/bloodshed/dark themes when they serve the fiction; allure a bit bolder.
# Sexual content is ALWAYS fade-to-black regardless of rating (imply, never describe explicitly).
```

---

## COMMANDS.md  (player command sheet — written once at P6 init)

A plain player-facing cheat sheet dropped into the game folder so the player always has the commands
on hand. It is NOT game state: write it once at init, never mutate it on a turn, and never cite a turn
id in it. The authoritative command rules stay in [`commands.md`](./commands.md); this is the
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
| stealth | 3 | moves unseen through crowds |
| lore | 5 | reads covenant script and old seals |
| persuasion | 2 | talks her way past clerks |

## Abilities (powers)  (ranks apply ONLY to listed powers)
| ability | rank | desc |
|---|---|---|
| ward-reading | 2 | reads protective wards by touch |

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
| sk:lore | Lore | Scholar | skill | 5 | attr:mind>=3 | 12 | owned | reads covenant script | T0000 |
| ab:ward-reading@3 | Ward-Reading III | Wards | ability | 3 | ab:ward-reading>=2 | 14 | available | names a ward's maker | T0000 |
| sp:seal-forgery | Seal Forgery | Scholar | specialization | 1 | sk:lore>=5, ab:ward-reading>=3 | 6 | locked | copies any seal | T0000 |

# desc: <=120 chars, written when gained or first rewritten.
# kind: weapon|armor|outfit|shield|tool|consumable|trinket|key|misc. slot: main-hand|off-hand|both-hands|body|armor|head|accessory|pack
#   (pack = carried; one item per slot; both-hands empties main/off-hand). The app may rewrite `slot`.
#   Double-edged / cursed / consumable effects are code-kept in LOOT.md `## Double-edged` (propose them, never
#   write LOOT.md): a worn cursed item cannot go back to `pack` until its curse is broken; a used consumable's
#   numbers become one STATE `conditions` entry `Item (might+1)`; the app ends it at its duration (`pending_after`) and adds `After Item (perception-1)` for a side effect (remove that when it wears off).
#   body = the outfit/clothes; armor = worn OVER body (both can be filled). Default slot by kind: outfit body,
#   armor armor, shield off-hand, trinket/key accessory, else main-hand. Old saves without armor stay valid.
#   The apps DRAW the hero wearing body/armor/head/hand/accessory items: name them concrete and visual, in the
#   campaign's genre ("lamellar cuirass", "red qipao", "jian", "wide straw hat"), never "armor" or "gear".
# Skill tree: owned = the sheet; + 2-4 OFFERED nodes fitting the world. node = attr:|sk:|ab:|sp: + slug (@N = tier);
#   requires = node ids or id>=N; cost_dp from advancement_costs; status owned | available (prereqs met) |
#   locked; since = turn added. Grow only when the story offers a path (teacher, relic, discovery).
#   Buying = a committed turn (resolution §6); narration never makes a node owned.

## Personality  (see world-and-characters.md Part B)
| field | value |
|---|---|
| traits.interpersonal | guarded, loyal-to-few |
| traits.emotional | slow to anger |
| traits.belief | duty over glory |
| type_sketch | social=introvert, info=sensing, decision=thinking, structure=judging (tendencies, not verdicts) |
| values | protect the border town; clear the family name |
| fears | the covenant's reach |
| voice | clipped, dry, speaks in facts not feelings |

## Relationships / Knowledge (initial — mirrored into RELATIONSHIPS.md / KNOWLEDGE.md on init)
| kind | entry |
|---|---|
| relationship | npc:elowen — mentor, trusted |
| character-known | the covenant seal is forged |
```

---

## STATE.md  (rewritten every commit — the current checkpoint)

```markdown
# STATE  — maps to UNIVERSAL_RPG_SAVE v0.3 (docs/custom-gpt/scribble-quest 05 & 17)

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
| conditions | wet, winded |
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
# backdrop: the picture the apps draw for the focused scene — exactly one id from this fixed list:
#   watchtower, castle_hall, tavern, forest, mountain_pass, village, city_street, alley, docks, ship_deck, rooftop, desert, snowfield, cave, temple, throne_room, library, office, apartment, hospital, police_station, nightclub, train_station, sect_courtyard.
#   Set at P6 and on every scene/location change; pick the CLOSEST id (a chapel → temple, a bar → tavern),
#   never invent a new id. Free-text position/scene stay as they are; backdrop is only the picture.
# tracks: live values for tracks declared in CAMPAIGN.tracks, ALWAYS numeric `name=value` or `name=value/max`
#   (e.g. `health=4, stress=2`), never prose. Unknown value? keep the last known number + a CHARACTER note.
#   The apps' HUD draws gauges from these numbers; validate warns when this drifts to prose.
# equipped: mirror of CHARACTER `slot` (slots main-hand, off-hand, body, armor, head, accessory; blank = empty); rewrite every commit.
# rng_cursor: dice drawn so far (index into DICE.md).
# open_decision: the EXACT unresolved voluntary choice.
# reroll_available: MUST be false once character_locked=true (else flag; no reroll).
# life_state: alive | incapacitated | dead.  integrity: ok | unverified | unverified-portable.
```

---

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

`## Dependencies` (directed, latest row per source→target wins): `| source | target | type:strength | turn |`,
type ∈ material, worship, protection, emotional, obligation, vice, informational; strength low/med/high. Any
entity on either side: `npc:`, `faction:`, `@protagonist`, or a substance / item / vice name for an addiction
(`| @protagonist | Ox Draught | [ vice:med ] | T0012 |`: the app derives the hero's craving from that turn).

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

---

## JOURNAL.md  (hero's deed log + episodic memory — salience-ranked recall)

The hero's chronicle: **every committed PLAY turn appends one deed row** (what the hero did + the
committed outcome) so the player can review past actions. It doubles as episodic memory for recall AND as
the **turn table-of-contents**: rows are appended in turn order and never reordered, so to find a scene
("where the hero first met the duke") you scan the deeds, read the `turn` id, and open that `TURNS/<NNNN>.md`.
Keep the on-disk rows chronological/append-only; apply the salience ranking only when *recalling*, not by
re-sorting the file.

```markdown
# JOURNAL
| turn | world_date | salience | class | deed / memory |
|---|---|---|---|---|
| T0007 | Year 312, Frost 14 | 0.5 | player-visible | Vess pulled the rusted lever; the gate rose halfway. |
| T0003 | Year 312, Frost 14 | 0.7 | player-visible | Vess barred the east door against the patrol. |
| T0000 | Year 312, Frost 14 | 0.6 | character-known | Elowen pressed the sealed letter into Vess's hand. |
```

Salience: consequential beats (decision, harm, help, promise, discovery, relationship change) start
~0.6; +0.03 per unit of impact, +0.02 per repetition, capped at 1. For recall, rank by
`salience / (1 + months_since)` and by relevance to the current scene.

> **Episodic digest (every 20 committed turns).** Beneath the 50-turn CHRONICLE Book there is a finer
> recall tier: every 20 committed turns, derive a short digest of that block that stores the **source
> memory ids** (the `turn` rows it covers) + bounded excerpts. The originals stay intact and are NOT
> rewritten — no semantic resolution, no reordering; the digest is an additional pointer the episodic
> route can recall cheaply without re-reading 20 turns. Keep digests with `CHRONICLE.md` or in
> `JOURNAL.md` as marked digest rows.

---

## GM_SECRET.md  (NEVER shown to the player)

```markdown
# GM_SECRET — engine only

## Arc objective  (class: gm-secret — the Director reads this at stage 1)
| field | value |
|---|---|
| dramatic_question | Will Vess expose the forged covenant before it crowns a false heir? |
| current_arc_objective | Get the real seal into the hands of someone who can act on it. |
| tension_curve | rising |
# tension_curve: setup | rising | turn | climax | resolution — where the campaign sits on its curve.
# The Director's per-turn forward beat (stage 1) advances the current arc objective. This block STEERS
# the world; it NEVER decides the hero's choices. It is gm-secret: never shown, never in the RAG packet.

## Hidden facts  (class: gm-secret)
| fact | turn |
|---|---|
| The warden already knows Vess's route; he waits at the bridge. | T0000 |

## Story fronts  (clock advances per CAMPAIGN cadence; matures at >= max)
| front | clock | goal | next |
|---|---|---|---|
| front:warden-hunt | 2/5 | capture Vess | patrol reaches chapel at clock 3 |
| front:tide | 1/4 | flood the nave | water rises one step per turn |

## Director notes
- Raise pressure when warden-hunt >= 3. Do not manufacture counters to player success.
```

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

## THREADS.md  (open narrative threads — always in recall, never decays)

The continuity spine. A **mutable** ledger of every narrative loop that is open but not yet paid off:
promises made, debts owed, mysteries raised, foreshadowing planted, Chekhov's guns loaded, deadlines
ticking the hero knows about. Distinct from `GM_SECRET.md` fronts (hidden/director-side) and from
`JOURNAL.md` (decaying episodic memory). This file is read **every turn** and never ages out, so a
thread opened long ago still surfaces when it should pay off. Opening, advancing, and resolving a thread
are committed deltas with `[Tnnnn]` provenance like any other.

```markdown
# THREADS   (open narrative loops; always loaded; latest row per id wins)
| id | status | opened | owed / payoff (what still has to happen) | last_touched |
|---|---|---|---|---|
| thread:forged-seal | open | T0000 | Vess must clear her name before the covenant proves the seal is hers | T0007 |
| thread:elowen-debt | advancing | T0002 | Vess owes Elowen a return favor; Elowen will call it in | T0005 |

## Resolved  (retired threads — one line each, kept for continuity)
| id | opened | resolved | outcome |
|---|---|---|---|
| thread:barred-door | T0003 | T0006 | The east door was forced; patrol lost the trail. |
```

- `status`: `open` (planted, untouched) | `advancing` (moved this chapter) | `resolved` (paid off →
  move the row to `## Resolved`). A thread goes stale if `open` for many turns with no movement — the
  Director should either advance or deliberately retire it, not silently drop it.
- Keep it SMALL: only loops that still owe a payoff. Fully-resolved threads live as one line under
  `## Resolved`. If `THREADS.md` grows past ~20 open rows, the world has too many dangling promises —
  resolve or merge, don't let it sprawl.

---

## CHRONICLE.md  (one summary per 50-turn Book — long-campaign recall)

Every time a 50-turn **Book** completes (T0049, T0099, T0149, …) the Bookkeeper appends ONE compact Book
summary here (preserving event and entity IDs) and archives that block's turn files to `TURNS/book-NN/`
(see Book archiving above). This keeps the recall window bounded without rescanning all of `TURNS/`.
Summaries compress prose only — **never drop** exact quantities, irreversible facts, active obligations,
knowledge provenance, open `THREADS.md` ids, or pending choices. Summarizing/archiving does NOT authorize
deleting the turn files (they move to `TURNS/book-NN/`).

```markdown
# CHRONICLE
## Book 1 (T0000-T0049) — Year 312, Frost → Thaw
- Vess fled the covenant with the forged seal [T0000]; barred in at the drowned chapel [T0003-T0007].
- Reached Greyhold, bought passage with the sealed letter [T0021]; Elowen named her heir [T0044].
- Standing: house:renn wary (+); warden-hunt front matured and spent [T0038].
- Open at Book close: thread:forged-seal, thread:elowen-debt (see THREADS.md).
```

Each Book summary ends with a one-line pointer to the threads still open at that Book's close, so the
through-line is never lost between Books.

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
