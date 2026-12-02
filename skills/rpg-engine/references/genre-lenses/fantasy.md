# Fantasy Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: fantasy` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns woven through magic, myth, and invented-world rules. Fantasy leans on **dramatic_question as prophecy or destiny**, **magic cost via resolution SITUATIONAL ± modifiers + DICE ledger**, **scene_length scaling (cinematic/epic at front maturity)**, **C4 high-magic/feudal-mentality worldview**, and **prose D2 two-sensory-details for magic moments**. The core discipline: magic weight-bearing, not decorative; prophecy constrains without deciding.

---

## Pacing: Tonal Rhythm, Not Linear Arc

Fantasy campaigns do not follow a single pacing arc. Instead, the lens maintains a **bright-hopeful ↔ dark-brutal tonal rhythm**, distributing contrast across turns:

1. **Bright-hopeful scene** — magic is wondrous. NPCs show mercy or found family. A spell works cleanly. Prophecy resolves unexpectedly but fairly. World reveals beauty.
2. **Dark-brutal scene** — magic has costs. NPCs betray or suffer. Spell backfires or demands payment. Prophecy comes due and crushes. World reveals weight.

**Alternate, do not isolate.** Bright and dark scenes distributed across campaign, often within single session. Hero who only sees wonder becomes numb; one who only sees cruelty becomes exhausted. Contrast gives both weight. No more than two consecutive scenes of one tone.

**Prophecy and agency.** If prophecy is present, use it as a Driver of choice, not removal of it. A prophecy should constrain the hero's options (they cannot ignore it) without deciding which constrained path they take. Hero *chooses* how to fulfill or subvert it; prophecy sets the cage.

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Dramatic_question as prophecy** | `GM_SECRET.md ## Arc objective` `dramatic_question:` | Frame the arc question as a prophecy or destiny knot: "Will Vess expose the forged seal before it crowns a false heir?" This `dramatic_question` is the hero's constraint; the `current_arc_objective` is how they move within it. |
| **Magic cost via resolution SITUATIONAL** | `resolution.md` § SITUATIONAL ±3 modifier; DICE.md ledger | Every spell carries a cost encoded as SITUATIONAL penalty (−1 to −3) on the caster or an ally in a follow-up roll. Cost is mechanical, not narrative-hand-wave: "You cast healing; next roll against cold water costs −2 (spell drained your heat)." Ledger the cost in DICE.md or TURNS/ so it persists. |
| **Scene_length scaling** | `CAMPAIGN.md` `scene_length: cinematic\|epic`; `turn-loop.md` Stage 5 narration length | Brief scenes (mundane prep); standard (single magical event); cinematic (extended magic sequence, multiple turns of spellwork); epic (climactic magical confrontation, full director-narration-focus). Scale scene length as story-front clocks mature (front clock >= max × 0.75 → cinematic; >= max → epic). |
| **C4 High-magic mentality** | `living-world.md` C4 genre-mentality vocabulary | NPCs in high-magic worlds reference magic in speech casually: "that merchant-cart was enchanted, obviously," "the seals on this door are third-circle wards." Magic is woven into everyday expectation. Director loads NPC voice with magical-literacy vocabulary. |
| **Prose D2 two-sensory-details on magic** | `prose-craft.md` D2 sensory detail | Magic moments load exactly two sensory details: "The spell hits—you *feel* the cold sigh leaving you, hear the wounded's breath catch as wounds close." Not three; two land harder. One per roll, visual + kinetic or audio + thermal, grounds magic in feeling. |

---

## NPC Emphasis

In fantasy campaigns, NPCs are embedded in a magical world with its own logic. The lens recommends:

- **Drives rooted in myth or loss** — companion or antagonist NPCs should have wants tied to the fantastical world: `drives: to lift a family curse`, `drives: to find the lost artifact that might restore my power`, `drives: to protect the last magic-user in the kingdom`. When an NPC's core need ties to magic or prophecy, their arc becomes intertwined with world's rules.
- **Knowledge of magical lore** — at least one NPC should be a source of magical knowledge: how artifacts work, what a prophecy might mean, which spells have backfired before. Their `speaks_about` block includes warnings and wisdom. They can be *wrong*, but they ground magic in lived experience, not mechanics.
- **Personal stakes in magic** — an NPC who casts magic, carries an artifact, or is named in a prophecy should have a visible emotional relationship to it. Reload their `current_emotion` before scenes where they use magic; that texture matters. Do they trust magic? Fear it? Is it a gift or a burden?
- **Magical consequences on them** — if the hero's magic or choices create consequences, let at least one NPC *feel* them. A companion cursed by the hero's spell, an artifact that turns on its carrier, a prophecy that demands an NPC sacrifice—these make the magical world weight-bearing, not decorative.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
fantasy_tone: bright_hopeful   # or: dark_brutal
```

With explicit difficulty/mortality tuning:

- **`bright_hopeful`** — baseline is wonder. Magic works more often than not. NPCs find grace. Prophecies tend toward redemption. World is dangerous but not cruel. SITUATIONAL modifiers cap at −1; resurrection/revival possible. Mortality rare.
- **`dark_brutal`** — baseline is cost. Magic always demands a price. NPCs often betray or suffer. Prophecies tend toward tragedy. World is indifferent. SITUATIONAL modifiers can reach −3; no easy recovery. Mortality standard. At `mature-18` this is grimdark in full: sacked cities and the pikes outside them, blood magic paid in a companion's flesh, torture in the inquisitor's cellar, slave legions, a wedding feast turned massacre, a beloved mentor who betrays the hero and wins, and court seduction written right up to the fade (`integrity.md §7`).

Default (neither preset set): the Director alternates freely between bright and dark scenes. Presets are optional guides for campaigns with a strong tonal anchor.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic | Magical moments land harder with visual/spatial framing; cinematic panel-work suits spellwork and prophecy. Literary is acceptable for grounded-fantasy. |
| `scene_length` | cinematic | Magic sequences benefit from extended narration; brief scenes reserved for mundane prep. Auto-escalates to epic on story-front maturity. |
| `content_rating` | standard (bright_hopeful) or mature-18 (dark_brutal) | `standard` = real battle blood and on-screen death; `mature-18` = graphic war, torture, blood-magic body cost, massacre and betrayal (see `dark_brutal` above). Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ stress: 5 }` (+ custom magic-cost track if desired) | Stress/morale track captures emotional weight of prophecy and magical burden. Optional custom track for persistent spell-depletion (complements SITUATIONAL cost). |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — the nine-stage loop handles resolution of all magic use; this lens maps magic to dramatic_question and cost.
- **`resolution.md` § SITUATIONAL modifier** — magic cost encoded mechanically, persistent across turns.
- **`living-world.md` C4 (genre-mentality)** — NPCs speak with magical-literacy vocabulary.
- **`state-files/engine-ledgers.md` ## Story fronts** — track prophecy milestones and magical-consequence fronts (tag untyped, visible clocks).
- **`state-files/world-and-belief.md`** — artifacts, curses, prophecies live as persistent world state.
- **`prose-craft.md` D2, D3** — sensory detail on magic grounds it in feeling; pacing detail on magical sequences.
- **`integrity.md`** — prophecy and player agency are preserved; Director presents constraint, not outcome.

---

## Example: Magic Consequence Integrated Into Choice Chain

**Thin magic (no cost):**
> You cast a spell to heal the wounded. Everyone recovers fully.

**Magic with integrated consequence (weight-bearing):**
> You cast a spell to heal the wounded. The spell works—their wounds close—but the magic has to go somewhere. You feel it leave you like a cold sigh. By morning, your sword arm is black from wrist to elbow, the veins standing out like ink, and two fingers no longer close. The healer you consulted says the cost was paid in your own vitality. The wounded are whole. You will recover, slowly. But the artifact the antagonist was carrying—now it is closer to their reach, because you are weaker. Next turn, they make a move you could have stopped if you were whole.

The second version integrates magic into a consequence chain. It makes the hero's choice real. The third time they face a wounded companion, they will remember this cost and choose differently—or choose the same thing and accept the price. That is agency: the cost is clear, choice remains theirs.
