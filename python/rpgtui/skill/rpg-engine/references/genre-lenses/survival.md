# Survival Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: survival` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The survival lens tunes Director emphasis for campaigns where the environment is the antagonist: cold, hunger, thirst, injury and distance. It leans on resource `tracks`, inventory and `need:` pressure, a hazard story front, and the `material` Dependency. No new dice, no new state, no core-loop change. The world's pressure is steady and fair; it does not cheat.

---

## Pacing

Survival runs on a **need → effort → setback → small victory** cycle.

1. **Need** — name what is short: water, heat, food, a way across. The hero always knows the next problem.
2. **Effort** — the hero works the problem. Scenes are procedural and sensory: building the fire, rationing, reading the weather, choosing the route.
3. **Setback** — the plan costs something. A tool breaks, rain ruins the fire, an injury slows the day. The Director spends supplies by committed delta only.
4. **Small victory** — a warm shelter, a found spring, a trap that works. The reward is relief. Let it be felt, then raise the stakes.

**Key discipline:** hard choices, not hopeless ones. Never let the environment decide alone; every dire situation should offer the hero a real, costed option (go now and be hurt, or wait and be hungry). Fair difficulty means no reward famine.

---

## Engine Hooks

| Hook | Tuning |
|---|---|
| **Resource `tracks`** | `CAMPAIGN.md` `tracks` hold numeric `name=value/max` values in `STATE.md` (e.g. `warmth`, `water`, `food`). They drain with time and effort and are restored by action. Fair: tell the player the rate. |
| **Inventory pressure** | The hero's inventory (`/inventory`) lists what they carry. Supplies run low and tools break (`living-world.md`: "Use up their resources", committed delta only). Weight and breakage are the real limit. |
| **Hazard story front** | A front in `GM_SECRET.md` such as `front:winter-closing` (`clock: 0/6`, `tag: —`) advances per `state-files/engine-ledgers.md` Story fronts as weather worsens, daylight shortens, or a threat tracks the hero. At max the hazard peaks: a blizzard, a flood, a dry season. |
| **`need:` pressure on NPCs** | `need: material` rising to `high` (`living-world.md`, C2d) makes companions desperate. Hunger and cold drive a good person to a bad act; model it through the existing desperation override. |
| **`material` Dependencies** | `type: material` in Dependencies (`state-files/world-and-belief.md`) records who relies on whom for food and warmth. A shared shelter is a dependency web. |
| **`trust` axis** | `RELATIONSHIPS.md` `trust` among the party decides who shares last rations and who is left behind. |

---

## NPC Emphasis

Per C2, C2c and C4, companions and strangers are shaped by scarcity.

- **Companions have limits.** Each has a body, a skill and a breaking point. A weak walker, a fine tracker, a cook: give them roles that matter.
- **Scarcity tests character.** A proud NPC (C2c) resists asking for help until `need: material` hits `high`; then they ask, steal, abandon the weak or collapse. Show the turn rather than announce it.
- **Strangers are risk and relief.** A camp of other survivors could be rescue or threat; do not decide in advance. Their own scarcity shapes their kindness.
- **Wildlife and weather have no malice.** Predators act on drives (`drives: hunger`), not grudges. The environment is indifferent, which is what makes it frightening.
- **Quiet moments matter.** Shared warmth, a story told at night, an honest apology. These carry the heart of survival fiction.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field, before `LOCKED: true`):

```
survival_mode: grounded   # or: cozy | brutal
```

- **`grounded`** — realistic needs and recoveries; careful planning pays off. Injuries heal slowly.
- **`cozy`** — gentle pressure; resources are findable and the reward is craft and comfort. Failure costs time, not lives.
- **`brutal`** — thin margins and permanent loss. At `mature-18`: frostbitten toes cut off with a knife by firelight, a compound fracture with bone through the skin, a companion eaten by wolves within earshot, starvation shown on the body, the party drawing lots over the dead. The Director still keeps difficulty fair: a way through always exists.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — Story fronts (hazard clocks).
- `state-files/checkpoint-and-character.md` — `tracks` and inventory.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes and Dependencies.
- `living-world.md` — C2c personality gating, C2d desperation override, C4 genre mentality.
- `resolution.md` — action resolution for risky tasks.
- `integrity.md` — §7 for violence and sexual content.
- Related lenses: [horror.md](horror.md), [adventure.md](adventure.md), [military.md](military.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the sign):**
> The stream you filled from at dawn is lower now, a hand's width of dry stone showing on its bank. The birds that were loud yesterday are not here. You note it and keep walking, and the note stays with you.

**Hard move (the setback with a choice):**
> The ice takes your boot and half your pack before you can think. You pull yourself out on the bank, shaking, and count what is left: the knife, the tinder, and a cold night. You can keep walking and risk the wind, or make camp with what you have and hope it holds.

The soft move gives a sign the player can act on; the hard move forces a costed choice, not a dead end.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Sensory, physical prose makes cold and hunger felt (D5.1). |
| `scene_length` | `standard` | Procedure and quiet moments need room; crises stay compact. |
| `content_rating` | `standard` | Standard: real injury, blood, a companion who dies. `mature-18` is survival at its rawest: graphic injury and field surgery, predators feeding, starvation, survival cannibalism as the last choice, despair and mercy killing, strong language, desire for warmth between adult survivors (fades per `integrity.md §7`). Field medicine and foraging stay narrative, never a usable guide. |
| `tracks` | `{ warmth: 6, water: 6, food: 6 }` | Visible needs drive every decision. |
