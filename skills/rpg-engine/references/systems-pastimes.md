# Lite systems IV — housing, mounts + pets, fishing + cooking, arena + races, Ironman + legacy

> BookRPG Lite; shared rules LITE-00..05 in [`systems-quests-loot.md`](./systems-quests-loot.md). Money here is
> in **units** (1 unit = the era's cheapest meal × settlement size %, rounded, ≥ 1; `price` helper with
> `class: food`) or **keeps** (cheapest lodging + cheapest meal = the quest day keep).

## Housing (HOME-01..05)

File `HOUSING.md` = the header line, then one `## <table>` section each, in this order:

    # Housing — holdings, upgrades, staff, stash, animals and limits, kept by the app (code-owned; days / money on the code clock; the .md copy for export / import; do not edit)

    ## holding

    | ord | id | name | place | kind | tenure | land_use | acres | status | day | owed | warned | note |
    |---|---|---|---|---|---|---|---|---|---|---|---|---|

    ## upgrade        → | holding | ord | name | kind |
    ## staff          → | holding | ord | npc | name | role | tier |
    ## stash          → | holding | ord | item | kind | qty |
    ## animal         → | ord | id | name | kind | class | species | personality | kept | active | day | owed | warned |
    ## animal_limit   → | kind | species | place | cap | why |
(each section: blank line, header row, `|---|` row, like `holding`.)

| kind | rent/day | buy | stash | stable | staff | upgrades |
|---|---|---|---|---|---|---|
| room | 3 | — | 10 | 0 | 1 | 0 |
| house | 8 | 1500 | 40 | 2 | 3 | 3 |
| manor | 40 | 9000 | 120 | 6 | 10 | 6 |
| land | — | yield × 150 | 0 | 4 | 4 | 2 |

| id | rule |
|---|---|
| HOME-01 | `tenure` rent \| own. Renting pays 7 days up front; rent then runs per calendar day. Selling back = 70 %. |
| HOME-02 | Land: yield per day = use × acres (≤ 50): farm / pasture / woodlot 1, orchard / fishery 2, vineyard / quarry 3, mine 4. Price = yield × 150. |
| HOME-03 | Daily: income pays bills first, then the hero's coins; the rest is `owed`. Warn first; still owing after 3 days → rented: evicted (stash + animals held until paid); staff leave; a boarded animal is sold. |
| HOME-04 | Wages/day: menial 1, skilled 3, expert 6. Upgrades (owned only): rest 300 (+1 rest step, cap 1), craft 250 (+1 craft checks, cap 2), storage 100 (+20 slots, cap 60), income 400 (+1/day, cap 3). |
| HOME-05 | Housing skills: repair/efficiency = engineer, staff = lead, pets = tame, garden = forage. |

## Mounts + pets (MOUNT-01..03)

| mount | speed % | carry | board/day | value |
|---|---|---|---|---|
| donkey | 110 | 60 | 1 | 60 |
| pony | 140 | 40 | 1 | 100 |
| horse | 200 | 50 | 2 | 250 |
| camel | 150 | 90 | 2 | 300 |
| warhorse | 180 | 80 | 3 | 900 |
| machine | 250 | 30 | 1 | 600 |
| great beast | 220 | 100 | 4 | 1500 |
| flyer | 300 | 40 | 4 | 3000 |

| pet class | +1 on | watch | value |
|---|---|---|---|
| companion | persuasion, charm, performance | no | 20 |
| hunter | hunting, tracking, survival | no | 40 |
| guard | perception, intimidation | yes | 60 |
| scout | scouting, stealth, perception | no | 50 |
| arcane | arcana, magic, lore, spellcasting, ritual | no | 200 |

| id | rule |
|---|---|
| MOUNT-01 | `kind` mount \| pet \| familiar; one `active` animal of each kind travels with the hero; others are `kept` at a home or boarded (board/day, pets 1). |
| MOUNT-02 | The active mount's speed % feeds TRAVEL-02. Pets: +1 on matching checks (counts inside the +3 cap). |
| MOUNT-03 | `animal_limit` rows are the world's rules (e.g. no mounts inside the palace): cap 0 at a place = can't be used there. |

## Fishing + cooking (FISH-01..04)

File `COOKFISH.md`: header line, then `## Species` `| place | ord | name | rarity | water |`, `## Food`
`| key | name | kind | quality | label |`, `## Buff` `| key | shift | until |`:

```
# Fishing + cooking — kept by the app (code-owned species, catches + dishes, the well-fed buff; the .md copy for export / import; do not edit)
```

| id | rule |
|---|---|
| FISH-01 | Fish (60 min) = `2d6 + fish rank + mods vs 10`. Mods: sea +1; dawn/evening +1, afternoon −1; summer +1, winter −1; no gear −2, net +1, bait +1; −1 per 3 casts at one spot today. |
| FISH-02 | Success → a second 2d6 (d1, d2) = the catch: species = ((d1−1)×6 + d2−1) mod pool, pool = the place's species up to rarity partial → common, full → uncommon, exceptional → rare (legendary at fish rank 3+). Size Small/Medium/Large/Trophy = degree (partial 0, full 1, exceptional 2) +1 when d1+d2 ≥ 10. ≤ 12 species per place. |
| FISH-03 | Cook (45 min) = `2d6 + cook rank + kitchen (≤2) + best ingredient quality (≤2) vs 9`. Margin → ruined (< −3), plain (−3..−1), tasty (0..2), fine (3..4), exquisite (5+). |
| FISH-04 | Eating: hunger −5 / −25 / −35 / −45 / −60 by quality; fine = well fed +1 for 240 min, exquisite +1 for 480 min (never stacks past +1). Contest = each entrant 2d6 + rank + dish quality (rivals of rank r: 0,1,1,2,2,3); ties go to the hero; prize coins ≤ 50 units. |

## Arena + races (ARENA-01..05)

File `ARENA.md`: header line, then `## Foes` `| id | ord | name | style | house | tier | wins | losses |`,
`## Bouts` `| id | ord | foe | tier | fee | purse | at | state | hero_pts | foe_pts |`, `## Races`
`| id | ord | name | kind | house | tier | fee | purse | state | winner |`, `## Runners`
`| race | ord | id | name | style | rating | odds | hero | total | place |`, `## Bets` `| race | ord | runner | stake | odds | paid |`:

```
# Arena + races — kept by the app (code-owned ladder, bouts, race cards, bets; the .md copy for export / import; do not edit)
```

| tier / rank | arena rank (wins) | foe cap | fee | purse | race rank (wins) | race fee | race purse | max bet |
|---|---|---|---|---|---|---|---|---|
| 1 | Pit Fodder (0) | 1 | 1 | 5 | Rookie (0) | 1 | 4 | 10 |
| 2 | Bloodied (2) | 2 | 2 | 12 | Contender (2) | 2 | 10 | 25 |
| 3 | Gladiator (5) | 3 | 4 | 30 | Front-runner (5) | 4 | 25 | 60 |
| 4 | Champion (9) | 4 | 8 | 70 | Champion (9) | 8 | 60 | 150 |
| 5 | Grand Champion (14) | 5 | 15 | 160 | Legend (14) | 15 | 140 | 400 |

(money in keeps)

| id | rule |
|---|---|
| ARENA-01 | Foe tier = hero rank + challenge (easy −1, even 0, challenge +1), 1..5; it fights at foe cap. Fee paid at booking; bout at 15:00 the first day ≥ 60 min ahead; not started within 240 min = missed (fee lost). |
| ARENA-02 | The fight is the usual exchange; each opposed check scores [hero, foe]: exceptional 2-0, full 1-0, partial 1-1, complication 0-0, failure 0-1 (margin ≤ −5: 0-2). First to 3 with a lead wins the purse. Injuries come only from the rolled exchanges. |
| ARENA-03 | Race: 3 legs × (2d6 + rating) per runner, leg by leg in field order; ties → higher rating, then field order. 2–7 rivals. |
| ARENA-04 | Hero rating = skill rank (foot: athletics, mount: ride) + mount bonus ((speed − 100) ÷ 25, 0..3) + mods (−3..3). Rival rating = tier + (−1..+1). |
| ARENA-05 | Odds = your honest estimate of the win chance, paid as odds per 100 staked (stake included), 101..5000. Casino-exact verifiable draws are app-only. |

## Ironman + legacy (LEG-01..04)

File `LEGACY.md` (field table; the apps read these exact fields):

```
# Legacy — kept by the app (code-owned; do not edit)

| field | value |
|---|---|
| id | <run id> |
| ironman | on |
| state | alive |
| born | <minute at New Game> |
| turn_end | |
| cause | |
| legend | |
| from_legend | |
```

| id | rule |
|---|---|
| LEG-01 | Ironman is chosen at New Game (P2), any difficulty, default off. No file = not Ironman. |
| LEG-02 | Death = `STATE.life_state` whose FIRST word is dead / deceased / slain / killed / perished, or the first health track at 0 (max > 0). Dying / unconscious are alive. |
| LEG-03 | Ironman death: set `state dead`, `turn_end`, `cause` (e.g. `health fell to 0`) in that commit; the run is over: **no retcon, no reroll, no reload of an older turn**. Offer only a New Game (or a pack of this world). |
| LEG-04 | Any hero may retire by choice (`state retired`). On death or retirement write the **legend** as a `## Legend` section under the table: epitaph (≤ 240 chars), deeds (≤ 12: class + rank, titles, done quests, top 3 standings, companions), unfinished goal. The Hall of Fame and the cross-save Ironman ledger are app-only. |
