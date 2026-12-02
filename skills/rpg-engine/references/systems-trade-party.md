# Lite systems II — reputation, merchants, haggling, party

> BookRPG Lite; shared rules LITE-00..05 in [`systems-quests-loot.md`](./systems-quests-loot.md).

## Reputation (REP-01..05)

| id | rule |
|---|---|
| REP-01 | Standing per faction −100..100 (no row = 0, neutral). You name a reaction; the meter moves by it: pleased +5, grateful +10, honored +20, indebted +30, annoyed −5, angered −10, outraged −20, betrayed −30. |
| REP-02 | At most **30 points of movement per faction per calendar day** (`moved` counts it; a new `day` resets it). Excess is lost ("capped"). |
| REP-03 | Shops / quests gated at `min_tier` (default unfriendly) refuse a hero below it. |
| REP-04 | A breakthrough or a test placement (`power.md`) is news: the watching faction moves (honored at core / a new realm) and it draws a named rival or watcher — notice, never a wall. A `karma` track (−5..+5) exists only if the campaign's power profile names it. **Regional fame** (by hand, `FAME.md` rows `deed · tier · sign · place · date`): every finished deed (quest, boss, breakthrough, placement, famous kill) is +, a crime / failed test / public shame −. Weight minor 4 · major 12 · epic 30 · legendary 60 where it happened, ×½ per place-tree step away (×⅔ if the hero holds a title), arriving one news-day per step (era speed), −5 % per month, never below 60 % (legendary) / 40 % (epic). Sum fame and infamy per place (cap 100): 5 whispered · 15 known · 35 famous · 70 legendary. **Recognition**: an NPC there knows the hero 1 in 4 (whispered), half (known), most (famous), always (legendary) — first words, ±10 % prices at famous, a crowd, an audience. A recognising NPC moves a social check 1 (fame easier, infamy harder; infamy eases intimidation), inside the situational ±3. Famous+ where the hero stands: once a week roll d6, 1–2 (legendary 1–3) = a challenger seeks them out. |
| REP-05 | **Dress (by hand).** Before a social scene, read the hero's worn gear vs the place: a court / palace / corp HQ / club / guild hall / temple expects fitting dress (noble or formal; a suit is court dress in cyberpunk), clean and unarmed; slums / black markets expect plain or street wear, a battlefield armour. Score −2..+2: +1 style fits (−1 if frowned on: rags at court, finery in the slums), −1/−2 below the finish expected (+1 above it at court; above it in the slums = stands out: mugging risk, +6 % prices), −1 dirty / torn / bloodied where it must be clean, −1 a weapon at hand where arms are frowned on. Presence checks move by the score inside the situational ±3 (intimidation never worse; armed / bloodied eases it), prices by −2 % per point. Score ≤ −1 at a gated place: guards / bouncers refuse — always offer ways in (bribe, disguise, escort, another door). Fussy NPC types (ESTJ, ESFJ, ISTJ, ISFJ, ENTJ, ESFP) react a step stronger; INTP, INFP, ISTP, ENTP, INFJ a step milder. A disguise passes at a glance; a close look = a deception roll (presence / finesse), exposed = −2 and alarm. Days on the road, a dungeon or a fight leave the hero grimy until a bath or a night at an inn / home. |

| tier | from | haggle mod | price |
|---|---|---|---|
| hated | −100 | −2 | +25 % at −100 |
| hostile | −59 | −2 | |
| unfriendly | −29 | −1 | |
| neutral | −9 | 0 | base |
| friendly | 10 | +1 | |
| honored | 30 | +1 | |
| revered | 60 | +2 | −25 % at +100 |

## Merchants + prices (SHOP-01..04)

File `TRADE.md` (headers verbatim; `day` = absolute day; `grade` = 0 common, 1 fine, 2 masterwork):

    # Trade — kept by the app (code-owned standing, merchants, wares; the .md copy for export / import; do not edit)

    ## Standing
    | key | name | value | day | moved |
    |---|---|---|---|---|

    ## Merchants
    | id | ord | name | place | faction | rank | min_tier | day |
    |---|---|---|---|---|---|---|---|

    ## Wares
    | merchant | ord | name | class | grade | base | qty | max_qty |
    |---|---|---|---|---|---|---|---|

| id | rule |
|---|---|
| SHOP-01 | `base` = era unit (cheapest meal) × class × grade × settlement size % (+50, ÷100, ≥1). Asking price = base × standing (+25 %..−25 %), never below the floor = base × (60 + 5 × merchant rank) %. Use the `price` helper. |
| SHOP-02 | Class units: food 1, drink 1, supplies 3, clothing 6, tool 8, medicine 10, curio 20, weapon 25, armor 40, luxury 60, mount 150, rare 300. Grade ×: common 1, fine 3, masterwork 10. |
| SHOP-03 | Merchant rank 0–5 (default 2), ≤ 20 wares. Stock refills 1 per calendar day up to `max_qty`. |
| SHOP-04 | Buying: qty ≤ stock, coins ≤ carried; coins out, item in, `qty` down, in one commit. |

| era | coin | unit | sizes % |
|---|---|---|---|
| tribal | shells | 1 | camp 80, village 100 |
| ancient / medieval / wuxia / renaissance / industrial | obols / pennies / taels / ducats / shillings | 1 | village 80, town 100, city 130 |
| modern | dollars | 10 | town 90, city 110, metropolis 140 |
| scifi | credits | 5 | outpost 90, colony 100, station 120, hive city 140 |

## Haggling (HAG-01..03)

| id | rule |
|---|---|
| HAG-01 | One round = opposed 2d6: hero (trade tag rank, else persuade) + mods vs merchant rank. Mods: standing tier (table), merchant ally +1 / foe −1, last of the stock −1, evening +1, night −1 (±3 total). |
| HAG-02 | Cut off the **current** price: exceptional 15 %, full 10 %, partial 5 %, complication / failure 0 (min 1 coin, never below the floor). Use the `haggle` helper. |
| HAG-03 | Max 3 rounds per ware per day. Failure = no more haggling today + that merchant's trust toward the hero −0.1 (a `RELATIONSHIPS.md` row). Voice the counter-offer at exactly the new number. |

## Party companions (PARTY-01..05)

File `PARTY.md` (header verbatim; `skills` / `gear` = JSON lists):

```
# Party — kept by the app (code-owned companions; skills / gear = JSON lists; the .md copy for export / import; do not edit)

| npc | name | status | loyalty | skills | gear | quest | joined_turn | warned_turn | moved_turn | moved |
|---|---|---|---|---|---|---|---|---|---|---|
```

| id | rule |
|---|---|
| PARTY-01 | Max 3 companions; each is an NPC with a card and acts as its own NPC (crew mode: its own sub-agent). `status` = joined \| away. |
| PARTY-02 | Loyalty 0..100, starts 50. Bands: breaking 0, wavering 20, steady 40, loyal 60, devoted 80. Summed change per companion per turn ≤ ±10. |
| PARTY-03 | Below 20: warn first (`warned_turn`); they may leave only on a LATER turn, and the story decides. |
| PARTY-04 | Loyalty ≥ 30 keeps watch at rest. |
| PARTY-05 | A personal `quest` (text) per companion; serving it is the main loyalty lever. |
