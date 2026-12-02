# Military Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: military` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The military lens tunes Director emphasis for war stories: the chain of command, the unit as a family, logistics and morale, and the cost of orders. It leans on a campaign story front, the `obligation`, `respect` and `trust` axes, `tracks` for morale and supply, and the `FACTIONS.md` split between the hero's side and the enemy. No new dice, no new state, no core-loop change. Violence is governed by `integrity.md` §7 and `content_rating`.

---

## Pacing

Military campaigns run on an **orders → march → contact → cost → rest** cycle.

1. **Orders** — the objective arrives from above, with partial information and a deadline. The hero learns what is asked and not why.
2. **March** — waiting, travel, weather, rations, boredom. Most of war is this. Use it to deepen the unit through small talk and small failures.
3. **Contact** — the engagement. Brief, chaotic, with limited information. Resolve through `resolution.md`; let a good plan matter more than a good roll.
4. **Cost** — the unit takes losses. Someone is wounded, someone breaks, someone does something they will not discuss. Never let an engagement pass without a real cost.
5. **Rest** — the quiet after. Letters, graves, a shared meal. Then new orders.

**Key discipline:** the cost must land on named people. A thousand anonymous soldiers are a statistic; the one the hero shared a canteen with is the war.

---

## Engine Hooks

| Hook | Tuning |
|---|---|
| **Campaign story front** | A front in `GM_SECRET.md` such as `front:the-push` (`clock: 0/8`, `tag: —`) tracks the larger operation, advancing per `state-files/engine-ledgers.md` Story fronts as the enemy moves, supplies run out, or the line shifts. It continues whether or not the hero's unit is involved. |
| **Morale and supply `tracks`** | `CAMPAIGN.md` `tracks` (e.g. `morale`, `supply`) hold numeric `name=value/max` values in `STATE.md`. Hardship, losses and bad orders lower morale; victory, rest and a trusted officer raise it. At zero the unit fails to hold. |
| **`respect` and `obligation` axes** | `RELATIONSHIPS.md` `respect` governs whether orders are followed in earnest; `obligation` captures debts of life. A commander with `respect` can ask more than one without. |
| **`trust` within the unit** | `trust` between soldiers decides who covers whom. Build it through shared hardship and break it through a failure or a hidden choice. |
| **`FACTIONS.md` sides** | The hero's army, allies and the enemy are `FACTIONS.md` entries with standing. Command politics (a rival officer, a rear-echelon staff) live here as well as on the field. |
| **Dependencies** | `protection` and `material` in Dependencies (`state-files/world-and-belief.md`) model who relies on whom: a wounded man on his friend, a unit on a supplier. |

---

## NPC Emphasis

Per C2, C2d and C4, soldiers are people first and roles second.

- **The sergeant is the unit's spine.** Practical, tired, and loyal downward. They give the hero the truth the officers will not.
- **Every soldier has a home.** Give each named member one small, human detail (a name they write to, a thing they miss). Do not announce it; let it slip.
- **Officers are under their own orders.** A commander who sends the unit into a bad position may be obeying a worse order. Let the hero see the pressure from above before judging.
- **Breaking is realistic.** A soldier with sustained high `need: emotional` (C2d) may freeze, desert, shoot an officer or do something terrible to a civilian. Show it fully as a cost of war, not as a plot twist.
- **The enemy has faces.** Prisoners, the wounded or a captured letter humanise the other side without softening the stakes.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field, before `LOCKED: true`):

```
military_tone: grounded   # or: heroic | grim
```

- **`grounded`** — realistic hardships and boredom, competent leadership with human flaws. Victory is partial and bought.
- **`heroic`** — clear lines, stirring set pieces and rousing courage, with real losses. Suits epic fantasy or space-opera war.
- **`grim`** — attrition, moral injury and orders no one should have to give. Fits `mature-18`, shown without flinching: a friend holding his guts in, a man burning in a vehicle, shell-shock, a village massacred and the unit that did it (maybe the hero's), executions of prisoners, rot in the trenches. Atrocity is shown through what it does to people; the point is cost, never glory.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — Story fronts (the campaign clock).
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, Dependencies, `FACTIONS.md`.
- `living-world.md` — C2 NPC autonomy, C2d desperation override, C4 genre mentality.
- `resolution.md` — combat and tactical resolution.
- `integrity.md` — §7 for violence and sexual content.
- Related lenses: [action.md](action.md), [science-fiction.md](science-fiction.md), [survival.md](survival.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the quiet before):**
> The cook has stopped singing. Nobody remarks on it. Down the line, three men are checking the same strap on the same rifle, and the sergeant has not yelled at any of them.

**Hard move (the order and its price):**
> The runner gives you the paper. Hold the bridge until dark. You read it twice, then once more for the line that is not there: the one about relief. When you look up, Tam is already counting how many bullets he has left, and he has noticed you noticed.

The soft move lets the player feel the dread of a unit that knows. The hard move turns an order into a choice with a face.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `noir` | Plain, physical prose carries fatigue and loss better than spectacle. |
| `scene_length` | `standard` | Marches and rests deserve space; engagements stay short. |
| `content_rating` | `standard` (heroic) or `mature-18` (grim) | Standard: men die on screen, wounds bleed, grief is real. `mature-18`: graphic combat wounds and field amputations, war crimes and their witnesses, profanity of the barracks, leave-town desire and the morning after (fades per `integrity.md §7`). Weapons and explosives stay cinematic, never a method. |
| `tracks` | `{ morale: 6, supply: 6 }` | Visible morale and supply mirror the unit's fragility. |
