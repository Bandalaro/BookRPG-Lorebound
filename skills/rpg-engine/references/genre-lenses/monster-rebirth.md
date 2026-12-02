# Monster Rebirth Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: monster-rebirth` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The monster-rebirth lens covers **"I woke up as a monster"**: a person dies and opens their eyes as a slime in a cave puddle, a spider in a dungeon wall, a skeleton in a crypt, a goblin runt at the bottom of the pecking order. They keep a human mind in a body the world hunts on sight. The story is **survive → evolve → be feared → find people**: grow from prey into something that matters, and discover whether anyone — monster or human — will treat them as a person. The lens leans on **`## Identity` `ancestry`** and **`## Appearance`** (the body changes with each evolution), **`## Skill tree`** (evolutions are nodes bought on committed turns), **`fear` and `trust` axes** (the hero is a monster to most and a person to a few), and **`FACTIONS.md` / reputation** (adventurer guilds, monster tribes, the dungeon's own ecology). No new mechanics: an evolution is a skill-tree purchase plus a committed identity rewrite, never a free narrated upgrade.

**How it differs from its siblings.** *Reincarnation* ([`reincarnation.md`](./reincarnation.md)): a new human life with an old mind. *Monster rebirth:* the new life is **inhuman** — the body itself is the first enemy (no hands, no voice, eight eyes, constant hunger), and every human the hero meets wants them dead before they speak.

---

## Pacing

Monster Rebirth runs on **hunger → hunt → evolve → encounter**:

1. **Hunger** — the body has needs the human mind finds alien: eat, grow, hide from bigger things. Early scenes are small, tense and physical; a cave rat is a boss fight.
2. **Hunt** — the hero takes prey, learns the body's tricks (dissolve, spin silk, reassemble bones), and climbs the local food chain. Each kill teaches something about the ecology.
3. **Evolve** — enough growth, and a threshold opens: a new form, a new sense, a new hunger. The Director offers branching forms that fit the world; the player chooses what to become, and what to give up.
4. **Encounter** — the hero meets *people*: an adventurer party clearing the dungeon, a lost child, a goblin tribe, a lonely necromancer. Each is a choice between being the monster they expect and something stranger.

Rhythm: early arcs are survival horror at bug's-eye level; mid arcs are power fantasy with a cost; late arcs are about belonging — a territory, a tribe, a name. Let the hero become truly frightening, and let the frightened be **right** to be frightened some of the time.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Evolution as advancement | `CHARACTER.md ## Skill tree` (`requires`, `cost_dp`, `status`), `## Progression` `advancement_costs`; `resolution.md` | Each evolution is a node with `requires` (enough growth, a rare kill, a place of power). Offer 2-4 branching forms when the story opens a path; buying is a committed turn. Narration never evolves the hero. |
| The body changes | `CHARACTER.md ## Identity` `ancestry`, `life_stage`; `## Appearance` `look:` | On a committed evolution, rewrite `ancestry` (slime → acid slime → ooze sovereign) and the `look:` line so the apps draw the new form. The old body is gone; say what was lost. |
| Inhuman limits | `CHARACTER.md ## Weaknesses`, `## Abilities (powers)` | No hands, no speech, sunlight, holy ground, a core that can be shattered: real Weakness rows that bite in play. An evolution can trade a weakness for a new one; it never just deletes them. |
| Monster to most, person to a few | `RELATIONSHIPS.md` `fear`, `trust`, `affection` axes (`state-files/world-and-belief.md`) | Every new human edge starts with high `fear`. `trust` is earned by deeds in sight of the NPC; one atrocity witnessed resets it. A single high-`trust` human is the campaign's turning point. |
| Hunted by the world | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The adventurers' guild, the church and nearby villages are factions starting unfriendly or worse. A "named monster" with a bounty drops further each time it is sighted; a protected village can climb to grateful. REP-03 keeps every human shop shut until then. |
| A bounty on the hero's head | `systems-quests-loot.md` QUEST-01, QUEST-04 | The guild posts a `bounty` whose target is the hero; its rank rises with the hero's notoriety. Hunters arrive as NPCs with a plan, not as random encounters. |
| The birth dungeon | `systems-world.md` DUN-01..05 | The hero often starts inside a dungeon: outlined once, rooms locked once filled. Clearing it from the inside — and meeting the delvers coming down — is the first arc. |
| Learning the ecology | `systems-world.md` CODEX-01..03 (kind `beast`) | Every monster the hero fights, eats or allies with grows a `beast` codex entry, unlocked only by what the hero actually learned. The hero's own species may have an entry humans wrote — and it is wrong. |
| The secret of the soul | `KNOWLEDGE.md` classes (`state-files/world-and-belief.md`); `living-world.md` C5 knowledge firewall | That the monster holds a human mind is a `character-known` fact. Who else learns it is recorded; a guild that knows the slime thinks will hunt it harder, or try to use it. |
| Dying again | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | Prey dies easily. Telegraph lethal threats, and if `revival` exists (a core that regrows, a phylactery), it has a cost and a location someone can find. |

---

## NPC Emphasis

- **Humans see the monster, not the mind (C4).** Villagers scream, priests pray, adventurers draw steel. Nobody listens to a spider's argument. The setting's mentality says monsters are killed; the hero has to break that one person at a time.
- **Hunters are people too (C2c).** The adventurer party in the dungeon has a healer who is paying off her mother's debts and a captain who lost a brother to a monster like the hero. Some can be reasoned with; some will never stop.
- **Monsters have societies.** Goblin tribes with chiefs and shamans, a hive with a queen, an old dragon who finds the hero amusing. Monster NPCs reason from hunger, hierarchy and territory, not human morality.
- **The first friend matters most.** A lost child, an outcast mage, a starving beast-tamer. Their `trust` edge is fragile and precious; the Director puts it in danger when the hero grows careless or cruel.
- **Desperation makes allies (C2d).** A village facing a worse monster, a hunter with a dying partner: high need can make humans bargain with the thing they fear.

---

## Optional Presets

```
monster_form: slime      # or: spider | undead | beast | goblin | other
monster_path: monstrous  # or: guardian | sovereign | hidden
```

- **`monster_form`** — the starting body; sets the first weaknesses, senses and evolution branches. `other` lets the player name something stranger.
- **`monstrous`** — the hero leans into what they are: apex predator, feared name, a body count. The drama is what humanity survives.
- **`guardian`** — the hero protects a village, a forest or a child the world would kill; feared by outsiders, loved inside.
- **`sovereign`** — the hero gathers monsters into a tribe, then a nation (pairs with [`kingdom-builder.md`](./kingdom-builder.md) later).
- **`hidden`** — the hero evolves toward a human-passing form and lives among people under a lie that can break.

**Content ceiling.** At `standard`, the hunt is real: blood, kills, a party wiped out in the dark and the hero eating what they killed, shown and cut away. At **`mature-18`** this lens delivers **monster horror from inside the monster**: graphic predation and devouring, dissolving prey alive, body horror of each evolution (bones splitting, flesh re-knitting, eyes multiplying), adventurers torn apart and the gear left in the slime, monster-tribe brutality and slave-pens, the hero doing monstrous things and living with the taste, crude speech once the hero has a mouth, and adult desire with a humanoid-evolved hero written to the door and faded per `integrity.md §7`. Sexual violence stays off the page; no minor is ever in a romantic or sexual frame, and no romance or allure attaches to a non-humanoid or child-like form.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first kill as a horror scene, eating to learn, the evolution menu with a cost, the adventurer who lowers her sword, the dungeon boss who was once prey too, a name given by a child, a village that leaves offerings, the hero's reflection in a pool after each evolution.

**Avoid:** evolving every few scenes, a monster body with no real limits, humans who instantly accept the hero, monster tribes as faceless mobs, and a hero who never has to choose between hunger and mercy.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero, a fist-sized cave slime, is digesting a bat when torchlight crawls down the tunnel. Four voices, laughing about the bounty on "the acid thing" on floor two. One of them steps in the hero's leftover acid and swears. Nothing has happened yet; the hero has been told who is coming and why.

**Hard move (consequence).** The hero hid but did not leave. The guild's `bounty` on the acid slime rises a rank after the delvers report the burned boot, and their healer, Ressa Vel, is cornered by a cave bear in the next chamber. The `fear` edge from Ressa toward the hero is high; the hero is still hungry. The move is committed with a `[Tnnnn]` and shown; the hero chooses: let the bear finish her, eat the bear's leavings, or save the woman whose friends came to kill them.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` | Inner monologue, evolution reveals and SFX-heavy hunts suit a framed voice. |
| `scene_length` | `standard` | Small hunts stay brisk; first meetings with people need room. |
| `content_rating` | `standard` | The genre is a predator's life; standard shows the blood. `mature-18` goes to full predation and body horror (see the content ceiling); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ hunger: 3, humanity: 5 }` | Hunger pushes toward the next kill; humanity falls with every cruelty and rises with every mercy. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/checkpoint-and-character.md` — `CHARACTER.md ## Identity` (`ancestry`), `## Appearance`, `## Weaknesses`, `## Skill tree`.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `KNOWLEDGE.md`, `FACTIONS.md`.
- `systems-world.md` — DUN-01..05 dungeons, CODEX-01..03. `systems-quests-loot.md` — QUEST-01/04 bounties. `systems-trade-party.md` — REP-01..03.
- `living-world.md` — C2c personality gating, C2d desperation, C4 genre mentality, C5 knowledge firewall.
- `resolution.md` — buying nodes on a committed turn. `integrity.md` §7 — content rating and the fade.
- Related lenses: [`reincarnation.md`](./reincarnation.md), [`isekai.md`](./isekai.md), [`dark-lord.md`](./dark-lord.md), [`survival.md`](./survival.md), [`horror.md`](./horror.md).
