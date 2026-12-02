# Genre Lenses

Genre lenses are opt-in guidance files that tune the Director's default behavior for a specific
genre — pacing, NPC emphasis, recommended tracks, and optional presets. A lens has **zero effect**
unless the campaign activates it. The core nine-stage loop and all mechanics are completely unchanged
by the presence of these files.

## Activation

To use a lens, set the optional `genre_lens:` field in `CAMPAIGN.md`:

```
genre_lens: romance   # any registered lens below — e.g. mystery | horror | action | fantasy |
                      # science-fiction | isekai | mecha | shonen | mafia | police-procedural | ...
```

When opening a session, if `genre_lens:` is set, the Director reads the corresponding lens file
alongside `SKILL.md` for genre-specific phrasing and emphasis guidance. If `genre_lens:` is **absent
or blank**, no lens is active — standard behavior applies. No step is added to the core loop; the
lens is a reading aid, not a mechanic.

## Investigative Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`mystery.md`](./mystery.md) | Mystery | Clue-seeding, false leads, revelation consequence via KNOWLEDGE classification |
| [`detective-fiction.md`](./detective-fiction.md) | Detective Fiction | Investigator method & deduction, the reveal (see `mystery.md`) |
| [`police-procedural.md`](./police-procedural.md) | Police Procedural | Case-of-the-week evidence chains, institutional constraints on hero agency |
| [`legal-drama.md`](./legal-drama.md) | Legal Drama | Client's secret, belief vs admissible proof via KNOWLEDGE status/source, opposing-case front, judge/jury/client axes |
| [`medical-drama.md`](./medical-drama.md) | Medical Drama | Shift pacing, patients as front clocks (triage), diagnosis up the KNOWLEDGE ladder, rank on respect/obligation, board/union/press factions, C2d impaired-healer arc; no real doses |

## Interior & Relational Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`romance.md`](./romance.md) | Romance | Proximity-tension arc, emotional-distance track, romantic-interest NPC emphasis, slow-burn vs active pacing |
| [`shojo.md`](./shojo.md) | Emotional-Interior | Feeling-as-plot driver, identity and relationship development |
| [`josei.md`](./josei.md) | Adult-Realist | Adult relationship and work-life stakes, interpersonal complexity |
| [`slice-of-life.md`](./slice-of-life.md) | Slice of Life | Routine & resonance, connection track, internal stakes over external conflict |
| [`psychological.md`](./psychological.md) | Psychological | Unreliable perception, KNOWLEDGE split, sustained doubt over revelation |
| [`cozy.md`](./cozy.md) | Cozy | Seasonal-wheel pacing, calendar/almanac, housing + cooking, community affection map, gentle low-max fronts |
| [`palace-drama.md`](./palace-drama.md) | Palace Drama (gongdou) | Consort rank as REP-01 + CLASS-03 titles, ruler's favour as a political front, residence rivalry fronts, succession clock, poison and purge via Hidden facts; adult romance cast only |
| [`idol.md`](./idol.md) | Idol / Entertainment | Train-evaluate-stage loop, fame as REP per fandom/agency, rankings as rivalry fronts, rumour vs scandal KNOWLEDGE split, contract debt Dependencies; hard age line, industry-dark preset adult cast |

## Kinetic & Competitive Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`action.md`](./action.md) | Action | Momentum & escalation through opposition learning, pressure cascade via story-front clocks |
| [`adventure.md`](./adventure.md) | Adventure | Journey & locale variance: reveal/opportunity move bias, location recall, discovery-deed JOURNAL salience, sensory environmental prose |
| [`pulp-adventure.md`](./pulp-adventure.md) | Pulp Adventure | Clue -> chase -> trap -> cliffhanger, rival-expedition fronts, maps/ciphers as KNOWLEDGE status, artefacts with provenance, local guide as full companion, no colonial tropes |
| [`sports.md`](./sports.md) | Sports | Training→match arc, rivalry pressure, incremental skill demonstration |
| [`shonen.md`](./shonen.md) | Heroic-Growth | Cyclical training loops, earned mastery, rival-as-mirror progression |
| [`mecha.md`](./mecha.md) | Mecha | Piloted-war scale, chain-of-command hierarchy, cost of war on crew |
| [`military.md`](./military.md) | Military | Campaign front, morale + supply tracks, respect/obligation/trust in the unit, cost lands on named people (presets: grounded, heroic, grim) |
| [`survival.md`](./survival.md) | Survival | Resource tracks, inventory attrition, hazard front, material-need desperation (C2d), fair hard choices (presets: grounded, cozy, brutal) |
| [`superhero.md`](./superhero.md) | Superhero | Secret identity via KNOWLEDGE split, villains-with-reasons fronts, public trust via FACTIONS standing, collateral & fallout |
| [`kaiju.md`](./kaiju.md) | Kaiju | Sign -> landfall -> stand -> ruin -> reckoning, landfall front clock, the city as a track, CODEX bestiary, scientists vs command KNOWLEDGE split |
| [`magical-girl.md`](./magical-girl.md) | Magical Girl | Transformation + hidden cost, contract as gm-secret obligation, team as PARTY, secret identity KNOWLEDGE split, hope track; age/framing rules, mature-18 only with adult cast |

## Progression & Structure Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`litrpg.md`](./litrpg.md) | LitRPG / GameLit | Visible game layer: a System voice over kept QUESTS/LOOT/CLASS/SKILLTAGS rows, rank-as-level, dungeons and bestiary, trapped-in vs reborn-into-a-game presets |
| [`system-apocalypse.md`](./system-apocalypse.md) | System Apocalypse | Earth becomes a game overnight: scenarios as story-front countdowns, the scenario window as a quest row, sponsors/constellations as factions (mythic sponsor preset), survivor politics, real death |
| [`tower.md`](./tower.md) | Tower Climb | Floors as sealed dungeons and timed tests, climber ranking and arena gate-floors, floor rulers as factions, quota betrayals as rivalry fronts, who-built-it as the gm-secret arc; mythic realm floors / litrpg system preset |
| [`gate-hunter.md`](./gate-hunter.md) | Hunters & Gates | Modern gates as dungeons with break-clock threat fronts, licence grade via quest rank, guilds and association as factions, cores and drops priced through loot, shop and haggling, late awakening via skill tree and class |
| [`academy.md`](./academy.md) | Magic / Hero Academy | School-year calendar pacing, ranking board via quest rank, exams as deadline quests, arena duels and tournaments, houses and clubs as factions, rival fronts that can step down to reconciled; under-18 romance hard line and an adult-college preset |
| [`dungeon-core.md`](./dungeon-core.md) | Dungeon Core | You are the dungeon/keeper: floors via DUN-01..05 (built rooms lock), core as a holding (HOME), essence track, loot lures, guild bounties on your boss, adventurer parties as fronts |

## Genre-World Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`fantasy.md`](./fantasy.md) | Fantasy | Magic-as-consequence via resolution cost, prophecy as constraint, bright↔dark tonal rhythm |
| [`sword-and-sorcery.md`](./sword-and-sorcery.md) | Sword & Sorcery | Episodic personal pulp, no chosen ones: coin and loot, HIGH_LETHALITY steel, vice Dependencies, sorcery as alien horror and corrupting skill nodes, grudges across tales; mature-18 = savage, sensual, brutal pulp up to the fade |
| [`urban-fantasy.md`](./urban-fantasy.md) | Urban Fantasy | Hidden society in the modern city: courts/covens/packs as factions, cases via QUEST rows, black-market SHOP/HAG, fae bargains as obligation Dependencies, the Masquerade as KNOWLEDGE.md holders, turf-war fronts |
| [`science-fiction.md`](./science-fiction.md) | Science Fiction | Tech-consequence idea pacing, hard/soft/dystopian worldview preset |
| [`space-opera.md`](./space-opera.md) | Space Opera | Galactic scale & found-family crews: destiny as dramatic_question, galactic-war front, empire/rebel/alien factions (distinct from science-fiction.md) |
| [`cyberpunk.md`](./cyberpunk.md) | Cyberpunk | Corp-vs-street standing, chrome/debt as Dependencies, corporate programs as fronts, data as KNOWLEDGE currency |
| [`steampunk.md`](./steampunk.md) | Steampunk | Invention, empire & class: engine-of-progress front, crown/guild/worker factions, patents as KNOWLEDGE, invention → adoption → fallout → reckoning |
| [`dystopian.md`](./dystopian.md) | Dystopian | Comply → crack → risk → consequence, regime-attention front, informants, complicity as choice, hope as small acts |
| [`post-apocalyptic.md`](./post-apocalyptic.md) | Post-apocalyptic | Scarcity & salvage: scarcity fronts + resource tracks, settlements as factions, trust/obligation debt economy, pre-collapse lore as rumor, rebuilding vs surviving |
| [`western.md`](./western.md) | Western | Frontier law & lone riders: rivalry-tagged showdown front + land/water front, respect/fear as town currency, law/ranch/railroad factions, slow burn to an earned showdown |
| [`pirate.md`](./pirate.md) | Pirate | Seafaring & the code: crew loyalty axes, mutiny + navy fronts, maps/treasure as rumors, optional hull/provisions/morale tracks, port → passage → prize → parting |
| [`supernatural.md`](./supernatural.md) | Supernatural | The uncanny persistent, rules of the unseen, belief vs evidence tension |
| [`horror.md`](./horror.md) | Horror | Dread-before-encounter pacing, cost-per-encounter emphasis, psychological/visceral/cosmic mode preset |
| [`gothic.md`](./gothic.md) | Gothic | Atmosphere toward revelation, layered family secret in GM_SECRET, past-as-present via CHRONICLE |
| [`wuxia.md`](./wuxia.md) | Wuxia / Xianxia / Murim | Sect & master bonds via respect/obligation, face as faction reputation, realms & techniques as skill-tree nodes, grudge rivalry fronts |
| [`xuanhuan.md`](./xuanhuan.md) | Spirit Master | Innate spirit awakened in childhood, spirit rings hunted from beasts as tiered skill-tree nodes, beast codex, academies and clans as factions, tournament rivalry fronts |
| [`time-travel.md`](./time-travel.md) | Time Travel | Fixed/mutable/branching causality, changed past as what-if branch, home era as parallel timeline, paradox front |
| [`alt-history.md`](./alt-history.md) | Alternate History | Locked point of divergence, causal chain in Hidden facts, official history vs truth, period mentality |

## Myth & Folklore Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`mythic.md`](./mythic.md) | Mythic / Divine | Gods as characters with standing (favour = reputation), blessings as debts, divine feud fronts, prophecy as arc question; Respect Rules; 12 pantheon packs in [`pantheons/`](./pantheons/greek.md) |
| [`fairy-tale.md`](./fairy-tale.md) | Fairy Tale & Folklore | Rule of three, bargains to the letter (obligation Dependencies), curses with breaking conditions (gm-secret), talking beasts that remember kindness; mature-18 = the old bloody versions |
| [`arthurian.md`](./arthurian.md) | Arthurian | Knights errant, vows as oath-bound flaws, court honour via REP, love vs loyalty (affection vs obligation), house feuds, the Grail as arc objective; era presets rising -> fall |
| [`yokai.md`](./yokai.md) | Yokai / Japanese Folklore | Disturbance -> reading -> rite -> price, Respect Rules per mythic, spirit contracts with true names, shrine/bureau/clan factions, CODEX bestiary, festival days via CAL |
| [`afterlife-office.md`](./afterlife-office.md) | Afterlife Office | Reapers and underworld bureaucracy: soul case files via QUEST/CODEX, departments as REP-01 factions, office feuds as fronts, official record vs truth in the KNOWLEDGE split; inherits mythic Respect Rules + pantheon packs |

## Second-Chance & Otherworld Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`isekai.md`](./isekai.md) | Otherworld | Fish-out-of-water adaptation arc, learning hidden-rule systems |
| [`reverse-isekai.md`](./reverse-isekai.md) | Reverse Isekai | Fantasy mindset vs the modern world, real prices and rent, crossing-changed magic as Weaknesses, who knows the secret, police/agencies/online crowds as factions |
| [`regression.md`](./regression.md) | Regression | Own past again: original timeline as a gm-secret ledger, foresight drifts (KNOWLEDGE downgraded), old disasters as mutating fronts |
| [`reincarnation.md`](./reincarnation.md) | Reincarnation | Reborn into a new life: life-stage pacing from infancy, old self vs new self, new-family affection edges |
| [`transmigration.md`](./transmigration.md) | Transmigration | Inside a known story: canon as a hidden-facts ledger, canon events as fronts that resist change, doomed-character fate avoidance |
| [`villainess.md`](./villainess.md) | Reborn as the Villainess | Dodging the otome bad end: canon flags as fronts against a secret ledger, engagement as a political front, heroine's love routes, court reputation per house (sibling of `transmigration.md`) |
| [`npc-hero.md`](./npc-hero.md) | NPC Hero | The main cast's story as NPC-only fronts, "the script" in Hidden facts, low rank/standing = a nobody, anonymity as spendable protection |
| [`monster-rebirth.md`](./monster-rebirth.md) | Monster Rebirth | Evolutions = skill-tree buys that rewrite ancestry + appearance, inhuman Weaknesses, fear vs trust, guild bounties, birth dungeon, the human mind as a secret |

## Unique Job & Cozy-Power Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`divine-kitchen.md`](./divine-kitchen.md) | Cooking for Gods | Dishes as power and diplomacy via FISH-03/04 cook rolls and contests, patron favour per god/monster faction, ingredient runs through travel/dungeons/markets, kitchen as a holding (see `mythic.md`) |
| [`shopkeeper.md`](./shopkeeper.md) | Shopkeeper / Innkeeper | Merchant life in reverse: premises, staff, rent and debt via HOUSING, supplier stock and haggling, tabs as Dependencies, regulars' expeditions and rival shops as story fronts |
| [`crafter.md`](./crafter.md) | Crafter / Artisan | Craft checks clamped by LOOT-01 rarity, +N upgrades, repair, appraisal, selling tiers (SHOP), workshop upgrade (HOME-04), commissions with hidden plots, guild rivalry; invented alchemy only |
| [`tamer.md`](./tamer.md) | Beast / Monster Tamer | Bonds over power: creatures as `## animal` rows (MOUNT, animal_limit), minded beasts as companions (PARTY), ranch care clock (HOME), beast codex, races (ARENA), breeding in prose, poacher fronts; hard no on sexual/romantic content with animals |
| [`healer.md`](./healer.md) | Healer / Doctor | Triage, medicine/faith checks on tracks/conditions, clinic as a holding, undervalued party healer, disease codex, life-debts, plague/war fronts, C2d addiction; fictional medicine only |
| [`kingdom-builder.md`](./kingdom-builder.md) | Kingdom Builder | Estate on HOME rules, advisors as companions with quests, commons/guilds/crown factions, rival domains as fronts, projects with deadlines, seasons |
| [`dark-lord.md`](./dark-lord.md) | Dark Lord / Villain Protagonist | Fear vs. trust axes for lieutenants, the empire as FACTIONS.md reputation, inner-circle PARTY loyalty, court plots as political/rivalry fronts, advancing heroes as a threat front, the lord's weakness as gm-secret knowledge; mature-18 = tyranny shown from the throne |

## Grounded & Mature Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`seinen.md`](./seinen.md) | Grounded-Mature | Moral complexity, realistic consequence, ambiguity over heroic triumph |
| [`grimdark.md`](./grimdark.md) | Grimdark | Every faction compromised, hope costs: bargain -> atrocity -> betrayal -> survival; FACTIONS/REP, trust betrayal, war fronts that tick without the hero, rivalry vendettas, C2d desperation, negative ARC-01 arcs |
| [`mafia.md`](./mafia.md) | Mafia | Family loyalty/betrayal via trust axis, obligation Dependencies, heat story-front pressure |
| [`crime-heist.md`](./crime-heist.md) | Crime / Heist | Crew/plan/job: plan as shared belief, hidden defences + traitor, heat front, trust-axis double-cross |
| [`noir.md`](./noir.md) | Noir | Fatale affection-vs-trust tension, lies as KNOWLEDGE false rows, hero's vice Dependency, city-rot story front |
| [`espionage.md`](./espionage.md) | Espionage | Trust as a spendable resource, KNOWLEDGE ladder with planted falsehoods, informational Dependencies, hidden burn-notice + hostile-service fronts |
| [`political-intrigue.md`](./political-intrigue.md) | Political Intrigue | FACTIONS standing as capital, obligation as a favour ledger, political-tagged + succession fronts, secrets split (presets: court, council, guild-city) |
| [`death-game.md`](./death-game.md) | Death Game | Rules-round-toll loop, true rules fixed in Hidden facts, round clocks as fronts, HIGH_LETHALITY + Ironman, trust/fear alliances, C2d desperation; fair fixed rules |

## Learning Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`educational.md`](./educational.md) | Educational | Out-of-the-box thinking: fair constraints in Hidden facts with many valid answers, `retry_requires_change`, a Creativity track, chapter debriefs; modes puzzle-story / kids / classroom (LEARNING.md skills report); rating fixed at standard or all-ages, never mature-18 |

## Comedic Lenses

| File | Genre | What it tunes |
|------|-------|---------------|
| [`comedy.md`](./comedy.md) | Comedy | Setup→payoff rhythm, running-gag callbacks, slapstick/dry/parody mode preset |

Pantheon packs (data for `mythic.md`, read at genesis via `mythic_pantheon:`): [`celtic`](./pantheons/celtic.md), [`chinese-heavenly-court`](./pantheons/chinese-heavenly-court.md), [`egyptian`](./pantheons/egyptian.md), [`greek`](./pantheons/greek.md), [`indian-epic`](./pantheons/indian-epic.md), [`japanese`](./pantheons/japanese.md), [`mesoamerican`](./pantheons/mesoamerican.md), [`mesopotamian`](./pantheons/mesopotamian.md), [`norse`](./pantheons/norse.md), [`polynesian`](./pantheons/polynesian.md), [`slavic`](./pantheons/slavic.md), [`west-african`](./pantheons/west-african.md).

---

## Authoring a Lens

When creating a new lens, follow this standard skeleton. Acceptance test `A44` (acceptance-tests.md) verifies all cited reference paths resolve.

### Required Sections

Every lens must include:

1. **Opt-in blockquote header** (required, must appear at top):
   ```
   > **Opt-in only.** This lens is inactive unless `genre_lens: <name>` is set in `CAMPAIGN.md`.
   > When absent or blank, standard behavior applies — no behavior change, no new mechanic.
   ```
   This blockquote is inactive until `genre_lens:` is set; no behavior change when blank.

2. **## Pacing** — How the Director distributes dramatic beats and tension across the campaign. Name the cycle or arc structure (linear, cyclical, looped, episodic, etc.). Concrete example strongly recommended.

3. **## Engine Hooks** — A table of concrete mechanic citations. Each row must:
   - Name the hook (e.g., "threat-tag story fronts", "trust axis", "KNOWLEDGE split")
   - Cite the exact field/axis/stage/anchor it uses (e.g., `GM_SECRET.md Story fronts tag: —`, `RELATIONSHIPS.md trust axis`, `KNOWLEDGE.md character-known status`)
   - Describe how the lens tunes that hook
   - **Every path cited MUST grep-resolve to a real anchor in the actual reference files.** Never invent fields or axes. If uncertain whether a field exists, search the codebase or ask.

4. **## NPC Emphasis** — How NPCs should be voiced, emphasized, or constrained. Reference C2c (personality gating) or other relevant rules by name. Concrete examples strongly recommended.

5. **## Optional Presets** — Optional `CAMPAIGN.md` fields that players may choose at genesis (before `LOCKED: true`). Name each preset, list values, and explain the difference each makes. Presets are suggestions only; they do not auto-apply and are never read mid-campaign.

6. **## Recommended CAMPAIGN Defaults** — A table of `CAMPAIGN.md` fields suggested for campaigns using this lens. Include `narration_style`, `scene_length`, `content_rating`, etc. Explicitly note: "Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied."

7. **## Cross-References** — A bulleted list linking to other documentation. Always use current post-split paths:
   - `living-world.md` (not world-and-characters.md)
   - `prose-craft.md` (not world-and-characters.md)
   - `turn-loop.md`
   - `state-files/world-and-belief.md` (not state-files.md)
   - `state-files/engine-ledgers.md` (not state-files.md)
   - `integrity.md`
   - `resolution.md`
   - Other lenses (via file links)

8. **## Example** — A concrete narrative snippet showing how the lens's core mechanic plays out in fiction. Two examples (one thin, one rich) are stronger than one. No abstract mechanics explanations; readers should see the pattern through the fiction.

9. **## Power profile** (optional; data) — the lens's profile below as a short list (power, roles, pools, ladder, tests, learning, finds), matching its `power_profiles.json` entry. The 8 progression lenses carry one (wuxia, xuanhuan, litrpg, tower, gate-hunter, system-apocalypse, academy, shonen); the rest derive.

10. **## Power ceiling** (every lens without a `## Power profile`) — one quoted line telling the GM the world's ceiling tier (mundane / heightened / supernatural / mythic) and its scale unit, from `power_profiles.json` (or the derived tier): size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. A lens with a `## Power profile` says it in the profile's `power:` line instead.

### Power profile

Every lens has a **power profile**: one data entry per lens id in the apps' `power_profiles.json` (the data truth;
a lens `.md` may mirror it as an optional `## Power profile` block for chat play, POWER-01 in `power.md`). It names:

- `roles` — the genre's attribute words -> the six hidden roles (force / finesse / mind / spirit / vigor / presence);
  common words (STR, Wits, Charm...) are already known, so list only genre words (`Martial might -> force`).
- `pools` — the hero's bars by POOL ROLE (`resolution.md` §5): `vital` (health), `power` (the genre's word: qi, mana,
  nerve, composure...), `stamina`, optional `strain` (heat, sanity, corruption...).
- `power` — the world's ceiling tier (mundane / heightened / supernatural / mythic), only when the keyword ceiling
  reads the lens wrong.
- `ladder` (realms past Master, or none), `tests`, `learning`, `finds` — short word lists for later systems.

**Derived fallback:** a lens (or a typed genre) with no entry gets one derived by code: tier from the genre's
keywords, pools `health / stamina / <a power word from the keywords, or none>`, everything else empty. Pantheon packs
inherit `mythic`. **Overriding:** to tune a lens, edit its entry in `power_profiles.json` (both apps read the same
file); a new lens works with no entry at all. Fair: pool sizes and skill costs stay code numbers the player sees.

### Mechanics Principles

- **Different engine hooks per sibling genre.** If mystery uses KNOWLEDGE split, a psychological lens should emphasize a different hook (e.g., NPC consistency or narration restraint) to stay distinct.
- **No new dice, no new state changes.** A lens tunes emphasis and pacing guidance. It does not add rolls, conditions, or state fields. The one exception is the `## Power profile` data block (POWER-01): it names the genre's words for roles, pools and realms and adds no rolls.
- **Acceptance test A44 enforces all paths resolve.** Keep the check green when adding a lens; verify each cited anchor before commit.

---

## Adding Lenses

To add a new lens, create a new `.md` file in this folder following the "Authoring a Lens" section above. Register it in the appropriate thematic cluster in the table above, then verify every cited path resolves by running the **`A44`** check in [`../acceptance-tests.md`](../acceptance-tests.md). This repo is pure-`.md` (no test runner) — `A44` is a greppable recipe: for each lens it extracts the referenced `.md` paths and confirms each resolves with `test -f`. If a cited path is missing, `A44` names it.
