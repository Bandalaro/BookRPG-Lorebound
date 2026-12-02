# Cozy Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: cozy` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The cozy lens tunes Director emphasis for cottagecore campaigns: low stakes, warmth, community, craft
and the turning of the seasons. It is distinct from [`slice-of-life.md`](./slice-of-life.md), so read
that first. Slice-of-life is about *interior resonance in a small circle* (a quiet scene where someone
understands you). Cozy is about *a place and its rhythms*: making, tending, gathering, and the comfort
of a village that holds together. Conflict is gentle and always solvable. It leans on the
**calendar/almanac**, **housing and pastimes systems**, **low-max fronts**, and a **many-NPC
community** rather than a 3-5 person circle. No new dice, no new state, no core-loop change.

---

## Pacing

Cozy follows a **seasonal wheel**, not a mountain: tend → gather → gentle snag → mend → rest.

1. **Tend** — the hero's chosen work: the garden, the bakery, the workshop, the inn. Describe the
   task with tactile specificity (D2.1 in `prose-craft.md`). Competence is its own pleasure.
2. **Gather** — a market day, a harvest supper, a barn raising. The community is the set piece.
3. **Gentle snag** — a small problem: a late frost, a lost recipe, a feud over a fence, a shy newcomer.
   It is solved with kindness, craft and cooperation, never violence. Soft moves only (C0 menu).
4. **Mend** — the problem resolves and the village is slightly closer.
5. **Rest** — hearth, tea, a held pause (D3). End most scenes on warmth, not a cliffhanger.

Let seasons turn on the calendar: spring planting, summer fair, autumn harvest, winter hearth. Time
passing is the narrative engine; `/timeskip` through a snowed-in week is welcome.

**Rule:** the snag must be small enough that the hero's help always matters and no one is beyond
help. Stakes are feelings, livelihoods and traditions, not lives.

---

## Engine Hooks

| Hook | Field | Tuning |
|------|-------|--------|
| **Seasons and festivals** | `CAMPAIGN.calendar` (`state-files/checkpoint-and-character.md`), Almanac CAL-01..03 (`systems-world.md`) | Register recurring markets, festivals and holy days; NPC shifts follow those days. Seasons are the pacing clock. |
| **Home and land** | HOME-01..05 (`systems-pastimes.md`) | A rented cottage or owned plot, a garden (`forage`), upgrades. Ownership is a slow, satisfying goal. |
| **Cooking and fishing** | FISH-01..04 (`systems-pastimes.md`) | Dishes, the well-fed buff and a catch are the cosy economy of small rewards. |
| **Community map** | `RELATIONSHIPS.md` `affection`, `trust` axes (`state-files/world-and-belief.md`) | Spread warmth across 8-12 villagers rather than 3-5. Affection moves slowly; a shared supper counts. |
| **Gentle fronts** | `GM_SECRET.md` story fronts, tag `love` or `rivalry` (`state-files/engine-ledgers.md`) | Keep `max` at 4-6; the fronts are courtships, a bake-off rivalry, a feud that mends. No front should reach a violent outcome. |
| **Open threads as to-dos** | `THREADS.md` | Small promises ("bring back the blue thread") are the campaign's gentle to-do list. |
| **Reward weights** | `CAMPAIGN.reward_weights` (`state-files/checkpoint-and-character.md`) | Weight `discovery` and `consequence` over `risk`; success is making and belonging. |
| **Quiet memory** | `JOURNAL.md` salience (`state-files/memory-and-scenes.md`) | Lower baseline salience for routine tending so cherished moments stand out. |

---

## NPC Emphasis

- **A village, not a party.** Give a dozen NPCs one habit, one favourite thing and one small worry.
  C2c: a gruff NPC stays gruff; a kindness from them is an event.
- **The traditions keeper.** An elder or innkeeper who explains why the festival matters.
- **The newcomer.** Someone who needs a place; the hero's welcome is the plot.
- **The foil with a soft spot.** A grumpy neighbour or rival baker. Conflict is petty and funny
  and resolves into respect.
- **Gifts and trade.** NPCs show care by bartering, sharing surplus, remembering your tea. Narrate
  affectionate touch fully (C2a), within `content_rating`.
- **Avoid:** hidden darkness (that is [`gothic.md`](./gothic.md) or horror), a villain who raids the
  village, a tragedy added for "weight", NPCs who exist only to dispense quests.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
cozy_focus: village   # or: craft | wander
```

- **`village`** — the community is the protagonist. Many NPCs, festivals, mediation of small disputes.
- **`craft`** — a trade (baking, weaving, herbalism, bookbinding) is the spine; progress is skill and
  recipes. Weight `mastery` in `reward_weights` modestly.
- **`wander`** — a travelling cosy: a peddler's wagon or a pilgrim path, with a new warm stop each
  chapter and recurring friends along the road.

---

## Example: Soft Move vs. Hard Move

Cozy has no true "hard move"; its sharpest beat is a **gentle snag**.

**Soft move (a texture, no problem yet):**
> The bread is out of the oven, cracking as it cools. Tilda from next door puts her head around the
> frame with a covered basket and does not quite meet your eye. "I know it's not market day," she
> says. The basket smells of apples. It also, faintly, smells of a favour.

**Gentle snag (the "hard" beat):**
> The frost came a week early, and the whole orchard is silvered. Old Perrin stands among the trees
> with his hat in both hands. "The festival cider," he says, to no one. By evening half the village
> is out with blankets and candle-lanterns, and you realise you are the one he is waiting to ask.

The snag threatens a tradition, not a life; the answer is the village showing up.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary | Sensory texture (food, weather, hands at work) is the genre's pleasure. |
| `scene_length` | standard | Brief for routine tending, cinematic for festivals and mending moments. |
| `content_rating` | all-ages or standard | Warmth first; violence is off-scale. Standard allows real grief (a funeral, a failed harvest) and charged, kissing-level courtship. Adult cozy (`mature-18`) stays gentle in plot but grown-up in life: frank desire between adult villagers, a slow seduction over a shared harvest, the lingering morning after (the scene itself fades per `integrity.md §7`), hard drink at the harvest supper, salty village gossip, an old widow's bawdy jokes, and loss that is allowed to hurt. Still no raids, no gore. |
| `reward_weights` | discovery and consequence up, risk down | Making, belonging and small discoveries drive progress. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- [`slice-of-life.md`](./slice-of-life.md) — contrast: interior resonance vs. place and community.
- `living-world.md` (C0, C2a, C2c) — soft moves, affectionate-touch craft, NPC consistency.
- `systems-pastimes.md` — housing, fishing and cooking; `systems-world.md` — calendar.
- `prose-craft.md` — D2.1 sensory richness, D3 pacing.
- `state-files/engine-ledgers.md`, `state-files/world-and-belief.md`, `state-files/memory-and-scenes.md`.
- Siblings: [`comedy.md`](./comedy.md), [`romance.md`](./romance.md).
