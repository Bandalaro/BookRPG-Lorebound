# Regression Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: regression` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The regression lens covers the hero who **returns to their own past carrying memories of a future that already happened**: a second chance, a known timeline, and a knowledge advantage that shrinks every time the hero changes something. It leans on **`KNOWLEDGE.md` statuses** (the hero's foresight is `suspected` / `known` until the world proves it), **`GM_SECRET.md ## Hidden facts`** (the original timeline, kept as a secret ledger), **story fronts that are the old timeline's disasters**, and **`living-world.md` C3 time** (the clock runs forward from a fixed return date).

**How it differs from its siblings.** *Regression:* the hero returns to **their own life, earlier**; the world is real and was lived before; the divergence is the story. *Reincarnation* ([`reincarnation.md`](./reincarnation.md)): a **new body and a new life**, the past self is a memory. *Transmigration* ([`transmigration.md`](./transmigration.md)): the hero enters a **fictional story** they have read. *Isekai* ([`isekai.md`](./isekai.md)): a **different world**, and the hero's knowledge is useless until learned.

---

## Pacing

Regression runs on **fix → drift → blind spot → reckoning**:

1. **Fix** — the first acts exploit known facts: a stock bought, a friend saved, a trap avoided. Early wins are fast and satisfying; the Director lets them land.
2. **Drift** — each change ripples. A person saved who was once a minor figure now makes decisions. An event moves a week; the hero's memories of what comes next are no longer reliable.
3. **Blind spot** — foresight runs out in an area the hero never studied (they knew the headlines, not the causes). A catastrophe the hero thought they understood arrives wrong.
4. **Reckoning** — the hero must act on judgment, not memory. The real question: what kind of person did the second chance make them?

Distribute the drift deliberately: not every prediction breaks, but each major hero action should invalidate something nearby.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The original timeline | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Keep the **old timeline** here as dated entries ("Day 412: the dam fails"). Never shown. The Director checks it each turn to decide what is still on schedule and what has drifted. |
| Foresight as belief | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | The hero's memories begin as `known`. When a remembered event fails to occur, downgrade the matching entry to `false` — in `KNOWLEDGE.md`, committed under `[Tnnnn]`. The player sees the lesson, not a notification. |
| Old disasters as clocks | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | Each known catastrophe is a front. The hero's interventions slow, shift or **mutate** it; it still matures at `>= max` unless truly stopped, and may mature differently. |
| The people from the other timeline | `RELATIONSHIPS.md` axes; `KNOWLEDGE.md` | The hero holds `character-known` facts about NPCs (their later betrayals, their futures) that those NPCs do not hold; handle trust carefully — the hero must not treat a stranger as a traitor yet. |
| Fixed calendar | `living-world.md` C3, `CAMPAIGN.md` calendar, `absolute_day` | Start `absolute_day` at the return date; the old timeline is keyed to day numbers so drift is measurable. |
| A second life earns different growth | `CHARACTER.md ## Progression` `advancement_costs`; `## Arc` (`ghost`, `truth`) | The hero's `ghost` is the first life's failure; `truth` is what the second chance teaches. Skills known from the first life are valid, but gains still cost `dp`. |
| No safe loops | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival`; `anti_loop_rules` | Regression is a **single** return. If the world allows another reset, make it a hard-won world fact, not a free retry. |

---

## NPC Emphasis

- **The hero is not the only one who changes.** Rivals who lost in the first timeline may adapt faster than the hero expects; per C0, NPCs always make a move.
- **The saved and the lost.** A person the hero saved owes them (`obligation`); a person they ignored may turn out to matter. Let consequences land without lecturing.
- **Suspicion at oddities.** An NPC who sees the hero act with impossible foresight (a "lucky" warning) notices; record that in `KNOWLEDGE.md` as the NPC's `suspected` belief, not as certainty. Per rule 7, no NPC knows the secret unless told.
- **Intimates are the hardest scenes.** The first-life spouse, mentor or friend meets the hero as a stranger or a younger self. The scene carries the genre; the Director leans on feeling, not mechanics.
- **Villains are people with their own timelines.** A first-life enemy who has not yet done the crime should be treated by the world as innocent. The hero's pre-emptive strike has a moral cost.

---

## Optional Presets

```
regression_scope: personal   # or: world | cosmic
```

- **`personal`** — the old timeline is mostly about the hero's own life and circle. The drift is intimate; the stakes are small and sharp.
- **`world`** — the old timeline included wars, collapses or plagues. Fronts are large; knowledge is more valuable and more dangerous.
- **`cosmic`** — the old timeline ended the world. The return itself is a mystery with an author; the knowledge advantage is tied to an opposing force.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first win that feels like cheating, the friend the hero did not save last time, a plan that breaks on contact with a changed world, a villain who was never what the hero remembered, the hero killing someone for a crime they have not committed yet and having to live with it.

**Avoid:** an infallible hero, a timeline that never drifts, retries on every failure, and NPCs who exist only to be "fixed".

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero warns the harbour-master about the flood. The old timeline says it comes on day 40; the harbour-master listens, shrugs, and moves one barge. A new line appears: the barge's owner is someone the hero never met. The Director notes the ripple in the `GM_SECRET.md` entry and says nothing.

**Hard move (consequence).** On day 33, a week early, the river rises. The hero's memory said "day 40" and was right about the cause, wrong about the date. The `front:river-flood` clock advances, `KNOWLEDGE.md` marks "flood on day 40" `false`, and the hero has to act with no map.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | Two timelines at once; interior knowledge is the genre. |
| `scene_length` | `standard` | Space for a remembered fact to meet a changed present. |
| `content_rating` | `standard` | Standard: the hero remembers deaths and watches some happen again. `mature-18` (the grim regressor, as in the genre's darkest hits): the first life's end recalled in full (torture, a city eaten by the catastrophe, loved ones dying in the hero's arms), PTSD from a future no one else remembers, pre-emptive murders of not-yet-villains, adult romance with a first-life lover who is now a stranger (fades per `integrity.md §7`). |
| `tracks` | `{ foresight: 5 }` | A visible advantage that shrinks as the timeline drifts. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `living-world.md` — C0 forward motion, C3 time and age, C5b arc.
- `integrity.md` — knowledge firewall; `timelines.md` is the multiplayer-track doc, not this mechanic.
- Related lenses: [`reincarnation.md`](./reincarnation.md), [`transmigration.md`](./transmigration.md), [`isekai.md`](./isekai.md), [`psychological.md`](./psychological.md).
