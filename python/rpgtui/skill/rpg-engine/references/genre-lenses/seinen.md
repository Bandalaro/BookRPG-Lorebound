# Seinen Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: seinen` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The seinen lens emphasizes **moral complexity without redemption**, **slow relationship damage**, and **costs that persist**. This lens leans on five core hooks: (1) resolution **degrees `partial` and `catastrophic`** are common (not exceptional), reflecting success-at-cost and genuine failure; (2) **`injury_persistence`** flag in CAMPAIGN.md ensures wounds, traumas, and scars do not heal fully between arcs, accumulating over the campaign; (3) **`content_rating: mature-18`** permits graphic violence, dark themes, and body horror when they serve the moral weight; (4) **`RELATIONSHIPS.md` axis growth capped at ~0.15 per event** (vs. the standard cap), forcing trust and affection to rebuild slowly, making betrayals cut deep and forgiveness take many turns; (5) **ambiguous `dramatic_question`** (not "will the hero win?" but "what will the hero sacrifice?" or "who survives?") — the question does not resolve into victory, only into *reckoning*. The genre enforces C4 pragmatism (C2c values are tested and sometimes compromised) and world-sim via Stage 6 reputation ripple: hard choices accumulate as NPC knowledge, affecting future Stages 2 and 7. No new dice, no new state, no core-loop change.

---

## Pacing

Seinen campaigns are **non-linear spirals of consequence**. Events do not resolve; they echo. The shape is:

1. **Dilemma** — present a choice where both options exact a real cost. Save one person and abandon another. Protect a secret and endanger an ally. Act on principle and lose leverage. The hero is *trapped*, not empowered. The choice is player-made (Stage 3 actor input); the Director does not manufacture false urgency or nudge toward one option. The dilemma is genuine.
2. **Compromise or refusal** — the hero chooses, fully aware of the loss. A compromise means accepting damage (relationship, moral standing, physical harm). A refusal means accepting a different damage. Either way, *something breaks*.
3. **Cost** — the outcome exacts a price that is *not* undone. The relationship is damaged (affection or trust axis drops; RELATIONSHIPS.md reflects this with provenance). A secret binds people in guilt or obligation (recorded in `actor-known` KNOWLEDGE.md rows). A principle is compromised (recorded in CHARACTER.md or a moral-weight track). An NPC act is triggered: they learn what the hero did; they *remember*.
4. **Reckoning** — later (same arc or next), the hero encounters the fallout. An NPC seeks closure, revenge, or answers. A compromise catches up: the person the hero saved becomes a burden or threat. An unprincipled action echoes in NPC behavior (Stage 6 reputation ripple: an NPC hostile in Stage 2 because of what the hero did). The lens resists redemption: characters do not become good; they *live with* what they have done and grow deeper, not cleaner.

**Moral ambiguity survives to the end.** The arc's dramatic question does not resolve into "good wins." It resolves into "the hero knows what they chose and lives with the cost."

**Tension curve mapping:** The curve is *flattened* — it does not spike and fall. Setup (the world's corruption is visible) → Rising (the hero must choose) → Turn (the hero learns what their choice cost others) → Climax (a reckoning NPC confronts the hero with the full weight) → Resolution (the hero lives in the world they shaped). Multiple climax moments; no clean ending.

---

## Engine Hooks

| Hook | Field | Tuning | Notes |
|------|-------|--------|-------|
| **Resolution degrees** | `resolution.md / degree table` | `partial` (success-at-cost) and `catastrophic` (failure) are *common*, not exceptional. Full success is rare. | Hero's plans often land as "you win, but..." A difficult choice rarely yields "clean victory." Catastrophic failures (hero fails, NPC dies, secret spreads) are possible outcomes, not end-session events. Track via degree field in TURNS/<NNNN>.md. |
| **Injury persistence** | `CAMPAIGN.md` | `injury_persistence: true` | Wounds persist between arcs. A scar from a duel in Arc 1 is still there in Arc 3. Psychological wounds (witnessed death, betrayal) do not heal in downtime. Characters carry what happened. Optional `injury_track` in STATE.md records accumulated trauma. Use in Stage 1 (Director weighs the hero's condition) and Stage 4 (resolution; injuries modify capability weights). |
| **Content rating mature** | `CAMPAIGN.md` | `content_rating: mature-18` | Permits graphic violence, gore, body horror, and dark themes when they serve moral weight. Does NOT widen fade-to-black on sexual content (integrity.md §7 — that is fixed). Graphic violence is *meaningful* (the cost of a hard choice), not decorative. |
| **Slow relationship growth** | `RELATIONSHIPS.md / axis cap` | Per-event cap ~0.15 (the universal cap, not stricter than standard). Trust and affection rebuild slowly. Betrayals drop axes further; recovery takes many turns. | After a hero betrays an NPC, that NPC's `trust` axis may drop from 0.4 → −0.1. Recovery to 0.4 again requires *multiple* turns of trustworthy behavior (no shortcut). This makes relationships feel real: damage is durable. |
| **Ambiguous dramatic question** | `GM_SECRET.arc / dramatic_question` | Question does not resolve into binary victory. Examples: "What will the hero sacrifice for the truth?" "Who survives the war?" "Can the hero trust their own mind?" | The dramatic_question is *answered* by the end of the arc, but the answer is complex, not clean. "The hero sacrificed their mentor" or "The hero and the antagonist both survive, both changed" — not "the hero wins."  |
| **C4 pragmatism** | `living-world.md / C4 genre mentality` | NPC vocabulary reflects a world where ideals are compromised. NPCs reason from survival, loyalty, and cost—not ethics. Genre mentality is *amoral* (not immoral, but transactional). | Director's Stage 2 context uses C4 mentality to generate NPC behavior: NPCs weigh survival over principle. They lie to protect family. They betray allies to save themselves. This is not evil; it is human. Hero encounters this worldview throughout. |
| **NPC ripple via Stage 6** | `state-files/engine-ledgers.md / story-fronts` | NPC learns what hero did (via KNOWLEDGE.md transfer or witnessing). Stage 6 (world-sim) advance reflects this: an NPC front-clock advances or regresses based on what they learned about the hero. | A hero who sacrificed an innocent is now known by one NPC as `status: suspected` then `known`. That NPC's motivation shifts (they may refuse to ally, or demand compensation). Reputation accumulates; the world remembers. |

---

## NPC Emphasis

Every NPC is a **moral agent with skin in the game**, not a pawn:

- **No one is purely good or evil.** An antagonist NPC has a drive that makes sense from *their* perspective (`drives: to protect my family even through violence`, `drives: to keep my secrets safe`, `drives: to survive at any cost`). The hero should understand the antagonist's logic, even when opposing it. A one-dimensional villain is a failure.
- **NPCs maintain their own moral lines.** A character who refuses to harm children should refuse consistently, even when it costs them. A character who rationalizes cruelty should rationalize it the same way each time. Consistency under pressure is what makes NPCs feel real. If an NPC's morality shifts to suit the plot, flag it with provenance in NPCS.md.
- **Relationships damage and recover *slowly*.** When an NPC learns the hero lied, stole, or betrayed, that NPC's `trust` axis drops and stays down. Recovery requires *many* turns of demonstrated trustworthiness—no forgiveness scene that erases the damage. The lens enforces: trust takes time to rebuild.
- **NPCs refuse the hero's plan.** A supporting NPC should sometimes refuse to help, take an action the hero disagrees with, or pursue their own goal over the hero's need. An NPC who always agrees is not a character; they are a tool.
- **Secrets bind people in obligation.** If an NPC learns the hero's secret (or the hero learns the NPC's), they are now *bound* by that knowledge. Record it in KNOWLEDGE.md as `class: actor-known` (NPC owns the secret) or NPCS.md as a concealed edge in `Dependencies` (secret obligation ties them). This creates pressure: the NPC may use the secret, or use the shared guilt as leverage (C2d desperation: high `need: safety`). Neither is evil; both are human.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
seinen_scope: gray              # or: institutional | personal | war
moral_cost_display: visible     # or: hidden (whether axis drops are shown to player)
```

**Moral scope:**
- **`gray`** — emphasize moral ambiguity at all scales. Every choice trades one principle for another. No clean wins.
- **`institutional`** — focus on how systems force compromise. Hero fights bureaucracy, hierarchy, and corruption. Individual morality struggles against institutional logic. Often paired with police/political fronts.
- **`personal`** — focus on intimate betrayals and loyalty conflicts. Dilemmas are between loved ones and principles. Moral ambiguity is human-scale. Often paired with family/relationship fronts.
- **`war`** — focus on survival, collateral cost, and orders that contradict ethics. Hero is soldier/commander; institutions demand choices no individual should make. Often paired with casualty counts and chain-of-command fronts.

**Rating ceiling:** at `mature-18`, seinen is the genre's full weight — Berserk/Vinland Saga register: dismemberment and slow deaths narrated anatomically, torture and its long aftermath, village massacres seen from the ditch, slavery, cults, addiction, the hero committing atrocities and living with them, villains who win and are never punished, strong profanity, and adult desire (the brothel scene, the lover in the war camp) played to the fade per `integrity.md §7`. Sexual violence may scar a character's past with weight — never shown, never eroticised.

**Cost visibility:**
- **`visible`** — player sees RELATIONSHIPS axis drops, injury persistence, and moral-weight track changes committed to turn files. They know the cost as it happens.
- **`hidden`** — player does not see axis numbers. Director narrates the damage (NPC coldness, injury pain) without showing mechanical impact. Redacted TURNS/<NNNN>.md sections. More dramatic uncertainty; less transparency.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **Rule 13, SKILL.md** — "Living world — the story ALWAYS moves forward." Consequences persist; the world does not undo them. Hard choices echo.
- **`integrity.md` §7** — fade-to-black on sexual content is fixed (content_rating does not widen it). Graphic violence is permitted when it serves moral weight; it is not decorative.
- **C2c values + C2d desperation** (`living-world.md`) — hero's values are tested. High unmet needs create pressure to compromise. The lens leans into this tension.
- **C4 genre mentality** (`living-world.md`) — NPC behavior reflects amoral pragmatism. NPCs reason from survival, not ethics. This creates moral friction with the hero's choices.
- **RELATIONSHIPS.md axis cap** (`state-files/world-and-belief.md`) — trust and affection rebuild at ~0.15 per witnessed event (the universal cap). This is mechanical enforcement of "relationships are fragile."
- **Story fronts via Stage 6** (`state-files/engine-ledgers.md`) — NPC reputation ripple: what the hero does becomes known; Stage 6 advances clocks for NPC-fronts accordingly.
- **`injury_persistence` flag** — wounds persist between arcs. Use in resolution SITUATIONAL modifiers (an injured hero gets −1 to physical checks) and in narration (scars, limping, pain).

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `content_rating` | mature-18 | Graphic, lingering violence, atrocity, torture and moral collapse at full weight (see Rating ceiling). `standard` still shows blood and death but cuts away before it lingers. |
| `narration_style` | literary | Introspection and emotional texture support ambiguous outcomes and moral complexity. Manga/cinematic work too. |
| `scene_length` | standard | Sustained pressure and dwell on cost; rarely epic (no triumphalism). Brief for recovery/reflection beats. |

---

## Example: Dilemma with Durable Cost

**Without seinen lens (clear right answer, clean ending):**
> The guard captain offers you a way to save the refugees: betray the rebel camp's location. You refuse. You save the camp. The refugees are caught, but their fates are summarized off-screen. You feel briefly sad. Next arc begins; the relationship heals.

**Seinen pacing (genuine dilemma, durable cost):**

**Dilemma (T5):** The guard captain makes the offer in person (Stage 2 context). "Give me the rebels' route. I will let the refugees go. You choose which group dies." The hero knows the refugees personally (names, faces, one has a child). The rebels are comrades but also soldiers who knew the risk. Both die if the hero refuses both demands. No good choice exists.

**Choice (T5 Stage 3 actor):** Hero chooses: save the refugees, betray the rebels. Mechanic: resolution happens; hero's deception check succeeds (rebels are captured by guards using the route).

**Cost (T6, Stage 4–5):** Hero's `trust` axis with the rebel leader drops 0.6 → −0.2 (deep betrayal). The rebel leader is captured; they are not killed (hero learns this later), but they spend months in prison. Hero's `obligation` axis with the guard captain ticks up (0.3 → 0.5) — hero is now indebted to the captain. A refugee elder thanks the hero but says: "You chose strangers over soldiers. They saved my child. I will always remember you chose them over your own." This is not forgiveness; it is gratitude mixed with judgment.

**Reckoning (T14, several arcs later):** The rebel leader is released from prison, broken by captivity: three fingers gone to the interrogators' shears, a burn-scarred throat that makes every word a rasp, and a flinch at every closing door. They find the hero. Not to forgive; to ask: "Why did you betray us?" No satisfying answer exists. The hero tries to explain (survival, numbers, guilt). The rebel leader listens, then says: "I believe you. It changes nothing. I cannot trust you again." They walk away. The relationship is *not* restored; it exists as a scar.

**Moral echo (T20):** A new conflict arises. The guard captain, recalling the debt, demands the hero betray another group. The hero can refuse (breaking the obligation, damaged `respect` axis) or comply again (deepening moral compromise, recorded in a `moral_weight` track or CHARACTER.md as a pattern). Either choice costs something. The past betrayal makes this decision heavier.

The seinen lens does not resolve betrayals. It makes them *permanent furniture in the world*. Characters are shaped by what they chose, and the world remembers.

