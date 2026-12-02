# Shopkeeper Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: shopkeeper` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The shopkeeper lens covers **"Shopkeeper / Innkeeper"** campaigns: the hero runs the item shop, inn or tavern that adventurers rely on. It is merchant life in reverse. The hero does not go into the dungeon; the dungeon comes to the counter, in the form of loot to appraise, debts to collect, rumours to sell and parties who leave at dawn and do not come back. The lens leans on the **holding** (`HOUSING.md`: premises, staff, stash, upgrades, rent and debt), **suppliers and prices** (`systems-trade-party.md` SHOP/HAG), **reputation with the town's factions** (REP-01), and **the regulars' lives as story fronts**. No new mechanics: the shop is a holding, the stock is the stash, a tab is a Dependency, and an adventuring party's expedition is a front.

---

## Pacing

Shopkeeper runs on **open → trade → tab → news**, a day-by-day loop with a long debt-clock under it:

1. **Open** — the doors open. Who walks in today: a regular, a stranger, a rival's spy, the tax collector, a nervous rookie buying their first sword. The Director gives each day one face worth remembering.
2. **Trade** — buying and selling with people who matter: haggling with a supplier, refusing a fence, appraising a cursed relic, deciding whether to give the rookie credit.
3. **The tab** — every favour, credit line and unpaid bill piles up. Rent is due whether customers come or not; staff want wages; the guild wants its cut.
4. **The news** — adventurers come back (or don't) with stories, loot and wounds. The shop hears about the world first, and the hero must choose what to do with what they hear.

Distribute weight: most days are small and textured (a broken barrel, a love note left on a table, a drunk who sings); every few days something comes through the door that changes the street: a monster sighting, a debt called in, a party's sole survivor asking for a room.

**Adventurers who don't come back** are the genre's heart. A regular who owes money and leaves on a deadly quest is a real clock; if they die, the tab dies with them, their gear may be sold to the hero by the scavengers who found it, and their room stays paid-for and empty.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The premises | `systems-pastimes.md` HOME-01..05 and `HOUSING.md` `## holding` (`tenure`, `owed`, `warned`) | The shop or inn is a holding (a rented room-front, a house, or a manor-sized inn). HOME-03 runs daily: income pays bills first, debts become `owed`, three days owing on a rented shop is eviction. This is the genre's main pressure; never wave it away. |
| Staff | `HOUSING.md` `## staff` and HOME-04 wages (menial 1, skilled 3, expert 6) | The barmaid, the cook, the bouncer are staff rows with wages and `RELATIONSHIPS.md` edges. HOME-05: staff management uses `lead`. |
| Stock and storeroom | `HOUSING.md` `## stash`; HOME-04 `storage` and `income` upgrades | The shelves are the stash; a bigger storeroom is the `storage` upgrade; a better reputation district or a sign over the door can be the `income` upgrade (+1/day, cap 3). |
| Buying stock | `systems-trade-party.md` SHOP-01..04 (`TRADE.md` `## Merchants`, `## Wares`), HAG-01..03 | Wholesalers, smiths and alchemists the hero buys from are merchant rows. Their wares, refill rate (SHOP-03) and the hero's haggling with them use the rules exactly. |
| Fair prices | SHOP-01 / SHOP-02 base (the `price` helper) | The base price is what the town thinks an item is worth. When the hero sells, the Director uses it as the reference: gouge above it or undercut below it, and the town reacts through reputation, not a new price rule. |
| Customers haggling | `systems-quests-loot.md` LITE-03 (the 2d6 check) and TAG-04 INVOKE (`trade`, `persuade`, `read_people`) | A customer who argues price is an ordinary check with the hero's `trade` rank; reading a liar uses `read_people`. CLASS-03 `trust` titles (haggling, trading) apply. |
| Town standing | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The adventurers' guild, the watch, the thieves and the temple are factions. Fair dealing is "pleased"; selling the guild's stolen loot is "betrayed". REP-03 works in reverse: a hated shop gets no guild custom. |
| Tabs and debts | `### Dependencies` in `state-files/world-and-belief.md` (`material`, `obligation`, `informational` types) | Credit to a regular is a `material` Dependency; a debt the hero owes a loan shark is the reverse edge. Rumours sold to a spy are `informational`. Calling in a debt is a real event. |
| Regulars' lives | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `tag`, `stage`) | Each important party's expedition is a front with tag `—`; the drunk's decline is an `addiction` front (`living-world.md` C2d); the barmaid and the knight courting in the corner is a `love` front. They advance off-screen; the shop sees the ripples. |
| Rival shop | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) | The new emporium across the street is a front that ticks: price wars, poached staff, a fire in the night at `vendetta`. |
| Market and festival days | `systems-world.md` CAL-01..03 (`market`, `festival`) | Market days bring crowds and competitors; festivals bring rowdy trade. Mention what is coming per CAL-03. |
| Appraising loot | `systems-quests-loot.md` LOOT-01 (rarity, stats) and LOOT-05 (unidentified) | Adventurers bring unidentified items. Identifying one reveals its rarity and stats; buying a cursed blade cheap is a gamble with consequences. |
| The bounty board | `systems-quests-loot.md` QUEST-01..06 | The inn's notice board is where quests are posted. The hero may still take one (a rare trip out), but more often hears who did. |

---

## NPC Emphasis

- **Regulars are the cast.** The veteran who always sits by the fire, the rookie party, the widow who sells eggs, the off-duty guard. Each has a want, a habit and a tab. Per C0, they make moves without the hero: a regular proposes marriage, quits adventuring, or picks a fight.
- **Adventurers are customers first, heroes second.** They lie about their gold, brag about kills, hide wounds, and sometimes beg. Some are kind; some are dangerous drunks with swords. Voice them through what they buy.
- **Suppliers have leverage.** The only smith in town can triple her prices; the alchemist won't sell to a shop that serves vampires. Supply is politics.
- **The law and the underworld both visit.** The watch wants a bribe or a witness; the thieves' guild wants a back room. Saying yes or no to either changes the shop.
- **Grief is part of the trade.** When a party does not come back, the regulars go quiet; someone pays for a round for the dead; someone asks if the hero will keep their gear. Let it land (C1, emotion not reflexive criticism).
- **Staff are not furniture (C2c).** An independent cook quits over an insult; a reliant barmaid will cover for the hero with the watch and then expect protection.

---

## Optional Presets

```
shop_kind: tavern         # or: item-shop | inn | apothecary | smithy | black-market
shop_tone: cozy           # or: frontier | grim
```

- **`tavern`** — drink, food, rumours, brawls; regulars and romance at the bar. **`item-shop`** — consumables, gear and appraisal; adventurers' supply line. **`inn`** — rooms, long-staying guests, secrets in locked trunks. **`apothecary`** — medicine and poisons the law watches. **`smithy`** — the hero makes (and the craft upgrade matters). **`black-market`** — fences, stolen relics, the watch always circling.
- **`cozy`** — the town is safe, the shop is home; pair with [`cozy.md`](./cozy.md). **`frontier`** — the dungeon is close, monsters raid, adventurers die often. **`grim`** — debt, a war, a crime family that owns the street.

**Ceiling by rating.** `all-ages`: a regular who doesn't return, a rival who cheats, a debt that could close the shop. `standard`: tavern brawls with blood, a knifing in the alley, a party's broken survivor, charged flirting at the bar and a kiss after closing. **`mature-18` goes to the limit:** a body found in an upstairs room and the mess left behind, adventurers coming back maimed and rotting with infection, protection rackets that break the hero's fingers, a crime family's executions in the cellar, addicts wasting away at the bar, cursed loot that eats its owner, raw tavern language, and frank adult desire between adult characters (a lover who rents the same room each month, the morning after over cold ale; the scene fades per `integrity.md §7`). Sexual violence never appears on screen; slavery and trafficking can exist as plot with weight.

---

## Tropes to Embrace and to Avoid

**Embrace:** the empty chair kept for a dead regular, the rookie who becomes a legend, the shop as neutral ground, the tab that is never collected, a cursed item sold too cheap, the rival who turns ally, the rent day dread, "no swords at the bar".

**Avoid:** money that never runs out, customers who exist only to buy, rent waived by narration, a hero who goes adventuring every session (the lens is about the counter), and adventurer deaths with no aftermath at the shop.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Brannoc's party leaves before dawn for the Sunken Crypt, his tab still at forty coins. He leaves his lucky dice on the bar "to collect when I'm back". Two nights later the scavenger Wenna comes in, orders nothing, and asks, too casually, whether the shop buys dented shields with a boar painted on them. Nothing has happened yet; the hero has been told.

**Hard move (consequence).** The hero said nothing and bought the shield. The expedition front `front:brannoc-crypt` matures: the party is dead, Brannoc's `material` Dependency is gone with him, and his sister arrives from the capital, sees his shield behind the counter, and accuses the hero of dealing in grave-loot. The adventurers' guild standing drops to "angered", and rent is due tomorrow. The move is committed with a `[Tnnnn]` and shown; the hero chooses what to say to her.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `literary` | The shop is a stage; faces, small objects and the sound of the room carry it. |
| `scene_length` | `standard` | Room for two or three customers per scene without dragging the day. |
| `content_rating` | `standard` | Brawls and grief are real; raise to `mature-18` for a grim street, rackets and adult romance (sexual content fades per `integrity.md §7`). |
| `tracks` | `{ stress: 5, custom: 5 }` | Stress for the debt-clock; custom mirrors how busy and trusted the shop is. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-pastimes.md` — HOME-01..05 premises, staff, stash, rent and debt.
- `systems-trade-party.md` — SHOP-01..04 suppliers and prices, HAG-01..03 haggling, REP-01..03 town standing.
- `systems-quests-loot.md` — LITE-03 checks, TAG-04 INVOKE, LOOT-01/05 appraisal, QUEST-01..06 the board, CLASS-03 titles.
- `systems-world.md` — CAL-01..03 market and festival days.
- `state-files/world-and-belief.md` — `### Dependencies`, `RELATIONSHIPS.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` `tag` and `stage`.
- `living-world.md` — C0 forward motion, C1 emotion, C2c personality gating, C2d addiction arc. `integrity.md` — §7.
- Related lenses: [`cozy.md`](./cozy.md), [`slice-of-life.md`](./slice-of-life.md), [`divine-kitchen.md`](./divine-kitchen.md) (the counter where gods eat), [`mafia.md`](./mafia.md) (rackets), [`fantasy.md`](./fantasy.md).
