# Reincarnation Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: reincarnation` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The reincarnation lens covers the hero who **dies and is reborn as a new person**, keeping memories of a past life: possibly as a baby or child, growing up in the new family, with an old self and a new self that must negotiate who is in charge. It leans on **`living-world.md` C3 time and age** (`born`, `age`, `life_stage`), **`CHARACTER.md ## Arc`** (`lie`, `ghost`, `want`, `truth`), the **`RELATIONSHIPS.md` `affection` and `obligation` axes** (a new family), and **`KNOWLEDGE.md`** (what the child knows versus what the adult remembers).

**How it differs from its siblings.** *Reincarnation:* a **new body and new life in (usually) the same kind of world**; the past self is a memory and a mind, and the story is **growing up and reconciling selves**. *Isekai* ([`isekai.md`](./isekai.md)): the **same person, body kept**, dropped into a foreign world, learning its rules. *Regression* ([`regression.md`](./regression.md)): **same life, earlier date**, and foreknowledge of the timeline. *Transmigration* ([`transmigration.md`](./transmigration.md)): a **known story**, and foreknowledge of its plot. A reincarnation hero rarely has plot-foreknowledge; what they carry is skill, habit, regret, and a worldview.

---

## Pacing

Reincarnation runs in **life-stages**, each its own tone:

1. **Infancy / early childhood (optional start)** — helpless, observing, learning the language, hiding the adult mind. Short, intimate scenes; use `/timeskip` to move through months with a few vivid beats rather than scene-by-scene.
2. **Childhood** — the hero's adult habits collide with a child's body, school and family rules. The old self must decide how much to reveal.
3. **Coming of age** — the adult skills and the new body's potential combine. The new family and friends are real; the past-life ties pull away.
4. **Adult choices** — the old self and the new self settle: integrate, split, or let one lead. The past life's unresolved matter resurfaces (a promise, a grudge, a mistake).

Keep each life-stage purposeful. Time-skips are fine; leaving the new family as scenery is not.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Birth, age and stage | `living-world.md` C3; `CHARACTER.md ## Identity` `life_stage` (`child \| youth \| adult \| elder`), `born`; `CAMPAIGN.md` calendar | Set the hero's `born` at the new birth. Age advances with `absolute_day`; `life_stage` changes what the body can do and what adults let the hero do. |
| The old self versus the new | `CHARACTER.md ## Arc` (`lie`, `ghost`, `want`, `truth`, `stage`); `living-world.md` C5b | `ghost` is the past life's death or failure; `lie` is "this time I will not rely on anyone" or similar; `truth` is what the new family teaches. The arc stalls if the hero never lets the new life matter (ARC-02). |
| What is remembered | `state-files/world-and-belief.md` `KNOWLEDGE.md`; `CHARACTER.md ## Skills` | Past skills are memories, not abilities: a child's hands cannot yet do an adult's craft. Cap capability by `life_stage` and body, rising with training (`advancement_costs`). |
| A new family | `RELATIONSHIPS.md` `affection`, `obligation`, `trust` axes; `living-world.md` C2 | A mother's `affection` grows from care, not plot. Let ordinary warmth build real edges; they are the ones that pull against the past. |
| The secret | `GM_SECRET.md ## Hidden facts`; SKILL.md rule 7 | The reincarnation is `character-known`. Who learns it, and how they react, is tracked in `KNOWLEDGE.md`. A slip while young (a too-adult word) is a soft move. |
| Death and rebirth | `CAMPAIGN.md ## Death profile` (`mortality_mode`, `revival`) | The first death is the premise. A second reincarnation should be a rule of the world, not a free reset. |
| Inherited circumstances | `FACTIONS.md`, `systems-trade-party.md` REP-01 | The new family's rank, name and debts are inherited standing the hero did not earn. |

---

## NPC Emphasis

- **Parents and siblings are people, not tutorials.** They have their own wants and flaws; a parent's worry about a "strange" child is real. Per C1, emotion over reflex.
- **Adults treat a child as a child.** Respect the body's age; refuse to let NPCs respond to a mind they cannot see. The friction is the genre.
- **Peers grow with the hero.** Childhood friends are the long arc; their changes across `/timeskip` jumps show time better than narration.
- **Past-life echoes are rare and loaded.** A person or place from the previous life is a major scene; keep them few.
- **Mentors notice talent, not secrets.** A teacher sees a gifted child and acts accordingly; the hero decides how much to hide.

---

## Optional Presets

```
rebirth_start: infant   # or: child | adult
```

- **`infant`** — begin at birth; the first arc is language, family and hiding the mind. Use time-skips generously.
- **`child`** — begin around age 6-10; the family and world already exist and the hero can act.
- **`adult`** — begin as a grown person (reborn into an adult body or a new identity); the old/new tension is about the identity, not growth.

Any start obeys `content_rating`; a child hero is never placed in romantic or sexual scenes, whatever the memories.

---

## Tropes to Embrace and to Avoid

**Embrace:** the warm new family, the old skill relearned from scratch, a past-life regret resolved differently, quiet growth over time, the old self admitting it was wrong, the past-life killer met again across the table, the new family lost and the old self's ruthlessness waking up.

**Avoid:** a baby who solves everything, a family that exists to praise the hero, a past-life skill that works unchanged in a child's body, and skipping childhood as if it were empty.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** At seven, the hero corrects the cook's sums aloud. The Director shows the cook's pause and the mother's glance; nothing is said. The slip is noted as a `suspected` belief in the mother's `KNOWLEDGE.md`.

**Hard move (consequence).** A year later the mother asks, gently, "Where did you learn to speak like him?" — a name from the hero's past life, mentioned once in sleep. Her `trust` and `affection` are both on the line; the hero must decide how much of the old self to give her. The move is committed and shown.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Inner voice and the slow texture of growing up. |
| `scene_length` | `standard` | Childhood scenes carry feeling, not event. |
| `content_rating` | `standard` | During minority the hero is never in any romantic or sexual context, at any rating, whatever the adult memories. `mature-18` opens fully at adulthood (`life_stage: adult`): the past life's violent death recalled in detail, war and assassination in the new family's house, the hero killing with first-life skill, adult desire written to the door (fades per `integrity.md §7`). Before then, mature-18 darkness around a child (a family slaughtered, a famine) is shown through grief and aftermath. |
| `tracks` | `{ self: 5 }` | A visible old-self / new-self balance, advanced by choices. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `living-world.md` — C1 emotion, C2 relationships, C3 time and age, C5b arc.
- `state-files/checkpoint-and-character.md` — `## Identity`, `## Arc`, `## Progression`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md`, `RELATIONSHIPS.md`. `integrity.md` — content rating.
- Related lenses: [`isekai.md`](./isekai.md), [`regression.md`](./regression.md), [`transmigration.md`](./transmigration.md), [`slice-of-life.md`](./slice-of-life.md).
