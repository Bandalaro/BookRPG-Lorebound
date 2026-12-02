# Lite systems I — quests, loot, classes, titles, skill tags

> BookRPG Lite. The apps run these in code; here YOU are the code. Same files, same columns, same numbers
> (all copied from the apps' `data/*.json`), so a save moves between the skill and the apps both ways.

## Shared rules (LITE-00..04)

| id | rule |
|---|---|
| LITE-00 | The AI side **invents** (names, lore, givers, plots); the code side **clamps + keeps** (numbers, states). Do both, in that order, and never let prose change a kept number. |
| LITE-01 | These files are written only at Stage 9 commit (or by the background Bookkeeper), with `[Tnnnn]` in the turn's `## Committed deltas`. Copy each file's header line **verbatim** the first time you create it. |
| LITE-02 | Numbers come from the `lorebound_engine` helpers (`price`, `reward`, `loot`, `travel`, `haggle`, `power`; CLI: `node engine/cli.mjs <helper> - '<json>'`) or the tables here. No helper/Node → use the tables by hand. Never invent a different number. |
| LITE-03 | Rolls are the usual 2d6 check (`resolution.md`): `2d6 + rank + mods vs T`; degrees exceptional (≥+5) / full (≥0) / partial (−1..−3) / failure (≤−4); opposed tie = complication. Every roll goes to `DICE.md`. |
| LITE-04 | `minute` = the code clock: `absolute_day × 1440 + hh × 60 + mm` (from `STATE.md`). JSON cells are compact (`[["Find the mill",false]]`, no spaces). |
| LITE-05 | Era = `CAMPAIGN.md world_era` (tribal, ancient, medieval, wuxia, renaissance, industrial, modern, scifi; blank = medieval). Settlement size = the `GAZETTEER.md` kind (camp, village, town, city, outpost, colony, station, metropolis, hive city). |

## Quests + bounty boards (QUEST-01..06)

File `QUESTS.md` (header verbatim):

```
# Quests — kept by the app's quest log (code-owned; deadline = absolute minute; plot = gm-secret; do not edit)

| id | kind | state | rank | title | giver | place | board | deadline | reward | items | objectives | proposed | plot | since |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
```

| id | rule |
|---|---|
| QUEST-01 | `id` = `quest:<slug>` (unique, `-2`, `-3`). `kind` = quest \| bounty. 1–6 objectives, JSON `[[text, done]]`. `items` JSON list. `plot` = gm-secret, never shown. `since` = minute posted. |
| QUEST-02 | States: `offered → accepted \| failed \| expired`; `accepted → done \| failed \| expired`. Past `deadline` while open = `expired` (say so). Rewrite the row (latest row per id wins). |
| QUEST-03 | Reward = `reward` helper (`{era, size, rank, level, proposed}`): band = day keep × band[rank] × size % × dial % ÷ 10000. The dial never cuts; brutal pays +25 %. Your proposal is clamped into the band; none = the middle. |
| QUEST-04 | Item rewards per rank: 1 / 1 / 2 / 2 / 3. A bounty's rank ≤ its settlement cap (camp 1, village/outpost 2, town/colony 3, station 4, city+ 5). |
| QUEST-05 | Hero rank = 1 + thresholds reached by done quests (0 / 3 / 8 / 15 / 25). A posting above hero rank + 1 can be seen, not taken. |
| QUEST-06 | On `done`: coins into the hero's money resource + each item (kind `loot`) in the same commit. |

Board by era: tribal = elders' fire (Youth, Hunter, Brave, Champion, Legend); ancient / medieval / renaissance =
guild board (Copper, Iron, Silver, Gold, Mithril); wuxia = sect mission hall (Outer, Inner, Core Disciple, Elder,
Grand Elder); industrial / modern = precinct bounty board (Tipster, Bounty Hunter, Licensed Agent, Veteran, Legend);
scifi = station contract board (Drifter, Contractor, Operator, Specialist, Ace).

| rank | band (day keeps) | medieval town (keep 3) |
|---|---|---|
| 1 | 2–5 | 6–15 |
| 2 | 5–12 | 15–36 |
| 3 | 12–30 | 36–90 |
| 4 | 30–75 | 90–225 |
| 5 | 75–200 | 225–600 |

## Loot (LOOT-01..10)

File `LOOT.md`: `| durability | identified | item | lore | rarity | set | stats | upgrade | turn |` (alphabetical,
one row per item, joined to `CHARACTER.md` equipment by name). `stats` = `stealth+1, archery+1`; `durability` =
`cur/max` or `-`; `identified` yes/no; `upgrade` = N.

| rarity | stat max | stat total | durability | upgrade max |
|---|---|---|---|---|
| common | 0 | 0 | 20 | +1 |
| uncommon | 1 | 1 | 30 | +2 |
| rare | 1 | 2 | 40 | +3 |
| epic | 2 | 3 | 60 | +4 |
| legendary | 2 | 4 | 80 | +5 |

| id | rule |
|---|---|
| LOOT-01 | Propose name, lore, rarity, stats; clamp with the `loot` helper (max 3 stats, the tier's caps; unknown rarity = common). |
| LOOT-02 | Durability only for weapon, armor, shield, tool, outfit. A check that uses a worn piece: −1. At 0 = broken: no bonuses until repaired (back to max). |
| LOOT-03 | `+N` upgrade: +1 per level on the top stat (no stats: weapon → attack, armor/shield/outfit → defense), up to the tier's max. Not while broken. |
| LOOT-04 | Sets: 2+ worn, identified, unbroken pieces of one `set` give +0 / +0 / +1 / +1 / +2 (by pieces worn) to the set's top stat. |
| LOOT-05 | Unidentified: no bonuses; the hero sees "unidentified <kind>"; identifying reveals rarity + stats + set. |
| LOOT-06 | All check bonuses (items, set, class, title, skill) together cap at **+3** per check, each source once. |
| LOOT-07 | A name already on record only stacks qty; its stats stay. |
| LOOT-08 | **Double-edged** (any kind): an item may carry a `drawback` = stat minuses + the price in words (a condition it inflicts, a cost per use / per day: blood, sleep, sanity, a voice). While WORN the minus counts on matching checks **outside** the +3 cap, identified or not, broken or not; the bonuses stay inside LOOT-01/06. Drawbacks are never capped away or silently dropped. A demonic sword = big attack (tier caps) + a real price. |
| LOOT-09 | **Cursed** = bound: once worn it cannot be unequipped (the apps refuse with a clear note) until its breaking condition is met in the fiction, then the curse lifts (`curse` = `-`); its drawback stays while worn. Fair difficulty: a curse needs a real benefit (stats at uncommon+, or an effect) AND a way to break it the hero can find in the world (a rite, a place, a person, a deed). Unidentified (LOOT-05) hides curse + drawback from the hero; the GM still plays the price. It may whisper, bargain or crave (hero dependency below). |
| LOOT-10 | **Consumables** (everything eaten, drunk or taken: meals, raw meat, drink, herbs, pills, medicines, draughts): `effect` (bonus stats inside the tier caps, hunger/fatigue relief ≤ 35, optional duration `lasts:30m/2h/1d`, max 7d) + optional `side_effect` (stat minuses, hunger/fatigue cost, `addictive:low/med/high`). Typical durations: a combat draught minutes, a stimulant pill an hour or two, a cooked meal a few hours, a medicine a day; no duration = until the clock next moves. Using one (`/use` in the apps): qty −1; the effect goes into STATE `conditions` as ONE entry `Item (might+1)` (inside the cap) and the effect's hunger/fatigue relief applies at once; STATE `pending_after` holds `Item@<end minute>` (use + duration; one entry per item, several items at once, a re-dose replaces it); when the clock reaches it the boost ends and the side effect lands: the entry becomes `After Item (perception-1)` (outside the cap) and the hunger/fatigue cost applies; addictive → the hero's dependency (the dose counts at use) (living-world.md C2d §7b). A stimulant pill: +alertness for 2h, then fatigue. A medicine: pain gone for a day, then drowsy. Raw meat: hunger gone, then a sick stomach. A narcotic herb: pain gone, then craving. The bag and CODE FACTS show the time left. Fiction only: never a real-world recipe or dose. |

`LOOT.md` keeps double-edged items in a second table (the apps add it on first need):
`## Double-edged` / `| item | drawback | curse | effect | side_effect | turn |` — cells `stealth-1; drinks a little
blood each fight` · `it is sheathed in the heart of its forger` (`-` = broken) · `might+1, fatigue-35, lasts:30m; surging
strength` · `fatigue+25, perception-1, addictive:med; the crash after` (mods before `;`, words after).

## Reward floors (REWARD-01..05)

The mirror of LOOT-01's cap: a deed's reward has a **floor** by the deed's size. You still invent WHAT the
reward is (any flavour); the floor only checks SIZE. Log each deed in `REWARDS.md` (header verbatim, under
`## Deeds`): `| deed | what | tier | state | dp | rarity | item | title | skill | turn |`.

| tier | reached by (the highest wins) | least DP | headline (item OR skill) | title |
|---|---|---|---|---|
| minor | anything else (quest rank 1–2) | 0 | — | — |
| major | quest rank 3 · a boss beaten · depth ≥ 2 floors · ≥ 7 days invested · an inner test placement (POWER-05) | 4 | uncommon+ item or a skill at rank 2+ (Apprentice) | — |
| epic | quest rank 4–5 · an arc-climax front resolved · depth ≥ 10 · ≥ 30 days · a realm breakthrough · a core test placement (`power.md`) | 10 | epic+ item or a skill at rank 3+ (Adept) | yes |
| legendary | depth ≥ 50 (a 100-floor tower) · ≥ 180 days · the first realm past Master (POWER-04) | 25 | legendary item, a skill at rank 5 (Master = signature) or a new realm | yes |

| id | rule |
|---|---|
| REWARD-01 | Size every finished deed (a quest `done`, a dungeon's boss room cleared, a front's climax, a tower / war / god-slaying in the story) by the table, from facts only: quest rank (QUEST-05), boss, climax, depth (floors), days from start to finish. Brutal dial: least DP × 125 % (the dial never cuts). |
| REWARD-02 | Pay at least the floor in the deed's commit: the DP, a **headline** (an item at the rarity, or a skill / technique at the rank: 2 Apprentice, 3 Adept, 5 Master — or a new realm), and a CLASS-03 title at epic+. A consumable counts at half value toward the floor and is never the whole headline of an epic+ deed. Over the floor is always fine — a floor, never a cap. |
| REWARD-03 | A legendary deed's skill reward is **signature-grade** (rank 5, Master: the hero's defining move). Small utility passives ("never slips on wet ground") are fine as minor rewards or bonus extras, **never the headline** of a major+ deed. |
| REWARD-04 | Under the floor: the row is `owed` — name it to yourself and pay it next turn in any flavour. Still short then: lift the numbers yourself — DP up to the floor, the headline item's rarity up to the floor (no item and no skill at step: the floor's DP again), a title `Hero of the deed: <what>` — and mark the row `lifted`. |
| REWARD-05 | Every `owed` / `lifted` row is an underpaid milestone: log it in `REFEREE.md` (`underpaid`) like any famine catch (resolution.md §6). |

## Classes + titles (CLASS-01..03)

`CLASS.md`: `| actor | archetype | skills | turn |` · `TITLES.md`: `| actor | perk | reason | title | turn |`.

| id | rule |
|---|---|
| CLASS-01 | One class per actor: archetype ≤ 40 chars + 2–4 skills. Rank is never stored: count practice sessions in those skills. |
| CLASS-02 | Initiate 0 (+0) · Journeyman 10 (+1) · Veteran 30 (+1) · Elite 60 (+2) · Paragon 100 (+2) on class-skill checks. |
| CLASS-03 | Titles are earned in play (a deed, not a wish). Perk +1 on its skills with those who know the title; one per perk kind: renown (persuasion, leadership, etiquette, performance), dread (intimidation, interrogation), trust (haggling, trading, bartering, negotiation), lore (lore, history, arcana, investigation), grit (endurance, survival, athletics). Unknown perk = renown. |

## Skill ladder tags + INVOKE (TAG-01..04)

`SKILLTAGS.md`: `| actor | skill | name | tags | techniques | grown | turn |` (tags primary first; techniques
`Name [tag rank]; ...`; grown = the rank the last tag was added at).

| id | rule |
|---|---|
| TAG-01 | Skills are free text; their EFFECTS use a closed tag list: melee, ranged, defend, athletics, ride, stealth, sleight, perceive, read_people, persuade, deceive, intimidate, trade, gamble, strategy, lore, beasts, arcane, faith, medicine, cook, fish, forage, craft_smith, craft_alchemy, craft_tailor, craft_wood, engineer, tech, pilot, navigate, survive, track, tame, swim, climb, lockpick, perform, lead, endure, investigate. |
| TAG-02 | A skill has 1 primary tag (full rank) + up to 2 secondary (rank − 1). A tag's rank = the best skill carrying it, never stacked. A skill named like a tag gets it automatically (Cooking → cook). |
| TAG-03 | Rank 0–5 → check bonus 0/0/1/1/2/2 (inside the +3 cap) · efficiency 0/0/10/20/30/40 % less time, cost, wear · info at rank 2 (odds), 4 (best move), 5 (hidden). One new tag per rank-up at most. |
| TAG-04 | **INVOKE:** the player names a skill for an action → use the best matching tag's rank as capability; a technique (named, bound to tag + rank) unlocks that one move when the rank is met. Nothing else: no power envelopes, no precedent, no numeric modifiers beyond this table (app-only). |

## Synergy + fusion (SYN-01..03)

| id | rule |
|---|---|
| SYN-01 | **COMBO (two skills, one action):** one check; both skills are used (each pays its cost / use). Read what the two ARE: opposites (fire/frost, light/shadow, life/decay, harm/heal, reveal/hide) **cancel** = the effect is one step weaker (−1 on the check or a smaller result); feeders (fire+wind, water+storm, frost+wind, weaken/mark+harm, insight+deceive) **amplify** = +1 on the check or one step bigger, still inside the +3 cap; two states that make a third (fire+water → steam, frost+water → ice, earth+water → mud) **merge** = narrate the combined effect, normal size. Same pair, same reaction, every time. |
| SYN-02 | **FUSION (two skills → a new one):** both skills at Adept (rank 3)+; the player asks for it on a committed turn. The GM names the new skill and writes its effect from both parents; it joins `CHARACTER.md` at the LOWER parent rank − 1 (`desc` "fused from A + B"); both parents stay. At most one fusion per in-game day, and each parent fuses at most once per rank it holds. |
| SYN-03 | Never punish a favourite combo. If the same pairing answers every scene, let the next scenes ask a different question (a foe braces, the ground changes) so a fresh pairing can shine. |
