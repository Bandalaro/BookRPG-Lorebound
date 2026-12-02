# Yokai Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: yokai` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The yokai lens tunes Director emphasis for campaigns set where the spirits of Japanese folklore live beside people: a mountain village with a fox shrine, a Heian capital where court diviners read the stars, an Edo post town on the night road, a modern city whose alleys still hold old things. The hero is an exorcist, a diviner, a shrine keeper, a spirit-touched child grown up, or a human who signed a contract with something not human. The lens leans on **contracts as Dependencies with true names in gm-secret**, **shrines, bureaus and yokai clans as factions**, **the bestiary as a knowledge climb** (`systems-world.md` CODEX-01..03), **festival days on the calendar**, and **sound and silence** (D5.1). No new mechanics.

---

## Respect Rules (always on with this lens)

Shinto and Japanese Buddhism are living traditions. This lens follows the Respect Rules in [`mythic.md`](./mythic.md) in full:

1. **Kami are treated with dignity.** Great kami, and above all the most widely worshipped (Amaterasu and her peers), are vast, ambiguous or testing powers, never petty villains or jokes. Local kami may be stern, wrathful or wronged, always with reasons.
2. **Yokai and oni may be villains.** Oni, man-eating spirits, vengeful ghosts and tricksters carry the outright villainy; that is what the folklore gives them. A yokai pretending to be a kami is a fine villain; the real kami it impersonates is not mocked.
3. **Rituals are real to the people who keep them.** Purification, offerings, prayers and shrine etiquette are shown sincerely and work in the fiction because the world honours them. Never ridicule a rite, a priest or a believer.
4. **No sexualised kami, no desecration for shock.** This holds at every `content_rating`.
5. **Original names.** Invent shrines, villages, clans and spirits; draw on folklore types (kitsune, tengu, kappa, oni, yurei, tsukumogami) without copying any one story's characters.

---

## Pacing

Yokai runs on a **disturbance → reading → bargain or rite → price → season** cycle:

1. **Disturbance** — a well that sings at night, a bride who never arrived, rice that rots in one field only. Begin small and local.
2. **Reading** — the hero learns what kind of spirit this is and what it wants: a slight it suffered, a promise someone broke, hunger. Folklore has rules; reading them correctly is the main skill of the genre.
3. **Bargain or rite** — the hero chooses: pacify it with the right offering, bind it with talismans, cut it down, or strike a contract. Each works on some spirits and insults others.
4. **Price** — something is owed: a name given, a year of life, a promise to return, defilement that clings. Spirits always collect.
5. **Season** — time turns. Festivals, the Bon nights when the dead come home, the first snow. Old debts come due on the days the calendar says.

Etiquette is drama. Entering a shrine wrongly, eating at a spirit's table, giving a true name: small acts carry the genre's biggest consequences.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Contracts with spirits | `### Dependencies` (`obligation` type) in `state-files/world-and-belief.md`; `GM_SECRET.md ## Hidden facts` | A familiar spirit or a bargain is an `obligation` Dependency both ways. The spirit's true name, its real price and the loophole sit in `## Hidden facts`. Learning a true name is earned in play and changes the balance of the contract. |
| Shrines, bureau, clans | `systems-trade-party.md` REP-01 / REP-02 / REP-03, `FACTIONS.md` | The local shrine, the court bureau of diviners, a temple, and yokai clans (a fox household, a tengu mountain) are factions. A rite done well is "honored"; a spirit slain on clan land is "outraged". REP-03 gates who will teach the hero. |
| The bestiary | `systems-world.md` CODEX-01 (`lore` / `beast`), CODEX-02 | Each spirit type is a codex entry whose sections (weakness, appeasement, origin) unlock only from the hero's own `KNOWLEDGE.md` rows. A village rumour unlocks a section as rumour, sometimes wrong. |
| Spirit sight | `KNOWLEDGE.md` `character-known` / `actor-known` split | Villagers who cannot see spirits hold `rumor` rows ("the old well is unlucky"); the hero holds `known`. Each acts on what they own, so the hero is often disbelieved. |
| Festival days | `systems-world.md` CAL-01 (`kind` `holy` / `festival`), CAL-02 `shifts` | Bon, the autumn festival and a shrine's own day are almanac events. On those days NPC routines shift and the boundary thins: the Director schedules returns of the dead and debts coming due here. |
| Talismans and rites | `systems-quests-loot.md` TAG-01 `faith`, `arcane`, `lore`; TAG-04 INVOKE; `CHARACTER.md ## Skill tree` | Exorcism and divination are skills tagged `faith` / `arcane`; folklore knowledge is `lore`. Named techniques (a binding seal, a purifying chant) are skill-tree nodes unlocked at rank. |
| Defilement | `CAMPAIGN.md tracks`, `resolution.md` §5 | Suggested track `purity`. Contact with death, broken taboos and blood on sacred ground lower it; rites at a shrine restore it. Low purity draws hungry spirits and closes shrine doors. |
| Yokai feuds | `## Story fronts` `tag` `rivalry`, stage ladder (`state-files/engine-ledgers.md`) | Two clans fighting over a mountain pass is a `rivalry` front that ticks whether the hero acts or not. |
| Old-world mentality | `living-world.md` C4 genre mentality | People reason by obligation, face, purity and pollution, debt to ancestors. A modern hero's scepticism earns no respect from a village priest or a thousand-year-old fox. |
| Sound and silence | `prose-craft.md` D5.1 | Cicadas that stop, a temple bell with no ringer, geta on stone behind the hero. Spirits announce themselves through sound and absence first. |

---

## NPC Emphasis

- **Spirits keep their nature.** A kitsune bargains and tricks, a kappa keeps its strange courtesy, an oni hungers, a yurei is bound to its wrong. Voice each through its want, and let its rules be learnable. C2c gating decides whether a proud mountain spirit ever asks a human for help.
- **The contracted spirit is a partner, not a pet.** It has its own aims, a past with other humans, and limits it will not cross. It may love the hero; it may be waiting for the contract to end.
- **Priests and diviners are competent.** Shrine keepers and court diviners know real things; treat their authority sincerely even when they are rivals or wrong.
- **Villagers live with spirits.** They leave offerings, avoid certain paths, and blame the outsider when things go wrong. Their fear is reasonable.
- **Villains have folklore reasons.** An oni lord avenging a slaughtered clan, a vengeful ghost wronged in life, a fox who wants the shrine that was hers. Grievances can be learned and sometimes answered.

---

## Optional Presets

```
yokai_era: edo           # or: heian | modern
yokai_role: exorcist     # or: diviner | shrine-keeper | contracted
```

- **`heian`** — court intrigue, diviners reading stars and directions, curses as politics.
- **`edo`** — post towns, night roads, travelling exorcists, ghost stories told by candle.
- **`modern`** — spirits in convenience stores and train tunnels; old shrines among towers; few still see.
- **`exorcist`** — the hero hunts and binds; combat and rites lead. **`diviner`** — reading omens and directions; investigation leads. **`shrine-keeper`** — one place, its kami, its community; slice-of-life with teeth. **`contracted`** — the hero is bound to one powerful spirit; the relationship is the campaign.

**Rating ceiling.** At `standard`, spirits kill: a traveller found drained, a curse that withers a child's family, an oni's club on screen. At `mature-18`, yokai delivers folklore at its cruellest: oni devouring villagers in anatomical detail, a vengeful ghost's murder shown in flashback with its full violence, curses that rot a body from the inside, human sacrifice demanded by a yokai posing as a mountain god (the impostor, never a real kami), cursed objects that wear their owners, a hero whose contract costs a loved one's life, and fox or spider women (adult) whose seduction of adult men runs to the door and fades per `integrity.md §7`, often as the lure before the kill. The Respect Rules hold at every rating.

---

## Tropes to Embrace and to Avoid

**Embrace:** names with power, offerings and their exact forms, a spirit's strange politeness, a hundred-tale night, the lantern procession, an object that wakes after a hundred years, the kindly spirit who is still dangerous, a debt repaid generations later.

**Avoid:** yokai as interchangeable monsters, rituals as props, Shinto or Buddhism mocked, great kami written as petty villains, a hero who ignores etiquette without cost, and folklore names lifted from one famous story.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The innkeeper at Shirasagi Crossing sets a second bowl of rice beside the hero's tray and says nothing. When asked, she answers, "For the one walking behind you." The cicadas outside have stopped. The hero has heard geta on the road since the last bridge.

**Hard move (consequence).** The hero refused the spirit its name-gift at the bridge and walked on. On the Bon night (a CAL-01 `holy` event), it collects: the hero's contracted fox, Koyomi, is bound by an older debt and cannot interfere. The spirit takes the innkeeper's voice, committed with a `[Tnnnn]`; the village shrine's standing toward the hero falls to "angered". The hero chooses: bargain at the bridge, seek the spirit's true name in the temple records, or ask the fox clan for help at their price.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` (dread) or `manga` (action exorcist) | Literary for ghost stories and D5.1 sound; manga for talisman battles. |
| `scene_length` | `standard` | Room for etiquette and readings without slowing the hunts. |
| `content_rating` | `standard` or `mature-18` | `mature-18` = oni devouring, rotting curses, sacrifice to impostor gods and seductive spirits faded at the door (see Rating ceiling). Respect Rules at every rating; sexual content fades per `integrity.md §7`. |
| `tracks` | `{ health: 5, purity: 5 }` | The body and the defilement spirits feed on. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- [`mythic.md`](./mythic.md) — Respect Rules (binding here); gods and kami as characters.
- `state-files/world-and-belief.md` — `### Dependencies`, `KNOWLEDGE.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `systems-world.md` — CODEX-01..03, CAL-01..03. `systems-quests-loot.md` — TAG-01..04. `systems-trade-party.md` — REP-01..03.
- `living-world.md` — C2c, C4. `prose-craft.md` — D5.1 sound. `integrity.md` — §7 content rating.
- Related lenses: [`supernatural.md`](./supernatural.md) (the unseen intrudes; yokai adds folklore rules and contracts), [`horror.md`](./horror.md), [`urban-fantasy.md`](./urban-fantasy.md) (for `modern`), [`wuxia.md`](./wuxia.md).
