# Sword & Sorcery Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: sword-and-sorcery` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The sword-and-sorcery lens covers pulpy, personal, gritty fantasy in the old tradition: a lone sell-sword or thief in a world of decadent cities, jungle ruins, serpent-cults and sorcerer-kings. **No chosen ones, no prophecy, no world to save.** The hero fights for coin, for a friend, for revenge, or because someone tried to kill them first. Steel is honest; sorcery is alien, corrupting and almost always in the villain's hands. Stories are **episodic**: one city, one heist, one temple, one night — then the hero walks away richer, poorer, or scarred, toward the next horizon. The lens leans on **coin and loot** (`TRADE.md`, `LOOT-01`), **`HIGH_LETHALITY`-style danger**, **`vice` Dependencies** (wine, gambling, the lotus), and **`fear`** (what sorcery does to those who see it). Use original names and places (no licensed characters or settings). No new mechanics.

---

## Pacing

Sword & sorcery runs on a short, hard **lure → descent → horror → escape** cycle, one adventure at a time:

1. **Lure** — gold, a woman or man with a map, a debt, a jewel in an idol's eye, a tavern brawl that goes too far. The hero has a personal reason; never a destiny.
2. **Descent** — into the tower, the tomb, the palace undercity, the swamp. The world grows older and stranger with each step. Traps, rivals, treachery from the employer.
3. **Horror** — the sorcery reveals itself: a thing from beyond the stars, a priest wearing a stolen face, a queen who has not aged in four hundred years. The hero is outmatched by magic and must win with steel, wit and nerve.
4. **Escape** — the temple falls, the city burns, the treasure is half lost. The hero leaves with something (and often spends it within a week). Then `/timeskip` and a new tale.

Rhythm: fast, physical, sensory. Sweat, sand, torchlight, spilled wine, the weight of a sword. Fights are short and brutal and decided by one decisive act. Cities are rotten and glorious. No long councils, no world maps of politics: the camera stays on the hero.

**Key discipline:** keep it **personal and small-scale**. The stakes are the hero's life, purse, friends and soul, not the fate of the realm. If a kingdom falls, the hero sees it from a rooftop and steals a horse.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Coin and the purse | `systems-trade-party.md` SHOP-01..04 (`TRADE.md`) and HAG-01..03 | Money is the motive and it runs out. Fences pay a fraction; haggling is part of every scene in a bazaar. The hero is often broke at the start of a tale and rich (briefly) at the end. |
| Treasure | `systems-quests-loot.md` LOOT-01..07 and TAG-04 INVOKE | Jewels, cursed blades, idols, star-metal. A sorcerous item has a tag and a cost; using it invites the darkness that made it. |
| Lethal steel | `CAMPAIGN.md ## Death profile` `mortality_mode` (`STANDARD_RISK` or `HIGH_LETHALITY`) | Fights can kill. Telegraph the deadly ones (a champion's scars, a smell of poison on the blade) and then let the dice and the committed outcome stand. |
| Vice and appetites | `### Dependencies` `vice` type (`state-files/world-and-belief.md`) and `living-world.md` C2d addiction arc | Wine, gambling, the black lotus, a dangerous lover. A `vice` Dependency is a lever for employers and enemies and an arc that worsens across tales. |
| Sorcery as horror | `RELATIONSHIPS.md` `fear` axis; `KNOWLEDGE.md` `gm-secret` class | Witnessing true sorcery raises `fear` in everyone present. The sorcerer's real nature and weakness are `gm-secret` until the hero digs them out. |
| Sorcery as corruption | `CHARACTER.md ## Skill tree` with `requires`, `## Progression` `advancement_costs` | If the hero ever learns sorcery, every node has a dark `requires` (a pact, a sacrifice, a mark). Most heroes never buy one; steel and cunning nodes are the main tree. |
| Comrades of the road | `systems-trade-party.md` PARTY-01..05 | A thief, a pirate captain, a disgraced guardsman: companions with their own `quest` and real loyalty that can break. They are partners, not a destined fellowship. |
| Old grudges | `GM_SECRET.md ## Story fronts` `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | A rival mercenary, a cheated merchant prince, a priest the hero humiliated. Grudges outlive the tale they started in and come back three adventures later. |
| Reputation in the cities | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Thieves' guilds, city watches, temples. The hero is "outraged" in one city and a folk hero in the next. Factions are local; the hero moves on. |
| Pulp mindset | `living-world.md` C4 genre mentality | People are superstitious, mercenary and proud. Nobody trusts sorcerers. Courage and cunning earn respect; titles do not. |

---

## NPC Emphasis

- **Employers lie.** The noble who hires the hero plans to kill them at the handover; the scholar wants the hero as a sacrifice. Assume a double-cross and make it clever.
- **Sorcerers are alien, not merely evil.** They are old, patient, and want things humans cannot fully understand: a door opened, a god woken, a body replaced. Voice them with cold courtesy and contempt.
- **Women and men of the tale have their own agendas (C2c).** The dancer is a spy, the queen is a pirate, the guardsman wants out. Allure is a tool and a danger, both ways, for every gender.
- **Comrades are flawed and loyal in their own way.** A friend who drinks too much and dies well. A partner who steals half the loot and comes back for the hero anyway.
- **Commoners give colour.** Innkeepers, beggars, slavers, river pilots: quick, vivid sketches, each with one want.

---

## Optional Presets

```
sns_flavour: barbarian      # or: rogue | doomed | weird
```

- **`barbarian`** — a warrior from the hinterland in the decadent south: strength, instinct, contempt for soft civilisation. The classic register.
- **`rogue`** — thieves and swindlers in a vast rotten city: heists, guild politics, getting out alive and paid.
- **`doomed`** — the hero carries a cursed blade or a sorcerous taint. Every victory costs something; the corruption is an arc.
- **`weird`** — leans into cosmic strangeness: dead stars, sunken cities, things older than gods. More horror, less heist.

**Content ceiling.** At `standard`: blood and steel on screen, severed limbs glimpsed, cruel sorcerers, a slight tasteful allure (bare shoulders, oiled skin in the arena, a silk gown with a high slit). At **`mature-18`** this lens delivers **savage, sensual, brutal pulp**: graphic sword-work (opened bellies, split skulls, a head taken in one blow), human sacrifice on the altar in full horror, body-warping sorcery, slave pits and the cruelty of decadent courts, torture and its aftermath, raw profanity, and frank sensuality — seduction, desire, nudity implied, the lead-up and the morning after — written right up to the fade (`integrity.md §7`). Sexual violence is never on the page; no minors in any sexual or romantic frame; poisons kill in the fiction, never with a usable recipe.

---

## Tropes to Embrace and to Avoid

**Embrace:** the idol's jewel eye, the tavern brawl, the treacherous employer, the serpent temple, the sorcerer's tower at the edge of the desert, a lover who might be a spy, gold spent in one glorious night, the hero's own code (no one else's), the last-second escape as the ruins collapse.

**Avoid:** chosen ones and prophecies, saving the world, a hero who masters magic easily, long political councils, good sorcerers as the default, a fixed party of destined companions, and tales that never end.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Deep in the drowned temple, the hero pries the first emerald from the serpent idol. Somewhere below, water that should be still begins to move in slow rings. The merchant's guide, Ashko, has stopped holding his torch high and is edging back toward the stair. Nothing has happened yet; the hero has been told the temple is awake and the guide knows more than he said.

**Hard move (consequence).** The hero took the second emerald. The priest in the pool rises, wearing the face of the merchant who hired them; everyone present gets a sharp `fear` spike, and Ashko, whose `vice` Dependency is a lotus debt to that very merchant, cuts the rope to the stair. The hero is alone, waist-deep, with one torch. The move is committed with a `[Tnnnn]` and shown; the hero chooses: fight the thing with steel, throw the emeralds back, or dive for the flooded tunnel and pray.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | Lush, muscular pulp prose; cinematic for the big fights and escapes. |
| `scene_length` | `brief` or `standard` | Pulp moves fast; scenes end on a blade or a cliff. |
| `content_rating` | `mature-18` | The genre is savage and sensual by tradition; `standard` keeps it bloody but restrained. Sexual content always fades per `integrity.md §7`. |
| `## Death profile` `mortality_mode` | `HIGH_LETHALITY` | Steel kills; the dread is real. `STANDARD_RISK` for a gentler table. |
| `tracks` | `{ coin: 3, taint: 0 }` | A purse that empties fast; taint for anyone who touches sorcery. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` `fear` axis, `### Dependencies` (`vice`), `KNOWLEDGE.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` `tag` / `stage`.
- `state-files/checkpoint-and-character.md` — `## Death profile` `mortality_mode`.
- `systems-trade-party.md` — SHOP, HAG, REP, PARTY rules. `systems-quests-loot.md` — LOOT-01..07, TAG-04.
- `living-world.md` — C2c personality gating, C2d addiction arc, C4 genre mentality.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`fantasy.md`](./fantasy.md) (magic as cost; sword & sorcery makes it alien and villainous), [`horror.md`](./horror.md) (the weird preset), [`pirate.md`](./pirate.md), [`western.md`](./western.md) (the lone outsider).
