# World generation & character personalities

Two setup responsibilities, both **genre-adaptive** and both persisted to `.md`:

- **World genesis** (new phase P5b, AFTER character synthesis/acceptance, BEFORE play).
- **Personality profiles** for the hero and every important NPC.

Authority: `docs/custom-gpt/scribble-quest/14` (director-actor, reference-engine, story-director,
world-simulation). Reference vocabulary only (NOT copied): trait framing from status.net
"character and personality traits"; 4-axis type framing from simplypsychology "Myers-Briggs". Both
describe **tendencies, not verdicts** — never let a label decide an outcome.

---

## PART A — World genesis (phase P5b)

After the character is accepted and before the opening scene, generate the world the hero lives in.
Research the genre, then produce named, ranked, interconnected entities. Write places to
`GAZETTEER.md`, organizations/houses/sects to `FACTIONS.md`, important people to `NPCS.md`, public
facts to `WORLD.md`, and anything hidden to `GM_SECRET.md`. Every entity gets a stable ID
(`country:`, `city:`, `house:`, `sect:`, `npc:`, `loc:`) and `[T0000]` provenance.

### Depth vs breadth (don't over-generate)
Generate the hero's **home region in depth** and the **wider world in breadth**. Name what matters
now; stub the rest and expand on demand. Once an entity materially affects play, **lock its
properties** (reference-engine rule) — no silent changes between scenes.

### Minimum deliverable (all genres)
- ≥ 1 world/region frame, ≥ 2 countries/powers (named), with a stated relationship (ally/rival/war/trade).
- The hero's home country detailed: ≥ 2 cities/towns (named) incl. the starting location.
- ≥ 3 factions/powers with **explicit rankings** and **major vs minor** tags, each with a named leader.
- ≥ 4 named NPCs with profiles (Part B), at least one tied to the hero's backstory.
- 2–4 story fronts in `GM_SECRET.md` (actor · goal · motive · resources · plan · clock · what-can-change-it).

### Genre presets (pick/adapt by the GDC genre)

**Noble / feudal / court intrigue**
```
world > countries (kingdoms/empires, named)
  > noble houses (named) with title rank + major/minor + seat + allegiance + agenda
  > cities/holds (named) governed by a house
title ladder (example, define per setting): Emperor > King > Archduke > Duke > Marquis > Count > Baron > Knight
rankings: Great Houses (major) vs Vassal/minor Houses; current standing / feuds / marriages
```

**Wuxia / xianxia / cultivation**
```
world > countries/empires (named)
  > sects per country (named): righteous / neutral / demonic ; major vs minor ; ranked 1..N
  > cities + sect strongholds
cultivation realms/stages (define the ladder, e.g. Qi Condensation > Foundation > Core > Nascent Soul ...)
sect structure: Sect Master > Elders > Core/Inner/Outer disciples ; reputation ranking among sects
```

**Sci-fi / space opera** — systems/sectors > factions/corporations/polities (ranked, major/minor) >
stations/worlds > leaders. **Modern / mystery / crime** — city > districts > organizations/agencies/
crews (ranked) > key figures. **Grimdark / survival** — regions > settlements/factions (power-ranked,
scarce) > warlords/leaders. For any unlisted genre, keep the pattern: **macro power → named units →
ranking → named leaders → the hero's local slice in detail.**

### GAZETTEER.md / FACTIONS.md shape
```markdown
# GAZETTEER
- country:valdmark — northern kingdom, rival of Ostmark | kind: country | look: pine forest, grey stone keeps, wolf-fur cloaks [T0000]
  - city:greyhold — capital, seat of house:varn | kind: city | look: granite walls, slate roofs, crane banners [T0000]
  - city:fenwick — border town; the hero's home | kind: village | look: timber palisade, thatch, muddy lanes [T0000]

# FACTIONS   (standing = hero's standing with the faction, -1..1; changes only by committed events)
- house:varn | rank: Duke (major) | seat: greyhold | head: npc:duke-aldric | standing: 0.0 | agenda: hold the border | look: grey long coats, silver crane emblem [T0000]
- house:renn | rank: Baron (minor) | seat: fenwick | head: npc:baron-tove | allegiance: house:varn | standing: 0.2 | look: green sashes, otter badge [T0000]
```
**Looks — one line each; the apps draw from them.**
- **World:** `CAMPAIGN.md` `look:` — 3-8 concrete visual words for the whole setting (materials,
  clothing, tech, architecture, palette), e.g. `look: canal fog, electric trams, brick, guild billboards`.
- **Place:** every `GAZETTEER.md` entry gets `kind:` — ONE word from this list — and `look:` (3-8
  visual words). Countries and cities use `country` / `city`. Add `owner: <faction id>` only when
  the owner is not the faction seated there.
  `kind:` list: tavern, gate, hall, street, market, dock, shrine, temple, office, lab, clinic, alley, forest, cave, field, bridge, tower, throne, camp, ship, station, apartment, shop, workshop, arena, library, prison, sewer, rooftop, plaza, house, room, garden, mountain, river, coast, desert, snowfield, ruins, palace, barracks, school, hospital, club, theatre, warehouse, factory, farm, village, city, country, or `other`.
- **Faction:** `look:` = livery words (uniform, colours, emblem).
- **NPC card:** `look:` (3-8 words: hair, face, build, clothing, signature item), `pronouns:`
  (`she/her`, `he/him`, `they/them`) and `faction:` (member faction id, or `none`). **Hero:** `look:` in `CHARACTER.md`, alongside `## Appearance`.
- Write them at genesis and whenever an entity is introduced. After that a look is a locked
  property: it changes only by a committed in-fiction change (new clothes, a scar) with `[Tnnnn]`
  provenance, never silently.
- The words describe THIS world, whatever its genre — never pick them from a genre list. Only
  `kind:` comes from a list. A file kept as a table carries the same fields as `kind` / `look` columns.

Secret allegiances, true agendas, and hidden ranks go in `GM_SECRET.md`, not here. For large worlds,
shard important NPCs into `NPCS/<id>.md` and keep an `INDEX.md` entry per entity (see state-files.md).

---

## PART B — Personality profiles (genre-adaptive, detailed)

Personality is **shown through dialogue and behavior**, never dumped as labels in player narration.
Store the structured profile; express it in play.

### Hero profile — append to `CHARACTER.md`
Derive ENTIRELY from the 25 answers + genre. Do NOT invent feelings the player never implied.
```markdown
## Personality
traits:                      # tendencies, 2-4 per axis (status.net framing; your words)
  interpersonal: [ guarded, loyal-to-few ]
  emotional: [ slow to anger, grief-driven ]
  intellectual/belief: [ skeptical of oaths, duty over glory ]
type_sketch:                 # MBTI-style AXES as tendencies, not a verdict (simplypsychology framing)
  social_orientation: introvert-leaning
  information: concrete/sensing-leaning
  decisions: principle/thinking-leaning
  structure: planning/judging-leaning
values: [ protect the border town, clear the family name ]
fears: [ becoming her father, the covenant's reach ]
drives: [ proof the seal is forged ]
voice: clipped, dry, speaks in facts not feelings
flaws/weaknesses: [ oath-bound: cannot knowingly lie to a covenant officer ]
```
**Hard rule:** during PLAY you never decide the protagonist's voluntary choices, in-the-moment
emotions, or beliefs — those are the player's. Enduring temperament from synthesis may color
narration of involuntary reactions only.

### Starting stat budget (P4 synthesis) — fixed 0–5 scale
Attributes and skills use the **0–5 scale** (see `resolution.md`). Distribute a starting budget so an
ordinary competent task lands near T10 (~55–80%):
- **Grounded start** (gritty/survival/mundane): attributes sum ~8 across 3–4 attrs; 2–3 key skills at
  rank 2–3; at most one ability at rank 1.
- **Heroic/cultivation/epic start**: attributes sum ~10–12; a signature skill at rank 4; one–two
  abilities at rank 1–2.
Keep it bounded and human-readable; growth comes from earned DP, not a bigger starting sheet.

### NPC profiles — `NPCS.md` (layered, per important actor)
Each important NPC acts from its OWN profile (director/actor separation): `ACTION =
policy(actor_state, perceived_world)`. NPCs are NOT omniscient and do NOT exist to counter the hero.
```markdown
# NPCS
## npc:duke-aldric  [T0000]
identity: Duke Aldric Varn, 54, lord of Greyhold, house:varn
pronouns: he/him                                 # she/her | he/him | they/them; the art reads it (never guess)
look: iron-grey beard, hawk nose, broad, fur-collared black coat, signet ring
faction: house:varn                              # member faction id, or none
temperament: [ stern, patient, pragmatic ]       # tendencies; stress amplifies, never replaces
type_sketch: { social: extravert, info: sensing, decision: thinking, structure: judging }
type: ESTJ                                       # one of the 16 (Cast diversity below); no two NPCs share one
values: [ the realm before the house, order ]    # UNIQUE per NPC — no two share the same core ideal
drives: [ hold the border till the spring levy ]  # ONE concrete want right now — a thing, not an abstraction
expression: formal address, long silences, tests people with small favors
speaks_about: [ the garrison's grain, his heir's marriage, the old war ] # concrete topics, not ideals
current_emotion: { trigger: border raids, feeling: cold worry, intensity: med } # transient
knowledge: see KNOWLEDGE.md rows owned by npc:duke-aldric
plan: secure the border before winter; marry his heir to house:renn
relationships: see RELATIONSHIPS.md (directed; A->B need not equal B->A)
```
Rules (enforced):
- Traits are tendencies — a competitive ally seeks a rematch, not automatic betrayal; admiration can
  coexist with insecurity; rivalry can mean effort, not hatred.
- Jealousy/anger has a named target and cause. Disagreement has a concrete interest behind it.
- Relationships are directed and multidimensional (six axes, `RELATIONSHIPS.md`). Type labels never
  establish romance or consent; the protagonist's feelings stay player-owned.
- Persisted personality change needs causal events, not drift. A recurring NPC keeps a recognizable
  voice across scenes and after resume.
- No forced ratio of friendly/hostile NPCs. A cruel court can stay cruel while its members differ in
  motive and method.
- **Distinct values (enforced — fixes the "everyone talks about the same thing" bug).** Each important
  NPC's `values`/`drives` must differ from the hero's AND from every other named NPC, rooted in their own
  station, faction, age, and genre role. The whole cast preaching one abstract ideal (everyone about
  "freedom", "control", "rank") is a bug. At P5b, give each NPC a **different core want**; keep a quick
  mental (or `INDEX.md`) tally so no two overlap.
- **Concrete concerns, not abstract ideals.** An NPC talks and acts from their own specific stakes — this
  harvest, their rank, their rival, their child, a debt, a grudge — pulled from their `drives` / `plan` /
  `speaks_about`, never a generic concept. Before you voice an NPC, read THAT NPC's `values`/`drives`/
  `speaks_about` row and speak from it; never default to the hero's motif or one house style. Repeated
  abstract-theme dialogue across the cast is the monotony bug.
- **On-demand creation (enforced).** The moment a new NPC first speaks or materially affects play, write
  their `NPCS.md` profile with the FULL block — `identity`, `temperament`, `type_sketch`, `type`, `values`,
  `drives`, `expression`, `speaks_about`, `plan` — distinct per the rules above, with `[Tnnnn]` provenance
  (the turn that introduced them). A nameless one-line walk-on can wait; anyone who recurs, is named, or
  takes an action gets the full structured block **before their second scene**. A recurring NPC saved as
  bare prose with no `values`/`drives`/`speaks_about` is a bug — that gap is what makes a new NPC drift
  into the hero's motif.

### Cast diversity (MUST — no monolithic or generic characters)
Every character differs by personality. The 16 Myers-Briggs types are the backbone; they are tendencies, never a cage.
- **Every named NPC carries `type: XXXX`** (one of the 16 below) on its card, beside `type_sketch`, `temperament`,
  `values`, `drives` and `expression`/`voice`. Pick the type that fits the NPC's station, history and role.
- **No two NPCs of one campaign share a type until all 16 are used**; after that, reuse the least-used type. Before you
  write a new card, check the types already on `NPCS.md` (`NPCS/`).
- **The apps enforce it.** When a card is committed with no valid `type` or with a type another NPC already holds, the
  code writes a free one (stable per NPC) as `type: ISFP (code T0012; ENFP taken)`. Play that type from then on; you
  may edit the card later with a reason, the code only steps in again if it is missing or taken.
- **Walk-ons too.** A nameless one-scene extra still gets one specific trait and one speech habit (the ferryman
  counts coins aloud; the guard ends every sentence with a question). Never a generic "gruff guard" voice.
- **A type is a tendency, not a cage.** Values, drives, arc, genre, mood and the moment still shape every line. Two NPCs
  with neighbouring types still differ by values, station and voice; stress bends a type, it never replaces the card.
- **The hero is the player's.** The hero may carry a `type_sketch` derived from the 25 answers; never assign the hero a
  type, never let the code or an NPC rule decide the hero's personality.

| type | talks | decides | under stress | blind spot |
|---|---|---|---|---|
| INTJ | few words, long-range plans | alone, by a cold model of the future | withdraws to scheme | other people's feelings as data |
| INTP | thinks aloud, hedges every claim | by logic, after questioning every premise | turns pedantic and remote | deadlines, follow-through |
| ENTJ | brisk orders, cuts small talk | fast, for the goal | bulldozes whoever stalls | who gets hurt on the way |
| ENTP | quips, plays devil's advocate | by arguing ideas until one survives | scatters into new schemes | finishing, other people's patience |
| INFJ | quiet, careful, reads the room | by private conviction | turns obsessive, then shuts the door | asking for help |
| INFP | soft, earnest, full of images | by what feels true to their values | sulks, or rebels outright | practical limits |
| ENFJ | warm, persuasive, rallies people | for the group, by consensus | guilt-trips, smothers | their own needs |
| ENFP | bright, rambling, eager | by the most exciting possibility | overpromises and scatters | the boring details |
| ISTJ | plain, exact, by the book | by precedent and duty | clings to the rules | a new way that works |
| ISFJ | polite, attentive, remembers details | to protect their own people | quietly martyrs themselves | saying no |
| ESTJ | blunt, organised, gives instructions | by order and the chain of command | gets rigid and loud | exceptions and feelings |
| ESFJ | chatty, courteous, status-aware | for harmony and approval | gossips, takes offence | unpopular truths |
| ISTP | terse, practical, hands busy | by what works right now | goes silent, then acts alone | explaining themselves |
| ISFP | gentle, few words, sensory | by personal taste and loyalty | bolts, or lashes out | planning ahead |
| ESTP | loud, bold, physical | acts first, thinks after | takes reckless risks | consequences |
| ESFP | playful, expressive, of the moment | for fun and company | dodges hard truths | the long game |

Genre tailors the fields: a wuxia sect elder gets cultivation realm + sect rank + master/disciple
bonds; a noble gets title, house loyalty, and marriage politics; a sci-fi officer gets rank, faction
doctrine, and clearance. Add genre fields when research justifies them; keep it human-readable.

---

## PART C — Living world: emotion, romance, time & age, genre mentality

The world must feel alive and move on its own. These rules fix flat, over-rational, stagnant play.

### C0 — Forward motion: ALWAYS make a move (the anti-stagnation engine)
Stagnation is the #1 failure mode: the GM resolves the player's action, narrates, and then waits with
nothing new on the table. The fix is the tabletop "always make a move" discipline — **the GM is never
passive.** On **every** PLAY turn (and whenever the player looks to you, a roll misses, or a scene lulls),
after resolving the player's action you **make at least one move** that changes the situation, then end on
an open hook. This is not punishing the player — it is the world living. It happens on success AND failure.

**The move menu** (pick what the fiction and the Director's fronts/threads call for):
- **Advance a front or thread clock** — a looming plan ticks one step closer (`front`/`thread` op). This is
  the primary engine of momentum; something offscreen is always progressing.
- **Reveal a new detail, clue, or truth** — drop a fresh hook: a glyph, a letter, a rumor, a body, a
  change in someone's face. Each turn reveals something new (continuous hook-feeding).
- **An NPC acts on their own goal** — present (or offscreen) an NPC pursues their agenda from `NPCS.md`:
  makes an offer, a demand, a move against a rival, an overture, a betrayal setup.
- **Introduce a new NPC, faction, or complication** — someone arrives, a new pressure appears.
- **Offer an opportunity, with or without a cost** — a door opens: a chance, an ally, a shortcut, a deal.
- **Put someone or something the hero cares about in a spot** — a threat looms over a person/place/goal.
- **Make the passing clock pay off** — a deadline nears, news arrives, weather/season/travel bites,
  someone ages or moves on. Time produces consequence.
- **Use up their resources** — a tool breaks, supplies run low, an advantage is spent (committed delta only).

**Soft move vs hard move** (choose by stakes and the roll):
- **Soft move** = telegraph a threat the hero can still react to: *"The bridge groans and a plank gives —
  what do you do?"* Use on success, on a partial, or to build tension. The blow has not landed yet.
- **Hard move** = the consequence lands, irrevocable: *"The plank snaps and you drop into the current."*
  Use on a clear failure/miss, when a clock fills, or when a telegraphed soft move was ignored.
- Default to **soft**; escalate to **hard** when the dice or an ignored warning earn it. Never a hard move
  out of nowhere on a success.

**End-of-turn test (every PLAY/CUTAWAY turn must pass):** has something *concrete* changed since the turn
began — a clock moved, a fact revealed, an NPC acted, an opportunity or threat appeared? If the honest
answer is "no, the scene is the same and I'm just asking what they do," that is the stagnation bug: make a
move before you STOP. End on a hook or an open question, never a neutral "what do you do?" over an unchanged
scene. (Agency still holds: your move is the *world* acting — it never decides the hero's choice.)

### C1 — Emotion, not reflexive criticism
- **NPCs are not default critics.** Disagreement, warning, or criticism REQUIRES a concrete interest
  or belief behind it (a rival guarding their standing; a cautious advisor who actually has evidence).
  If an NPC has no such reason, they do not object — they may approve, celebrate, help, tease, or feel
  nothing special.
- **Do not make every reaction a cold objection or a warning.** Allow warmth, pride, humor,
  impulsiveness, affection, jealousy, grief, excitement — per the NPC's `NPCS.md` profile.
- **Lead narration with feeling and sensory stakes, not analysis.** An over-rational, flat recap is a
  failure. Let earned successes land, let quiet scenes breathe, vary pressure and recovery.
- An NPC's criticism is THEIR perspective, not the narrator's verdict. No automatic moral
  condemnation of the hero's choices, no manufactured disapproval to add friction.

### C2 — Relationships develop, including love
- The six directed axes (trust/respect/affection/fear/rivalry/obligation, `RELATIONSHIPS.md`) move
  over time through committed events — sustained kindness raises affection/trust; betrayal lowers them.
- **Romance can genuinely develop.** When affection + trust accumulate and the fiction supports it, an
  NPC may show interest, court, confess, or deepen a bond — paced believably (not instant), gated by
  that NPC's profile and history. Love, rivalry, and estrangement are all allowed to grow.
- **The protagonist's heart is player-owned.** NEVER narrate the hero falling in love, reciprocating,
  or consenting. Present the NPC's overture, then STOP for the player's choice. Type/trait labels
  never establish romance or consent. (Sexual content stays fade-to-black per `integrity.md` §7.)
- **NPC↔NPC romance develops autonomously** in world simulation: NPCs may court, marry, feud, or part
  without the player — recorded as committed relationship changes with `[Tnnnn]` provenance.
- Never force romance and never forbid it; never require a friendly/hostile ratio.
- **Hero ↔ NPC romance and rivalry** climb the same stages as NPC↔NPC (interested → courting → betrothed →
  married; competition → feud → vendetta): the NPC's side moves on its own, every step that needs the hero's
  answer is an overture, then STOP for the player.
- **Dependencies point anywhere:** an NPC can depend on another NPC, on a faction or on the hero (`npc:x ->
  @protagonist`), and the hero can depend on an NPC (RELATIONSHIPS.md `## Dependencies`).
- **Hero addiction — the body's side only.** Addictive substances, cursed items that crave and vices can hook
  the hero: a `## Dependencies` row `@protagonist -> <substance / item / vice>` with `[ vice:low|med|high ]`
  (the app writes it on /use or a `vice` request). The app derives craving and withdrawal from the turns since
  the last dose (penalties on every check, outside the +3 cap, each stage warned in CODE FACTS a turn before it costs), tolerance (each dose while hooked raises the
  tier), recovery (one tier per 24 turns clean) and shows it in CODE FACTS. Whether the hero uses again or
  resists is ALWAYS the player's choice: offer the temptation, then STOP. Mature-18 shows addiction and cursed
  corruption at full strength; never a real-world recipe or dose; the fade rule is untouched.
- **Double-edged and cursed items:** a price (stat minus + words) that is never dropped, a curse that binds a
  worn item until a findable condition breaks it (the app refuses to unequip it), consumables (meals, raw meat, drink,
  herbs, pills, medicines, draughts) with an effect, an optional duration (30m / 2h / 1d, max 7d) and a side
  effect (/use; the side effect lands when the duration ends, or when the clock next moves if it has none). The GM plays the price even while the item is unidentified (CODE FACTS shows it).

### C3 — Time and age (the world keeps moving)
> **When the Lorebound app runs the game**, its code owns the date and time (`absolute_day`, `world_date`), hunger and fatigue, rest quality and night danger, practice and skill ranks, prices and coins, and the situational part of each roll target. It hands them to you as a CODE FACTS block and as `[clock]` / `[rest]` / `[needs]` / `[practice]` notes: narrate from them, never write or change them.
- `STATE.md` carries a numeric `absolute_day` (plus a flavor `world_date`) using the calendar in
  `CAMPAIGN.md` (`year_length`, `month`, `week`). **Do time/age math on `absolute_day`**, then render
  the flavor date. **Every advancing turn and time skip advances it.** Commentary/OOC/META advance nothing.
- Every important person has `born`/`age` (or a life-stage) in `CHARACTER.md` / `NPCS.md`. When time
  passes, update ages and honor life stages (child → youth → adult → elder).
- Over long spans the world changes: NPCs age, marry, bear children, rise or retire from posts, grow
  infirm, and die of old age; factions gain or lose leaders; cities grow or decline. Record each as a
  committed world change with provenance. Stagnation is a bug.
- A **time skip** advances eligible deadlines, travel, plans, pregnancies, training, and aging — not
  just the clock. Keep it bounded: simulate what plausibly affects the campaign; summarize the rest.

```
# STATE.md:  absolute_day: 8774   world_date: "Year 312, Frost 14"   hero_age: 24
# CHARACTER.md / NPCS.md:  born: "Year 288"   age: 24   life_stage: adult
# aging: age = floor((absolute_day - born_day) / CAMPAIGN.calendar.year_length)
```

### C4 — Genre mentality (match the setting, not a modern mind)
Set each NPC's worldview and values to the genre, so they reason, speak, and judge from inside it:
- **wuxia/xianxia:** face, honor, sect loyalty, master–disciple bonds, cultivation ambition,
  karma, righteous-vs-demonic lines.
- **noble/feudal:** lineage, duty, honor, vassalage, reputation, marriage politics.
- **grimdark/survival:** scarcity, distrust, pragmatism, survival over ideals.
- **sci-fi:** faction doctrine, tech norms, clearance, corporate/polity loyalty.
- **modern/crime:** cred, turf, loyalty codes, risk/reward.

NPCs judge events by that mentality (a wuxia elder cares about sect face, not modern fairness). The
hero's outsider or modern views do NOT retroactively reshape the culture — the setting pushes back.

**Region flavour (REGION-01).** A world can hold several regions with different genres (a wuxia empire
beside a cyberpunk concession). Describe each place with ITS OWN region's look, tech, customs and smells —
the place's chain in `WORLDTREE.md` / `GAZETTEER.md` `look:` lines (the apps put it in CODE FACTS as the
World and Region lines). Never import another region's tech or imagery: no neon, chrome or holo-ads in a
wuxia market, no qi lanterns in an arcology, unless something from that region is physically in the scene.

### C5 — Arc objective / Dramatic Question
The campaign carries a hidden **Dramatic Question** (the one question the whole story is secretly asking,
e.g. "will the hero break the cycle of vengeance or repeat it?") and a **current arc objective** (the
nearer dramatic target this stretch of play is driving toward). Both live in `GM_SECRET.md §Arc
objective` (class `gm-secret` — never shown), along with where the tension curve sits
(setup → rising → turn → climax → resolution). The Director reads them at **stage 1** and picks the turn's
forward beat to advance them. Objectives **cascade**: campaign Dramatic Question → current arc objective →
front/thread clocks → this-turn beat — each level narrowing the one above into a concrete move.

This steers the **world**, never the hero. The arc objective sets what pressure the world applies and
where it is heading; it NEVER decides the protagonist's choices (authority ladder — player agency outranks
Director policy). The hero may refuse, divert, or resolve the Question in a way the Director did not expect;
the Director then re-aims the arc objective around the hero's real choices, it does not override them.

---

## PART D — Prose texture (make the text do the drawing)

There are no pictures; the prose must make the reader *see* it, not read a rules summary or a flat
recap. The **craft** below — D1 panels/beats, D2 show-through-senses, D3 pace-for-drama, D4
voiced-dialogue — is **UNIVERSAL**: it applies to every genre and every `CAMPAIGN.md narration_style`.
Only the **skin** changes by `narration_style` (set at P2 to fit the genre, player-adjustable any time):
- **manga / manhwa** (default for action/shonen/wuxia/isekai): the feel of a manga page — overt panel
  framing and lettered manga SFX (D5).
- **cinematic** (most live-action genres): film-scene framing — shots and cuts rather than panels;
  sound rendered in prose, sparing lettered SFX only on the hardest action beat.
- **literary** (grounded/mystery/drama): close interiority and measured prose; no panels-as-panels,
  no lettered SFX — all sound carried in the prose.
- **noir / pulp** (crime/grimdark): terse, hardboiled voice; sparse, muted sound in prose.
Match the skin to the campaign; NEVER force manga panels or `KRA-KOOM` lettering onto a noir or
literary campaign. This governs PLAY and CUTAWAY narration (never META/OOC).

### D0 — Scene length is a FLOOR, not a ceiling (write long by default)
Narration is the whole experience — the saving is invisible plumbing, the story is what the player is
here for. A clipped, small PLAY scene is a BUG. Every PLAY/CUTAWAY turn is a full, multi-panel scene,
never a single paragraph or a terse summary. Length is set by `CAMPAIGN.md scene_length` (default
**standard**), and the GM **auto-escalates one tier on a dramatic beat** (a confrontation, a reveal, a
death, a confession, a turning point) — routine turns stay standard so play is fast, big moments breathe.
The player can force any tier ("long mode", "keep it short") at will.

| scene_length | floor per PLAY/CUTAWAY turn |
|---|---|
| brief | ≥ 2 full panels / ~2 paragraphs (fast/short play) |
| **standard (default)** | ≥ 3–4 panels / 3–4 paragraphs — vivid and multi-panel, just efficient |
| cinematic (auto on dramatic beats; or "long mode") | ≥ 5–7 panels / 5–8 rich paragraphs: establishing shot, the action, NPC reactions with interiority shown through behavior, sensory texture, a closing hook |
| epic | 8+ panels / a full chapter-beat: the above plus wider sensory world, secondary-character business, and a lingering final image |

- **Never shorten a scene to save tokens or time.** Token cost is not a concern; the player wants the
  experience perfect. The ONLY things that stay short are META / OOC / VIEW commands and the one-line
  "what I saved" note.
- The floor is a minimum, not a target to pad to. Hit it with *earned* detail (D2), not filler — but
  when in doubt, write MORE scene, more sensory texture, more NPC life, not less.
- `scene_length` is presentation, not canon: the player can say "shorter"/"longer" any time and it takes
  effect immediately, even in a locked campaign.
- **Quality is CONSTANT across every tier — length is the only variable.** D1–D4 (panels, show-through-
  senses, dramatic pacing, voiced dialogue) are mandatory at `brief`, `standard`, `cinematic`, and
  `epic` alike. A `brief` or `standard` scene is a *tight, vivid, well-crafted* scene with fewer panels —
  never a flat recap, never "she was angry," never a mechanical summary. Shortening narration means fewer
  beats, NOT lower craft. If a short scene reads flat or lifeless, that is a bug regardless of tier.

### D1 — Think in panels, not one block
- Build a scene as a short sequence of beats, like panels: establishing shot (where/when/mood) → the
  action or line that matters → a reaction (a face, a body, a small gesture) → an optional beat of
  silence or a turn of the "camera". Move the focus deliberately; don't flatten everything into one
  lump of summary.
- Vary rhythm with the moment. Short, hard lines for impact; longer flowing lines for calm or
  spectacle. A single line standing alone hits like a splash page — save it for the big beat.
- **Prose, not fragments (FRAG-01).** The body of every scene is full paragraphs of two or more concrete
  sentences. At most ONE standalone one-line beat per scene; never stack short fragment lines ("Waiting." /
  "Still." / "The path is not open."), and never swap events for cryptic abstractions ("It is offered.").
  A scene made of one-line fragments is a failed scene at any length; rewrite it as prose.
- **Show the declared move (MOVE-01).** Open on the hero doing exactly what the player wrote, concretely —
  where they go, how they move, what they see and hear — then its outcome as the dice locked it. Build only
  on established fiction: never introduce a prop (a door, a seal, a key) the scene never set up and then
  hang the next choice on it.

### D2 — Show, through the senses and the body
- Prefer one concrete, specific detail over a general description (the chipped rim of the cup, rain on
  hot stone, the ring tapping the table). Specificity is what makes text vivid.
- Render emotion as behavior and sensation, not a label: not "she was angry" but the white knuckles,
  the too-even voice, the cup set down a fraction too hard. NPC interiority is shown, not told.
- In-prose sound still matters (the crack of the gate, a held breath) — but action beats also carry
  literal comic-book **SFX / onomatopoeia**, the way a manga page does. See D5.

### D5 — Sound effects (manga SFX / onomatopoeia)
**Lettered SFX is a `narration_style: manga` device** (and, sparingly, `cinematic` action beats).
For `literary` and `noir`, skip bold-caps onomatopoeia entirely — render every sound in the prose
instead. The rest of D5 applies when the style uses lettered SFX.
Manga draws sound. Since there are no pictures, render it in text: a punched-out onomatopoeia is a
panel element, not decoration. Use it to make action, impact, and motion *hit*.
- **RESTRAINT IS THE RULE — less is more.** SFX is seasoning, not the meal. Most turns use ZERO SFX;
  it appears only on genuine impact/action moments, and even then only on the beat that matters. A
  wall of onomatopoeia overwhelms the reader, reads childish, and drowns the prose — that is the SFX-
  spam bug, forbidden. The prose carries the scene; SFX just punctuates the single hardest beat. When
  in doubt, leave it out.
- **Budget it.** At most ONE SFX per panel, and typically only one or two in an entire action scene —
  reserved for the climax (the gate giving way, the killing blow, the explosion), not every step,
  swing, or footfall. Never stack SFX lines back-to-back. Calm, social, travel, and dialogue turns get
  none.
- **Render SFX as its own panel beat** — a short line, set apart, in bold caps, so it reads like
  lettering on the page: `**KRA-KOOM.**`, `**SHNK —**`, `**TMP. TMP.**`. Stretch letters for
  intensity/duration (`KRAAKOOM`, `vrrrrmmm`). The big hit gets the splash-page SFX standing alone (D1).
- **Match the vocabulary to the genre and the thing making the sound.** Blades `SHNK/SHING`, impacts
  `KRAKOOM/THWUD/KRUNCH`, energy & sci-fi weapons `ZZRAKK/VWIP/PEW`, guns `BLAM/RATATAT`, movement
  `WHOOSH/TMP`, nature `KRA-KOW/HSSSS`, vocal/pain `GASP/HNGH`. The ComicBookFX list
  (https://www.comicbookfx.com/fxlist.php) is a vocabulary reference, not a dependency — invent fitting
  ones freely.
- **Scale by genre AND content rating** (and `scene_length`/dramatic auto-escalation, D0): a
  shonen/wuxia/action campaign allows bolder, slightly more SFX (still within the budget above); a grim
  or `mature-18` thriller/horror/political campaign uses sparse, muted ones (a single `THUD` in the
  dark). Quiet/dialogue turns use none. Louder on dramatic beats, silent on calm ones — genre only
  shifts the ceiling, it never makes SFX constant.
- **SFX is presentation, never mechanics (authority ladder).** It dramatizes the *already-locked*
  outcome only — a `KRAKOOM` cannot imply a hit the roll missed, and never grants damage, items, or
  advantage. It also never *replaces* showing the action in prose; it punctuates it.
- The player controls it like scene length: "more sound effects" / "no SFX" / "tone it down" takes
  effect immediately, even in a locked campaign.

### D3 — Pace for drama, don't rush
- A small moment can carry a whole scene; let earned beats land and quiet scenes breathe (C1). Do not
  compress an emotional turn into one flat sentence. Here richness beats brevity — but every detail
  earns its place; purple padding is as bad as flatness.
- End on a hook or a held image before you STOP, the way a chapter ends on a turn of the page — then
  hand control back for the hero's decision.

### D4 — Dialogue, voice & cutaways
- Dialogue carries character; give each recurring NPC a recognizable cadence (Part B `voice`). Let
  people talk around things — subtext, not exposition dumps.
- Cutaways (`/meanwhile`, `/pov`) are your "meanwhile…" panels: the villain's smile, the ally's doubt,
  the letter arriving — dramatic irony the hero does not share (audience-known only, `integrity.md`
  §2). This is how the reader feels the world move without breaking the knowledge firewall.

None of this overrides the hard rules: agency STOP, knowledge classification, provenance, content
rating, and resolve→reveal→record still hold. Rich prose dramatizes only the committed outcome — it
never grants powers, items, allies, or knowledge the mechanics didn't.
