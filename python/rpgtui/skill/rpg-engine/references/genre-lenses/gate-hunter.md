# Hunters & Gates Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: gate-hunter` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The gate-hunter lens covers modern-world campaigns where portals tear open in city streets, subway tunnels and school gyms, and the dungeons behind them must be cleared before they break. People "awaken" to powers, are graded, licensed and signed by guilds; gate cores are a commodity; hunters are celebrities, soldiers and gig workers at once. The hero usually starts at the bottom — graded weakest, or awakened late — and the world is already organised around people stronger than them. The lens leans on **`EXPLORE.md` dungeons** (a gate is a dungeon, DUN-01..05), **threat fronts** (a gate break is a clock), **`QUESTS.md` rank** (the hunter grade, QUEST-05), **`TRADE.md` / `LOOT.md`** (cores and drops are money), and **`FACTIONS.md`** (guilds, the hunter association, the state). No new mechanics.

All names here are original. Never reuse characters, guild names or titles from existing manhwa; invent the city's own.

---

## Pacing

Gate-hunter runs on an **alert → raid → payout → fallout** cycle under a city-wide threat clock:

1. **Alert** — a gate opens: a grade estimate, a countdown to break, a location that matters (a hospital car park, the hero's old school). Guilds bid; the association assigns; the news is already filming.
2. **Raid** — the dungeon behind the gate is its own world with a theme and a boss. Raids are team jobs: roles, a leader who may be lying about the grade, porters and low-rankers used as bait.
3. **Payout** — cores, drops and the clearance fee are split by contract. Who gets what is a scene: the guild skims, the broker lowballs, the injured member is cut out.
4. **Fallout** — the raid changes standing: a guild's offer, a rival's grudge, a viral clip, a casualty report. Then the next alert.

Under it all runs one rule: **a gate not cleared in time breaks**, and its monsters walk into the city. Let at least one break happen early, off-screen or on, so the clock means something.

**Late awakening** is the genre's heart: a hero graded too low, or awakened years after everyone else, who finds their power grows in a way the grading never measured. Keep the growth earned and visible in committed turns; the world is slow to believe the new grade.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Gates as dungeons | `systems-world.md` DUN-01..05 (`EXPLORE.md` `## dungeon` / `## room`) | A gate is one dungeon: name, theme, boss, 1–5 floors outlined ONCE (DUN-01). Rooms lock when filled (DUN-03), so a gate's contents cannot shift mid-raid. Boss room cleared = `state cleared` = the gate closes. |
| Gate break clock | `GM_SECRET.md ## Story fronts` (`clock`, `matures at >= max`, `tag: —`) | Every open gate is a threat front: `front:gate-<slug>`, clock = time to break. It advances whether the hero raids or not; at maturity the break fires in the city. |
| Hunter grade | `systems-quests-loot.md` QUEST-05 (hero rank from done quests) and LITE-05 `world_era: modern` | Rank 1–5 is the licence grade; name the five grades in `WORLD.md` at genesis (e.g. F to S, or iron to obsidian). A posting above rank + 1 is visible, not takeable: the association will not license the hero for it. |
| Raid contracts and bounties | `systems-quests-loot.md` QUEST-01..04, QUEST-06 | A raid or a break cleanup is a `QUESTS.md` row (`kind: bounty` for association postings). Rewards come from the `reward` helper, never a number invented in prose. |
| Cores and drops | `systems-quests-loot.md` LOOT-01..07; `systems-trade-party.md` SHOP-01..04, HAG-01..03 | Drops are clamped by rarity. Cores sell to brokers on `TRADE.md` (class `rare`); haggling is the opposed roll, max 3 rounds a day. |
| Guilds and the association | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each guild, the hunter association, the state and the media are factions. REP-03 `min_tier` gates guild shops and raid invitations. A public failure is "angered" with every guild that watched. |
| Raid team | `systems-trade-party.md` PARTY-01..05 | Up to 3 companions, each its own NPC. A low-ranker used as bait drops loyalty fast; PARTY-03 warns before anyone walks. |
| Awakening and growth | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`; `systems-quests-loot.md` CLASS-01..03, TAG-04 | The awakened ability is a class archetype + skills; new powers are tree nodes with `requires` (a gate cleared, a grade reached). Narration never flips a node to owned. Titles (CLASS-03) are earned deeds: the clip that went viral. |
| Who opens the gates | `GM_SECRET.md ## Arc objective`, `## Hidden facts`; `systems-world.md` CODEX-01..03 | The cause of the gates is the arc's dramatic question. Monster and gate lore lives in `beast` / `lore` codex entries, unlocked only by what the hero learns. |
| Modern mindset | `living-world.md` C4 genre mentality (modern/crime: cred, turf, risk/reward) | Hunters think in contracts, rankings, sponsorships and clout. Civilians fear breaks and resent hunters' privilege. |

---

## NPC Emphasis

- **Guild masters are executives (C2c).** A guild master protects the guild's brand first. They recruit the hero when the hero is useful and drop them the moment the hero is a liability.
- **High-rankers are a different class.** Top hunters are national assets with handlers, endorsements and immunity. Write them as people who stopped being afraid years ago — some kind, some monstrous, all busy.
- **Low-rankers are the genre's soul.** Porters, healers with one spell, hunters who raid E-grade gates to pay rent. They know which leaders get people killed.
- **The association is a bureaucracy.** Grading officers, inspectors, a director with a secret. They follow procedure until procedure costs them; then they bury reports.
- **Civilians have opinions.** Families in break zones, anti-hunter protesters, kids who idolise rankers, journalists who want the hero's worst clip.

---

## Optional Presets

```
gate_register: modern-city   # or: collapsed-world | covert
awakening: late              # or: graded-low | reawakened | none
```

- **`modern-city`** (default) — gates in an ordinary city; hunters are licensed, guilds are listed companies.
- **`collapsed-world`** — breaks won; the hero lives in a walled district after the last great break. Leans on survival scarcity.
- **`covert`** — gates are secret; hunters are a hidden order, and a break must be cleaned and covered up.
- **`late`** — the hero awakens years after their generation. **`graded-low`** — awakened on time, graded weakest. **`reawakened`** — a second awakening after near death. **`none`** — the hero never awakens and works the industry (broker, porter, analyst).

**Content ceiling.** `all-ages`: gates with real danger, a break that destroys a neighbourhood, losses felt. `standard`: blood and injury, raids where people die, guild corruption, a break shown in the street. `mature-18`: the genre without mercy — raid parties sacrificed as bait by their leader, mangled bodies at the gate mouth, break-zone massacres, criminal hunters who rob and murder other teams inside gates, black-market core harvesting from captured monsters and worse, guild masters who disappear witnesses. Adult hunters' desire, seduction and morning-afters run up to the fade (`integrity.md §7`). The hard lines never move.

---

## Tropes to Embrace and to Avoid

**Embrace:** the weakest hunter, a gate that is the wrong grade, raid leaders who lie, the broker scene after the raid, a break in a place the hero loves, a grade re-test that stuns the officers, the guild that wanted the hero only after the clip.

**Avoid:** copied names from existing series, a hero who out-grades the world in three sessions, gates without clocks, loot without prices, rankers as cardboard bullies, and monsters with no ecology.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The association posts a D-grade gate behind the Marrow Street laundromat. Inside, the hero notices the walls are sweating frost two floors early, and the raid leader, Doyun, pockets the measuring device before anyone else can read it. Nothing has happened yet; the hero has been told the grade is wrong.

**Hard move (consequence).** The hero said nothing. On floor three the boss room opens on something two grades higher, and Doyun orders the porters to hold the door while the guild team retreats. `front:gate-marrow` was already at 4/5; the failed raid ticks it to maturity and the gate breaks into the street at dawn. The `QUESTS.md` contract goes `failed`, and the guild's standing with the hero drops to "betrayed". The move is committed with a `[Tnnnn]` and shown; the hero chooses: hold the door, run with the guild, or go deeper where no one is looking.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Status reveals, raid action and news cut-ins. |
| `scene_length` | `standard` | Briefing, raid and payout each get their beat. |
| `content_rating` | `standard` | Raids kill people; raise to `mature-18` for bait sacrifices, massacres and criminal hunters. |
| `world_era` | `modern` | Modern prices, precinct-board ranks, dollars (LITE-05). |
| `tracks` | `{ grade: 1, mana: 5 }` | Licence grade mirrored from QUEST-05, and a visible power pool. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** supernatural (scale x4: a district / a battlefield)
- **roles:** Sense -> mind
- **pools:** health = vital · mana = power · stamina = stamina
- **ladder:** E-rank, D-rank, C-rank, B-rank, A-rank, S-rank (`realm:` on `CHARACTER.md`; ranks 0–5 restart in each realm, each realm doubles scale)
- **tests:** awakening test · licence re-grade
- **learning:** skill books · guild mentors
- **finds:** mana cores · drops · crystals

---

## Cross-References

- `systems-world.md` — DUN-01..05, CODEX-01..03. `systems-quests-loot.md` — LITE-05, QUEST-01..06, LOOT-01..07, CLASS-01..03, TAG-04.
- `systems-trade-party.md` — REP-01..03, SHOP-01..04, HAG-01..03, PARTY-01..05.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Arc objective`, `## Hidden facts`.
- `state-files/world-and-belief.md` — `WORLD.md`, `RELATIONSHIPS.md`, `FACTIONS.md`. `integrity.md` §7 content rating.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5 arc objective.
- Related lenses: [`tower.md`](./tower.md) (one vertical dungeon instead of many gates), [`litrpg.md`](./litrpg.md) (status windows and levels), [`superhero.md`](./superhero.md), [`horror.md`](./horror.md).
