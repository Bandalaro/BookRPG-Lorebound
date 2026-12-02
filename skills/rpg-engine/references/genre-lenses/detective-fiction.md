# Detective-Fiction Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: detective-fiction` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The detective-fiction lens tunes Director emphasis for campaigns centered on a singular investigator's *voice*, deductive reasoning, and the moment when scattered clues align into airtight logic. It is distinct from mystery.md (which structures the clue-seeding via the 3-clue rule and advances by front-clock cadence). Detective-fiction owns the **deductive chain** — how the investigator *thinks* — and rejects mystery's assumption of team play. It centers on three core hooks: **singular investigator VOICE** (noir narration, hardboiled prose), **a `certainty` track** advancing toward reveal threshold via logic gates, and **KNOWLEDGE upgrade via second-source rule**. No new dice, no new state, no core-loop change.

---

## Pacing

Detective-fiction rejects the four-beat template in favor of **deductive cadence**. Structure the investigation by logic gates, not plot beats:

1. **Case presented** — a crime or disappearance lands on the detective's desk. The detective notices what others miss: an inconsistency, a detail out of place, a pattern.
2. **First deduction** — the detective chains observation → inference → hypothesis. Narrate the thinking aloud. The player should follow the logic and feel it *work*.
3. **False lead or setback** — the detective's own reasoning leads them astray, or an adversary has set a trap. The detective realizes the flaw and starts again.
4. **Chain completion** — all clues the hero has seen slot into place. The logic is airtight. The reveal is inevitable in hindsight, not surprising in fact (the reverse of mystery's rule 4).

**Key discipline:** every clue the player hears must be available to the detective *before* the deduction. No new information at reveal time. The satisfaction is seeing the detective connect the pieces, not discovering surprise facts. Withhold *interpretation*, not evidence.

---

## Engine Hooks

This lens leans on singular investigator voice, a `certainty` track, and deduction as the pacing engine. Concrete mechanics:

| Hook | Tuning |
|---|---|
| **Singular VOICE** | The detective's interiority and thought-process dominate narration. Use noir or literary `narration_style` (not manga). First-person or close third, locked to the investigator's perceptions. No cutaways to other characters' private thoughts; only what the detective observes/overhears. The player lives in the detective's mind. Prose texture: D4 internal monologue, D3 pacing slowed on thinking beats, D2 sensory anchors (the cigarette, the desk lamp, the way a suspect's jaw tightens). |
| **`certainty` track** | Optional but recommended: a track advancing from 0→N as the detective locks down each link in the deductive chain. Requires *two independent sources* to upgrade a KNOWLEDGE row from `suspected` → `known`. First source: a clue (testimony, evidence, observation). Second source: convergence with another fact or independent channel that confirms it. Reach certainty threshold = ready for reveal. This is distinct from mystery's front-clock; it gates on deductive completeness, not just evidence volume. |
| **KNOWLEDGE `suspected`→`known` on two-source rule** | A clue alone leaves belief `suspected`. The detective must corroborate via a second channel (witness confirmation, physical evidence, alibi-check). Only then does a row upgrade to `known`. This forces the detective to think; it prevents lucky guesses. The detective solves the case by logic, not serendipity. |
| **No team play** | Unlike mystery (which can involve multiple investigators or a team), the detective-fiction lens centers the detective's *singular* pursuit. A sidekick or ally is welcome, but they serve as sounding board (who doubts, who questions the logic) or foil (who holds the detective back). The detective's isolation is their strength. |

---

## NPC Emphasis

The detective's relationships to suspects and witnesses are ideological. Per C2 and C4 genre mentality:

- **The detective's isolation is by choice or nature.** They work best alone because their mind moves faster than committees, or because they do not trust others to see what they see. Respect their autonomy; do not force collaboration.
- **Witnesses are contradictory.** Each testifies from their own frame. The detective's job is to triangulate truth from conflicting accounts. No witness is lying *per se*; each is selective, limited, or protecting something. The detective reads the lie's shape (omission, emphasis, hesitation) to understand the witness's motive.
- **The suspect may respect the detective.** Unlike mystery's criminal-as-obstacle, the detective-fiction criminal is defined by their relationship to the detective's pursuit. They may admire the detective's mind even as they try to escape. The final confrontation is between two people who understand each other's logic.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
detective_style: analytical   # or: intuitive | hard-boiled
```

**`analytical`** — the detective is cerebral, methodical, precise. Logic and forensic evidence are paramount. Observation and deduction dominate; emotion is subordinate. Prose tone: measured, exact, cold-blooded. Difficulty: only strict logical reasoning solves the case; wild guesses fail. Resolution CAPABILITY weights to `logic`/`observation`/`analysis`.

**`intuitive`** — the detective follows hunches and instinct. They leap to conclusions, then work backward to prove them. Faster to the answer, riskier, reliant on their uncanny accuracy. They *feel* the solution before they can articulate why. Prose tone: abrupt, stream-of-consciousness, driven by instinct. Difficulty: the detective's intuition often lands correctly, but they must still gather evidence to prove it (two-source rule holds). Setbacks come when instinct misfires and they must rebuild their logic. Resolution CAPABILITY weights to `intuition`/`empathy`/`reading people`.

**`hard-boiled`** — the detective is pragmatic, cynical, embedded in the criminal world. They use street logic, personal connections, and moral flexibility. The case's solution is inseparable from the detective's code and the underworld's politics. Prose tone: terse, sardonic, world-weary. Logic is personal honor, not abstract truth. Difficulty: the detective's connections are as important as evidence; favors owed and debts called in are valid moves. Resolution CAPABILITY weights to `persuasion`/`underworld-knowledge`/`street-sense`.

All three styles follow the two-source certainty rule; the difference is what counts as a "source" (evidence, intuition, or a connected informant) and the prose tone.

**Rating ceiling.** At `standard`, the body is on the slab and described: lividity, the knife wound, blood under the nails. At `mature-18`, detective fiction goes full noir and full forensic — the autopsy read aloud in clinical detail, a serial killer's tableau staged in a church, the detective beating a confession out of a pimp, bribed cops, junkie informants, the femme fatale's seduction in a rain-streaked office (fade per `integrity.md §7`, then the morning-after lie), and a solution that convicts someone the detective loves. Poisons and methods are named and their effects shown; never a usable dose or recipe.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Detective voice dominates; manga panels and SFX break interiority. Literary style (measured, precise) suits analytical detectives; noir (terse, sardonic) suits hard-boiled. Cinematic is acceptable only for action-heavy deductions. |
| `scene_length` | standard | Detective reasoning needs breathing room — neither rushed (brief) nor bloated (epic). Standard length allows the deductive chain to unfold clearly with the detective thinking aloud. |
| `content_rating` | `standard` (analytical) or `mature-18` (hard-boiled) | `mature-18` = graphic forensics, staged killings, police brutality, vice and seduction up to the fade (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **mystery.md** — mystery owns the 3-clue rule and front-clock cadence; detective-fiction owns the deductive-chain logic. Both involve investigation, but mystery is about puzzle-structure and clue-seeding; detective-fiction is about singular reasoning and voice. A campaign may use both lenses or choose one.
- **police-procedural.md** — police procedural centers team, case workflow, and institutional constraint; detective-fiction centers singular investigator voice and deduction. A detective works for themselves; a detective-in-procedural works for the department. Both may involve the same crime, but procedural emphasizes process and scrutiny; detective-fiction emphasizes the mind of the investigator. Complete the investigative triangle: mystery (3-clue + front-clock), detective (deductive-chain + certainty), procedural (case-workflow + scrutiny).
- **KNOWLEDGE.md** (`state-files/world-and-belief.md`) — the two-source upgrade rule for `suspected`→`known` is the detective's pacing gate. Track which NPCs have confirmed which facts.
- **C2 relationships** (`living-world.md`) — the detective's relationship to the suspect/witness shapes what information they can access. Affection, respect, fear axis all matter.
- **D4 dialogue-subtext** (`prose-craft.md`) — the detective reads what suspects *do not* say. Interrogation scenes show the detective's interpretation; subtext is the engine.
- **D3 pacing** (`prose-craft.md`) — slow on thinking beats; let the deductive chain breathe. The player should feel the detective *work*.

---

## Example: Deduction Chain

**First observation → first deduction:**
> The victim's hands are unmarked. No defensive wounds. The thorns have opened his cheek to the teeth and he never flinched from them. A man found in the thorns with no scratches means he was already dead, or already unconscious, when he entered the garden. The gardener's hands are laced with cuts — exactly as you'd expect from reaching through thorns. The butler's hands are pristine. But the butler's shoes: stone dust on the left sole, not the right. He favors his left side even when standing still. The study floor is stone. He stepped there. Stepped there, and only there. Because he went to the study to *retrieve* something, not to search. He knew where it was. He had been there before, recently.

**Setback → working backward:**
> You confront the butler. He admits to the study. He says he was retrieving a letter the victim had asked him to find. You believe him — the relief in his face is genuine. So your logic was right, but your *inference* was wrong. He did not kill the victim. He was protecting a secret the victim harbored. The letter — evidence of what? You must start again. But now you have a new source: the letter itself. The handwriting is the victim's, not the butler's. The letter is to someone named only as "M." It promises a meeting. The letter is dated the day of death. The victim *planned* to meet someone. Where? When? Who is M?

**Chain completion:**
> The gardener's timecard shows he left the grounds at four o'clock — before sunset. The groundskeeper (a separate witness, independent source) confirms it: the gardener was nowhere near the chapel at dusk. But the victim's physician records a dinner engagement at five. The physician's office sits next to the chapel. The physician's initials are M. You ask the physician directly: did you meet the victim in the chapel? She nods slowly. "He wanted to tell me something. He never got the chance. Someone was already there." She saw the killer arrive. She did not see the face. But she saw the direction: from the house, not the garden. The butler's stone-dust logic holds. The killer had access to the house, knew it well enough to leave by the kitchen without being seen, and had cause to silence the victim. The butler retrieved the letter to protect the physician. The chain is complete. You present it. The logic is airtight. The killer is already in police custody, waiting for your proof.

The lens guides the Director to make the detective *think aloud* and let the player follow the reasoning home.
