# Crafter Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: crafter` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The crafter lens covers campaigns where the hero is a **maker, not a fighter**: a blacksmith, an alchemist, a tailor, a woodwright, an artificer. Heroes come to the hero's door; the blade they carry into legend was hammered here. The story is the work: hunting for the right ore, the failed batch, the commission that cannot be refused, the rival guild, the masterpiece that takes a year, and the day the hero learns what their weapons did. The lens leans on **loot grades and upgrades** (`LOOT.md`, LOOT-01..07), **craft tags** (`craft_smith`, `craft_alchemy`, `craft_tailor`, `craft_wood`, `engineer`; TAG-01..04), **the workshop as a holding** (HOME-01..05, the `craft` upgrade), **ware grades and prices** (SHOP-01..04), and **commissions as quests** (QUEST-01..06). No new mechanics: a made item is loot clamped like any drop, a workshop is a holding, a commission is a quest row.

**How it differs from its siblings.** *Shopkeeper* ([`shopkeeper.md`](./shopkeeper.md)): the hero runs the counter and trades in other people's goods. *Crafter*: the hero makes the goods, and the drama is in the making. *Divine Kitchen* ([`divine-kitchen.md`](./divine-kitchen.md)) is the cooking cousin.

---

## Pacing

Crafter runs on **commission → gather → make → reveal**, with a masterwork arc above it:

1. **Commission** — someone wants something: a knight's sword, a bride's dress, an antidote by dawn, a lock nobody can pick. Who asks, and why, is the hook. A strange request hides a plot.
2. **Gather** — materials are scarce and political. Star-iron is in a mine the duke has closed; the moon-lily blooms once a year on a cliff; the right silk comes from a rival's supplier. Gathering is the adventure the crafter does take.
3. **Make** — the work itself, told with the senses: the colour of the heat, the smell when a brew turns, the sound a good blade makes. One roll decides how the batch came out; the Director narrates the result honestly, flaws and all.
4. **Reveal** — the item goes into the world and does something. The sword wins a duel or kills an innocent. The draught saves a prince or is used as a poison by his brother. The maker's name travels with the work.

Above it runs **the masterwork arc**: one item the hero has wanted to make all their life, needing a legendary material, a lost technique and a reason. It is the campaign's spine.

Rhythm: show one making scene in full per session; the rest are brisk. Never let a recipe become a shopping list: every component is a story.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Making a thing | `systems-quests-loot.md` LITE-03 (2d6 + rank + mods vs T), TAG-04 INVOKE | A craft attempt is one check with the matching tag (`craft_smith`, `craft_alchemy`, `craft_tailor`, `craft_wood`, `engineer`). The engine has no degree-to-rarity rule: the GM proposes the result in prose, using the degree, the material and the tools (failure = ruined materials, partial = flawed, full = sound, exceptional = beyond the plan), then clamps it per LOOT-01. |
| Grade of the work | LOOT-01 (`loot` helper, rarity caps), the rarity table (`stat max`, `stat total`, `durability`, `upgrade max`) | A made item is proposed like a drop (name, lore, rarity, ≤ 3 stats) and clamped. Rarity is bounded by the best material: common iron does not make an epic blade, however good the roll. |
| Upgrades | LOOT-03 (`+N`, top stat, tier max; not while broken) | Reforging, re-tempering and enchanting are `+N` upgrades on a committed turn, each with its own check and material cost. The rarity's `upgrade max` is a hard ceiling: say it out loud when a client asks for more. |
| Repair | LOOT-02 (`durability` `cur/max`, broken at 0) | Broken gear comes to the forge. Repair restores `max`; the bill and the wait are the crafter's daily bread. Adventurers who ignore wear are regulars. |
| Signature sets | LOOT-04 (2+ worn pieces of one `set`) | A crafter's line of armour or a matched set of tools is a `set`. Pieces sold to different people make a story when they meet. |
| Appraisal | LOOT-05 (unidentified, no bonuses) | Ancient pieces come in unidentified; a crafter with lore can identify them. Recognising a rival's hidden flaw is an `investigate` or `lore` scene. |
| Selling the work | `systems-trade-party.md` SHOP-01..04 (`grade` 0 common, 1 fine, 2 masterwork; class units), HAG-01..03 | When the hero sells, the base price follows class × grade (masterwork ×10). The common / fine / masterwork shop grade is how the market sees the item's quality. Haggling with buyers uses the hero's `trade` rank. |
| The workshop | `systems-pastimes.md` HOME-01..05; `HOUSING.md` `## upgrade` (`craft` +1 craft checks, cap 2), `## staff`, `## stash` | The forge or lab is a holding. The `craft` upgrade is a better anvil or a proper still; apprentices are staff with wages; materials live in the stash. Rent comes due during long projects. |
| Materials from land | HOME-02 land yield (woodlot, quarry, mine) | A hero who owns a woodlot or a mine has a steady supply; buying one is a late-campaign goal. |
| Commissions | QUEST-01..06 (`giver`, `deadline`, `reward`, `plot`) | Every serious order is a quest row with a deadline and a reward clamped by QUEST-03. `plot` holds what the client really wants the item for. Missing a royal deadline is `expired`, said aloud. |
| Mastery and fame | CLASS-01..03 (class ranks by practice, titles by deeds), TAG-03 (efficiency at rank 2+) | The class rank counts practice in the craft. A title ("Maker of the Sunless Blade") is earned when a work becomes known; `trust` perks help haggling, `renown` helps commissions. TAG-03 efficiency cuts time and material as rank rises. |
| Guilds and rivals | `systems-trade-party.md` REP-01..03, `FACTIONS.md`; `GM_SECRET.md ## Story fronts` `tag: rivalry` | The smiths' guild, the alchemists' college and the crown armoury are factions; REP-03 gates who will supply the hero. A rival workshop is a `rivalry` front that escalates to sabotage. |

---

## NPC Emphasis

- **Clients are the cast.** The young knight who cannot afford the blade, the noble who wants poison dressed as perfume, the mother who needs a prosthetic hand for her son. Each brings a want and a secret (C0: they act after they leave).
- **The master and the apprentice.** The hero learned from someone and teaches someone. An old master who hoarded a technique; an apprentice who is better than the hero and knows it (C2c: independent apprentices strike out alone).
- **Suppliers hold power.** The only miner who reaches the deep vein, the herbalist who wants a favour, the smuggler with dragon scale. Supply runs through people.
- **Fighters respect makers late.** Adventurers treat the crafter as a vendor until their life depends on the work. Let that respect be earned on screen.
- **Rivals have styles.** A rival smith who folds steel a hundred times; an alchemist who cuts corners and outsells the hero. Voice their work through its look and feel.

---

## Optional Presets

```
craft_trade: smith        # or: alchemist | tailor | woodwright | artificer
craft_stakes: guild       # or: frontier | war
```

- **`smith`** — weapons and armour; the hero's blades go to war. **`alchemist`** — draughts, pills, salves and dangerous reagents. **`tailor`** — clothing, enchanted cloaks, court fashion and its politics. **`woodwright`** — bows, staves, ships and instruments. **`artificer`** — gears, locks, clockwork limbs, the line between craft and magic.
- **`guild`** — city life: dues, rules, competitions, a masterwork exam. **`frontier`** — no supply chain; every material is fought for. **`war`** — the crown commands the forge; quotas, conscription and the weight of making killing tools.

**Hard line, all ratings.** Alchemy, poisons, explosives and weapons are fiction only. Use invented ingredients and processes (moonmoss, ember-salt, dusk-glass); never real chemicals, quantities or steps that would work outside the story. A poison may kill on the page; its recipe never appears.

**Ceiling by rating.** `all-ages`: a ruined masterpiece, a rival's trick, a client's sword lost in battle. `standard`: forge burns and blood, a commissioned blade used to murder, a guild war with real casualties, charged romance between adult artisans and a kiss among the cooling metal. **`mature-18` goes to the limit:** maiming forge accidents shown in full (a hand caught under a drop hammer, alchemical burns that take a face), blood-quenched cursed steel and what it costs the donor, slave mines feeding the hero's supply, the hero's weapons used in a massacre and the hero walking the field after, an alchemist rival who tests on prisoners, and frank adult desire (a patron who wants more than a sword, the morning after in the loft; the scene fades per `integrity.md §7`).

---

## Tropes to Embrace and to Avoid

**Embrace:** a hammer swing per heartbeat, the legendary material that must be earned, a hidden flaw that matters three sessions later, the apprentice's first good piece, a commission that is a trap, the maker's mark recognised far away, refusing to make a weapon for the wrong hand.

**Avoid:** crafting as a shopping list, every batch a success, rarity that ignores materials, upgrades past LOOT-03's cap, a crafter who secretly fights better than the knights, and real-world chemistry passed off as alchemy.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Captain Varre pays double for a sword "that will not break against star-iron" and asks that it carry no maker's mark. That week a second stranger asks the iron merchant who in town has bought star-iron lately. Nothing has happened yet; the hero has been told.

**Hard move (consequence).** The hero made the blade, an epic piece at +2, and kept quiet. The commission's `plot` surfaces: the front `front:varre-coup` matures, and the sword kills the duke's champion at the tourney, star-iron shield and all. The smiths' guild knows the hero's folding pattern at a glance; the guild standing drops to "outraged", and the duke's men are at the forge door before nightfall. The move is committed with a `[Tnnnn]` and shown; the hero chooses: run, deny, or name the client.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Heat, smell and texture carry the making scenes. |
| `scene_length` | `standard` | One full making scene plus the people around it. |
| `content_rating` | `standard` | Burns, blood and the work's consequences; raise to `mature-18` for war forges, cursed steel and grim supply chains (sexual content fades per `integrity.md §7`). |
| `tracks` | `{ health: 5, fatigue: 5 }` | Long nights at the forge wear the body. |
| `mortality_mode` | `RARE_AND_TELEGRAPHED` | The danger is mostly in what the hero makes, not in fights. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-quests-loot.md` — LOOT-01..07 grades, upgrades, repair, sets, appraisal; QUEST-01..06 commissions; CLASS-01..03; TAG-01..04; LITE-03.
- `systems-trade-party.md` — SHOP-01..04 ware grades and prices, HAG-01..03, REP-01..03.
- `systems-pastimes.md` — HOME-01..05 the workshop, `craft` upgrade, land yield.
- `state-files/engine-ledgers.md` — `## Story fronts`. `state-files/world-and-belief.md` — `FACTIONS.md`.
- `living-world.md` — C0 forward motion, C2c personality gating. `integrity.md` — §7.
- Related lenses: [`shopkeeper.md`](./shopkeeper.md), [`divine-kitchen.md`](./divine-kitchen.md), [`litrpg.md`](./litrpg.md) (the gear treadmill), [`steampunk.md`](./steampunk.md), [`military.md`](./military.md).
