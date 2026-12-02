# Kaiju Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: kaiju` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The kaiju lens tunes Director emphasis for campaigns where something the size of a district rises from the sea, the mountain or the sky, and a city must live through it. Its siblings tell different stories: [`mecha.md`](./mecha.md) is about the pilot and the machine, [`military.md`](./military.md) about the unit and the chain of command. **Kaiju is about the monster and the city.** The monster is a force of nature with an ecology and a secret; the city is a character with districts, crowds and a breaking point; the hero is small (a defence-force analyst, a scientist, a rescue worker, a reporter, a pilot among hundreds) and their choices decide who is saved and who is spent. The lens leans on **landfall story fronts with visible clocks**, **the bestiary as a knowledge climb** (`systems-world.md` CODEX-01..03), **the city as a resource track**, and **public trust as faction standing**. No new mechanics.

---

## Pacing

Kaiju runs on a **sign → landfall → stand → ruin → reckoning** cycle:

1. **Sign** — the world notices before it understands: a fishing fleet gone silent, a seismograph line no one can explain, whales beaching by the hundred. Hold the monster offscreen. Scale is built by what it does to things the player knows the size of.
2. **Landfall** — the reveal. One image at true scale (a tail across a motorway, an eye level with the twentieth floor), then the city reacting: sirens, gridlock, a bridge choosing who gets across.
3. **Stand** — the defence force acts and the hero has a role in it: a plan to divert it, an evacuation route to hold, a theory to prove before the generals fire the weapon of last resort.
4. **Ruin** — the monster leaves or falls, and the cost is counted in streets. A district is gone; someone the hero knew was in it.
5. **Reckoning** — politics, grief and science after: who ordered what, what the monster was, whether it was the last one. The next sign is already in the data.

Between attacks the campaign is the city rebuilding, the scientists arguing, and the dread of the next siren. The monster need not appear every session; its absence is pressure.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Landfall clock | `GM_SECRET.md ## Story fronts` (untyped, `matures at >= max`) | `front:landfall 2/6`, goal "it reaches the harbour district". Visible to the player as rising signs; it ticks every turn per `turn-loop.md` LIVE-01. The hero's best plays slow it or change where it lands, rarely stop it. |
| The city as stakes | `CAMPAIGN.md tracks` and `resolution.md` §5 Harm & resource tracks | Suggested track `city`, plus `public-trust`. The monster's harm is applied to the city, not just the hero. A district lost is a point gone that does not come back without a rebuilding arc. |
| The bestiary | `systems-world.md` CODEX-01 (kind `beast`), CODEX-02 (sections unlock from hero `KNOWLEDGE.md` rows) | Each monster is a codex entry whose sections (feeding, weakness, origin) stay hidden until the hero learns them in play. A rumour row unlocks a section as rumour, so a wrong theory can look right. |
| What the monster is | `GM_SECRET.md ## Hidden facts` and `## Arc objective`; `living-world.md` C5 knowledge firewall | The truth (a protector, a weapon test gone wrong, a mother hunting her stolen young) is gm-secret and is the arc's dramatic question. The firewall keeps it out of narration until earned. |
| Science vs command | `KNOWLEDGE.md` statuses (`state-files/world-and-belief.md`) | A scientist holds `suspected: it is following the cable line`; the general holds `known: it is hostile`. Both act from their rows. Proving the theory upgrades rows and changes the plan. |
| Defence force and government | `systems-trade-party.md` REP-01 / REP-02, `FACTIONS.md` | The defence force, the city council, the foreign allies who offer a bomb, and the cult that worships the creature are factions. Disobeying an evacuation order, or exposing a cover-up, moves standing. |
| Evacuation routes | `systems-world.md` TRAVEL-01 `danger` 0..3, TRAVEL-03 | During landfall, routes across the city carry `danger` 2 or 3; a failed leg is an ambush by falling debris or the creature's shadow, not a bandit. |
| Rescue and loss | `RELATIONSHIPS.md` `trust`, `fear`, `obligation` axes | Pulling a family from rubble builds `obligation`; leaving one behind is remembered by the survivor who watched. Survivors' `fear` toward the sea, the sky or the defence force shapes the city after. |
| Crisis mentality | `living-world.md` C4 genre mentality | Officials think in casualty counts and votes; old fishermen think in omens; soldiers in orders. Nobody reasons like a viewer who knows the genre. |

---

## NPC Emphasis

- **The monster is a manifestation with one drive** (the horror lens model): to reach the nest, to feed on the reactor, to drive the rival back into the trench. It never schemes; it moves. Its drive is learnable, and learning it is how the city survives.
- **Scientists and generals are both right about something.** The zoologist who wants it alive and the commander who wants it dead each carry part of the truth. Neither is a strawman.
- **The city speaks through faces.** A noodle-stand owner who refuses to evacuate, a child separated at the station, a news anchor still broadcasting from the twentieth floor. Recurring civilians make lost districts mean something.
- **Officials are frightened.** A minister who orders the bridge blown with people on it is not a villain twist; they are a frightened person with numbers. Let the hero argue, and let the order stand or fall on play.
- **Cultists and profiteers.** Some will worship the monster, some will sell its scales. Use them to show the city's sickness, not as comic relief.

---

## Optional Presets

```
kaiju_mode: disaster   # or: defence-force | monster-hunter | guardian
```

- **`disaster`** — the hero is a civilian or first responder; no way to fight it, only to survive and save people. Grounded, terrifying.
- **`defence-force`** — the hero serves in the organisation built to stop it; plans, politics, weapons that may be worse than the monster.
- **`monster-hunter`** — monsters come often; the city has adapted, and the hero's crew harvests and studies the carcasses. Faster, more episodic.
- **`guardian`** — at least one titan defends humanity, for its own reasons; the question is what it wants in return and what happens when it loses.

**Rating ceiling.** At `standard`, the monster kills on screen: crowds crushed, a rescue that fails, bodies under sheets in a stadium morgue. At `mature-18`, kaiju is disaster at its most graphic: people crushed and burned in the street described as they are, radiation sickness eating a survivor over weeks, mutation body horror in those exposed to its blood, a government that sacrifices a district to bait the creature and buries the count, a nuclear option fired over a living city, mass graves dug by bulldozer, looting and martial-law executions in the ruins, and a hero who chose the plan that killed thousands and must live with the number. Adult survivors' desire in the shelters runs to the door and fades per `integrity.md §7`.

---

## Tropes to Embrace and to Avoid

**Embrace:** scale shown by familiar objects, the monster's roar heard before it is seen, a sympathetic creature, the weapon worse than the monster, an old scientist who was right decades ago, the city that rebuilds with the bones in its skyline, silence after the siren stops.

**Avoid:** a monster with no secret, a defence force that always wins, destruction with no named victims, the hero punching kaiju, mecha-pilot heroics replacing the city's story (switch to the mecha lens instead), and deaths the story never counts.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The harbourmaster calls the hero at 3 a.m. The tide went out a hundred metres too far and has not come back. On the exposed mud, thousands of crabs are walking inland, all in the same direction. Far out, the water is perfectly flat.

**Hard move (consequence).** The council refused the hero's evacuation request. `front:landfall` reaches 6/6: the creature comes ashore at the fish market, not the industrial port the defence force mined. The `city` track drops by 2 and `public-trust` by 1, committed with a `[Tnnnn]`. The hero's sister was working the morning auction. The Director shows the market, then the choice: run toward it, get the defence force to redirect fire, or record the creature's behaviour that might stop the next landfall.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Scale needs wide shots and cuts between the monster and the street. |
| `scene_length` | `cinematic` | Landfall set-pieces need room; reckoning scenes can drop to standard. |
| `content_rating` | `standard` or `mature-18` | `mature-18` shows the crushed, the burned and the irradiated, and the governments that spend them (see Rating ceiling). Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ health: 5, city: 10, public-trust: 5 }` | The hero, the city and the city's faith in its protectors. |
| `mortality_mode` | `STANDARD_RISK` | Civilians die in numbers; the hero is small and can too. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`, `## Arc objective`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md`, `RELATIONSHIPS.md` axes, `FACTIONS.md`.
- `systems-world.md` — CODEX-01..03 bestiary, TRAVEL-01..06 routes. `systems-trade-party.md` — REP-01..03.
- `living-world.md` — C4 genre mentality, C5 arc objective and knowledge firewall.
- `resolution.md` — §5 harm and tracks, §7 death profile. `integrity.md` — §7 content rating.
- Related lenses: [`mecha.md`](./mecha.md) (pilot and machine), [`military.md`](./military.md) (unit and command), [`horror.md`](./horror.md) (the single-drive manifestation), [`post-apocalyptic.md`](./post-apocalyptic.md) (after the city falls).
