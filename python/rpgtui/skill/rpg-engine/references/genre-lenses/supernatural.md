# Supernatural Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: supernatural` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The supernatural lens tunes Director emphasis for campaigns where an external entity or unseen force intrudes on the ordinary world. It centers on three core hooks: **KNOWLEDGE split** (believers vs. skeptics hold different status on the same events), **the entity as an NPC** with `gm-secret` drives and rules, and **sound as dramatic texture** (D5.1 ambient/silence-as-beat). No new dice, no new state, no core-loop change.

---

## Pacing

The supernatural lens structures campaigns by **belief thresholds**, not plot beats. The baseline is disbelief or skepticism. Evidence accumulates, but interpretation remains open until the moment interpretation snaps. Build in three phases:

1. **Disturbance without explanation** — something is wrong. Cold without source, an absence, a pattern. Rational explanations are still viable. NPCs may attribute it to weather, accident, psychology.
2. **Convergence of evidence** — the same anomaly repeats or multiple NPCs witness the same thing. Rationality strains. Skepticism now requires active denial.
3. **Undeniable manifestation** — the unseen acts in a way that defeats rationalization. The entity *presents itself* or violates natural law so visibly that belief becomes inescapable.

The shift is not the entity becoming "real" — it was always real. The shift is the *observer's recognition*. An entity with low-belief observers and high-belief observers holds both realities simultaneously in the story.

---

## Engine Hooks

This lens leans on KNOWLEDGE split, entity NPCs with gm-secret motives, and literary sound design. Concrete mechanics:

| Hook | Tuning |
|---|---|
| **KNOWLEDGE split: belief-gated** | Same event, different KNOWLEDGE status by observer. Hero's `character-known`: "I saw a spirit." Skeptic NPC's `character-known`: "I heard the wind." Entity's `actor-known` / `gm-secret`: the spirit is a named NPC with drives and rules. Believers and skeptics both act from their genuine understanding. Convergence happens when a skeptic witnesses something they cannot rationalize, and their KNOWLEDGE row upgrades. |
| **Entity as NPC** | The supernatural agent (spirit, force, creature) is an NPC in `NPCS.md` with `drives` (e.g., `drives: to return to the place of death`, `drives: to be acknowledged`), relationships, and a coherent logic. Gm-secret motives; the hero does not start knowing the entity *wants* anything — only that it *acts*. Entity `fear` axis runs both directions: the hero may fear it; it may fear the hero or have other emotional stakes. |
| **Content rating presets** | `folk` (spirits as ancestors/guardians, fear low, respect high): standard rating, ritual matters. `cosmic` (indifferent vast intelligence): mature-18 for scale/existential cost and graphic physical toll; only sexual content fades, per `integrity.md §7`. |
| **Sound (D5.1 literary)** | Ambient constant (drip, wind, silence-where-sound-should-be) + event sound (what changes this moment). No lettered SFX. The creak of the door is more effective when you linger on the held breath before it. Silence as a beat: the birds stop; the ambient hum dies; nothing moves. |

---

## NPC Emphasis

Believers and skeptics are equally valid. Per C4 genre mentality:

- **Believers are knowledge-holders.** The NPC who knows the ritual, reads signs, or speaks to the unseen carries authority earned from their tradition or experience. Their worldview is coherent; they are not superstitious, they are informed. Respect their competence.
- **Skepticism is also valid.** An NPC who insists on rational explanation is protecting a coherent reality. They are not wrong; they are defending against the destabilization the supernatural brings. Their discomfort is *reasonable*.
- **The entity has no human agenda (usually).** If the entity appears as an NPC, give it a single strong drive that is not "harm humans" or "help humans." Drives like `to return to rest`, `to communicate a truth`, `to reclaim what was taken`, `to consume cold` are alien to human convenience. The entity's rules should be learnable (by believers or through painful experience) but not designed for the hero's comfort.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
supernatural_anchor: folk   # or: eerie | cosmic
```

**`folk`** — spirits are embedded in tradition: ancestors, land-spirits, guardians. Belief systems are cultural knowledge. Respect and ritual work because those who believe understand the rules. `content_rating: standard`. Fear is low; awe and respect run high. Believers have real authority. The boundary between worlds is permeable by protocol.

**`eerie`** — the unseen is close and intimate. Hauntings are personal and local. The familiar made strange is the source of dread. One home, one relationship, one person can be the locus of uncanniness. Belief is not required; terror is sufficient. Mixture of skeptics and believers, each experiencing the same space differently. `content_rating: standard` or `mature-18` for psychological toll.

**`cosmic`** — the unseen is vast and indifferent. Entities operate by logic incomprehensible or only partially learnable. The horror is scale, not proximity. Individual survival is a win; understanding is impossible. Knowledge of the entity warps the mind. `content_rating: mature-18` for existential weight. Believers often descend into obsession (C2d desperation with `need: worship/reverence`).

**Rating ceiling.** At `standard`, the unseen kills: a possession that breaks a body on screen, a drowned girl's ghost who takes the hero's friend. At `mature-18`, supernatural delivers its full dread — possession written in its bodily violence (joints bending backward, self-inflicted wounds the host cannot stop), cult sacrifice and the altar after, a haunting rooted in a real murder shown in its flashback, demonic bargains paid in a loved one's flesh, an incubus- or succubus-type entity whose seduction runs to the fade per `integrity.md §7`, and minds that break past repair. Real-world faiths are respected per `genre-lenses/mythic.md`; invented spirits and gods may be monstrous.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Ambient sound and silence-as-beat (D5.1) are core to supernatural dread. Literary or noir style enforces prosaic restraint; the unseen is more frightening when described plainly. Manga SFX and panels diminish the uncanny. |
| `content_rating` | standard (folk/eerie) or mature-18 (eerie/cosmic) | `mature-18` = violent possession, cult sacrifice, flesh-price bargains and broken minds at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **KNOWLEDGE.md** (`state-files/world-and-belief.md`) — belief-gated status. Same event, different rows by observer class and belief status.
- **Entity as NPC** — assign `NPCS.md` card with `drives` (gm-secret until understood), `fear` axis, relationships to other NPCs (it may favor one NPC over another; it may have been human once).
- **D5.1 literary sound** (`prose-craft.md`) — ambient + event sound; silence as beat; no lettered SFX; the held breath before the door opens.
- **C2c personality gating** (`living-world.md`) — believer NPCs' values include respect for the unseen; skeptic NPCs' values include coherence/rationality.
- **C4 genre mentality** (`living-world.md`) — believers operate under spirit-lore mentality; skeptics under material-cause mentality. Both are "correct" until evidence forces update.
- **Cross-ref psychological** — psychological: threat is internal/perceptual; supernatural: threat is external entity. Both use KNOWLEDGE split, but supernatural adds a real entity with motives.

---

## Example: Disturbance vs. Convergence

**Disturbance (rational explanation still holds):**
> The door is open again. You locked it. Your roommate says you forgot; she did not hear it open. But you *know* you locked it. The night before, it was open too. There is a draft from the hallway — cold, steady. The building is old. Doors do not seal. You lock it again and leave a chair against it this time. That night, it stands against the door untouched. The door is open. You are starting to think you are losing sleep. You tell no one.

**Convergence (rational explanation strains):**
> Your roommate walks in as you are testing the lock. "Again?" She has seen it three times now. Three times, she has dismissed it. This time, she sits on the edge of the bed without turning away. "My grandmother used to talk about a place like this. A place where something wanted in." You have never heard her speak of her grandmother's beliefs. She does not sound like herself. "She said you acknowledge it or it gets louder." The door is closed. You can feel the cold on the other side. Low on the wood, at the height of a crawling thing, are scratches — and caught in one of them, a torn fingernail that is not yours. Your roommate is looking at you with an expression you have not seen before — not fear, not quite, but recognition. "I think we need to acknowledge it," she says.

The lens guides the Director to hold disbelief and belief in suspension until the moment they must break.
