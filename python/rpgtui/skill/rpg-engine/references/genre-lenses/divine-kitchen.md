# Divine Kitchen Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: divine-kitchen` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The divine-kitchen lens covers **"Cooking for Gods"** campaigns: the hero is a cook whose table is where power is settled. Gods, monsters and legendary heroes come to eat, and a dish can win a war god's favour, calm a dragon, seal a treaty between realms or start a feud between pantheons. The hero's weapon is the knife and the stove; the fights are food battles, and the dungeons are where the ingredients live. The lens leans on the **cooking roll and dish quality** (`systems-pastimes.md` FISH-03/04), **reputation per patron** (`systems-trade-party.md` REP-01), **ingredient runs** through travel, dungeons and markets, and the **kitchen itself as a holding** (`HOUSING.md`). No new mechanics: a dish is a `COOKFISH.md ## Food` row, a patron's mood is a standing, a signature recipe is a skill-tree technique.

It is a sibling of [`mythic.md`](./mythic.md): gods are characters with domains, pride and appetites, and the **Mythic Respect Rules apply in full** whenever real-world gods or faiths appear (no sexualised deities, mock the god's choices never the faith, sacred foods and dietary laws are treated with care, never as a joke).

---

## Pacing

Divine kitchen runs on **order → hunt → cook → verdict**:

1. **The order** — a patron arrives with a demand and a mood: the storm god wants "a meal that tastes of the first rain"; the ogre chief wants meat that screams; the exiled hero wants his dead mother's soup. The order is a riddle about the patron, not a recipe.
2. **The hunt** — the right ingredient is somewhere dangerous: a fruit in the underworld orchard, a fish that only bites at the edge of the sky realm, a spice traded by a fox spirit who wants a secret in return. Every ingredient has a place, a price and a guardian.
3. **The cook** — one decisive roll with real stakes, framed like a duel: heat, timing, a rival's sabotage, a kitchen boy who dropped the salt. The Director shows the craft in sensory detail (crackle, steam, the knife's rhythm) before the dice.
4. **The verdict** — the patron eats. A god pleased is a door opened; a god insulted is a curse, a lost contract or a rival kitchen favoured. Then a new order walks in, often from the patron's enemy.

Run quiet service days (prep, regulars, the market) between big banquets. A great feast is a set piece: courses as acts, each course a beat, the guests' politics playing out across the table.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The dish | `systems-pastimes.md` FISH-03 (cook roll `2d6 + cook rank + kitchen + ingredient quality vs 9`) and `COOKFISH.md` `## Food` (`quality`, `label`) | Every important dish is a real FISH-03 roll; its margin names the result (ruined → exquisite). A legendary ingredient raises quality through the ingredient term only, never by narration. The `label` carries the dish's name and story ("Thunderbird broth, first-rain style"). |
| Food battles | `systems-pastimes.md` FISH-04 contest (each entrant `2d6 + rank + dish quality`, ties go to the hero, prize ≤ 50 units) | A cook-off is a FISH-04 contest. The judge's taste is narrated from their domain; the numbers decide. Rival cooks of rank r use the listed rival bonuses. |
| Well fed | FISH-04 well-fed buff (`COOKFISH.md` `## Buff`) | Feeding a companion or patron before a trial grants the buff exactly as written; a fine meal before a battle is a real edge, never stacked past +1. |
| Patron favour | `systems-trade-party.md` REP-01 / REP-02 and `FACTIONS.md` | Each god, monster clan or hero guild is a faction. An exquisite dish to taste is "honored"; a taboo ingredient served is "outraged". REP-02 caps daily swing, so a god's delight or grudge builds over several meals. REP-03 gates the best patrons behind a tier. |
| Offerings as bonds | `### Dependencies` in `state-files/world-and-belief.md` (`worship/reverence`, `obligation`, `material` types) | A god who eats only at the hero's table forms a `worship/reverence` or `obligation` Dependency on the kitchen; a supplier who extends credit is `material`. Cutting a patron off is a real event with fallout. |
| Ingredient runs | `systems-world.md` TRAVEL-01..06 (routes, danger) and DUN-01..04 (dungeon rooms, items) | Realm roads are declared routes with `danger`; the underworld orchard is a dungeon whose `final` room guards the fruit. Ingredients come home as loot (`systems-quests-loot.md` LOOT-01). |
| Market and stores | `systems-trade-party.md` SHOP-01..04 (class `food`, `rare`), HAG-01..03 | Spices, divine salt and dragon pepper are wares with a class and grade; haggling with the fox spirit uses HAG-01 and HAG-03's three-round limit. |
| The kitchen | `systems-pastimes.md` HOME-01..05 (`HOUSING.md` `## holding`, `## staff`, `## stash`, `## upgrade`) | The restaurant is a holding: staff are wage rows (HOME-04), the larder is the stash, the `craft` upgrade is a better stove. HOME-02 land (orchard, fishery, vineyard) grows the house's own produce. HOME-03 debts apply to a rented kitchen. |
| Signature recipes | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-01 (`cook`, `forage`, `fish`, `craft_alchemy`) and TAG-04 INVOKE | A signature dish is a technique bound to `cook` + rank; it unlocks one named move ("Nine-Flame Searing") when the rank is met. Bought on a committed turn, never granted by a god's praise. |
| Fame | `systems-quests-loot.md` CLASS-03 titles (`renown` perk) | "The Cook Who Fed the Sun" is a title earned by a deed at the table, with its +1 among those who know it. |
| Feast days | `systems-world.md` CAL-01..03 (`festival`, `holy`, `market`) | Holy days bring patrons with ritual demands; market days bring rare stock; the Director mentions what is coming per CAL-03. |
| Kitchen feuds | `GM_SECRET.md ## Story fronts` `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | A rival restaurant favoured by a rival god is a front that ticks whether the hero cooks or not. |
| Monster lore | `systems-world.md` CODEX-01..03 | What a beast tastes like and how to bleed it are codex sections, shown only once the hero has learned them. |

---

## NPC Emphasis

- **Patrons are picky because of who they are (C2c, C4).** A sea god finds land food dull; a war god hates "soft" food and respects a cook who refuses to apologise; a lich cannot taste and wants a meal it can *remember*. Write the order from the patron's wound, domain or pride, and let the hero win by understanding them.
- **Gods are independent.** A god never fixes the hero's supply problem for free and pursues their own feuds off-screen (as in `mythic.md`). A god who loved last week's stew may be cursing the hero's rival this week for reasons the hero learns later.
- **Rival cooks have a philosophy.** The rival is not just "better": they believe food should humble, or should be pure, or should be cheap enough for the poor. A food battle is an argument the hero answers with a plate.
- **The staff are a household.** The dishwasher who is a fallen goddess, the knife-boy with a debt, the old sous-chef who cooked for the last emperor. Staff have `RELATIONSHIPS.md` edges and wants; a mistreated cook sabotages, a loyal one bleeds for the kitchen.
- **Suppliers are dangerous people.** The underworld fruit-seller, the poacher of sky whales, the monk who grows forbidden rice. Each wants something that is not coin.
- **Diners carry politics to the table.** Seat two enemy gods at one banquet and the courses become negotiations; the hero's menu choices are diplomacy.

---

## Optional Presets

```
kitchen_patrons: divine     # or: monster | heroic | mixed
kitchen_stage: restaurant   # or: wandering | court | battle-arena
```

- **`divine`** — gods are the main diners; favour, offerings and pantheon feuds (pair with a `mythic_pantheon` pack).
- **`monster`** — the dining room is full of beasts, demons and dragons; every regular could eat the cook. Ingredient hunts are deadly.
- **`heroic`** — legends and adventurers come to eat before and after quests; the kitchen feeds the war effort.
- **`mixed`** — all of the above at one counter; the house rule ("no fighting at my table") is the setting's one law.
- **`restaurant`** — one fixed kitchen, built up over time (HOME rules carry it). **`wandering`** — a cart or caravan kitchen, new patrons per town. **`court`** — the hero is a court cook and every dish is politics. **`battle-arena`** — tournament cook-offs drive the arc.

**Ceiling by rating.** `all-ages`: picky monsters, scary hunts, a beloved diner who does not come back. `standard`: blood at the butcher's block, hunts that maim, charged flirting across the counter, a kiss in the cold store. **`mature-18` goes to the limit:** graphic butchery of sentient monsters and what the hero must become to do it, gods with forbidden appetites (a deity who demands a living sacrifice served at the table, a cannibal feast the hero is forced to cook), war rations in a starving siege, poisoners at court (a poison may kill; never a usable recipe), addiction to divine food that ruins mortals, strong language in the kitchen, and charged adult desire between adult characters over late-night service and the morning after (the scene fades per `integrity.md §7`). The Mythic Respect Rules never relax: no sexualised deities at any rating.

---

## Tropes to Embrace and to Avoid

**Embrace:** the dish that makes a god cry, a peasant meal beating a palace feast, the ingredient that costs a memory, "no fighting in my restaurant", a food battle judged by a hungry dragon, the regular who is secretly a god in disguise, a recipe inherited from someone dead.

**Avoid:** cooking by narration alone (roll FISH-03), every patron loving every dish, ingredients that cost nothing to get, food as a pure power-up with no taste or story, and jokes at the expense of real sacred foods, fasts or dietary laws.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The goddess of the harvest sends back the hero's bread untouched. A sheaf of wheat is left on the counter, tied with black thread, and the morning's flour delivery is full of weevils. Nothing has happened yet; the hero has been told that she is offended, and the old sous-chef mutters that the bread was baked on her fasting day.

**Hard move (consequence).** The hero served the same menu at the harvest festival. Her standing in `FACTIONS.md` falls to "hostile", the HOME-02 orchard yields nothing this week, and the rival kitchen across the square, now favoured by her, wins the festival FISH-04 contest and the governor's contract. The `rivalry` front `front:harvest-kitchen` reaches `stage: feud`. The move is committed with a `[Tnnnn]` and shown; the hero chooses: atone with an offering dish, seek another patron, or go into the underworld for the one grain she cannot refuse.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Food battles want reaction shots, steam and lettered sizzles; banquets want a sweeping camera. |
| `scene_length` | `standard` | Room for the sensory build-up before the cook roll. |
| `content_rating` | `standard` | Hunts bleed and patrons threaten; raise to `mature-18` for monster butchery, sacrifice feasts and adult kitchen romance (sexual content fades per `integrity.md §7`). |
| `tracks` | `{ health: 5, fame: 3 }` | Health for the hunts; fame mirrors renown and the best patrons' standing. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-pastimes.md` — FISH-03/04 cooking and contests, HOME-01..05 the kitchen holding.
- `systems-trade-party.md` — REP-01..03 patron favour, SHOP-01..04 and HAG-01..03 ingredients.
- `systems-world.md` — TRAVEL and DUN ingredient runs, CAL feast days, CODEX monster lore.
- `systems-quests-loot.md` — TAG-01/TAG-04 signature recipes, LOOT-01 ingredients, CLASS-03 titles.
- `state-files/world-and-belief.md` — `### Dependencies`, `RELATIONSHIPS.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`.
- `living-world.md` — C2c personality gating, C4 genre mentality. `integrity.md` — §7 content rating.
- Related lenses: [`mythic.md`](./mythic.md) (gods as characters, Respect Rules), [`shopkeeper.md`](./shopkeeper.md), [`cozy.md`](./cozy.md), [`slice-of-life.md`](./slice-of-life.md), [`shonen.md`](./shonen.md) (tournament rhythm for cook-offs).
