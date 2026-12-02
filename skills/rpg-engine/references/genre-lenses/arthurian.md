# Arthurian Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: arthurian` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The Arthurian lens covers the matter of Britain: a high king and his round table, knights errant on quests, enchanted forests, the Lady of the Lake, Merlin's prophecies, Morgan's schemes, the Green Knight's game, and the Grail that only the pure may see. Its true subject is **chivalry and its failure**: an ideal so high that every knight falls short of it, a fellowship that breaks from within, and a golden age doomed by love, pride and a son's grudge. The legend is public domain (Malory, the French romances, the Welsh tales, the Gawain poet), so its figures may appear by name; the hero is usually a new knight, squire or lady of the court, and the GM may also run the cycle in an original realm with its own names. The lens leans on **vows as character** (`personalities.md` `flaws/weaknesses`, `obligation` Dependencies), **court standing** (`FACTIONS.md`, REP-01), **`respect` and `affection` axes** (honour and forbidden love), **`rivalry` fronts** (the feuds that break the table), and **the Grail as `## Arc objective`**. No new mechanics.

---

## Pacing

Arthurian runs on a **vow → errantry → test → reckoning** cycle, set inside a larger rise and fall:

1. **Vow** — at a feast, a knight swears: to follow the white hart, to answer the challenger, to find the Grail, never to refuse a lady's boon. The vow is the quest.
2. **Errantry** — the knight rides alone into the forest. Adventures find them: a castle with a strange custom, a damsel with a grievance, a knight who guards a ford and fights all comers.
3. **Test** — the adventure tests a virtue, not a sword arm: courtesy, chastity, honesty, mercy, loyalty. The Green Knight's game is won or lost on a hidden girdle, not a blow.
4. **Reckoning** — the knight returns to court and tells the tale truly, or lies. Honour rises or falls; the table remembers.

Over the whole campaign the **golden age decays**: early books are feasts and marvels; middle books bring the first cracks (a secret love, a slain kinsman, a feud); late books bring the Grail quest that empties the table and the war that ends it. The player may slow or redirect the fall; they should feel it coming.

**Key discipline:** **the ideal is real and nobody meets it fully.** Never mock chivalry; never pretend anyone embodies it perfectly. The drama is the gap between the vow and the knight.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Vows as character | `personalities.md` hero/NPC profiles, `flaws/weaknesses` (e.g. `oath-bound`) | A knight's vows go in the profile as binding flaws: never refuse a boon, never strike an unarmed foe, never lie to the king. They create the dilemmas; the player decides when one breaks. |
| Debts of honour | `### Dependencies` `obligation` type (`state-files/world-and-belief.md`) | A boon granted, a life spared, a lady's favour worn: each is an `obligation` Dependency that can be called in at the worst moment. |
| Honour at court | `FACTIONS.md` and `systems-trade-party.md` REP-01..03 | The court, the great houses, the Grail order and the fey are factions. A true tale told at the feast raises standing; a lie discovered or a broken vow drops it, and REP-02 means disgrace builds over days. |
| Honour and forbidden love | `RELATIONSHIPS.md` `respect`, `affection` and `obligation` axes | Love for a liege's spouse, loyalty to the king: high `affection` against high `obligation` on the same triangle is the engine of tragedy. Track it honestly; the player chooses. |
| The feuds that break the table | `GM_SECRET.md ## Story fronts` `rivalry` tag, `stage:` `competition` → `feud` → `vendetta` | Kin-feuds between houses (a slain brother, a slain mother) climb the ladder. A `vendetta` at the round table splits it. |
| The doom of the realm | `## Story fronts` (clock, `matures at >= max`) | Morgan's scheme, a bastard son's ambition, a secret love about to be exposed: long fronts that tick toward the fall. |
| The Grail | `GM_SECRET.md ## Arc objective`; `living-world.md` C5 knowledge firewall | The Grail is the campaign's dramatic question, seen only by the worthy. Its nature and the test of worthiness stay hidden in `GM_SECRET.md` and are learned through play, never explained. |
| Merlin's prophecies | `GM_SECRET.md ## Hidden facts`; `KNOWLEDGE.md` belief `status` | Prophecy arrives as riddle and `rumor`; its meaning is `gm-secret`. It names what will happen, never how the hero meets it. |
| Arms and marvels | `systems-quests-loot.md` LOOT-01..07 and TAG-04 INVOKE | A sword from the lake, a scabbard that stanches wounds, a girdle that turns blades. Each has a tag and a condition; misuse is a betrayal of its giver. |
| Feudal mindset | `living-world.md` C4 genre mentality | Rank, lineage, oaths and Christian-era piety sit beside the old faerie world. Courtesy is law; shame is worse than death. |

---

## NPC Emphasis

- **The great figures are flawed humans.** Arthur is just and blind to what is under his roof; Lancelot is the best knight and a traitor in love; Gawain is courteous and vengeful; Guinevere is a queen with her own will and politics; Mordred has a real grievance. Voice them through their contradiction (C2c).
- **Ladies are actors, not prizes.** Enchantresses, queens, hostages, quest-givers who test knights and judge them. A damsel with a grievance often knows more than the knight.
- **Morgan and Merlin play long games.** Both are wise, both are partial. Neither is a cartoon; both want the realm to go a certain way and use knights as pieces.
- **Challengers have customs.** The knight at the ford, the giant at the castle, the hag at the crossroads: each enforces a strange law the hero must learn and answer, often with courtesy rather than steel.
- **Faith is sincere.** Hermits, holy men and the Grail order speak with real devotion. Treat it seriously, as `mythic.md` asks of every faith.

---

## Optional Presets

```
arthurian_era: rising       # or: high-table | grail-quest | fall
arthurian_setting: legend   # or: original
```

- **`rising`** — the young king unites the land: battles, the founding of the table, wonder everywhere.
- **`high-table`** — the golden age: errantry, tournaments, courtly love, the first cracks.
- **`grail-quest`** — the table scatters on the holy quest; visions, tests of purity, many do not return.
- **`fall`** — the secret is out, the feud is war, the last battle comes. Tragic register.
- **`arthurian_setting: original`** — the same cycle in an original realm with new names (a high king, a fellowship, a sacred vessel).

**Content ceiling.** At `all-ages`: tournaments, quests and marvels; peril and death offstage but felt. At `standard`: joust and melee with blood, a beheading game, grief at the bier, courtly love with charged glances and a kiss. At **`mature-18`** this lens delivers **the legend at its most brutal and passionate**: the last battle where kin hack kin to pieces and a king and his son kill each other, beheadings that do not stay clean, the slaughter in the queen's chamber, burnings at the stake, a hermit's mortifications, the Wasteland's famine, giants who eat captives, and the adulterous love that dooms the realm written with full desire — the secret meetings, the risk, the morning after — up to the fade (`integrity.md §7`). Squires and pages under 18 never appear in a romantic or sexual frame; sexual violence is never on the page; holy objects are never desecrated for shock.

---

## Tropes to Embrace and to Avoid

**Embrace:** the vow at the feast, the white hart, the knight at the ford, the beheading game, the lady's favour, the castle with a custom, the true tale told at court, the Grail seen by the worthy, love against loyalty, the round table cracking, and the king who will return.

**Avoid:** chivalry as a joke, knights who are simply good or simply bad, ladies as trophies, a Grail that is explained, prophecy that railroads, and battles won by numbers alone instead of by virtue tested.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** At Pentecost the hero swore before the king to grant any boon asked of them within the year. Tonight, on the third day of riding, a lady in grey waits at the bridge with a covered basket and the hero's name already on her lips. The knight who rode with them, Sir Corvain, has quietly turned his horse away. Nothing has happened yet; the hero has been told the vow is about to be tested.

**Hard move (consequence).** The hero hesitated, then agreed. The lady asks for Sir Corvain's head; he slew her brother. The hero's `oath-bound` vow and their `obligation` Dependency to the lady now pull against high `respect` toward Corvain, and the `rivalry` front between their houses steps to `stage: feud`. The move is committed with a `[Tnnnn]` and shown; the hero chooses: keep the vow and do it, break the vow and carry the shame to court, or find the letter of the vow that saves them both.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | The romance voice: banners, forests, feasts, grief. |
| `scene_length` | `standard` or `cinematic` | Errantry breathes; jousts and the last battle earn the long mode. |
| `content_rating` | `standard` | Blood and courtly love; `mature-18` for the brutal last battle and full passion. Sexual content always fades per `integrity.md §7`. |
| `## Death profile` `mortality_mode` | `RARE_AND_TELEGRAPHED` | Knights die for meaning, not attrition; `STANDARD_RISK` in the `fall` era. |
| `story_type` | `golden-fleece` or `institutionalized` | The quest that changes the knight; or a fellowship to serve, flee or break. |
| `tracks` | `{ honour: 5, doom: 0 }` | Honour spent and earned; doom rising as the golden age cracks. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `personalities.md` — hero and NPC profiles, `flaws/weaknesses`.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies`, `KNOWLEDGE.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`, `## Arc objective`.
- `state-files/checkpoint-and-character.md` — `## Death profile`, `story_type`, `tracks`.
- `systems-trade-party.md` — REP-01..03. `systems-quests-loot.md` — LOOT-01..07, TAG-04.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5 knowledge firewall.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`mythic.md`](./mythic.md) (respect rules for faith), [`fairy-tale.md`](./fairy-tale.md) (folklore logic), [`fantasy.md`](./fantasy.md), [`political-intrigue.md`](./political-intrigue.md), [`romance.md`](./romance.md).
