# Xuanhuan Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: xuanhuan` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The xuanhuan lens covers **"Spirit Master"** campaigns in the Soul Land / Douluo Dalu mould: every child awakens an **innate spirit** at six — a tool, a beast, a weapon, sometimes nothing — and a few awaken twins or a legendary line. Power grows by **hunting spirit beasts and absorbing their spirit rings**, whose colour shows their age and strength (white ten-year, yellow hundred-year, purple thousand-year, black ten-thousand-year, red hundred-thousand-year). The world is a visible ladder of titles, academies, tournaments and team battles, ringed by beast forests where something old is always watching. The lens leans on **`CHARACTER.md ## Skill tree`** (rings as tiered `ability` nodes with `requires`), **`CODEX.md` beasts** (CODEX-01..03), **`FACTIONS.md` / reputation** (academies, clans, empires), **`PARTY.md`** (the team of seven), and **`rivalry` fronts** (tournament rivals). No new mechanics.

**How it differs from its siblings.** *Xuanhuan:* power is **innate, then hunted** — your spirit is fate, your rings are kills. *Wuxia* ([`wuxia.md`](./wuxia.md)): power is **trained and taught**, through masters, manuals and face. *LitRPG* ([`litrpg.md`](./litrpg.md)): the ladder is printed on **screens**. Here the ladder is printed on your body: anyone can count your rings.

Original names only. Invent the empires, academies, clans and beasts at genesis; never reuse a source work's characters or places.

---

## Pacing

Xuanhuan runs on an **awaken → hunt → compete → ascend** cycle, generational in scale:

1. **Awakening** — the childhood ceremony: the crystal, the village watching, the spirit that appears. A "trash" spirit with full innate power, or a great spirit with none. It sets the hero's path and who looks down on them. Childhood is a short prologue — move to the teen and adult years with `/timeskip`.
2. **Hunt** — the hero enters a beast forest for a ring of the right age. Too old a ring kills the absorber; too young wastes a slot. The hunt is a full adventure: tracking, a mentor's guard, a rival team hunting the same beast, a beast that is smarter than it looks.
3. **Compete** — academy exams, inter-academy tournaments, team battles of seven. Matchups matter: a control spirit beats a strength spirit if the team protects it.
4. **Ascend** — a new title (a realm: `realm:` on `CHARACTER.md`, crossed per `power.md` POWER-04; ranks stay 0–5 and restart inside it, the realm multiplies scale), a new ring, a spirit evolution or a hidden second spirit revealed. Every ascent opens the next tier of enemies.

Rhythm: academy slice-of-life (dorms, canteen rivalries, the strict teacher) between hunts and tournament arcs. The forest scenes carry the awe; the arena scenes carry the noise.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Spirit and rings | `CHARACTER.md ## Skill tree` (`kind ability`, `tier`, `requires`, `cost_dp`, `status`), `## Progression` `advancement_costs` `ability_tiers` | The innate spirit is the root `ab:` node; each ring is a higher tier (`ab:<spirit>@N`) whose `requires` names the previous ring and a hunted beast. A ring is absorbed on a committed turn — narration never flips a node to `owned`. Titles are realms (`realm:` on `CHARACTER.md`), not tree nodes or ranks past 5. |
| Ring skills | `systems-quests-loot.md` TAG-04 INVOKE, `SKILLTAGS.md` techniques | Each ring grants one named technique bound to a tag + rank (a vine bind → `beasts` or `arcane`; a war-hammer slam → `melee`). The technique unlocks that one move; nothing else. |
| Beast lore | `systems-world.md` CODEX-01..03 (`kind beast`) | Each beast species is a codex entry; sections (habitat, age signs, weakness, ring skill) unlock only as the hero learns them. A hunter who skipped class pays for it in the forest. |
| Beast forests | `systems-world.md` TRAVEL-01..06 (`danger` 0–3), DUN-01..05 | The outer forest is `danger 1`, the core `danger 3`. A beast lair is a dungeon with a `final` room; the boss is the target beast. |
| Bone and relics | `systems-quests-loot.md` LOOT-01..07 (`rarity`, `identified`) | Rare beasts may drop a spirit bone or a hidden-weapon blueprint: loot with a rarity tier, unidentified until a master examines it. LOOT-06 keeps every bonus inside +3. |
| Academies, clans, empires | `systems-trade-party.md` REP-01..03, `FACTIONS.md` | Each academy, clan and empire is a faction. A tournament win is "honored" (+20) with your academy; humiliating a clan heir is "outraged" (−20) with the clan. REP-03 gates who will teach you. |
| The team | `systems-trade-party.md` PARTY-01..05 | Up to 3 companions on screen (the rest of the seven are NPCs at the academy). Loyalty and each companion's `quest` drive the team drama. |
| Tournament rivals | `GM_SECRET.md ## Story fronts` `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | A rival team's captain seeds a `rivalry` front; the bracket is the clock. |
| Beasts who become human | `living-world.md` C3 time and age, C2c personality gating | A hundred-thousand-year beast may take human form — an independent NPC with its own grief and aims, never a pet. |

---

## NPC Emphasis

- **Mentors are eccentric and fierce.** The broke teacher with a theory nobody believes; the old monster who guards the academy gate. They push hard and, per C2c, do not hunt the hero's ring for them.
- **Status is visible.** Everyone counts rings. Clan heirs sneer at a two-ring commoner; a waitress with five rings is not just a waitress. Voice arrogance through what people assume.
- **Beasts are people too.** Ancient beasts have families, territories and a hatred of the human hunt. The genre's richest drama is a beast who chooses to give a ring, or a human who must kill a friend for one.
- **Rivals are mirrors.** A rival with the same spirit type, or the opposite one, who wins the first match. Rivalry carries respect when earned.
- **Empires and the hall.** Above the academies sit two empires and a spirit-master hall that crowns titles; the hall's politics decide wars.

---

## Optional Presets

```
xuanhuan_focus: academy     # or: hunter | war
xuanhuan_spirit: single     # or: twin
```

- **`academy`** — school arcs: exams, dorms, the team, the great tournament. The classic opening.
- **`hunter`** — the hero lives in and around the beast forests: ring hunts, beast politics, poachers and protectors.
- **`war`** — empires at war, spirit masters as soldiers, titled masters as walking armies.
- **`single` / `twin`** — one spirit, or the rare twin spirit (two ring ladders, double the danger, a secret worth killing for; keep it in `GM_SECRET.md ## Hidden facts` until shown).

**Ages and the line.** The awakening is at six and childhood is a prologue: no romance, allure or sexual framing for any character under 18, ever. Romance begins only once the cast are adults (advance with `/timeskip`; ages follow `living-world.md` C3).

**Content ceiling.** `standard`: real hunts with blood, broken bones in the arena, the death of a mentor. `mature-18` delivers this genre's extremes among adults: beasts killed and harvested in anatomical detail, rings absorbed through agony that ruptures meridians and flesh, ring-overload body horror, poachers who flay young beasts alive, war atrocities by titled masters, evil spirit masters who feed on people's spirits. Adult desire may be charged; any sex scene fades to black per `integrity.md §7`.

---

## Tropes to Embrace and to Avoid

**Embrace:** the "trash" spirit that becomes legendary, a ring older than allowed survived by will, the team of oddballs, a beast who chooses the hero, tournament brackets, a hidden-weapon sect, a title earned in front of the whole continent.

**Avoid:** reused names from the source works, rings without a hunt, the hero out-ringing everyone off-screen, beasts as loot piñatas, and powers granted by narration.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero's team tracks a thousand-year moon-viper for its purple ring. The guide stops at a tree where the bark is stripped in a spiral far too wide for a thousand-year snake. The birds have gone silent. Nothing has happened yet; the hero has been told something older lives here.

**Hard move (consequence).** The team pressed on. The viper's mother, a ten-thousand-year serpent, rises from the marsh; `TRAVEL` danger was 3 and the encounter roll failed. The companion carrying the hero's supplies is caught in its coils; loyalty and life are both on the line. The move is committed with a `[Tnnnn]` and shown; the hero chooses: fight, flee, or offer the serpent the hunt's spoils.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Ring colours, arena roars and forest awe want a big screen. |
| `scene_length` | `standard` | Room for team banter and a full hunt. |
| `content_rating` | `standard` | Real blood and loss; raise to `mature-18` for war and evil spirit masters. |
| `tracks` | `{ spirit_power: 5, health: 5 }` | The pool that fuels ring skills, and the body that pays for them. |
| `world_era` | `wuxia` or `medieval` | Empires, academies and forests; no guns. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** mythic (scale x10: a city / a mountain)
- **roles:** Spirit power -> spirit
- **pools:** health = vital · spirit = power · stamina = stamina
- **ladder:** Awakened, Ringed, Elder, Sovereign, Saint (`realm:` on `CHARACTER.md`; ranks 0–5 restart in each realm, each realm doubles scale)
- **tests:** spirit awakening · academy entrance
- **learning:** spirit rings · manuals · inheritances
- **finds:** beast cores · herbs · rings

---

## Cross-References

- `state-files/checkpoint-and-character.md` — `## Skill tree`, `## Progression` `advancement_costs`.
- `systems-quests-loot.md` — TAG-04 INVOKE, LOOT-01..07. `systems-world.md` — CODEX-01..03, TRAVEL-01..06, DUN-01..05.
- `systems-trade-party.md` — REP-01..03, PARTY-01..05.
- `state-files/engine-ledgers.md` — `## Story fronts`, `## Hidden facts`.
- `living-world.md` — C2c personality gating, C3 time and age. `integrity.md` — §7 content rating.
- Related lenses: [`wuxia.md`](./wuxia.md) (trained power, sects and face), [`shonen.md`](./shonen.md) (training and rivals), [`litrpg.md`](./litrpg.md), [`sports.md`](./sports.md) (tournament rhythm).
