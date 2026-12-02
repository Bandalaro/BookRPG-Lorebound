# NPC Hero Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: npc-hero` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The npc-hero lens covers **"I'm just a background character"**: the hero is the innkeeper's daughter, gate guard number three, the classmate with no lines, the goblin-cave villager the real heroes ride past. Somewhere a *main cast* is living the big story — the chosen one, the prince, the rival genius — and the world is arranged around them. The hero is not. They refuse the script anyway: they get in the way, get involved, get noticed, and find that the "main plot" is full of people who were never asked either. The lens leans on **NPC↔NPC story fronts** (the main cast's arcs run without the hero, LIVE-04), **`GM_SECRET.md ## Hidden facts`** (the shape of "the script" the world is pulling toward), **`## Identity` `profession` / `status`** (an ordinary life with ordinary obligations), and **QUEST-05 hero rank** (the big jobs are visible and out of reach). No new mechanics: being "unimportant" is just low rank, low standing and a world that does not wait.

**How it differs from its siblings.** *Transmigration* ([`transmigration.md`](./transmigration.md)): the hero **read the story** and holds its map. *NPC hero:* the hero usually **did not**; what they have is the sense that a story is happening *over their head*, and a life too small for anyone to have planned. The tension is not foreknowledge but **visibility**: every step toward the main stage costs the safety of being nobody.

---

## Pacing

NPC Hero runs on **errand → brush with the plot → noticed → stake a claim**:

1. **Errand** — ordinary work with ordinary stakes: deliver the bread, mend the gate, pass the exam nobody watches. The Director makes the small life vivid and worth keeping.
2. **Brush with the plot** — the main story passes through: the chosen one buys rope at the hero's stall, a demon general burns the next village, the prince's duel spills into the market. The hero sees a piece of it, from the wrong angle.
3. **Noticed** — the hero acts where an extra "shouldn't": warns a doomed side character, picks up the dropped letter, answers the villain back. Someone important now knows their name, for good or ill.
4. **Stake a claim** — the hero commits to a piece of the big story on their own terms: saves the village the heroes wrote off, out-thinks a plot the main cast missed, or walks away and builds something the main plot never touches.

**Key discipline:** the main cast is never a cutscene. They have their own scenes off-screen; the hero learns of them as an extra would — rumours, wanted posters, a crater where the tavern was. And the hero's small life is **never filler**: the Director gives the bakery, the shift roster and the neighbour's feud the same weight as a coronation.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The main cast's story runs without the hero | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`), worked NPC-vs-NPC front (LIVE-04) | The chosen one's quest, the prince's betrothal and the rival's grudge are fronts whose actors are all NPCs. They tick per cadence whether the hero acts or not; matured fronts reshape the hero's town as fallout. |
| "The script" | `GM_SECRET.md ## Hidden facts` (class: gm-secret) and `## Arc objective` | The Director keeps a secret outline of what the world is pulling toward ("the hero-academy falls at midwinter"). Unlike transmigration, the hero does not hold it; they infer it from what they see. Never shown. |
| Being nobody | `systems-quests-loot.md` QUEST-04, QUEST-05 | Hero rank starts at 1; a posting above rank + 1 can be seen, not taken. The dragon bounty is pinned right there on the board. Climbing rank is the slow, honest way onto the main stage. |
| Standing with the powerful | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The guild, the royal house and the hero party's patrons start neutral or below; REP-03 gates their doors. One act that matters moves a faction a full step; REP-02 means fame builds over days, not one scene. |
| An ordinary life with weight | `CHARACTER.md ## Identity` `profession`, `status`; `systems-pastimes.md` HOME-01..04 | The hero's job, rent and family are real obligations. A shop that must open, a shift that must be worked, a debt owed (HOME-03) are the first things the main plot threatens. |
| Main-cast bonds | `RELATIONSHIPS.md` axes (`state-files/world-and-belief.md`); `living-world.md` C2, C2c | The chosen one starts with no edge toward the hero at all. Each meeting moves real numbers; a main-cast member who comes to respect an extra is earned, never scripted. |
| Who knows the hero exists | `KNOWLEDGE.md` statuses `confirmed \| known \| suspected \| rumor \| false` | The villain's ignorance of the hero is armour. Once the hero acts openly, record who now holds `known` facts about them; anonymity, once spent, does not come back. |
| The extra's own arc | `living-world.md` C5b character arc engine; C0 forward motion | The hero's change is the story the "real" plot never wrote. C0 still applies: every turn the world moves, including the hero's small corner of it. |
| Plot fallout lands on extras | `CAMPAIGN.md ## Death profile` `mortality_mode` | Extras die in the main cast's battles. Telegraph it; the hero standing in the blast radius is how the story gets personal. |

---

## NPC Emphasis

- **The main cast is human-sized up close (C2c).** The chosen one is exhausted and nineteen; the genius rival is cruel to waiters; the saintly princess remembers every servant's name. Show them through how they treat people who "don't matter".
- **Fellow extras are the hero's people.** The gossiping laundress, the guard who hates his captain, the apprentice who also failed the entrance exam. They have needs (C2d), lives and grudges, and they become the hero's crew.
- **The powerful do not notice — until they do.** Nobles look past the hero; the villain's lieutenant kills extras without breaking stride. The first time someone powerful *looks at* the hero should land like a blade.
- **The world resists the upstart (C4).** Class, rank and custom say an extra does not speak to a prince. NPCs judge the hero by their station; the setting pushes back on every step above it.
- **Not everyone wants the hero to rise.** A parent who wants them safe, a friend who liked them small, a main-cast member who resents the nobody who saved them.

---

## Optional Presets

```
npc_awareness: sensed     # or: aware | blind
npc_station: commoner     # or: servant | minion | classmate
```

- **`sensed`** — the hero feels the world bending around someone else (luck that favours the chosen one, events that "should" happen) but has no story to read. Default.
- **`aware`** — the hero knows outright they are a side character in a story-shaped world (a game's NPC, a novel's extra). Pairs with a light `canon_form` touch from transmigration, but the hero still lacks the plot.
- **`blind`** — no meta at all; a grounded "little people of the epic" campaign.
- **`npc_station`** — what kind of extra: `commoner` (villager, shopkeep), `servant` (in the main cast's household), `minion` (low rank in the villain's army — pairs with [`dark-lord.md`](./dark-lord.md) from the bottom), `classmate` (the academy extra — pairs with [`academy.md`](./academy.md)).

**Content ceiling.** At `standard`, the main plot's violence reaches the hero as blood on the cobbles and a neighbour who does not come home. At **`mature-18`** this lens delivers **the epic seen from the ground**: villages razed as collateral and walked through after, extras butchered in the hero's battles, the minion's-eye view of a massacre ordered from above, executions of "nobodies" nobody records, crude barracks and gutter talk, and adult desire between extras — or an extra and a main-cast lead — written to the door and faded per `integrity.md §7`. Sexual violence stays off the page; no under-18 classmate is ever in a romantic or sexual frame.

---

## Tropes to Embrace and to Avoid

**Embrace:** the hero who sells the chosen one their sword, the side character who survives because nobody bothered to kill them, the main cast's grand speech overheard from the kitchen, the extra who solves what the heroes missed, a wanted poster with the wrong face, "nobody writes songs about the people who rebuilt the bridge".

**Avoid:** the hero secretly being the real chosen one (unless the player steers there and earns it), a main cast reduced to fools so the extra looks good, a hero who outranks everyone by mid-campaign, and treating the small life as a waiting room.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero, a dockside net-mender, finds a sealed letter dropped by the knight escorting the chosen one. It bears the royal crest and smells of lamp oil. That evening two men in plain coats ask along the docks who found "a lost paper". Nothing has happened yet; the hero has been shown the door into the plot, and the price of opening it.

**Hard move (consequence).** The hero kept the letter and read it. The NPC-vs-NPC front `front:regent-coup` advances, and the plain-coated men now hold a `suspected` belief naming the net-mender. Her foreman's shop is searched and his `fear` edge toward her climbs; the chosen one's party, two streets away, does not know any of this. The move is committed with a `[Tnnnn]` and shown; the hero chooses: burn the letter, take it to the chosen one, or sell it to the regent's enemies.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | The gap between epic and everyday reads best in a framed, wry voice. |
| `scene_length` | `standard` | Room for a vivid small life and the plot crashing into it. |
| `content_rating` | `standard` | The main plot hurts the people around it. `mature-18` shows the epic's collateral in full (see the content ceiling above); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ notice: 0, roots: 5 }` | Notice climbs as the powerful learn the hero's name; roots fall as the small life is spent to get there. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` (LIVE-04 NPC-vs-NPC fronts), `## Hidden facts`, `## Arc objective`.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `KNOWLEDGE.md` statuses, `FACTIONS.md`.
- `systems-quests-loot.md` — QUEST-04/05 rank. `systems-trade-party.md` — REP-01..03. `systems-pastimes.md` — HOME-01..04.
- `living-world.md` — C0 forward motion, C2c personality gating, C2d desperation, C4 genre mentality, C5b character arc.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`transmigration.md`](./transmigration.md) (the hero who has the map), [`villainess.md`](./villainess.md), [`shopkeeper.md`](./shopkeeper.md), [`slice-of-life.md`](./slice-of-life.md), [`academy.md`](./academy.md).
