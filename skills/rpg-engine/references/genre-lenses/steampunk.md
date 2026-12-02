# Steampunk Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: steampunk` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The steampunk lens tunes Director emphasis for campaigns of invention, empire, and class: brass and smoke, airships and engines, and the cost of progress paid by someone who did not choose it. It leans on **an `engine-of-progress` story front**, **`FACTIONS.md` for guilds, crown, and workers**, **`KNOWLEDGE.md` for patents and secret designs**, **C4 industrial-age mentality**, and **resolution CAPABILITY for craft and mechanism**. It is distinct from [`science-fiction.md`](science-fiction.md): the technology here is visible, tinkered, and owned by someone. No new mechanic.

---

## Pacing: Invention, Adoption, Fallout, Reckoning

Steampunk is about what a machine does to the people around it:

1. **Invention** — someone builds something remarkable: a difference engine, a rail-borne cannon, a sky-dock, an automaton. Make it tactile: valves, soot, a smell of hot oil, a hum felt through the boots.
2. **Adoption** — power notices. The crown wants it, a guild wants a patent, a rival wants it broken. Show the machine entering the social order.
3. **Fallout** — progress has a price: poisoned river, laid-off weavers, a boiler that was never inspected. The hero meets the people on the wrong side of the gears.
4. **Reckoning** — a choice about the machine: build it, sell it, smash it, steal it, give it away. The campaign need not condemn or celebrate progress; it should make its price visible.

**Key discipline:** wonder first. The genre's pleasure is the marvel, so let the player enjoy the airship before they learn who was crushed laying its keel. Then bring the cost.

---

## Engine Hooks

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **The engine-of-progress front** | `state-files/engine-ledgers.md ## Story fronts` (`front`, `clock`, `goal`, `next`) | Run the great project as a front: `front:sky-fleet-launch`, `front:great-exhibition`, clock 0/6. It ticks as funding, sabotage, and public attention converge; maturity is the launch, the disaster, or the seizure. |
| **Class pressure** | `FACTIONS.md` (`state-files/checkpoint-and-character.md` Powers/houses) | Model crown, guild, factory owners, and the workers' union as separate factions with separate standing. A hero cannot be a darling of the drawing room and the shop floor at once. |
| **Patents and secrets** | `state-files/world-and-belief.md ## KNOWLEDGE.md` classes `confirmed\|known\|suspected\|rumor\|false` | A blueprint is a KNOWLEDGE row: who `known` it, who only `suspected` it, which `false` copy was planted. Industrial espionage becomes a question of who knows what, and the GM keeps it consistent. |
| **Mechanism skills** | `resolution.md` § CAPABILITY weights; `state-files/checkpoint-and-character.md` skill ratings | Weight craft, engineering, and pilotry so that a skilled tinkerer reliably out-builds a brawler, but give hard-to-fix machines a SITUATIONAL penalty (rushed, wrong parts, wet powder). Failure should come as a mechanical consequence: the boiler vents, the gear binds. |
| **Dependencies on the machine** | `state-files/world-and-belief.md ## Dependencies` (`material`, `emotional`) | A family fed by one mill, a city powered by one furnace: make `material` dependence on the system visible, and let the hero see who is fragile when the machine fails. |
| **Industrial-age mentality** | `living-world.md` C4 (noble/feudal + sci-fi strands: lineage, duty, clearance, corporate loyalty) | NPCs reason in terms of rank, patronage, patent, and progress-as-virtue. A foreman says "efficiency"; a duchess says "propriety"; a stoker says "shift." |

---

## NPC Emphasis

People are defined by their relationship to the machine. Per C2c and C4:

- **The inventor is a person, not a plot device.** Give them a flaw (pride, debt, blindness to who pays) and a `drives` entry (the work, recognition, a dead partner's dream). Their obsession is the story's engine and its risk.
- **The aristocrat funds progress and fears it.** Their `values` (lineage, order) push against their own greed. They act politely until the machine threatens the arrangement.
- **The worker knows the machine best.** A stoker or riveter can read the engine by its noise. Give them dignity, dry humor, and a union loyalty; their `speaks_about` carries the cost of progress.
- **The enforcer is a polite professional.** A guild inspector or a constabulary man, formal, patient, and relentless. Menace by procedure, not rage.
- **Automata and constructs are a question, not a gimmick.** If one exists, let its `drives` and `values` expose the setting's assumptions about personhood.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
steampunk_tone: adventure   # or: gaslamp | grimy
```

- **`adventure`** — airship raids, mad-science duels, daring rescues. Wonder and momentum; the cost of progress is present and real, just not the centre.
- **`gaslamp`** — drawing rooms, clubs, expeditions, and intrigue. Manners, secrets, and social rank; the machine is a fashion and a weapon.
- **`grimy`** — soot, tenements, and child labor. Progress is paid for in lungs and lives; resistance and sabotage are central. At `mature-18`: a child's arm taken by a loom, phossy jaw rotting a match-girl's face, strikers shot down by the constabulary, opium dens, body-snatchers feeding the anatomy schools, an automaton built from a dead man's parts.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic (adventure/gaslamp) or literary (grimy) | Cinematic sells spectacle and set-pieces; literary suits tenement texture and moral weight. |
| `scene_length` | standard | Room for workshops and drawing rooms; epic for a launch, a chase across rooftops, or a boiler disaster. |
| `content_rating` | standard (adventure/gaslamp) or mature-18 (grimy) | Standard: industrial accidents that maim, duels to the death, gaslit flirtation. Mature-18: graphic industrial mutilation, massacres of strikers, addiction, Ripper-style murders in the fog, vivisection, gentleman's-club vice and seduction written to the door (fades per `integrity.md` §7). Child labour is shown as harm and injustice, never in any sexual context. |
| `tracks` | `{ health: 5, stress: 4 }` (+ optional `steam` or `reputation`) | An optional `steam` or `standing` track suits a ship- or workshop-centered campaign. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — story-fronts stage advances the great project between scenes.
- **`state-files/engine-ledgers.md`** — `## Story fronts` for the project and its pressure.
- **`state-files/world-and-belief.md`** — `## KNOWLEDGE.md` for designs; `## Dependencies` for fragile systems.
- **`resolution.md` § CAPABILITY weights** — craft and mechanism skills.
- **`living-world.md` C2c, C4** — personality gating and genre mentality.
- **`prose-craft.md` D2** — sensory detail of heat, oil, and noise.
- **`integrity.md`** — player agency and content lines.
- Related lenses: [`science-fiction.md`](science-fiction.md), [`adventure.md`](adventure.md), [`pirate.md`](pirate.md), [`fantasy.md`](fantasy.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (wonder, with a note in the margin):**
> The airship rises from the Marlow yards like a held breath let go. You feel it through the boards before you see it: a low shudder in the dock, rivets singing, the smell of warm brass and coal-smoke. Below, a line of workers watches with their caps in their hands. None of them cheer.

**Hard move (the cost arrives):**
> The boiler plate was thinned to save a week. You learn it when the gauge needle jerks past the red and the old stoker, Tam, is already moving: he drops the shovel and throws his whole weight on the valve wheel, and the engine room fills with a white roar. When the steam clears, he is sitting against the bulkhead, grinning stupidly, one hand gone to the wrist. "Told them," he says. "Told them."

The soft move invites the player to love the machine. The hard move shows what loving it costs, and to whom. The steampunk lens keeps both honest: marvel and consequence, in that order.
