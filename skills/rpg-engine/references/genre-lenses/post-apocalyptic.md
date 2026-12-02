# Post-Apocalyptic Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: post-apocalyptic` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The post-apocalyptic lens tunes Director emphasis for campaigns set after the collapse, where the story is **scarcity and what it does to people**, **salvage and what the old world left behind**, and the choice between **surviving and rebuilding**. It leans on **scarcity fronts**, **`trust` and `obligation` as the survival economy**, **`FACTIONS.md` for settlements over the ruins**, **C4 grimdark/survival mentality**, and the **`stress` track**. No new mechanic; violence is governed by `content_rating` and `integrity.md` §7.

---

## Pacing: Need, Find, Cost, Choice

The genre's engine is a cycle of need and moral tradeoff:

1. **Need** — something runs out: clean water, medicine, fuel, ammunition, a place to be safe. Establish what a day without it looks like.
2. **The find** — salvage: a sealed vault, a convoy wreck, a working generator, a stranger with a map. Show the old world through its leftovers (a child's drawing under dust, a sign for a store that is a shape in the weeds). Every find is also a question: who left it, who wants it?
3. **The cost** — taking it costs something: a risk, a trade, a favor owed, a person left outside. No windfall arrives clean.
4. **The choice** — hoard or share, trust or leave, rebuild here or move on. The campaign's meaning lives in what the hero does when surviving and being decent point in different directions.

**Key discipline:** scarcity must be real but never a punishment. Make a hunger or a failed trade create a story, not a dead end. When the hero is cornered, offer a way through with a price. Tragedy is allowed; futility is not.

---

## Engine Hooks

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Scarcity as a story front** | `state-files/engine-ledgers.md ## Story fronts` (`front`, `clock`, `goal`, `next`) | Model the pressure as a front: `front:well-failing`, `front:winter-stores`, clock 0/6. It ticks when stocks drop or raiders hit, and matures into a concrete crisis (the settlement splits, the well dries). Surface the clock in the world, not as a number. |
| **Resource tracks** | `CAMPAIGN.md tracks` (`state-files/checkpoint-and-character.md`; live values in `STATE.md`) | Declare tracks such as `water`, `rations`, or `fuel` with a max (`name=value/max`). Spend them on travel and on hard choices; recovery is a scene, not an auto-refill. |
| **Settlements as factions** | `FACTIONS.md` (`state-files/checkpoint-and-character.md` Powers/houses) | Each enclave (a walled farm, a salvage guild, a bunker cult, a roaming convoy) is a faction with its own standing for the hero and its own rules about outsiders. Alliances come with obligations. |
| **Obligation economy** | `state-files/world-and-belief.md ## RELATIONSHIPS.md` axes `trust`, `obligation`, `fear`; `## Dependencies` (`material`, `emotional`) | Debts of water, medicine, or rescue are the currency. A person who owes the hero is bound by `obligation`; a settlement that fears them gives less trust and more caution. Dependencies are the pressure points raiders and leaders use. |
| **Desperation override** | `living-world.md` C2d (rule-based, never a dice roll) | When an NPC's `need:` reaches `high` and conditions meet, they act against their values: steal, betray, abandon. Make it human and legible; the hero should understand why, even when they cannot forgive it. |
| **Survival mentality** | `living-world.md` C4 (grimdark/survival: scarcity, distrust, pragmatism) | NPCs reason from scarcity; cooperation is chosen, not assumed. They test strangers, ration kindness, and keep a private account of who owes whom. |
| **What the old world knew** | `state-files/world-and-belief.md ## KNOWLEDGE.md` classes `confirmed\|known\|suspected\|rumor\|false` | Pre-collapse knowledge (what caused it, where a seed vault or reactor sits) arrives as rumor and survivor myth. Mark most of it `rumor` or `false` until the hero verifies it in the ground. |

---

## NPC Emphasis

Everyone has a ledger. Per C2c and C4:

- **Every survivor carries a loss.** Give each major NPC a specific absence (a child, a trade, a name) that shapes `drives` and `values`. A medic who keeps working because stopping means thinking.
- **The rebuilder and the survivor disagree for good reasons.** One NPC wants the settlement to plant for next year; another wants to stockpile and keep the gates shut. Both are right about something, so the hero's alliance matters.
- **Warlords are administrators.** The raider chief has a logistics problem and a lieutenant who wants her job. Menace comes from competence: the cruelty is real and deliberate, a policy rather than a tantrum.
- **Kindness is expensive and therefore memorable.** An NPC who shares last night's food is making a real sacrifice; let their `affection` and `obligation` axes show the weight of it.
- **Scavengers speak in trade-craft.** Terse, practical, full of nicknames for places and risks (the Hollow, the Glass Mile). Use `speaks_about` to carry the geography of the ruined world.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
apocalypse_tone: grim   # or: hopeful | pulp
```

- **`grim`** — scarcity is relentless and trust is rare. Choices have hard costs; the question is what the hero will not do to survive. At `mature-18`: cannibal clans and the larder they keep, raiders who crucify trespassers along the road, slavers' pens, radiation sickness shown sloughing off a body, mercy killings, the hero leaving someone to die for a jerrycan.
- **`hopeful`** — the world is wrecked but healing. Seeds sprout, a school opens, a trade route returns. The question is what the hero helps build, and who tries to stop it.
- **`pulp`** — mutant wastelands, road warriors, and absurd gear. Color and momentum over deprivation; scarcity is a flavor, not a grind.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary (grim/hopeful) or cinematic (pulp) | Close interiority and sensory detail carry hunger, weather, and loss; cinematic suits pulp road-chases. |
| `scene_length` | standard | Room for quiet scavenging and aftermath; epic for a siege or a convoy fight. |
| `content_rating` | standard (hopeful/pulp) or mature-18 (grim) | Standard: real killing, bodies in the ruins, grief. Mature-18 shows the end of the world at full weight: graphic violence, cannibalism, slavery, addiction to whatever is left, despair and moral collapse, strong language, desire between survivors and the morning after (fades per `integrity.md` §7); sexual violence by raiders exists only as backstory with weight. Improvised weapons and drugs stay fictional, never a method. |
| `tracks` | `{ health: 5, stress: 5, rations: 6 }` (+ optional `water`) | Stress is the cost of living on the edge; a supply track makes scarcity felt and tradeable. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md`** — world-sim and story-fronts stages keep scarcity and raiders moving between scenes.
- **`state-files/engine-ledgers.md`** — `## Story fronts` for scarcity and faction pressure.
- **`state-files/world-and-belief.md`** — `RELATIONSHIPS.md`, `## Dependencies`, and `## KNOWLEDGE.md`.
- **`living-world.md` C2c, C2d, C4** — personality gating, desperation, survival mentality.
- **`prose-craft.md` D2, D3** — sensory texture of ruin, and pace-for-drama.
- **`integrity.md`** — player agency and violence/sexual-content lines.
- Related lenses: [`horror.md`](horror.md), [`western.md`](western.md), [`science-fiction.md`](science-fiction.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the old world, quietly):**
> The pharmacy's shelves are stripped, but someone has swept the floor. Not recently; the dust lies even again. In the back, behind the counter, a hand-lettered card is taped to the register: *OUT OF STOCK — BACK TUESDAY.* The ink is the faded blue of a pen that stopped working years ago.

**Hard move (the cost of the find):**
> The antibiotics are real. Eight vials, sealed, the label still legible. You are turning one over in the dark when the cough starts behind you: a boy from the canal settlement, hollow-eyed, who followed you in. He sees what you hold. He does not ask. Back at the wall, Marta's fever is climbing, and the boy is looking at the vials as if they were a door.

The soft move gives the player a world to read. The hard move makes salvage into a choice between people. The post-apocalyptic lens uses scarcity to make the hero's ethics concrete, not to make the player suffer.
