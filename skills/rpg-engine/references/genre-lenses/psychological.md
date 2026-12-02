# Psychological Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: psychological` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The psychological lens tunes Director emphasis for campaigns where the threat is internal: a hero's perception breaks apart from reality, their own mind becomes unreliable, or their sense of self fractures under pressure. It centers on three core hooks: **KNOWLEDGE split** (hero's `suspected`/`false` beliefs vs. `gm-secret` truth), **literary narration** with restraint and interiority, and **unreliable perception** as the engine of dread. No new dice, no new state, no core-loop change.

---

## Pacing

The psychological lens rejects the four-beat skeleton in favor of a **tension curve mapped to doubt accumulation**. Plot progression stalls; internal consistency crumbles. Structure the campaign in **pressure waves**: periods of false stability (the hero tells themselves a coherent story) followed by **small contradictions that destabilize that story**. Each wave tightens the hero's world and narrows their options for denial.

**Key rhythm:** after a moment where the hero's perception is confirmed wrong, *do not move on*. Sit in the contradiction. Let the hero live with not knowing whether they can trust their own mind. Escalate slowly — a forgotten name, a date that doesn't match, someone's story changing subtly. The external world need not be dramatic; the internal rupture is the drama.

**Hard rule on narration:** never state emotion or mental state directly. Show unreliability through **contradictory sensory evidence**. An NPC's warmth (they hold your hand, their voice softens) contradicts their words ("I've never trusted you like this before"). A memory feels certain until a photo or witness proves it never happened. Render this gap as scene, not summary.

---

## Engine Hooks

This lens leans on KNOWLEDGE classification and narrative restraint. Concrete mechanics:

| Hook | Tuning |
|---|---|
| **KNOWLEDGE split** | Hero's `character-known` rows hold `suspected` or `false` status; `GM_SECRET.md` holds the truth. At revelation, a new `character-known` row upgrades `suspected` → `known` via in-fiction channel. Believers and skeptics hold different KNOWLEDGE status on the same event (e.g., hero believes they saw a ghost; NPC has `actor-known` explanation; both are true in their frame). |
| **narration_style: literary** | No panels, no manga SFX, no spectacle. All sound carried in prose (D5.1 ambient/silence). Interiority shown through behavior and sensation, never labeled. A scene of doubt is two people in a room; one contradicting the other; no music, no lighting tricks. |
| **Restraint over spectacle** | Hard moves (the moment of rupture) require sustained soft moves (small contradictions) building first. A scene with high stakes and no internal doubt is action, not psychological pressure. Invert: soft move (a tiny inconsistency) lands harder than a crisis. |
| **Unreliable perception** | NPC voices reload before every scene; consistency in behavior *across turns* is what makes contradiction real. The NPC's `current_emotion` and `drives` stay coherent; the gap between what they show the hero and what is true is the engine. Cross-ref supernatural: the threat here is *internal/perceptual*; there the threat is an *entity with gm-secret motives*. |
| **Director contradiction log** | In `GM_SECRET.md ## Director notes`, maintain a running log of contradictions: (1) what the hero BELIEVES (rows in their `character-known` KNOWLEDGE marked `suspected` or `false`), (2) what the TRUTH is (`gm-secret` facts), and (3) what EVIDENCE has destabilized the hero's belief in each turn. This is not a mechanic; it is a tracking sheet so the Director stays coherent on what contradictions are in play and which ones have been surfaced. When the hero's belief shifts mid-campaign, mark the [Tnnnn] timestamp and the evidence that triggered it. This transforms unreliability from narration into mechanical tracking. |

---

## NPC Emphasis

Every NPC in a psychological campaign is a **mirror or a stone**. Per C2c personality gating:

- **NPCs are not villains.** A family member who subtly undermines the hero may genuinely not know it. Someone who is coldly honest may be protecting the hero by refusing to coddle their delusions.
- **Consistent voice is essential.** Reload each NPC's `values`, `drives`, `current_emotion` before every scene they appear. A romantic interest who sounds different across two turns is a bug; across 50 turns, they are the reason the hero's trust holds or breaks.
- **The NPC's perspective is true in their frame.** If the hero misremembers a conversation and the NPC remembers it correctly, the NPC is not gaslighting — they are correcting. Honor that the NPC's reality may be more reliable than the hero's. Dramatic irony means both readings are valid until the hero sees the evidence.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
psychological_split: perception_vs_truth   # or: self_vs_other | identity_fracture
```

- **`perception_vs_truth`** — the hero's senses and memories are the unreliable variable. The external world is more stable; the threat is that the hero cannot trust what they perceive. Concrete: hero's `character-known` rows track their beliefs; `gm-secret` contradicts them.
- **`self_vs_other`** — the hero's self-image is under assault by external actors (not hostile; simply truthful). People the hero trusts present a version of the hero that does not match the hero's self-belief. Concrete: NPC `drives` may explicitly include helping the hero see reality, or may include protecting a truth about the hero they have learned. Escalate by revealing what others know that the hero does not.
- **`identity_fracture`** — the hero's sense of continuous self breaks. They may slip between different versions of themselves depending on context, or discover a self they do not recognize. Concrete: assign the hero multiple competing `drives` or show contradictory memory-events in KNOWLEDGE across different contexts.

Each preset trades which variable (perception, other's view, or hero's identity) is the destabilizing force. All three follow the same KNOWLEDGE split and literary restraint.

**Rating ceiling.** "Restraint" is a prose technique, not a content cap. At `standard`, the break is frightening and real: self-doubt, gaslighting, a death the hero may have caused. At `mature-18`, psychological horror goes to the floor — a hero who discovers they did the killing in a dissociated state, a cult that rebuilds a recruit's identity through sleep deprivation and humiliation, an abuser's grip shown through its effects, addiction and withdrawal hallucinations, self-mutilation as aftermath (never method), suicide in the cast handled with full weight, an unreliable lover whose seduction runs to the fade per `integrity.md §7` and whose morning-after story does not match. The campaign may end with the hero still unsure what was real.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary | Interiority and prose restraint carry the unreliability; manga SFX and panels undermine psychological ambiguity. Literary style enforces the emphasis on sensory contradiction and subtle narrative gaps. |
| `scene_length` | standard | Psychological campaigns benefit from deliberate pacing — neither compressed (brief) nor spectacle (cinematic). Standard length allows space for doubt to accumulate without overwhelming the moment. |
| `content_rating` | `mature-18` (or `standard` for a lighter thriller) | `mature-18` = dissociated violence, cult conditioning, abuse and addiction as plot, despair without rescue (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **KNOWLEDGE.md** (`state-files/world-and-belief.md`) — hero's character-known beliefs (`suspected`, `false`) vs. actor-known truth (`gm-secret`). The gap is the entire story.
- **C2c personality gating** (`living-world.md`) — NPC values and temperament shape what they see as true. Two NPCs can disagree about a fact and both be acting from honest belief.
- **D5.1 literary sound** (`prose-craft.md`) — ambient/silence as dramatic beat. No lettered SFX. All sensory detail in prose carries weight.
- **integrity.md §2 & §5** — knowledge classification and mode gates enforce what the hero knows vs. what the player sees (audience-known cutaways do not become character-known).
- **Cross-ref supernatural** — psychological: threat is internal/perceptual; supernatural: threat is external entity. Use both presets together if a campaign conflates them.

---

## Example: Contradiction as Pressure

**First inconsistency (the small crack):**
> You mention the dinner party last month. Sarah looks confused. "That was three weeks ago." No. It was last Thursday. You remember the dress you wore, the fish course, the argument about her sister. You remember *his hand on your back*. "Sarah, you were there." She was not there. Her eyes are kind as she says it. She has never been kinder. Under your fingernails, when you look down, there is something dark and dried that you scrubbed at this morning and do not remember getting.

**Accumulated contradiction (the rupture):**
> You find the photograph in the old album. There you are, six years old, on a beach. Your mother beside you, your arm in hers. You show it to her. She studies it a long moment. "That's not me," she says quietly. "It's someone who looks like me." Her voice is certain. She means it. She is not lying. That is the moment you stop trusting what you know. You look at the photograph again. The woman's face is your mother's face. Your arm is in her arm. But she is certain it is not. And now you must choose: trust the image or trust the person you love most. There is no middle ground.

The lens guides sustained doubt over sudden revelation. The horror is not discovering a secret — it is losing the ground beneath certainty itself.
