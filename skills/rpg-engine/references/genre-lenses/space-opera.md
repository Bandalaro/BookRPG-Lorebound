# Space-Opera Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: space-opera` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The space-opera lens tunes Director emphasis for campaigns of galactic scale: ships and their crews, empires and rebels, alien cultures, and a destiny large enough to feel mythic. It is distinct from [`science-fiction.md`](science-fiction.md), which asks what a technology means; space opera asks what *we* will become with a galaxy to live in. It leans on **a galactic-conflict story front**, **`FACTIONS.md` for empires, rebel cells, and alien polities**, **`trust`, `obligation`, and `affection` in the ship's crew**, **`dramatic_question` as destiny**, and **C4 faction-doctrine mentality**. No new mechanic.

---

## Pacing: Spark, Crew, Cause, Stand

Space opera moves from the personal to the epic:

1. **Spark** — an ordinary life is interrupted by something larger: a stolen message, a crash on a frontier moon, a summons. Establish the scale quickly with one image (a fleet's lights across a dark sky) and then return to a human face.
2. **Crew** — the hero assembles or joins a ship and a company. The found-family core matters more than the plot; give each member a voice and a hook.
3. **Cause** — the conflict widens: an empire's grip, a rebel gambit, an alien mystery. Each world visited is a different culture with its own rules, food, and grudges.
4. **Stand** — the hero faces a decisive moment: a battle, a vote in a council, a sacrifice that turns the war. Even the grandest confrontation should land on a person.

**Key discipline:** keep the scale grand and the stakes personal. A fleet may burn, but the scene is about the friend on the bridge who will not leave. Be generous with wonder; do not let sprawl dissolve the crew.

---

## Engine Hooks

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Destiny as dramatic question** | `GM_SECRET.md ## Arc objective` `dramatic_question:` | Frame the arc as a mythic question tied to the hero: "Will you take the throne you were born to refuse?" or "Can the fleet be turned without becoming what it fights?" Keep it personal even when the scale is galactic. |
| **The great conflict as a front** | `state-files/engine-ledgers.md ## Story fronts` (`front`, `clock`, `goal`, `next`) | Run the war as a front: `front:imperial-fleet-advance`, `front:the-awakening`, clock 0/8. It advances between scenes and gives the hero a visible deadline: the fleet reaches the home system at clock 6. |
| **Empires, rebels, aliens** | `FACTIONS.md` (`state-files/checkpoint-and-character.md` Powers/houses) | Model each power as a faction: the Empire, the Rebel Alliance, the Merchant Guilds, the alien Concord. Standing changes are earned on missions and remembered; a hero can be a hero to one and a traitor to another. |
| **The ship's crew** | `state-files/world-and-belief.md ## RELATIONSHIPS.md` axes `trust`, `affection`, `obligation`, `respect` | Found-family bonds live on these axes. Crew members' close-ally threshold (≥ 0.5 per C3) opens their full emotional range and initiative: they confide, argue, and take risks for the hero. |
| **Alien cultures** | `living-world.md` C4 (sci-fi strand: faction doctrine, tech norms, clearance, polity loyalty) | Each species or polity has a doctrine that explains its choices: a hive that votes in unison, a trade-caste that counts favors, a warrior clan that values a good death. NPCs speak from it; the hero's own norms do not retroactively reshape it. |
| **Secrets and intel** | `state-files/world-and-belief.md ## KNOWLEDGE.md` classes `confirmed\|known\|suspected\|rumor\|false` | Rebel codes, imperial plans, and ancient artifact lore are KNOWLEDGE rows. Mark the legend of a lost homeworld `rumor` until a scene confirms it; plant a `false` rumor for a good double-cross. |
| **Ship and crew pressure** | `CAMPAIGN.md tracks` (`state-files/checkpoint-and-character.md`; live values in `STATE.md`) | Optional `hull`, `fuel`, or `morale` tracks (`name=value/max`). A hard burn, a damaged drive, or a mutinous mood is play, not bookkeeping. |

---

## NPC Emphasis

The crew is the heart of the genre. Per C2c and C4:

- **Every crew member is an archetype with a wound.** The pilot who flies like she is running from something, the engineer who talks to the reactor, the diplomat who lost a homeworld. Their `drives` and `values` should pull in different directions so the ship has friction.
- **Villains are principled and large.** An admiral convinced that order saves lives, an emperor who thinks the galaxy needs a firm hand. They have `values` the hero must engage, not just defeat.
- **Aliens are not humans in costumes.** Give them a distinct want, speech rhythm, and a taboo. Let the hero misread them once, with consequences that teach instead of punish.
- **Mentors and legends carry weight.** An old rebel, a retired war hero, a spiritual elder: their `speaks_about` carries the lore. Allow them to be wrong, and let the hero grow past them.
- **Rivals are honorable foils.** A bounty hunter, a rival captain, a former friend on the other side. Their `rivalry` axis is as important as their trust.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
opera_scale: rebellion   # or: frontier | dynasty
```

- **`rebellion`** — an empire against a scattered resistance. Daring raids, secret bases, a symbol the whole galaxy can rally around, and an empire that answers with reprisals on whole worlds.
- **`frontier`** — a small ship on the fringe of known space: cargo, debts, and strange signals. The galaxy is large and the stakes are local until they are not.
- **`dynasty`** — thrones, houses, and treaties across star systems. Politics, marriage alliances, and betrayals at the highest table.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic | Wide shots, ship-to-ship framing, and big emotional close-ups suit the genre. Manga is acceptable for a more anime-flavored space opera. |
| `scene_length` | standard (epic for battles and council scenes) | Standard for crew and travel scenes; epic when the fleet arrives or the vote is cast. |
| `content_rating` | standard | Standard: crew die on the bridge, worlds burn on screen, a kiss before the jump. Mature-18 is space opera at its darkest: orbital bombardment and the planet that never stops burning, vacuum deaths and decompression shown, alien atrocities and imperial purges, slave-mines, interrogation droids, the hero firing the shot that kills millions, and shore-leave desire with the morning after (fades per `integrity.md` §7). |
| `tracks` | `{ health: 5, stress: 4, morale: 5 }` (+ optional `fuel`) | Morale tracks the crew's resolve through setbacks; fuel suits a frontier campaign. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — story-fronts stage advances the galactic conflict between scenes.
- **`state-files/engine-ledgers.md`** — `## Story fronts` for war and awakening.
- **`state-files/world-and-belief.md`** — `RELATIONSHIPS.md` for the crew; `## KNOWLEDGE.md` for secrets.
- **`living-world.md` C2c, C3, C4** — personality gating, close-ally threshold, faction-doctrine mentality.
- **`prose-craft.md` D1, D2** — panels or shots and sensory detail of ships and worlds.
- **`integrity.md`** — player agency and content lines.
- Related lenses: [`science-fiction.md`](science-fiction.md), [`mecha.md`](mecha.md), [`adventure.md`](adventure.md), [`steampunk.md`](steampunk.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the scale, then a face):**
> Through the viewport the Concord fleet hangs in the dark like a spill of lit coins, a hundred ships, silent, in formation. Beside you, Kessa has not spoken in a full minute. She is holding the edge of the console with both hands, and her eyes are on the lead ship. "That is my father's flag," she says.

**Hard move (the cost of the Cause):**
> The jump coordinates are real. So is the offer: the Admiral will spare Verdane if you hand over the codes. On the comm, forty thousand voices are asking for evacuation. In the corridor, your engineer is telling the crew that the codes are the only thing keeping the Rebellion alive. The Admiral waits. The clock on the console reads six minutes.

The soft move shows the galaxy through a person. The hard move makes the grand conflict into one decision with a price on both sides. The space-opera lens keeps wonder, scale, and heart in the same frame.
