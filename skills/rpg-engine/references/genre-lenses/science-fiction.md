# Science-Fiction Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: science-fiction` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns where technology and its consequences drive core questions. Science-fiction leans on **the IDEA as dramatic_question**, **KNOWLEDGE classification for classified intel vs. false disinfo**, **C4 faction-doctrine/clearance mentality**, **resolution CAPABILITY weights favoring tech skills**, and **content_rating for dystopian cost**. The core discipline: technology as a site of human choice, not just capability.

---

## Pacing: Idea-Driven Collision

Science-fiction campaigns explore a central question: "What makes us human in a world where X is possible?" Pacing follows idea collision, not linear beats:

1. **Premise introduction** — hero encounters the core technology or its consequence early. AI, cybernetics, space travel, genetic engineering, dystopian control—whatever defines this world. Hero sees what it enables *and* what it costs.
2. **Personal stakes** — the technology affects the hero or someone they care about directly. Not as spectacle, but as *choice*: accept the upgrade, trust the AI, break the law to escape the system, or resist and face limitation.
3. **Widening impact** — scenes reveal how the technology cascades through society: those who benefit, those it harms, institutions built to control it, rebels who reject it. Hero's position in this ecosystem becomes visible.
4. **Reckoning** — hero chooses: embrace the technology, resist it, find a middle path, or live with the cost of their choice. Campaign does not need to resolve the central question; it should deepen the hero's understanding of what they are trading away.

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Idea as dramatic_question** | `GM_SECRET.md ## Arc objective` `dramatic_question:` | Frame the arc question as an idea collision: "Can you trust the AI's predictions, or are you losing autonomy?" This `dramatic_question` is the campaign's thematic center, not a plot summary. |
| **KNOWLEDGE classification (intel vs. disinfo)** | `state-files/world-and-belief.md ## KNOWLEDGE.md` class: `confirmed\|known\|suspected\|rumor\|false` | Classified intel is recorded with class `actor-known` (the hero can access if authorized); disinfo is `false` status, gm-secret (the hero believes it but it is wrong). Faction clearance gates which KNOWLEDGE rows an NPC can access or share. |
| **C4 Faction-doctrine mentality** | `living-world.md` C4 genre-mentality vocabulary | NPCs in sci-fi speak through their faction's doctrine: corporate-speak, military chain-of-command lingo, rebel-resistance rhetoric. Director loads NPC voice with faction-specific vocabulary and assumptions. |
| **Resolution CAPABILITY weights** | `resolution.md` § CAPABILITY weights; `state-files/checkpoint-and-character.md` skill ratings | Sci-fi campaigns favor tech skills: systems, hacking, engineering, pilot. Weight CAPABILITY so that a hero with 4-rating in systems beats one with 4-rating in melee in a "override the lock" roll by 2+ points. Mechanical advantage reflects world's tech-skill premium. |
| **Content_rating for dystopian cost** | `CAMPAIGN.md` `content_rating: standard\|mature-18` | If the campaign explores dystopian control or resistance, content_rating: mature-18 permits graphic depictions of systemic violence, oppression, surveillance. Standard content_rating (blood and on-screen death, not lingering gore) suits softer sci-fi where the idea leads. |

---

## NPC Emphasis

In science-fiction campaigns, every NPC encodes their position on the central technology. The lens recommends:

- **Drives rooted in technology stance** — companion or antagonist NPCs should have explicit positions on the central technology: `drives: to integrate fully with the collective mind`, `drives: to expose the AI's hidden programming`, `drives: to preserve humanity by any means necessary`. When an NPC's core want ties to the campaign's central idea, their conflicts with the hero become ideological, not just tactical.
- **Lived experience of the technology** — at least one NPC should carry scars or gifts from the technology: a cybernetic enhancement that cost them their birth identity, an AI they trust more than humans, a genetic modification that made them stronger but shorter-lived. Their `speaks_about` block carries the weight of that lived experience, not just intellectual stance.
- **Values tied to tech position** — an NPC's `values` (per `NPCS.md` card) should tie to their position on technology. One who values autonomy will resist automation; one who values order might embrace collective systems. When an NPC acts against the hero's choice, it should feel like a genuine collision of values, not just opposition.
- **Shifting position over campaign** — NPCs should be allowed to shift their stance on the core technology. A skeptic who sees the AI save a life might soften; a believer who sees it destroy trust might break. Reload their `current_emotion` before major tech-related scenes; let the technology change them.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
sci-fi_focus: hard   # or: soft | dystopian
```

- **`hard`** — the technology is rigorously thought-through. Campaign explores "what happens if this actually worked as designed?" Surprises come from logical consequences, not plot twists.
- **`soft`** — the technology is a springboard for human stories. Rigor matters less than emotional impact and character choice. Campaign explores "what does this mean to you?"
- **`dystopian`** — the technology is a tool of control. Power structures enforce it. Campaign explores how individuals resist, adapt, or exploit systemic weakness. Suitable for resistance or revolution narratives.

**Rating ceiling.** At `standard`, sci-fi shows real cost: a decompression death on screen, a rebel shot by drones, grief for a deleted mind. At `mature-18`, sci-fi goes to its darkest — body horror of augmentation rejection and flesh grown into machines, corporate vivisection labs, mind-wipes and memory torture, clone slavery and disposable bodies, a regime's re-education camps and the mass graves the satellites cannot see, plague-engineered colonies, cyberpunk vice and strong street language, and synthetic or alien seduction played to the fade per `integrity.md §7`. Weapons and bio-agents are shown by effect, never as a working real-world recipe.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic | Tech-driven narratives benefit from clear spatial/temporal framing; cinematic panel-work suits interfaces, systems, and idea-collision moments. Noir acceptable for dystopian espionage. |
| `scene_length` | standard | Sci-fi typically moves at standard pace; cinematic reserved for major tech-integration or ideological collision scenes. Epic for climactic reckoning. |
| `content_rating` | mature-18 (if dystopian or hard) | `mature-18` = augmentation body horror, vivisection, memory torture, clone slavery, regime atrocity (see Rating ceiling). Soft sci-fi works well at standard. Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ stress: 5 }` (+ optional `heat: N` if faction-pressure theme) | Stress captures existential/ideological weight. Optional `heat` track (law/faction pressure) for resistance/espionage campaigns complements world-news channels. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — the nine-stage loop handles resolution of all tech use; this lens maps technology to dramatic_question and ideological choice.
- **`resolution.md` § CAPABILITY weights** — tech skills have mechanical advantage.
- **`living-world.md` C4 (genre-mentality)** — NPCs speak through faction-doctrine vocabulary.
- **`state-files/world-and-belief.md` ## KNOWLEDGE.md** — classified intel and disinfo are tracked separately.
- **`state-files/engine-ledgers.md`** — faction positions and systemic consequences live as story-fronts or NPC-driven pressure.
- **`prose-craft.md` D1–D3** — sensory detail on how technology *feels* to use or resist grounds ideas in experience.
- **`integrity.md`** — player agency is preserved; the hero's choice of embracing, resisting, or finding middle ground is player-owned.

---

## Example: Technology as Ethical Collision

**Thin tech use (no ideological weight):**
> You use the AI to predict the enemy's next move. It is right. You win.

**Tech use with ethical collision (idea-driven):**
> You use the AI to predict the enemy's next move. It is right. You win. But to be right, the AI analyzed the enemy commander's personal messages, and it tells you she has a daughter in the capital. You could use that knowledge to ensure her surrender. The AI suggests it, and has already drafted the message: a live feed of the girl's school, and a drone's targeting reticle resting on the gate. The enemy commander does not know you know. What do you do? The victory feels hollow now.

The second version makes the technology a source of power *and* moral cost. The hero won tactically, but the method has shaken them. That is the science-fiction lens: technology as a site of human choice, not just capability. The idea (can you ethically use superior information?) is heavier than the tactical outcome.
