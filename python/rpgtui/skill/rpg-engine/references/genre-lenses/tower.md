# Tower Climb Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: tower` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The tower lens covers campaigns built around a single vertical structure that must be climbed: every floor is a test, every test has a ruler, and everyone below is ranked against everyone above. Tower of God, Solo-style trial towers, the Babel myth, the tower at the end of the world. The tower is **a place with an author**: someone built it, someone runs each floor, and someone profits from who reaches the top. The lens leans on **`EXPLORE.md` dungeons** (a floor band is a dungeon, DUN-01..05), **`QUESTS.md` rank** (QUEST-05, the climber's ranking), **`ARENA.md` ladders** (floor tournaments, ARENA-01..02), **`FACTIONS.md` / reputation** (floor rulers and climber cliques), and **`GM_SECRET.md ## Arc objective`** (the truth of who built it). No new mechanics: a floor is dungeon rooms, a ranking is quest rank, a floor ruler is a faction.

---

## Pacing

Tower runs on an **arrive → read the test → betray or be betrayed → ascend** cycle, one cycle per floor:

1. **Arrival** — a new floor is a new world: its own sky, laws, currency, ruler and locals who never left. Show the floor's single strange rule in the first scene (gravity runs sideways; no one may speak above a whisper; the dead rejoin the next test).
2. **The test** — the floor administrator announces the test with rules, a deadline and a pass quota. Tests are puzzles, races, hunts, elections, survival weeks or wars — rarely "kill the boss". The rules are fair and exact; the trap is always in what the rules leave out.
3. **Betrayal point** — quotas mean climbers compete. Allies made on the floor below meet as rivals here. The Director puts one temptation in plain view: step on someone to pass.
4. **Ascent** — passing costs something kept (a companion left below, a standing burned, a secret learned). The next floor's door opens; the floor below goes on without the hero.

Every 5–10 floors, a **gate floor**: a ruler-level test, a tournament, or a revelation about the tower's builder. Between gate floors, let quiet floors breathe — markets, inns, climbers who settled and stopped climbing, and why.

**The reason to climb** is set at genesis and never forgotten: a wish at the top, a person who went up first, a debt, escape, revenge on whoever built it. Every few floors, the tower offers a reason to stop. The hero's answer is the arc.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Floors as dungeons | `systems-world.md` DUN-01..05 (`EXPLORE.md` `## dungeon` / `## room`) | A band of floors is one dungeon (1–5 floors of 1–8 rooms, last room `final`). Outline it ONCE at discovery; rooms lock when filled (DUN-03), so a floor's test cannot be rewritten after the hero sees it. Gate keys (DUN-02) are test tokens. |
| Climber ranking | `systems-quests-loot.md` QUEST-05 (hero rank from done quests) and the board-by-era names | Each floor test is a `QUESTS.md` row with a `deadline`; passing is `done`. Rank 1–5 is the climber's public ranking; a posting above rank + 1 can be seen, not taken — the higher floors literally refuse the hero. |
| Floor tournaments | `systems-pastimes.md` ARENA-01..02 | A gate floor's bracket is the arena ladder: first to 3 with a lead wins. Injuries come only from rolled exchanges. |
| Floor rulers and cliques | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each floor ruler, each administrator bureau and each climber clique is a faction. REP-03 `min_tier` gates the floor's shops and safe houses. REP-02 caps the daily swing: a ruler's favour builds across a stay. |
| Climbing team | `systems-trade-party.md` PARTY-01..05 (`PARTY.md` loyalty) | Max 3 companions. A quota test pressures loyalty; PARTY-03 warns before anyone leaves. A companion's personal `quest` (PARTY-05) is often "reach a floor I never could". |
| Rival climbers | `RELATIONSHIPS.md` `rivalry` axis and `GM_SECRET.md ## Story fronts` `tag: rivalry` (`stage: competition` → `feud` → `vendetta`) | A betrayal on floor 4 seeds a rivalry front that matures floors later. The stage ladder needs both the axis threshold and the clock, so grudges ripen, never snap. |
| Who built it | `GM_SECRET.md ## Arc objective`, `## Hidden facts`, `living-world.md` C5 | The builder's truth is the arc's dramatic question, kept gm-secret. Each gate floor reveals one fact through play, never by narration. |
| Floor lore | `systems-world.md` CODEX-01..03 | Each floor and its ruler is a `lore` codex entry; sections unlock only when the hero learns the key phrase (CODEX-02). |
| Powers bought, not given | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-04 | A floor reward can open a node (`requires`: floor N passed); buying it is a committed turn. A test that hands out power for free is a trap. |
| Death in the tower | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival`; `systems-pastimes.md` LEG-01..04 | Lethal tests are telegraphed in their rules. Ironman climbs end at the floor where the hero fell, with a legend. |

---

## NPC Emphasis

- **Administrators are bound by their own rules (C2c).** A floor administrator is proud of the test and will not cheat for or against the hero — but they enjoy loopholes and reward whoever finds one. Voice them as referees with a stake.
- **Rulers are kings of a floor and prisoners of the tower.** A floor ruler owns everything on their floor and cannot leave it. Give each one a want that only a climber can carry upward.
- **Locals never climbed.** Most people on a floor were born there, gave up, or were sent back down. Their contempt or envy of climbers is the floor's texture (C4: they judge by floor law, not the hero's).
- **Rankers above are a society.** High-ranked climbers have cliques, sponsors and scandals; they notice the hero only when the hero's rank threatens theirs.
- **The builder is a presence, not a cameo.** Whoever built the tower speaks through its rules, its rewards and its dead. Meeting them is an endgame event.

---

## Optional Presets

```
tower_builder: unknown     # or: god | ancient-civilization | system | a-person
tower_structure: floors    # or: realms | trial-gauntlet
```

- **`unknown`** (default) — no one knows; the climb is the investigation.
- **`god`** — a deity raised it to sort mortals; pairs with [`mythic.md`](./mythic.md) `sponsor` (gods bid on climbers floor by floor).
- **`ancient-civilization`** — a dead people's machine still running its last instruction.
- **`system`** — the tower is a game interface: status windows, floor quests, notifications; pairs with [`litrpg.md`](./litrpg.md).
- **`a-person`** — someone alive built it and waits at the top. The final floor is a conversation, not a fight.
- **`realms`** — each gate band is a mythic realm (an Asgard floor, an Olympus floor, a Naraka floor), read from a pantheon pack ([`pantheons/greek.md`](./pantheons/greek.md)); Mythic Respect Rules apply.
- **`trial-gauntlet`** — short, brutal, few floors; every floor kills.

**Content ceiling.** `all-ages`: tests with real peril, climbers who fall and are mourned. `standard`: blood, cruel tests, betrayal on screen, death at the quota line. `mature-18`: the tower at its worst — floors where climbers are culled by rule, tests that force one climber to kill another, a floor ruler who keeps failed climbers as slaves, starvation weeks, the bodies of last year's applicants used as the next test's terrain. Desire and seduction among adult climbers run up to the fade (`integrity.md §7`). The hard lines never move.

---

## Tropes to Embrace and to Avoid

**Embrace:** a test whose rules hide the answer, the friend who went up first, quotas that turn allies into rivals, floors with their own physics, rankers who sneer, a floor ruler who wants out, the slow truth of who built the tower.

**Avoid:** floors as reskinned fights, a hero who skips floors by plot armour, rules that change after the hero commits, rankings with no social weight, and a builder revealed by exposition.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** On floor 12 the administrator announces: "Forty enter the orchard. Twenty leave by dusk." The hero's companion Asel quietly counts the climbers she has already beaten once, and stops counting when she reaches the hero. Nothing has happened yet; the hero has been shown the quota.

**Hard move (consequence).** The hero ignored the count. At dusk Asel takes the last gate token from the hero's pack; `PARTY.md` loyalty had fallen to wavering and PARTY-03's warning was given two turns ago. The floor-12 test row in `QUESTS.md` goes `failed`, and `front:asel-gate` opens at `stage: competition`. The hero is not dead — failures stay on floor 12. The move is committed with a `[Tnnnn]` and shown; the hero chooses: wait a season for the next test, buy passage from the floor ruler at a price, or climb the outside wall where no one returns.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Test announcements, reveals and rank boards read well paneled. |
| `scene_length` | `standard` | Room to read the rules carefully before the test bites. |
| `content_rating` | `standard` | Cruel tests and betrayal; raise to `mature-18` for cull floors and slave rulers. |
| `tracks` | `{ floor: 1, rank: 1 }` | Floor reached and public ranking, mirrored from `EXPLORE.md` and QUEST-05. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** mythic (scale x10: a city / a mountain)
- **roles:** common words only
- **pools:** health = vital · mana = power · stamina = stamina
- **ladder:** none (the floor reached is the measure, not a realm)
- **tests:** floor tests · ranking arena
- **learning:** inheritances · floor rewards
- **finds:** floor rewards · keys · cores

---

## Cross-References

- `systems-world.md` — DUN-01..05 dungeons, CODEX-01..03. `systems-quests-loot.md` — QUEST-01..06, TAG-04.
- `systems-pastimes.md` — ARENA-01..05, LEG-01..04. `systems-trade-party.md` — REP-01..03, PARTY-01..05.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Arc objective`, `## Hidden facts`.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `FACTIONS.md`. `integrity.md` §7 content rating.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5 arc objective.
- Related lenses: [`mythic.md`](./mythic.md) (a floor per realm or pantheon), [`litrpg.md`](./litrpg.md) (the tower as a system), [`gate-hunter.md`](./gate-hunter.md) (dungeons in the modern world), [`shonen.md`](./shonen.md).
