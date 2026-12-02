# Western Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: western` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The western lens tunes Director emphasis for campaigns about frontier law, lone riders, and the slow ripening of a showdown. It leans on **a `rivalry`-tagged story front as the showdown clock**, **`respect` and `fear` as the currency of a town**, **`FACTIONS.md` for the railroad, the ranchers, and the law**, **C4 frontier-code mentality**, and **land and water as the thing everyone is really fighting over**. No new mechanic; violence is governed by `content_rating` and `integrity.md` §7.

---

## Pacing: Arrival, Pressure, Noon

Westerns are about a stranger and a town, and about the gap between the law on paper and the law at hand. Pace in four movements:

1. **Arrival** — the hero rides into a place with its own settled arrangements. Show the town as a character: who sits where, who does not look up, what the one clean building costs. The first scene should make the player feel the town's weather, its water, and its fear.
2. **The squeeze** — a power (the cattle baron, the railroad, the corrupt marshal) is tightening something: a well, a deed, a freight rate. The hero is offered a side before they understand the stakes.
3. **The long walk** — pressure builds in small, quiet, slow scenes: a closed door, a burned barn, a deputy who no longer meets the hero's eye. Silence is a beat; use it.
4. **Noon** — the showdown. It is short, specific, and earned. The scenes before it are long; the exchange itself is brief and final. Aftermath matters as much: who stays, who rides on, what the town does with its own history.

**Key discipline:** let distance be real. A ride across open country is a scene, not a transition: heat, thirst, a horse that favors a foreleg, a smoke line on the horizon. Space is the genre's pacing tool.

---

## Engine Hooks

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Showdown clock** | `state-files/engine-ledgers.md ## Story fronts` (`front`, `clock`, `tag: rivalry`, `stage`) | Run the central grudge as a `tag: rivalry` front in `GM_SECRET.md`, e.g. `front:dalton-feud`, clock 0/6. It matures into a feud/vendetta, which is the showdown. Tick it on provocations, not on elapsed time alone; the town feels each tick. |
| **Land-and-water front** | `state-files/engine-ledgers.md ## Story fronts` (`tag: —`) | A second, untagged front for the real resource: `front:creek-diverted`, `front:rail-survey`. The gunfight is the visible symptom; this front is the cause. Advance it between showdowns so the hero can win a fight and still be losing the valley. |
| **Respect and fear as town currency** | `state-files/world-and-belief.md ## RELATIONSHIPS.md` axes `respect`, `fear`, `trust` | A reputation is built on these axes. A man who is feared but not respected gets obeyed to his face and shot in the back; a man respected but not feared gets robbed politely. Track both, and let townsfolk treat the hero according to the pair. |
| **Law and power blocs** | `FACTIONS.md` (`state-files/checkpoint-and-character.md` Powers/houses) | Model the marshal's office, the ranch, the railroad, and the settlers as factions with separate standings. The hero is rarely welcome to all; a favor to one is a debt owed to it and a mark with the rest. |
| **Frontier-code mentality** | `living-world.md` C4 genre-mentality vocabulary (grimdark/survival + noble/feudal strands) | NPCs reason from the code: a man's word, hospitality, not shooting first (or being known for it), water and grazing rights, scorn for the town man and the greenhorn. They judge the hero by whether they keep a promise, not by their intentions. |
| **Debt and desperation** | `living-world.md` C2d (desperation override) and `## Dependencies` in `state-files/world-and-belief.md` | A homesteader with a foreclosure coming, a deputy with a drinking problem: need drives choices. Use `material` dependencies for mortgages and `emotional` ones for family, and make the squeeze personal. |

---

## NPC Emphasis

The town is a cast, not scenery. Per C2c (personality gating) and C4:

- **The lone rider's counterweight is a person who stays.** Give the hero someone rooted: the widow with the claim, the barkeep, the doctor. Their `values` (home, patience, memory) set the stakes of the rider leaving or staying.
- **The antagonist is a reasonable man in his own mind.** The cattle baron remembers the winter he built the herd; the sheriff remembers the last three he buried. Their `drives` should be defensible, so the hero's choice to oppose them costs something.
- **Old gunmen know the price.** A veteran who will not draw is a stronger beat than one who will. Use `suppresses_as` on a man who wants to stay quiet and a `tells:` entry for what he does with his hands.
- **Townsfolk keep their own counsel.** Fear mutes testimony. People who saw the killing give a version of "I was inside" until `trust` and `respect` toward the hero cross the threshold (≥ 0.5 per C3 close-ally) to say otherwise; log what they know in `KNOWLEDGE.md` as `rumor` or `suspected` until then.
- **Outsiders are watched.** The railroad agent, the circuit judge, the Pinkerton: each wants something from the town and speaks in that institution's cadence.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
western_tone: revisionist   # or: classic | spaghetti
```

- **`classic`** — a clear moral frontier. Lines between law and outlaw are readable; courage and honor are rewarded. The hero's choices are about *standing up*.
- **`revisionist`** — the frontier is a grind of dust, debt, and displaced people. Law is a tool of whoever owns it; every win has a cost to someone the hero could name. Choices are about *what you refuse to become*.
- **`spaghetti`** — operatic and stylized: long silences, close-ups, sudden brutality, mercenary bargains, mythic faces. Beats are held and then broken. At `mature-18` the break is savage: a man's hands smashed so he can never draw again, a bounty brought in as a head in a sack, a whole town gunned down at noon.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic (or literary for revisionist) | Wide shots, long silences, and cut-to-the-draw framing suit the genre; literary carries the grit and moral weight of revisionist play. Avoid manga panels. |
| `scene_length` | standard | Slow burn needs room; reserve epic for the showdown and the final ride. |
| `content_rating` | standard (classic) or mature-18 (revisionist/spaghetti) | Standard: men shot dead in the street, a hanging, saloon flirtation. Mature-18 is the Blood Meridian frontier: gut-shot men dying for hours, scalping and massacre, lynch mobs, a homestead burned with the family inside, brutal frontier justice, villains' slurs inside the fiction (never aimed at real groups), the brothel above the saloon and the morning after (fades per `integrity.md` §7). |
| `tracks` | `{ health: 5, stress: 4 }` (+ optional `notoriety`) | Stress carries the long-held tension; an optional `notoriety` track suits outlaw heroes whose name travels faster than they do. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — the nine-stage loop; show the town's response to each hero action in world-sim.
- **`state-files/engine-ledgers.md`** — `## Story fronts` carries both the feud and the land/water pressure.
- **`state-files/world-and-belief.md`** — `RELATIONSHIPS.md` axes and `## Dependencies` carry reputation and debt.
- **`living-world.md` C2c, C2d, C4** — personality gating, desperation, and frontier-code mentality.
- **`prose-craft.md` D2, D3, D5.1** — sensory detail, pace-for-drama, and sound carried in prose for cinematic or literary styles.
- **`integrity.md`** — player agency and the graphic-violence/sexual-content lines.
- Related lenses: [`adventure.md`](adventure.md), [`action.md`](action.md), [`mafia.md`](mafia.md), [`post-apocalyptic.md`](post-apocalyptic.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the town closes around the stranger):**
> The saloon does not stop when you walk in. That is the tell. The piano keeps its tune, a man at the bar studies his glass with the attention of someone reading scripture, and the barkeep sets your whiskey down with a hand that is steady and a face that is not. By the window, someone has turned a chair to face the door.

**Hard move (the squeeze lands):**
> You find the creek at first light. It runs thin, brown, and wrong, a dam of fresh-cut timber upstream, and the Hadleys' cattle bunched at the bank bawling at dry stones. Behind you, hooves; three riders, unhurried, because they have all day and you do not. The marshal's star is on the man in the middle. He lifts two fingers to his hat. "Morning. Heard you've been asking about the water."

The soft move tells the player the rules of the room without anyone speaking. The hard move makes the consequence of the previous scenes real: the hero's inquiry has moved a front and now the law is on the other side of the problem. The western lens holds the hard move until the town's silence has said everything it can.
