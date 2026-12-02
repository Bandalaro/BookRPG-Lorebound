# Pirate Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: pirate` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The pirate lens tunes Director emphasis for campaigns of the sea: the ship as home, crew loyalty as the thing that holds or breaks, the sea's moods as an antagonist, treasure as a promise that rarely pays what it says, and the navy and the code as the two laws a pirate lives between. It leans on **`trust`, `respect`, and `obligation` among the crew**, **a navy-pressure story front**, **`FACTIONS.md` for crown, company, and rival crews**, **`KNOWLEDGE.md` for maps and rumors**, and **C4 code-and-honor mentality**. No new mechanic.

---

## Pacing: Port, Passage, Prize, Parting

Voyages have a shape, and the Director should use it:

1. **Port** — provisioning, hiring, rumors, debts, old enemies. Ports are stories of trade and talk; a crew is made and unmade here.
2. **Passage** — days at sea. Weather, boredom, a sail on the horizon, a quarrel in the forecastle. The sea sets the rhythm; let it be slow, then sudden.
3. **Prize** — a chase, a boarding, a landfall, an island with a map's worth of trouble. The action is quick and bright after the slow passage.
4. **Parting** — the split of the take, the consequences, and who stays aboard. Loyalty is tested when the money is on the table.

**Key discipline:** the ship is a character. Name it, give it quirks (the sticky capstan, the groaning third deck), and let the hero's relationship to it change. Losing the ship should land as a death.

---

## Engine Hooks

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Crew loyalty** | `state-files/world-and-belief.md ## RELATIONSHIPS.md` axes `trust`, `respect`, `obligation`, `fear` | A crew runs on these. A captain who is feared but not respected faces mutiny; one who is respected but not feared gets haggled with. Track the key officers' edges toward the hero and toward each other. |
| **Mutiny and rivalry clock** | `state-files/engine-ledgers.md ## Story fronts` (`tag: rivalry`, `clock`, `stage`) | A `tag: rivalry` front for the quartermaster, the first mate, or a rival captain: `front:quartermaster-grudge`, clock 0/5. It ticks on short rations, bad shares, and humiliation; at maturity it is a vendetta or a mutiny. |
| **Navy pressure** | `state-files/engine-ledgers.md ## Story fronts` (`tag: —`, `next`) | A front for the crown's hunt: `front:admiralty-patrol`, clock 0/6, `next: a frigate reaches the harbor`. It ticks on notorious deeds and loose tongues, and drives the hero toward port, flight, or pardon. |
| **Powers at sea** | `FACTIONS.md` (`state-files/checkpoint-and-character.md` Powers/houses) | Model crown, trading company, free ports, and rival crews as factions with separate standings. A letter of marque, a harbor welcome, or a price on the hero's head is a standing change. |
| **Maps, rumors, treasure** | `state-files/world-and-belief.md ## KNOWLEDGE.md` classes `confirmed\|known\|suspected\|rumor\|false` | A treasure map is a KNOWLEDGE row; most will be `rumor` or `false` (a forged chart, a drunk's boast). Verification is play: sail there, bribe the cartographer, read the landmarks. |
| **The sea as pressure** | `CAMPAIGN.md tracks` (`state-files/checkpoint-and-character.md`; live values in `STATE.md`) | Optional ship tracks such as `hull`, `provisions`, or `morale` (`name=value/max`). Storm, shot, and bad luck deplete them; port and plunder restore them. |
| **Code-and-honor mentality** | `living-world.md` C4 (modern/crime strand: loyalty codes, risk and reward; grimdark/survival strand) | Pirates reason from the articles: shares, a vote, no quarter, hard punishment for theft among the crew. Their code is real, and breaking it is a plot beat. |

---

## NPC Emphasis

A crew is a cast of voices. Per C2c and C4:

- **Every officer has an angle.** The quartermaster guards the shares, the boatswain guards the crew's mood, the navigator guards the knowledge. Their `values` shape what they back in a dispute.
- **The rival is a mirror.** A captain who made different choices with the same tools: honor-bound where the hero cuts corners, or ruthless where the hero hesitates.
- **The navy officer is not a villain.** A lieutenant with a family and a sense of duty; a commodore with an admiralty's patience. Their cadence is formal; their threat is procedural.
- **The old hand knows the sea's temper.** A cook, a carpenter, a blind cartographer: they tell tall tales and hard truths, and their `speaks_about` should carry sea-lore that turns out useful.
- **Port folk set prices.** The fence, the harbormaster, the tavern keeper: each has a rate, a rumor, and a loyalty to whoever paid last.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
pirate_tone: swashbuckling   # or: gritty | supernatural
```

- **`swashbuckling`** — romantic and bright. Duels on the rigging, witty banter, daring escapes; the code holds and the sea is beautiful.
- **`gritty`** — scurvy, press-gangs, and hanging ropes. The life is hard, shares are short, and the navy is a real threat; choices have weight. At `mature-18`: flogging that opens a back to the bone, keelhauling, a boarding fought in blood ankle-deep, a captured crew given no quarter, the slave hold below a prize ship and what the hero does about it, tar-dipped heads on the harbour gibbet.
- **`supernatural`** — cursed gold, ghost ships, drowned gods. The sea is alive and bargains are real; dread and wonder in equal measure. At `mature-18`: drowned men who walk with crabs in their eye sockets, crew who rot alive under the curse, a sea-witch's bargain paid in a body part.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic (swashbuckling) or literary (gritty) | Cinematic carries chases and boardings; literary carries the sea's weight and the crew's inner lives. |
| `scene_length` | standard | Room for decks and ports; epic for a sea battle or a storm. |
| `content_rating` | standard (swashbuckling) or mature-18 (gritty/supernatural) | Standard: cutlass wounds that bleed, men lost overboard, a hanging. Mature-18 is piracy as it was: torture for a hidden cache, massacre and no quarter, slavery as the trade the hero sails beside, rum-soaked profanity, port-town desire and the morning after (fades per `integrity.md` §7); sexual violence by raiders is backstory with weight, never on the page. |
| `tracks` | `{ health: 5, stress: 4, morale: 5 }` (+ optional `hull`, `provisions`) | Morale is the crew's mood; ship tracks make the sea's pressure tangible. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — world-sim and story-fronts stages move the navy and rival crews between scenes.
- **`state-files/engine-ledgers.md`** — `## Story fronts` for mutiny, navy pressure, and the quest.
- **`state-files/world-and-belief.md`** — `RELATIONSHIPS.md` axes and `## KNOWLEDGE.md` for maps.
- **`living-world.md` C2b, C2c, C4** — NPC↔NPC arcs, personality gating, code mentality.
- **`prose-craft.md` D2, D5.1** — sensory sea-detail and sound rendered in prose.
- **`integrity.md`** — player agency and content lines.
- Related lenses: [`adventure.md`](adventure.md), [`steampunk.md`](steampunk.md), [`mafia.md`](mafia.md), [`supernatural.md`](supernatural.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the crew's mood turns):**
> The shares were read out at noon, and nobody has said a word about them since. At supper the men eat in clumps. Ferris passes the biscuit past the quartermaster's hand without looking. Above, the wind swings a point north and the mainsail booms once, loud as a door.

**Hard move (the code tested):**
> "Articles say a man who steals from the common chest is marooned." Ferris holds the purse up where the lamplight finds it. The silver in it is Ada's, and Ada has been your hand on the wheel for six years. The deck has gone quiet. Every eye finds you, because you are the captain, and the articles are yours to read.

The soft move tells the player the crew's temper without anyone speaking. The hard move forces the code to cost something. The pirate lens makes the hero live between the law of the sea and the law of friends.
