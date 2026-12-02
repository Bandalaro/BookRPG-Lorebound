# Action Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: action` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns built around kinetic escalation and tactical pressure. Action leans on **threat-tag story-front clocks** (Stage 7), **tension-curve escalation** mapping (rising/turn/climax), **success-at-cost resolution degrees**, **scene_length kinetic pacing**, and **prose D4–D5 kinetic + SFX techniques**. The core discipline: combat escalation driven by tactical opposition learning, not exploratory downtime.

---

## Pacing: Escalation Ladder

Action paces through **mounting pressure**, not linear beats. Each round raises the cost of the original plan:

1. **Momentum** — hero enters volatile situation with clear short-term objective. Opposition positions; a clock becomes visible (threat-tag front, Stage 7).
2. **Opposition learns** — first tactical failure or hero's method exposed. Opponent repositions, adapts, raises difficulty. The original solution no longer works.
3. **Pressure cascade** — new actors arrive, timers tighten, collateral stakes widen (allies endangered, backup targets revealed). Hero must pivot or press harder.
4. **Climax choice** — hero presses forward for primary objective or consolidates; this choice determines whether they press into a second pressure cycle or resolve the front.

**Stack fronts in collision.** The lens tunes for overlapping clocks that force sequential choices: round 2's enemy move cuts off round 1's escape route. Use `Stage 7` front-clock advancement (per `turn-loop.md`) to synchronize pressure points. Not every pressure point is combat; a heist's alarm-clock and a guard-captain's repositioning pressure the hero differently. Both advance same turn: Stage 6 world-sim move advances clocks (LIVE-01), Stage 7 story-fronts phase processes the maturity (`state-files/engine-ledgers.md` ## Story fronts).

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Story fronts (threat tag)** | `GM_SECRET.md` Story fronts `tag: —` (un-typed, visible clock) | Threat-fronts are never hidden; clock advancement visible each turn. Hero reads opponent's time pressure same as their own. |
| **Tension curve escalation** | `GM_SECRET.md ## Arc objective` `tension_curve: rising\|turn\|climax` | Action sequences map to `rising` (pressure mounting) → `turn` (hero must choose/pivot) → `climax` (final press). Do not extend a `rising` arc without pacing breaks. |
| **Resolution degree (success-at-cost)** | `resolution.md` § degree table `partial = -1` margin | Partial success on opposed rolls shifts T-band outcome: "you disable the alarm *and* the guard captain gets a message out before you cut the line" (mission success, escalated heat). Mechanical cost feeds next pressure beat. |
| **Scene length kinetic pacing** | `CAMPAIGN.md` `scene_length: brief\|standard\|cinematic` | Brief (breath-catch between clashes); standard (single pressure beat); cinematic (multi-round pressure cascade in one scene). Action campaigns shift lengths per sequence rhythm. |
| **Prose D4 kinetic dialogue** | `prose-craft.md` D4 subtext under pressure | NPC voices tighten under threat; speeches become gasped orders. Emotional truth stays sharp. |
| **Prose D5 SFX budget** | `prose-craft.md` D5 manga-style SFX | Kinetic prose loads SFX budget. Onomatopoeia marks precise moments: door slam, gunshot, sword-strike. One SFX per beat lands harder than three. |

---

## NPC Emphasis

In action campaigns, every antagonist NPC encodes tactical adaptation. The lens recommends:

- **Drives tied to concrete opposition** — the adversary's `drives` (per `living-world.md` C2c) express a goal that *directly blocks* the hero's path: `drives: capture the thief alive for leverage`, `drives: defend my crew at any cost`. This creates layers beyond binary combat.
- **Reloaded voice-block per scene** — Stage 2 (Context, per `turn-loop.md`) is the Director's reload moment. Before each action scene, reload the NPC's `NPCS.md` card **in full** (values, drives, current_emotion from last turn). An opponent who learned the hero's tactics in turn T shifts their stance at turn T+1; voice reflects what they now know.
- **Fear or rivalry axis** — both RELATIONSHIPS.md axes (per `state-files/world-and-belief.md`) register different pressure. A feared opponent may break and flee; a rival may accept a duel when surrounded. `fear >= 0.5` gates whether an antagonist views the hero as a credible threat (high emotion); `rivalry >= 0.3` (competition-stage per `state-files/engine-ledgers.md`) gates whether they engage the hero directly as a rival opponent.
- **Cumulative damage and grudges** — named antagonists survive their first encounter in action campaigns. Track *persistent* edge updates: wounded limb from T5 clash still slows them T9. An opponent who has fought the hero twice is tactically smarter T3, not overconfident.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
action_tempo: steady   # or: relentless | variable
```

- **`steady`** — pressure beats arrive at predictable cadence. Director plans escalations in advance; player anticipates kinetic peaks. Suitable for heist or infiltration campaigns where timing is explicit.
- **`relentless`** — minimal gaps between pressure beats. Breath-catch scenes are rare; pressure rarely fully resets. Suitable for survival-horror or hunted-on-all-sides campaigns.
- **`variable`** — long calm scenes interspersed with sudden eruptions. Action contextual, not rhythmic. Suitable for mystery or adventure campaigns where kinetic peaks cluster unpredictably.

**Rating ceiling.** At `standard`, fights draw blood: broken noses, knife slashes, a gut-shot ally bleeding out on screen. At `mature-18`, action is full-contact and anatomical — bullets that exit, bones that come through skin, limbs taken by blades or rotors, a henchman beaten to death with a fire extinguisher, a hostage executed mid-negotiation to prove the clock is real. The hero kills up close and the prose stays on what that does to a body. Weapon *use* is shown; usable real-world build or modification steps never are. Sexual content fades per `integrity.md §7`.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md` Stage 2 (Context)** — reload opponent voice-blocks; Stage 6 (World-sim) — NPC moves trigger front-clock advancement; Stage 7 (Story-fronts) — threat clocks advance per cadence.
- **`living-world.md` C2c (personality-gating, values/temperament)** — drives gate how an NPC reacts under pressure. High independence = stand-and-fight; high reliance = seek backup.
- **`resolution.md` § degree table** — `partial` success shifts T-band; mechanical cost feeds escalation.
- **`state-files/engine-ledgers.md` ## Story fronts** — threat-tag (`—`) fronts are visible clocks, not hidden mysteries.
- **`state-files/world-and-belief.md`** — fear/rivalry axes lock when NPC breaks or presses harder.
- **`prose-craft.md` D4, D5** — dialogue under pressure; SFX budget for kinetic prose.

---

## Example: Escalation Through Opposition Adaptation

**Thin pressure (single solve):**
> You create a distraction. The guards are confused. You slip past.

**Escalation cycle (opposition learns):**
> You throw a pebble; first guard distracted. Second turn, the captain has repositioned the team *expecting* a distraction. They watch for thrown objects and ignore the pebble. You've used your planned solution; now you must adapt or press harder — vault the wall (risky, damage costs) or find another route (costs time, clock advances). You choose to vault. The glass-topped coping opens your palm to the tendon; you clear the wall leaving a red handprint on the stone. You're on the next level. But the guards are now alert and closing: the alarm-front ticks up, and over the radio the captain says the hostage on level three has five minutes. Next turn, backup arrives.

The opposition's learning directly feeds the escalation; the hero's adaptation determines which pressure point dominates next.

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Panel framing / cinematic cuts carry kinetic set-pieces; both support the D5 SFX budget. |
| `scene_length` | `brief` ↔ `cinematic` | Alternate brief breath-catch scenes with cinematic multi-round pressure cascades. |
| `content_rating` | `standard` (or `mature-18` for full-gore combat) | `standard` = bloody, real injury, on-screen death; `mature-18` = graphic, anatomical, lingering violence and executions (see Rating ceiling above). Sexual content fades per `integrity.md §7`. |
