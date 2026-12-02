# Comedy Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: comedy` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The comedy lens tunes Director emphasis for campaigns where timing, levity, and humor are primary 
tools. It leans on four core hooks: **scene_length: brief** (tight, fast pacing for joke timing), 
**D3 pacing** (the pause as a comic tool), **D5 SFX** (single-beat comedic punctuation), and 
**short story-front clocks** for quick arc payoff. Comedy is precise; every beat serves rhythm. 
No new dice, no new state, no core-loop change.

---

## Pacing

Comedy does not follow a single arc. Instead, the Director maintains a **rhythmic cycle of 
setup-complication-misdirection-payoff** across turns and sessions. Timing is everything. A joke 
explained twice is dead; a setup hung for weeks then paid off unexpectedly creates deep engagement.

1. **Setup** — introduce an absurdity, a misunderstanding, or an NPC quirk. The player is now 
   waiting for the logical consequence. This beat is planted in Stage 5 narration (D1 framing: 
   clear, specific, visually *funny*). Keep it short; setup should land in a sentence or two.

2. **Complication** — the absurdity deepens or a second layer appears. The hero's response makes 
   it worse. An NPC's sincerity amplifies the absurdity. The tension of *when* payoff will land 
   increases. Complicate in Stage 5 or 6, depending on whether it is narrated or NPC-driven.

3. **Misdirection** — the expected payoff does NOT land where anticipated. Either it lands 
   elsewhere, or a NEW absurdity interrupts. Surprise maintains engagement (C0 soft move: introduce 
   a new complication, put someone in a spot that is not the expected one). This breaks the player's 
   anticipation and resets the laugh cycle.

4. **Payoff** — the logical (or illogical) consequence arrives. The player gets the laugh, or the 
   catharsis, or both. Payoff lands in Stage 5 narration (D1 one-liner standing alone for impact; 
   D3 the pause before or after to let the laugh land).

**Key discipline:** Track open comedic threads in your notes (not a track; just Director notes). 
Threads hung for 3+ sessions land harder than threads resolved immediately. Use D3 timing: the 
pause after a joke is as important as the joke itself. Do not rush. Do not repeat. One setup per 
thread per turn.

---

## Engine Hooks

Comedy tunes these specific mechanics for precision timing:

| Hook | Tuning |
|------|--------|
| **scene_length: brief** (`CAMPAIGN.md`) | Default to `brief` (≥2 full panels / ~2 paragraphs). This is *not* thin narration—it is tight, vivid, *efficient* narration. Each panel must land. Auto-escalate to `standard` only on the payoff beat (when the joke lands). Never cinematic on routine comedy; save escalation for cathartic payoffs. Speed is the rhythm. |
| **D3 pacing** (`prose-craft.md D3`) | The pause is a comic beat. After setup, let the absurdity *sit* for a moment. After misdirection, let the player realize their wrong prediction. After payoff, do not immediately move to the next thing; the laugh needs *space*. D1 (panels) + D3 (rhythm) = timing. |
| **D5 SFX budget** (`prose-craft.md D5`) | Single SFX per comic payoff beat. A pratfall gets `**THWUD.**` standing alone. A perfectly-timed verbal fumble might get none (the words are funny enough). Do NOT stack SFX. Restraint makes the one that lands hit harder. Comic SFX is small and precise, not a wall of sound. |
| **short fronts** (`GM_SECRET.md` story fronts) | Keep `max` clock ≤ 4 (very short arcs). Comic story-fronts resolve fast; the joke lives in quick arcs that escalate then collapse. A misunderstanding front should mature in 3–4 turns, not hang indefinitely. Exception: recurring gags (same front, reset after payoff) can cycle. |
| **resolution exceptional threshold lowered** (`resolution.md`) | Optional house-rule (Director's call): the threshold for an `exceptional` outcome on a comic moment can be set 1 T-band lower (e.g., exceptional=4 instead of 5). This makes comic success feel more frequent and earned, reinforcing the genre's lighter touch. |
| **NPC voice consistency** (`NPCS.md` speaks_about, temperament) | Comic NPCs live on consistency. One quirk, absolutely predictable. The audience (player) anticipates and is delighted by *variation on the theme*, not departure. Reload the NPC's speech patterns before they speak; a character who sounds different is a bug, not a plot surprise. |

---

## NPC Emphasis

NPCs in comedy campaigns are engines of humor through **absolute consistency**. The lens reinforces 
C2c personality-gating and voice coherence:

- **One or two core quirks, rock-solid.** Each comic NPC should have a single behavioral pattern or 
  verbal tic that is *absolutely predictable*. A NPC who always quotes plays. One who cannot lie but 
  couches truth in absurdity. One competent at everything except social cues. When the quirk is 
  locked in, the player anticipates and is delighted by *variation on that theme*. Inconsistency 
  reads as broken, not funny.

- **Drives that collide hilariously.** When two NPCs have opposing wants, or wants incompatible with 
  reality, comedy emerges naturally (C2c motivation). A NPC who drives to "impress the hero" by doing 
  the opposite of what the hero asks creates ongoing friction. A NPC who wants to be taken seriously 
  but is consistently mistaken for someone else is primed for comedy threads. Motivation + personality 
  = recurring gags.

- **Voice lands the joke.** Reload the NPC's `speaks_about` and verbal patterns (`NPCS.md` voice 
  block) before scenes where they drive comedy. A character's comic voice is a tool. Use it 
  deliberately. Rhythm, vocabulary, the way they misunderstand or over-explain—these carry the 
  humor.

- **Sincerity underneath.** An NPC who is *only* comic is exhausting. The lens recommends giving 
  comic NPCs at least one moment where their sincerity shows: a real fear, a real want, a beat where 
  the comedy drops and you see the person underneath. This deepens the character and makes their humor 
  feel earned rather than performed. A perfectly-timed sincere line after rounds of absurdity hits 
  differently.

---

## Optional Presets

Add to `CAMPAIGN.md`:

```
comedy_style: slapstick           # or: dry | parody
```

- **`slapstick`** — Baseline is physical absurdity and escalating chaos. Plans collapse in ridiculous 
  ways. Characters end up in situations defying logic. Bodies move funny; gravity is optional. D1 panel 
  framing emphasizes physical comedy (D1: panels as visual beats). D5 SFX budget is slightly higher 
  (still restrained, but impacts and pratfalls get sound). Suitable for high-energy, lighthearted 
  campaigns.

- **`dry`** — Baseline is understatement and wit. Humor lives in what is *not* said, or in deadpan 
  response to chaos. Characters react with minimal expression; their tone carries the absurdity. D5 
  SFX is minimal or absent (restraint is the style). Verbal wit lands harder than physical comedy. 
  Suitable for campaigns with a sharper, more sophisticated tone.

- **`parody`** — Baseline is genre deconstruction. NPCs, tropes, and plot beats are exaggerated or 
  inverted. A heroic quest where every dramatic moment is undercut by mundane reality. Tropes are 
  named and subverted. Suitable for campaigns that play with genre expectations and reward genre 
  literacy.

**Rating ceiling.** At `standard`, comedy can bite: mild profanity, slapstick that actually hurts, 
flirt-and-fluster gags that end in a kiss. At `mature-18`, comedy goes fully adult — filthy 
innuendo and crude banter, gross-out and bodily humor, gore played for black comedy (the 
incompetent assassin, the cursed sword that keeps beheading the wrong people), drunken 
walk-of-shame mornings-after, and satire that savages the powerful. Seduction gags run right up to 
the bedroom door and fade per `integrity.md §7`; the punchline lands the morning after. The jokes 
punch at the fiction and its tyrants, never at real-world groups.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | manga or cinematic | Manga (D1 panel framing, D5 SFX beats) suits slapstick and visual comedy. Cinematic suits timing and visible reaction. Both support D3 rhythm (the pause is a comic beat). |
| `scene_length` | brief | Tight, efficient narration is the rhythm. Each panel must land. Auto-escalate to standard *only* on payoff beats (when the joke lands or sincerity emerges). Speed is the style. |
| `content_rating` | `standard` (or `mature-18` for raunchy / black comedy) | `mature-18` unlocks crude, filthy and gore-gag humor at full volume (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **D1–D3** (`prose-craft.md`) — panels (D1), timing (D3), and rhythm are core craft tools. Comedy 
  depends on them absolutely.
- **D5** (`prose-craft.md D5`) — SFX restraint. One beat, one sound. Overspend the budget and the 
  joke dies.
- **C0** (`living-world.md C0`) — the move menu. Soft moves (reveal, NPC acts, put someone in a spot) 
  can all be comedically framed. Hard moves (consequences landing) can undercut comedy (misdirection 
  beat). Mix them deliberately.
- **C2c** (`living-world.md C2c`) — personality gating. Comic NPCs' motivations and values drive their 
  quirks.
- **state-files/memory-and-scenes.md** — track running gags and open threads so payoffs land at the 
  right time. JOURNAL salience for comedic turns can lean lower (the laugh is the beat, not the plot 
  consequence).

---

## Example: Thread Timing Across Sessions

**Thin comedy (one-shot joke):**
> "The guide keeps falling down stairs. It's funny."

**Comic threading (payoff across sessions):**
> **Setup (Turn 2):** Your guide trips and falls down a short flight of stairs. They stand up, 
> embarrassed. "I'm fine. Very graceful. Totally intentional." You do not mention it again.
>
> **Complication (Turn 8):** A dramatic moment: you are fleeing enemies through a ravine. Your guide 
> leads you to a narrow bridge. You trust them. Halfway across, you realize: this guide has fallen 
> down stairs *three times* since you met. What is their spatial awareness? But it is too late to ask. 
> They make it across. So do you, barely. You file it away.
>
> **Misdirection (Turn 15):** A betrayal seems imminent. Your guide has been acting strange, secretive, 
> making odd choices. You wonder if they are a saboteur. Then they trip over a rock, tumble into a 
> ravine (again), emerge soaking wet and furious at the rock. The tension breaks. Not a saboteur. Just 
> chronically unlucky. The misdirection resets the laugh cycle.
>
> **Payoff (Turn 22):** The final obstacle is a treacherous descent into a cavern. Your guide says 
> quietly, "I should probably warn you. I have never successfully navigated a downward slope." 
> 
> You laugh. Because you have watched them fall down stairs, bridges, and ravines for sessions. 
> They laugh because they are acutely aware. What happens next?—you make the descent slowly, 
> together, and it is the most successful coordination of the entire campaign. Not despite the 
> guide's clumsiness; *including* it. Sincerity underneath: they trust you enough to warn you. 
> You trust them anyway.

Setup hangs in the player's mind. Complication builds doubt. Misdirection surprises. Payoff 
integrates the thread into character and meaning. That is comic timing across a campaign.
