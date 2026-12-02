# Educational Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: educational` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The educational lens turns the campaign into practice in **out-of-the-box thinking**. Every chapter is
built around problems that have **many valid solutions**, and the Director's job is to reward the
unusual idea, not to guard one "right answer". It is distinct from [`mystery.md`](./mystery.md): a
mystery has one hidden truth to uncover; an educational problem has a fixed set of *constraints* and
an open set of *answers*. It leans on `retry_requires_change`, a **Creativity** track, KNOWLEDGE
earned in play and a **chapter debrief** of the player's thinking. No new dice, no core-loop change.

**Rating ceiling (fixed for this lens).** An educational campaign runs at `content_rating: standard`,
or `all-ages` (suggested for `kids`). It is **never** `mature-18`: the apps clamp the rating, and the
Director treats any higher value as `standard`. This lens is exempt from the "every lens at its
rating's ceiling" intensity rule — gentleness and clarity are the point.

---

## Pacing

Educational play runs in **problem chapters**: hook → constraints → attempts → breakthrough → debrief.

1. **Hook** — a concrete, physical situation the hero cares about: a flooded mill, a bridge with no
   planks, a village that cannot agree on how to share one well. Never a quiz.
2. **Constraints** — state, in the fiction, what is *fixed* (the river is too fast to swim, the
   merchant only trades in salt) and leave everything else open. Fair puzzles show their walls.
3. **Attempts** — the player proposes ideas. Each honest attempt moves something, even a failed one
   (C0: always make a move). A retry must change the approach (`retry_requires_change`).
4. **Breakthrough** — any solution that respects the constraints works. An answer the Director did
   not foresee is the *best* outcome; if it is clever, let it be elegant and say so through the world.
5. **Debrief** — at the chapter's close, a short out-of-fiction reflection (see *Chapter debrief*).

A chapter is 6-15 turns. Between problem chapters, a breather scene lets the hero use what they
learned. Escalate *complexity* (more constraints, more people with needs), never cruelty.

**Rule:** never punish the unexpected. If an idea is physically possible inside the stated
constraints, it gets a fair roll or simply works. "That's not what I planned" is never a reason.

### Chapter debrief

After each breakthrough, close the chapter with 3-5 lines, plainly marked as out-of-fiction:
- **What you tried** — the approaches, in order, without judgement.
- **The thinking move** — name the skill shown: reframing, working backwards, using an object for an
  unusual purpose, removing an assumption, combining two ideas, asking a stakeholder.
- **Another door** — one other valid solution the player did not take (show the space was wide).
- **Creativity** — the track change and why (see Engine Hooks).
- **A question to carry** — one open question for the player to think about before the next chapter.

---

## Engine Hooks

| Hook | Field | Tuning |
|------|-------|--------|
| **Creativity track** | `CAMPAIGN.tracks` + `tracks` live values in `STATE.md` (`state-files/checkpoint-and-character.md`) | Declare `creativity=0/10`. +1 for a solution the Director did not foresee, +1 for combining ideas or reframing the problem; never lowered for a failed attempt. It measures range, not correctness. |
| **Change-to-retry** | `retry_requires_change` (`state-files/checkpoint-and-character.md`) | Keep `true`. A failed attempt may be retried only with a changed approach — the engine already enforces the core habit of lateral thinking. |
| **Partial successes** | `thresholds` (`state-files/checkpoint-and-character.md`), `resolution.md` | Lean on partials: an idea that half-works reveals a new constraint or resource. Failures teach; they do not end the chapter. |
| **Fair constraints** | `GM_SECRET.md` Hidden facts (`state-files/engine-ledgers.md`) | Write each chapter's *fixed* constraints here before play. The solution is **not** written down — only the walls. Any answer inside them is valid. |
| **Earned clues** | `KNOWLEDGE.md` character-known status (`state-files/world-and-belief.md`) | A resource or rule the hero discovers becomes character-known; the debrief may name it. Never require a clue the hero could not have found. |
| **Open problems** | `THREADS.md` (`state-files/memory-and-scenes.md`) | One thread per active problem; it closes at the breakthrough. Keep at most 2 open problems at once (3 in `classroom`). |
| **Reward weights** | `CAMPAIGN.reward_weights` (`state-files/checkpoint-and-character.md`) | Weight `discovery` and `mastery` up, `risk` down: thinking is the progress. |
| **Debrief memory** | `JOURNAL.md` salience (`state-files/memory-and-scenes.md`) | Raise salience on breakthrough turns so recall and the debrief can cite the exact idea. |
| **Chapters** | `CHRONICLE.md`, `/chapters` (`commands.md`) | Problem chapters may close before the 50-turn Book; the debrief rows in `LEARNING.md` carry the chapter numbers. |
| **Gentle danger** | `mortality_mode` (`state-files/checkpoint-and-character.md`) | `DISABLED` for `kids`, `RARE_AND_TELEGRAPHED` otherwise. Peril creates urgency, never a death trap with one exit. |

### LEARNING.md (classroom mode)

In `educational_mode: classroom` the Director keeps `LEARNING.md` in the game folder: a plain skills
report a teacher or trainer can read. The apps show it in the journal (`/learning`) and include it in
the `/export` story book. It is player-safe: never a `GM_SECRET.md` fact, only what happened in play.
Append one section per chapter at the debrief; never rewrite old sections.

```
# LEARNING — <campaign name>
mode: classroom · learner: <hero / player name>

## Chapter 1 — The Flooded Mill (T0001-T0011)
- Problem: the mill race floods the village bakery every spring tide.
- Approaches tried: sandbags (partial), asked the miller (new constraint), reversed the sluice gate.
- Thinking skills shown: asking a stakeholder; working backwards from the tide.
- Other valid solutions: a second channel; moving the bakery's ovens upstairs.
- Creativity: 2 -> 4 (reversed the gate's purpose; combined two failed ideas).
- Strength: patient questioning. Next step: try an idea before ruling it out.
> Question to carry: what else in the village is used for only one thing?
```

Lists and `>` lines only (no tables): the journal and the export render it line by line.

---

## NPC Emphasis

- **Stakeholders, not quest-givers.** Each problem involves 2-4 NPCs who *want* different things. A
  creative solution often satisfies more of them. C2c: a stubborn NPC stays stubborn; persuading them
  is part of the puzzle, not a dialogue roll to skip.
- **The mentor who asks, never tells.** One recurring NPC answers questions with questions ("What is
  the rope *for*?"). They never hand over the solution, even when asked directly.
- **The confident wrong answer.** An NPC who insists on the obvious solution and is gently proved
  incomplete — models that the first idea is rarely the only one.
- **Celebrate thinking in-world.** NPCs react to *how* the hero solved it: the miller tells the story
  at the inn, the engineer copies the trick. Praise the idea, not the person's "intelligence".
- **Avoid:** riddles with one secret word, "guess what I'm thinking" puzzles, maths homework in
  costume, NPCs who mock a wrong idea, lectures longer than two lines.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means `puzzle-story`):

```
educational_mode: puzzle-story   # or: kids | classroom
```

- **`puzzle-story`** (teens + adults) — lateral-thinking problems with real dilemmas and several
  stakeholders; the full chapter debrief; the Creativity track. `content_rating: standard`.
- **`kids`** (ages 8-12) — short sentences, everyday words, warm encouragement after every attempt
  ("Good thinking — the rope moved! What else could it do?"). Mild peril only: a stuck cart, a lost
  pet, a storm coming; nobody is hurt and nothing is scary for long. Debrief in 3 short lines.
  `content_rating: all-ages` suggested; `mortality_mode: DISABLED`.
- **`classroom`** (classroom / training) — scenario problem solving a teacher or trainer can set: a
  team project, a customer complaint, a safety drill, a negotiation. Keep `LEARNING.md` (above). The
  debrief names the thinking skill in plain terms a report can use. `content_rating: standard`.

---

## Example: Soft Move vs. Hard Move

**Soft move (a constraint, gently revealed):**
> The ferryman shakes his head. "Rope won't reach the far bank. Forty paces short, always has been."
> He loops it over his shoulder. Beside the jetty, three empty barrels knock together in the current,
> and a goat watches you from the far side with great patience.

**Hard move (the problem tightens — never a dead end):**
> The rain starts in earnest. The river climbs a hand's width while you watch, and the ferryman
> starts untying his boat. "Last crossing before the flood," he says. "Whatever you're planning,
> plan it now." The barrels are still there. So is the rope. So, for now, is the goat.

**Debrief (out-of-fiction, after the player floated the barrels as a pontoon):**
> *What you tried:* swimming (ruled out), the short rope (partial), barrels + rope as a floating line.
> *The thinking move:* using an object for a new purpose. *Another door:* trading the ferryman your
> help with his boat. *Creativity* 3 → 4. *Carry this:* what else here floats?

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `content_rating` | standard (`all-ages` for `kids`) — never mature-18 | Fixed ceiling for this lens; the apps clamp it. |
| `narration_style` | clear, concrete | Constraints must be readable; every object in the scene may matter. |
| `scene_length` | brief or standard | Short scenes keep attention on the problem; cinematic only for the breakthrough. |
| `tracks` | `creativity=0/10` alongside the usual tracks | Makes range of thinking visible. |
| `retry_requires_change` | true | The core lateral-thinking habit. |
| `reward_weights` | discovery and mastery up, risk down | Progress is ideas, not danger survived. |
| `mortality_mode` | DISABLED (`kids`) / RARE_AND_TELEGRAPHED | Urgency without traps. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- [`mystery.md`](./mystery.md) — contrast: one hidden truth vs. many valid answers.
- [`cozy.md`](./cozy.md) — gentle stakes and community problems suit `kids`.
- `living-world.md` (C0, C2c) — forward motion on every attempt; personality-gated stakeholders.
- `resolution.md` — partial successes; `integrity.md` §7 — content rating.
- `state-files/checkpoint-and-character.md` — `tracks`, `retry_requires_change`, `reward_weights`, `mortality_mode`.
- `state-files/engine-ledgers.md` (Hidden facts), `state-files/world-and-belief.md` (KNOWLEDGE),
  `state-files/memory-and-scenes.md` (THREADS, JOURNAL).
- `commands.md` — `/chapters`.
