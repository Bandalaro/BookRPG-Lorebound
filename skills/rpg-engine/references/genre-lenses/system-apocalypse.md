# System Apocalypse Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: system-apocalypse` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The system-apocalypse lens covers campaigns where **the real world becomes a game overnight**. A voice speaks to every human at once; a tutorial begins; monsters pour out of the subway; the first **scenario** has a deadline and a death count. Above it all, **sponsors** — constellations, gods, ancient beings — watch the survivors like a broadcast, send gifts to favourites and grudges to the ones who bore them. The lens leans on **`GM_SECRET.md ## Story fronts`** (each scenario is a front with a clock that ticks whether the hero acts or not), **`QUESTS.md`** (the scenario window), **`FACTIONS.md` / reputation** (sponsors, survivor groups), **`PARTY.md`** loyalty, and **`## Death profile`** (death is real). No new mechanics.

**How it differs from its siblings.** *System apocalypse:* the game lands on **our world**; the stakes are society collapsing and who rebuilds it. *LitRPG* ([`litrpg.md`](./litrpg.md)): the hero enters **a game world**; Earth is somewhere else. *Post-apocalyptic* ([`post-apocalyptic.md`](./post-apocalyptic.md)): the end came without rules; scarcity, not scenarios. *Mythic* ([`mythic.md`](./mythic.md)) supplies the **sponsors**: pair this lens with `mythic_structure: sponsor` and a pantheon pack so the watchers are real gods with standings and grudges.

---

## Pacing

System apocalypse runs on a **scenario → scramble → reward → fallout** cycle, starting hard:

1. **Scenario** — the voice announces a rule set: "Kill one living thing within 30 minutes." "Hold the station until dawn." "Only half of each district may advance." The rules are fair and terrible. Read them out exactly; the hero's best tool is reading them closely.
2. **Scramble** — panic, cowards, heroes and opportunists. People the hero knows reveal who they are. Monsters are the obvious threat; other survivors are the real one.
3. **Reward** — coins, a skill, a sponsor's gift. The System pays exactly what it promised, and sponsors pay what amuses them.
4. **Fallout** — the survivor camp has to eat, sleep and decide who leads. Bodies, grief, the first laws of the new world. Then the next scenario's countdown appears.

Open on day one, minute one: the ordinary morning, then the voice. The first scenario should cost the hero someone or something. Keep a countdown visible in tense scenes.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Scenarios as clocks | `GM_SECRET.md ## Story fronts` (`clock`, `goal`, `next`, matures at >= max) | Each main scenario is a front whose clock is the countdown. It advances per cadence whether the hero acts or not; at maturity the penalty fires (the System's "failure" clause). |
| The scenario window | `systems-quests-loot.md` QUEST-01..06 (`objectives`, `deadline`, `reward`, `plot`) | The visible rules are a `QUESTS.md` row; the hidden clause or true purpose is `plot` (gm-secret). `deadline` is an absolute minute; when it passes, `expired` is said aloud. Rewards come from the `reward` helper (QUEST-03), never invented. |
| Sponsors and constellations | `systems-trade-party.md` REP-01..03, `FACTIONS.md`; [`mythic.md`](./mythic.md) `sponsor` preset | Each sponsor is a faction. A bold or entertaining act is "pleased" or "honored"; cowardice or boring play is "annoyed". REP-02 caps the daily swing. A sponsor's gift is loot or a skill-tree node offer; a rival sponsor's grudge is a `rivalry` front. |
| Sponsor bargains | `### Dependencies` in `state-files/world-and-belief.md` (`obligation` type); `GM_SECRET.md ## Hidden facts` | Accepting a sponsorship is an `obligation` Dependency: the sponsor can demand a show. What the sponsor really wants lives in `## Hidden facts`. |
| Skills and stats | `CHARACTER.md ## Skill tree`, TAG-04 INVOKE, CLASS-01..03 | Coins and points buy nodes on a committed turn. A class or title from the System (CLASS-03) is earned by a deed in a scenario. Narration never grants power. |
| Loot from monsters | `systems-quests-loot.md` LOOT-01..07 | Monster cores and gear drop with rarity; LOOT-06 caps bonuses at +3, so a lucky drop never ends a scenario alone. |
| Survivor groups | `FACTIONS.md`, REP-01; `RELATIONSHIPS.md` `trust` / `fear` axes | Camps, gangs and cults are factions. A camp leader's hold is `fear` or `trust` on their people's edges; a coup is when those flip. |
| The crew | `systems-trade-party.md` PARTY-01..05 | Companions' loyalty is tested by scarcity and scenario rules that pit people against each other. PARTY-03: warn before anyone walks. |
| Who knows what | `KNOWLEDGE.md` statuses; `living-world.md` C5 knowledge firewall | Rumours about later scenarios spread as `rumor` rows. If the hero has foreknowledge (a regressor, a reader), it is `known` or `suspected`, and can be wrong. |
| Death is real | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | `HIGH_LETHALITY` or `STANDARD_RISK` suits the genre; telegraph through the scenario rules. A sponsor's revival is a world fact with a price, never a free reset. |

---

## NPC Emphasis

- **The voice is neutral; the sponsors are not.** The System reads rules flatly and never cheats its own terms. Sponsors comment, mock, cheer and bid; give each a domain, a taste and a pet peeve. Per the Mythic Respect Rules, gods may be villains, but never mocked as faiths.
- **Ordinary people under pressure.** The office manager who becomes a warlord, the quiet student who saves a platform full of strangers, the parent who would kill for formula. Let the apocalypse reveal, not replace, who they were.
- **Survivor politics.** Camp leaders hoard, trade, take hostages and write laws. Use `FACTIONS.md` standing for who lets the hero through the barricade.
- **Other players of the scenario.** Some cooperate, some hunt humans for points. A ranker who is ahead of the hero is a rival, not a boss: give them a reason.
- **Independence (C2c).** No NPC waits for the hero to save the day. Groups move, fail and die off-screen while the hero is busy.

---

## Optional Presets

```
apoc_hero: ordinary        # or: regressor | reader
apoc_sponsors: mythic      # or: alien | none
```

- **`ordinary`** — the hero knows nothing more than anyone else. Pure survival and discovery.
- **`regressor`** — the hero lived through this once and died; they wake on day one. Pair with [`regression.md`](./regression.md); their memories are `KNOWLEDGE.md` rows that the changed timeline can make `false`.
- **`reader`** — the hero read the web novel this apocalypse follows. Pair with [`transmigration.md`](./transmigration.md); the canon lives in `GM_SECRET.md ## Hidden facts`.
- **`mythic`** — sponsors are gods from a pantheon pack ([`mythic.md`](./mythic.md) `mythic_pantheon`), bidding as constellations.
- **`alien`** — sponsors are unknowable beings or a cosmic audience; motives stranger, rules colder.
- **`none`** — no audience; the System alone, silent and absolute.

**Content ceiling.** `standard`: monsters kill on screen, blood and injury, the dead in the street, grief that stays. `mature-18` delivers this genre's extremes: mass death in the first scenario shown through specific bodies, survivors forced to kill each other by the rules, graphic monster gore and dismemberment, executions and torture in warlord camps, cannibalism under famine, cults that sacrifice to sponsors, sponsors who reward cruelty and the people who learn to perform it. Adult desire under pressure may be charged; any sex scene fades to black per `integrity.md §7`. Sexual violence never on screen.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first-scenario moral choice, a rule with a loophole, sponsors as a heckling audience, a coin shop in the sky, the stranger who becomes family, rankings that make heroes and targets, the slow reveal of who built the System and why.

**Avoid:** scenarios with no way through, rewards invented outside the helpers, a hero who out-levels the apocalypse in a week, survivors as faceless extras, and sponsors who just hand out power.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** In the shelter under the train station, the camp leader starts a "fair" ration list. The hero's name is near the bottom; so is the old man who shared his water on day one. Somewhere a sponsor's message flashes: "[The Hound of the Western Gate finds this tedious.]" Nothing has happened yet; the hero has been told the camp and the audience are both restless.

**Hard move (consequence).** The hero stayed quiet. The scenario clock on `front:station-hold` matures: "[Only those with a skill above rank 1 may enter the safe zone.]" The leader bars the gate; the old man is left outside with the crowd as the monsters come up the tracks. The leader's camp standing in `FACTIONS.md` jumps; the hero's falls. The move is committed with a `[Tnnnn]` and shown; the hero chooses: break the gate, go out to the crowd, or bargain with a sponsor for a way.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Countdowns, crowds and monsters want speed. |
| `scene_length` | `standard` | Room for the camp's politics between scenarios. |
| `content_rating` | `mature-18` or `standard` | The genre is brutal by design; `standard` still shows real death. |
| `tracks` | `{ health: 5, stress: 5 }` | Bodies break; minds break faster. |
| `mortality_mode` | `HIGH_LETHALITY` or `STANDARD_RISK` | Scenarios are only frightening if death is real. |
| `world_era` | `modern` | It starts on an ordinary morning in our world. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** mythic (scale x10: a city / a mountain)
- **roles:** common words only
- **pools:** health = vital · mana = power · stamina = stamina
- **ladder:** F, E, D, C, B, A, S (`realm:` on `CHARACTER.md`; ranks 0–5 restart in each realm, each realm doubles scale)
- **tests:** scenarios · class selection
- **learning:** skill stones · sponsors
- **finds:** coins · cores · loot

---

## Cross-References

- `state-files/engine-ledgers.md` — `## Story fronts`, `## Hidden facts`.
- `systems-quests-loot.md` — QUEST-01..06, LOOT-01..07, CLASS-01..03, TAG-04. `systems-trade-party.md` — REP-01..03, PARTY-01..05.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies`, `KNOWLEDGE.md`.
- `state-files/checkpoint-and-character.md` — `## Skill tree`, `## Death profile`.
- `living-world.md` — C2c personality gating, C5 knowledge firewall. `integrity.md` — §7 content rating.
- Related lenses: [`mythic.md`](./mythic.md) (sponsor preset, pantheon packs), [`litrpg.md`](./litrpg.md), [`post-apocalyptic.md`](./post-apocalyptic.md), [`survival.md`](./survival.md), [`regression.md`](./regression.md), [`transmigration.md`](./transmigration.md).
