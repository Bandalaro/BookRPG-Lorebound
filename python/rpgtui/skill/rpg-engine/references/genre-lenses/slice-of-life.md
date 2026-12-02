# Slice-of-Life Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: slice-of-life` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The slice-of-life lens tunes Director emphasis for ensemble campaigns built on everyday moments, 
small-circle affection, and quiet pacing. It leans on four core hooks: **scene_length** (brief/standard 
with deliberate pauses), **affection axis** in a bounded social circle, **low-max social fronts** 
(no world-ending clocks), and **prose craft D3** (the pause as a beat). The campaign's living world 
hums without catastrophe as its engine. No new dice, no new state, no core-loop change.

---

## Pacing

Slice-of-life does not climb a dramatic mountain. Instead, the Director maps turns to **deliberate 
breath-rhythm** — routine → texture-shift → resonance → equilibrium adjusts, then cycle repeats 
at a new baseline.

- **Routine** — the hero's ordinary frame. What do they do each day? Establish this without apology. 
  A scene in a slice-of-life campaign often *returns* to the familiar, building comfort. Stage 5 
  narration settles into the small details (D2: sensory specificity, D3: no rush).
- **Texture-shift** — a small current moves. New neighbor. An NPC's mood colors shifts. An unexpected 
  conversation. A small failure. Nothing cataclysmic—a ripple only. In Stage 6, this is a soft move 
  (C0 move menu: reveal a detail, an NPC acts on their own goal, put someone the hero cares about 
  in a spot).
- **Resonance** — the shift echoes. An offhand remark becomes meaningful in hindsight. A mundane 
  choice reveals something about the hero or an NPC. The hero sits with the change; meaning unfolds 
  slow. Stage 5 narration carries this (D3: pace for drama, let earned beats land).
- **Equilibrium adjusts** — the hero integrates the shift. Their routine adjusts subtly. They are 
  slightly different at the baseline. The cycle continues, never identical to before.

**Key discipline:** Use `scene_length: brief|standard` as a floor. On dramatic beats (an emotional 
confession, a relationship threshold, the hero's private epiphany) auto-escalate to `cinematic`. 
Hold the pause in D3: do not compress an emotional turn into one flat sentence. A conversation 
where nothing is "accomplished" but two people understand each other better is a *full scene*, 
not a skip.

---

## Engine Hooks

Slice-of-life tunes these specific mechanics:

| Hook | Tuning |
|------|--------|
| **scene_length** (`CAMPAIGN.md`) | Default `brief`\|`standard`; auto-escalate to `cinematic` on emotional/relational beats only. No epic tier. Preserves pacing: routine turns are fast, intimate moments breathe. |
| **affection axis** (`RELATIONSHIPS.md`) | Small circle only. Concentrate affection dynamics on 3–5 primary NPCs. Affection cap per relationship is reached naturally (moves 0.15/event, gated by C2a intimacy craft). No affection arms race; depth over breadth. |
| **social fronts** (`GM_SECRET.md` story fronts) | Keep `max` clock ≤ 6 (short arcs). Fronts tagged `love` or `rivalry` are permitted; fronts tagged `political`/`—` (threat) should be rare or off-stage. No world-ending clocks visible. Ensemble story-fronts (House courtship, a group challenge) stay small and personal. |
| **D3 pacing** (`prose-craft.md D3`) | Deliberate pauses are mandatory. A quiet scene is *as valuable as* an action scene. Build rhythm through D1 panel-beats: setup, small action or line, reaction, held image. Vary sentence rhythm (D2.1) to carry emotional weight. |
| **D2 interiority** (`prose-craft.md D2`) | NPC interiority is shown via behavior and sensory detail (C1: emotion not reflexive criticism). The hero observes an NPC's worry obliquely, notices a habit break, reads a mood shift in a gesture. Internal lives are learned by accumulation, not exposition. |
| **JOURNAL salience** (`state-files/memory-and-scenes.md JOURNAL.md`) | Lower baseline salience (0.4–0.5 instead of 0.6) for routine turns; quiet moments preserve better. Small conversations, a habit noticed, an NPC's offhand confession—these lodge because they are *felt*, not because they are plot-loud. Decay still applies (decay salience/(1+months)). |

---

## NPC Emphasis

Slice-of-life NPCs are fully interiorized. The lens reinforces C2c personality-gating and C2a 
affectionate-touch craft:

- **Values and temperament drive consistency.** An NPC's `values` and `temperament` from `NPCS.md` 
  are the scaffold of their visible life. Reload them before each scene. A reserved NPC (temperament: 
  cautious) does not suddenly overshare; when they do open up, it *means* something because it breaks 
  their consistency. A warm NPC (values: devotion) shows care through habits.
- **Everyday habits are character.** Every primary NPC should have visible routines: how they take 
  coffee, which topic they return to, which chair they sit in, how they respond when nervous. These 
  are not flavor—they are the texture of knowing someone. The hero should notice when a habit breaks 
  (the NPC who never misses morning tea missing it). That notice is an engine: it prompts curiosity, 
  which leads to a scene.
- **Small acts of affection are the meat.** C2a affectionate-touch is not reserved for romance. 
  Slice-of-life campaigns show hands on shoulders, embraces after difficult news, the steadiness 
  of someone sitting with you in silence. Narrate these at full craft (D2 sensory detail, D4a 
  intimate voice). No fade-to-black applies; these are their own category of human connection.
- **Need and reliance are visible.** C2c personality-gating gates how an NPC responds to need. A 
  proud NPC resists asking for help unless `need: high`. A duty-bound NPC more readily leans on 
  allies. Show this in how they *ask*, not just whether they ask.

---

## Optional Presets

Add to `CAMPAIGN.md`:

```
slice_of_life_tone: wistful       # or: comedic | grounded
```

- **`wistful`** — Baseline is melancholic. NPCs carry unspoken longings. Small moments of connection 
  feel bittersweet. Themes: memory, loss, time's passage. Maps to `narration_style: literary` (D2 
  interiority, D5.1 sound in prose). Usually `content_rating: standard`; `mature-18` when the loss 
  is adult-sized.
- **`comedic`** — Baseline is humorous warmth. Misunderstandings and awkward dynamics are gently 
  funny. NPCs find lightness in struggle. Themes: acceptance despite flaws. Maps to `narration_style: 
  cinematic` or `manga` (D5 SFX budget for comedic beats, D3 timing).
- **`grounded`** — Baseline is steady-handed. NPCs work through problems without drama. Satisfaction 
  from competence, care, mutual support. Themes: craft, routine, resilience. Maps to `narration_style: 
  literary` or `noir` (D5.1 spare sound, D2 tactile detail).

**Rating ceiling.** Spectacle stays off-scale; the ceiling is emotional and adult, not gory.
- **Teen cast (school life)** — `standard` at most for romance: crushes, a festival-night kiss. 
  Hard life still lands: a parent's death, a friend moving away, bullying, money trouble.
- **Adult cast (shared flat, bar, small-town job — the Nana / Honey and Clover register)** — at 
  `mature-18`: hangovers and one-night stands (lead-up and awkward morning after, faded per 
  `integrity.md §7`), drinking that becomes a problem, an unplanned pregnancy, a parent's dementia, 
  terminal diagnosis, debt, a breakup screamed through thin walls, strong everyday swearing.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary | Close interiority and sensory texture (D2, D2.1) suit everyday moments. Render quiet observation, habit, mood shift through body and sensation. |
| `scene_length` | brief or standard | Routine turns are brief (full scenes with craft, not skipped). Auto-escalate to cinematic on emotional/relational beats only. Never epic; the scale is intimate. |
| `content_rating` | standard (or `mature-18` for adult-cast life) | Violence and gore are off-scale; if they appear, they are aberrations, not texture. `mature-18` = adult desire, addiction, illness and grief at full weight, adult cast only (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **C0** (`living-world.md`) — forward motion rule: every turn, make a move. In slice-of-life, that 
  move is often soft (reveal, NPC acts, put someone in a spot), not a hard threat. Momentum lives 
  in accumulation of relationship shifts and discovered details.
- **C2a** (`living-world.md C2a`) — affectionate-touch craft. Embrace these beats fully; they are 
  not asides.
- **D0–D3** (`prose-craft.md`) — scene length is a floor, not a ceiling. `brief`/`standard` are 
  *full scenes with craft*. Deliberate pacing (D3) is mandatory.
- **RELATIONSHIPS.md** (`state-files/world-and-belief.md`) — track affection carefully. It moves 
  slowly (0.15/event cap); the map *is* the campaign.
- **JOURNAL.md** (`state-files/memory-and-scenes.md`) — small moments preserve at lower base salience. Quiet 
  truth lodges deeper than plot noise.

---

## Example: Small Change, Deep Resonance

**Thin everyday moment:**
> You see your friend across the cafe. They seem distant. You order. You go home. Nothing changed.

**Slice-of-life scene (full craft, quiet pacing):**
> You push open the cafe door—the same one you have pushed for two years, Sunday mornings. 
> The espresso machine hisses the same hiss. Your friend is already at your table, which is 
> unusual; normally you meet them there. They have their usual drink untouched in front of them.
> 
> "You look tired," you say. Not a question. They don't answer immediately. They look at their 
> hands. "My mom got sick," they say finally. "It's in her bones now. I've been staying at her 
> place. She didn't know my name on Tuesday." You say nothing 
> sage. You reach across the table—not far, just enough—and rest your hand near theirs. Your 
> fingers do not quite touch. You leave it there. After a moment, they slide their hand over and 
> you hold it, the way you held it once before when everything felt impossible. You do not say 
> it will be okay. You say, "What do you need?" 
>
> That word—*need*—opens something. They talk for an hour. You listen. You do not solve 
> anything. But in sitting with them while they were afraid, you made a space for them to be 
> held. Next week you ask how their mom is doing. Now you are woven into their crisis. That is 
> how the campaign changes—not in one big revelation, but in dozens of moments where someone 
> chooses to let you in, and you choose to stay.

The scene accomplishes nothing externally. The world does not shift. But two people understood 
each other more deeply, and that *is* the story.
