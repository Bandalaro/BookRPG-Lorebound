# LitRPG Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: litrpg` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The LitRPG / GameLit lens covers campaigns where the hero is **inside a game**: trapped in a full-dive world they cannot log out of, or reborn into a game they once played. The world shows its rules on screen — a status window, a class, levels, skills, quests, loot with rarity, and a dry **System voice** that announces them. Many NPCs do not know it is a game, and some of them are more real than the hero expected. The lens leans on the engine's own kept systems, which already behave like game screens: **`QUESTS.md`** (QUEST-01..06), **`LOOT.md`** (LOOT-01..07), **`CLASS.md` / `TITLES.md`** (CLASS-01..03), **`SKILLTAGS.md`** (TAG-01..04), **`CHARACTER.md ## Skill tree`**, and **`EXPLORE.md`** dungeons (DUN-01..05). No new mechanics: the System is a *voice laid over numbers the code already keeps*.

**How it differs from its siblings.** *LitRPG:* the world has a **visible game layer**; the hero reads stats, not plot. *Transmigration* ([`transmigration.md`](./transmigration.md)): the hero knows the **story's plot**; there need be no screens at all. *Isekai* ([`isekai.md`](./isekai.md)): an unknown world with **hidden** rules to discover; no status window. In LitRPG the rules are printed in the corner of the eye, and the question is what the numbers do not say.

---

## Pacing

LitRPG runs on a **grind → quest → boss → patch** cycle:

1. **Grind** — short, satisfying loops: a field of low monsters, a crafting queue, a practice session. Each one ends with a System line ("Skill Sword Mastery has reached Journeyman"). Keep grinding scenes brisk; one or two lines, then the reward.
2. **Quest** — a quest window pops: title, objectives, deadline, reward. The hero accepts or declines. The objectives are true; the *plot* behind them (QUEST-01 `plot`, gm-secret) is the twist.
3. **Boss** — a dungeon's final room, a field boss, a raid. Real danger, telegraphed by the System ("Warning: recommended rank 3"). Loot drops at the end, never before.
4. **Patch** — the world shifts under the hero: a hidden quest line opens, an NPC breaks script, a rule the hero relied on stops working, another player-character appears. The game is bigger than its tutorial.

Under the cycle runs the **why**: why can't anyone log out, who runs the System, what happens to those who die. Reveal it in pieces across the arc; never in one lore dump.

Rhythm: numbers are seasoning, not the meal. Show at most one screen per scene. The best LitRPG scenes are the ones where the hero must choose between the optimal build and a person.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Quest windows | `systems-quests-loot.md` QUEST-01..06, `QUESTS.md` (`state`, `objectives`, `deadline`, `plot`) | Every System quest is a `QUESTS.md` row; the window shows `title`, `objectives`, `deadline`, `reward`, never `plot`. Hidden and chain quests are `offered` only when the hero finds the trigger. Past `deadline` = `expired`, said aloud by the System. |
| Rank and "level" | QUEST-05 hero rank (0 / 3 / 8 / 15 / 25 done quests), CLASS-02 class ranks (Initiate → Paragon) | The status window's "level" is the hero's quest rank plus class rank, read from the kept rows. A posting above hero rank + 1 shows as greyed out. Prose never adds a level. |
| Class and titles | `CLASS.md` / `TITLES.md`, CLASS-01..03 | The hero's class is one archetype with 2–4 skills; titles are earned by a deed ("First to clear Hollow Crypt") and give one perk. The System announces a title only when the deed is committed. |
| Skills and techniques | `SKILLTAGS.md`, TAG-01..04 INVOKE; `CHARACTER.md ## Skill tree` (`requires`, `cost_dp`, `status`) | An active skill is a technique bound to tag + rank; a skill-tree node is the "skill book". Unlocks are bought on a committed turn — narration never flips a node to `owned`. |
| Loot and rarity | `systems-quests-loot.md` LOOT-01..07, `LOOT.md` (`rarity`, `identified`, `set`, `upgrade`) | Drops use the `loot` helper's caps; common → legendary colours the item name. Unidentified gear shows "???" until appraised. Set bonuses and `+N` upgrades are the gear treadmill. LOOT-06 caps all bonuses at +3, so gear never trivialises a check. |
| Dungeons and bosses | `systems-world.md` DUN-01..05, `EXPLORE.md` | A dungeon is outlined once at discovery; rooms lock once filled, so a re-run is the same map. The `final` room holds the boss; clearing it is the "Dungeon Cleared" screen. |
| Monster wiki | `systems-world.md` CODEX-01..03 (`kind beast`) | The bestiary fills as the hero learns: a codex section unlocks only when a hero `KNOWLEDGE.md` row matches. No free wiki. |
| Game-world mindset | `living-world.md` C4 genre mentality; `KNOWLEDGE.md` statuses | NPCs think inside their world; a guard does not know what "respawn" means. Whether an NPC knows it is a game is a `KNOWLEDGE.md` row they own, or they do not know. |
| Death in the game | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | Set at genesis: a respawn point (`revival` with a price — lost gear, lost rank progress) or "die in the game, die for real" (`revival: none`). Tell the hero which, early. |

---

## NPC Emphasis

- **The System is a narrator, not a person — until it isn't.** Default voice: flat, bracketed, a little bureaucratic ("[Quest accepted: Rats in the Cellar. 0/10]"). It never lies about a kept number, but it can be silent. If the campaign decides the System has a will, reveal it as a plot turn with a `GM_SECRET.md ## Hidden facts` row behind it.
- **NPCs who do not know.** Innkeepers, guards and quest-givers live real lives: they grieve, remember, and resent a hero who treats them as vending machines. Per C2c, an NPC with independence refuses a quest-giver role when the hero has wronged them.
- **NPCs who wake up.** One NPC may begin to notice the screens, the respawns, the repeating days. That realisation is a slow `KNOWLEDGE.md` arc (`rumor` → `suspected` → `known`), never instant.
- **Other trapped players.** Guild leaders, PKers, min-maxers, the ones who gave up. They see their own screens; they can lie about their level. Use `FACTIONS.md` for guilds and REP-01 standing between them.
- **Party members.** Companions (PARTY-01..05) have loyalty and personal quests, not just a role in the build. A tank with a `quest` of their own is a person.

---

## Optional Presets

```
litrpg_entry: trapped      # or: reborn
litrpg_screens: light      # or: full
```

- **`trapped`** — a full-dive game becomes a prison. Thousands logged in, nobody logs out. Survival, guild politics, the question of who did this and whether the bodies outside are still breathing. Death is usually real.
- **`reborn`** — the hero dies (or wakes) inside a game they played for years: same maps, same bosses, but the NPCs are alive and the hero is level 1. Their meta-knowledge is of *mechanics* (drop rates, hidden classes, boss patterns), kept as `KNOWLEDGE.md` rows that may be `false` — the world has drifted from the version they knew.
- **`light`** — one System line per scene, numbers only on request (`/character`, `/quests`).
- **`full`** — framed status windows on level-ups, quest offers and drops; the voice is part of the comedy and the dread.

**Content ceiling.** `standard`: monsters bleed, deaths land, PKers are menacing. `mature-18` delivers this genre's extremes: graphic monster kills and dismemberment, body horror of a world that renders pain at 100 %, permadeath with bodies left in the field, NPCs tortured by players who think they are not real, slave markets for "unregistered" NPCs, and the despair of the long trapped years. Desire may be charged and adult (adult characters only); any sex scene fades to black per `integrity.md §7`.

---

## Tropes to Embrace and to Avoid

**Embrace:** a hidden class nobody chose, a "useless" skill that combos into something absurd, the System's dry comments, a loot drop that changes a plan, a raid boss that teaches by killing, NPCs who prove they are people, the economy players break and the NPCs who pay for it.

**Avoid:** stat dumps every scene, levels gained by narration, the hero as an unexplained cheat with no cost, NPCs as furniture, loot inflation that breaks LOOT-06's cap, and a System that explains the whole mystery in chapter one.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero farms the goblin warren for the third day running. On the fourth, the System line changes: "[Goblin Scout defeated. Experience reduced: Repetitive Kill.]" A goblin child watches from behind a rock and runs. Nothing has happened yet; the hero has been told the game is noticing.

**Hard move (consequence).** The hero kept farming. The warren's chief, now a named NPC with a `rivalry` front `front:warren-revenge` at `stage: feud`, leads a raid on the starter village at night. The quest `quest:defend-millbrook` is posted with a deadline at dawn; the innkeeper who sold the hero healing draughts is among the missing. The move is committed with a `[Tnnnn]` and shown; the hero chooses: defend, pursue, or bargain with the chief.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Brisk fights and clean System lines; room for a dry joke. |
| `scene_length` | `standard` | Grind scenes short, boss scenes full. |
| `content_rating` | `standard` | Real peril and loss; raise to `mature-18` for "die in the game, die for real" grimness. |
| `tracks` | `{ health: 5, mana: 5 }` | The HP and MP bars every status window shows. |
| `mortality_mode` | `STANDARD_RISK` (trapped) or `RARE_AND_TELEGRAPHED` (reborn) | Trapped worlds earn their dread with real death. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** mythic (scale x10: a city / a mountain)
- **roles:** common words only (STR, DEX, INT, WIS... already map)
- **pools:** health = vital · mana = power · stamina = stamina
- **ladder:** F, E, D, C, B, A, S (`realm:` on `CHARACTER.md`; ranks 0–5 restart in each realm, each realm doubles scale)
- **tests:** class advancement · guild rank exam
- **learning:** skill books · skill runes · trainers
- **finds:** loot · cores · gold

---

## Cross-References

- `systems-quests-loot.md` — QUEST-01..06, LOOT-01..07, CLASS-01..03, TAG-01..04.
- `systems-world.md` — DUN-01..05 dungeons, CODEX-01..03 bestiary. `systems-trade-party.md` — REP-01..03, PARTY-01..05.
- `state-files/checkpoint-and-character.md` — `## Skill tree`, `## Progression`, `## Death profile`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses. `state-files/engine-ledgers.md` — `## Story fronts`, `## Hidden facts`.
- `living-world.md` — C2c personality gating, C4 genre mentality. `integrity.md` — §7 content rating.
- Related lenses: [`system-apocalypse.md`](./system-apocalypse.md) (the game comes to Earth), [`xuanhuan.md`](./xuanhuan.md) (a visible power ladder without screens), [`isekai.md`](./isekai.md), [`transmigration.md`](./transmigration.md), [`shonen.md`](./shonen.md).
