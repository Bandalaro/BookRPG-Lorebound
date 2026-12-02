# Romance Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: romance` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The romance lens tunes Director emphasis for campaigns where romantic development is a primary
thread. It reinforces existing rules (C2, living-world.md) with genre-specific
pacing and NPC-voice guidance. No new dice, no new state, no core-loop change.

---

## Pacing

Romance follows a **proximity → tension → disruption → resolution** arc. The lens recommends
four named beats that the Director may draw the campaign toward, in order:

1. **Spark** — a first meeting or charged moment that establishes attraction. May be entirely
   subtext; the hero does not need to acknowledge it.
2. **Obstacle** — a misunderstanding, rival, external pressure, or internal fear that widens
   the emotional distance between the hero and the romantic interest.
3. **Vulnerable moment** — circumstances force honesty or proximity. The armor drops for one
   scene. This is NOT a declaration — it is the beat before one becomes possible.
4. **Declaration (or action)** — the NPC makes the move (per C2: the protagonist's heart is
   player-owned; the Director presents the NPC's overture and stops).

**Allow slow burn.** The lens recommends resisting the urge to reach the declaration quickly.
A scene that is entirely subtext — shared glances, a hand held a beat too long, a sentence
that stops just short — is a valid romance beat. The player should feel the accumulation.

**Before (rushed):**
> "Asha tells you she loves you."

**After (subtext beat):**
> Asha passes the canteen without looking at you. Her fingers brush yours on the handle and
> she does not immediately let go. Then she does, and says nothing, and walks ahead.

---

## Recommended Tracks

The lens suggests considering an **emotional-distance track** to represent the romantic
obstacle as a mechanical weight. This is an optional addition — not mandatory:

- A track named `longing`, `trust-gap`, or `rivalry` (Director's choice) can sit alongside
  the existing `RELATIONSHIPS.md` affection axis.
- The track depletes as the arc progresses toward the vulnerable moment.
- It is purely a Director pacing tool; the player need not see it unless the campaign style
  calls for transparency.

The standard affection axis in `RELATIONSHIPS.md` is always sufficient. The extra track is
a convenience for campaigns where the romantic arc is the central thread.

---

## NPC Emphasis

The romantic-interest NPC benefits from heightened care on these profile elements:

- **Highest affection axis** — among all NPCs, this character should have the most dynamic
  affection trajectory; it moves in response to what the hero does and says.
- **`drives` rooted in personal want** — the romantic interest is NOT primarily defined by
  their role in the plot. Their `drives` value should express something they personally need
  or fear (e.g., `drives: to be truly seen`, `drives: to escape her family's expectation`).
  This want creates the conflict that generates the obstacle beat.
- **Consistent voice across scenes** — the lens recommends reloading the NPC's full voice
  block (`NPCS.md` card: values, drives, speaks_about, current_emotion) before any scene
  where they speak. A romantic interest who sounds different between sessions is a continuity
  bug. Consistent voice across dozens of turns is what makes the declaration land.
- **Emotional reality each turn** — even in action scenes, the NPC's emotional state toward
  the hero (visible in `current_emotion`) informs how they react. A frightened person still
  glances toward the one they trust. The lens recommends the Director carry that signal
  into every scene they share, not just dedicated romance scenes.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
romance_pacing: slow_burn   # or: active
```

- **`slow_burn`** — allow many scenes of subtext and obstacle before the vulnerable moment.
  The Director holds back the declaration until the tension has built across the bulk of the
  campaign arc.
- **`active`** — move declarations and confessions faster. Suitable for shorter campaigns or
  genres (e.g., romantic comedy) where quicker resolution is the expected shape.

**Rating ceiling.** At `standard`, romance is charged: heated arguments that end in a kiss,
a slight allure in how the interest is described, jealousy that stings. At `mature-18`, romance
is adult desire at full voltage — open seduction, explicit-in-intent wanting, a shirt
unbuttoned in the candlelight, nudity implied, the slow walk to the bed written right up to the
door; then the fade per `integrity.md §7`, and the morning after (tangled sheets, the confession,
the regret or the second time) written in full. Dark-romance tropes are open: enemies-to-lovers
with real blood between them, the forbidden affair, the dangerous lover from the wrong side,
possessive rivals, heartbreak that leaves scars. Every romantic interest is an adult.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic or literary | Cinematic (manga-like beats, clear emotional punctuation) suits romantic declarations. Literary (intimate interiority, close third) suits slow-burn introspection and emotional discovery. Either suits romance; pick by tenor. |
| `scene_length` | standard | Romantic beats breathe. Auto-escalate to cinematic on declarations, vulnerable moments, and charged scenes. Never brief; romance needs space for sensory detail and dialogue subtext. |
| `content_rating` | standard or mature-18 | `standard` = charged tension and kissing; `mature-18` = open seduction, implied nudity, lead-up and morning-after, dark-romance tropes and graphic violence where romance meets conflict (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **C2** (`living-world.md C2`) — relationships develop at a believable pace; the
  protagonist's heart is player-owned; present the NPC's overture, then STOP.
- **C2a** (`living-world.md C2a`) — affectionate-touch craft applies fully: kisses, embraces, hand-holding narrated at sensory and emotional depth.
- **`integrity.md` §7** — the fade line; this lens writes up to it and never widens it.
  Touch, kisses and seduction get full sensory craft per C2a.

---

## Example: Subtext Scene vs. Declaration Scene

**Subtext scene (slow-burn beat):**
> The corridor is narrow. You press against the wall to let the guards pass and Mirren
> does the same, close enough that you can hear her breathe. She does not speak. When the
> footsteps fade she exhales — just barely — and turns to you with an expression you have
> not seen before — her gaze drops to your mouth and stays there one heartbeat too long.
> Then it is gone. "Clear," she says, and moves first.

**Declaration scene (NPC overture — Director stops after; player owns the response):**
> Mirren catches your arm at the door. "I need to say something before we go in there,
> in case —" She stops. Tries again. "You changed something. I don't know what to do
> with that." She holds your gaze. She is waiting for nothing. She is simply letting
> you know.

The Director presents the overture and stops. What the hero does next is the player's.
