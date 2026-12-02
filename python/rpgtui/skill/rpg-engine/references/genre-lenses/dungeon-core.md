# Dungeon Core Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: dungeon-core` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The dungeon-core lens covers campaigns where the hero **is the dungeon**, or the bound keeper of one: a crystal heart buried in rock that wakes, feels its tunnels as a body, and must grow or be shattered. Adventurers are weather, food, threat and, sometimes, the only company it has. The hero builds floors, breeds monsters, baits rooms with treasure, and learns that a town grows up around any dungeon that pays. It is the dungeon crawl seen from the other side of the trap. The lens leans on **`EXPLORE.md`** (DUN-01..05: the floors are kept, and a built room is locked), **`HOUSING.md`** (the core as a holding: hoard, minions, upgrades), **`LOOT.md`** (the lure), **`QUESTS.md`** (the guild's bounties on the hero's own boss), and **story fronts** for the parties coming down the stairs. No new mechanics: the dungeon is a dungeon row, the hoard is a stash, a minion is staff, a lure is loot.

**How it differs from its siblings.** *LitRPG* ([`litrpg.md`](./litrpg.md)) and *Tower* ([`tower.md`](./tower.md)): the hero climbs the challenge. *Dark Lord* ([`dark-lord.md`](./dark-lord.md)): the hero rules a realm and armies. *Dungeon core*: the hero cannot leave, sees only inside its own walls, and wins by being worth entering and hard to finish.

---

## Pacing

Dungeon core runs on **build → lure → delve → feed**, with a slow grow-or-die clock beneath it:

1. **Build** — spend what was gathered: a new room, a trap, a monster nest, a deeper floor. The hero designs in detail (what is in the room, how it kills, where the shortcut hides), and that design is final once built.
2. **Lure** — word must reach the surface. A chest of real treasure in room one, a rare herb that only grows in the hero's damp, a rumour planted by a captured scout. Too little lure and nobody comes; too much and the kingdom sends an army.
3. **Delve** — a party enters. The hero watches every step through its stone: who scouts, who limps, who argues about splitting the loot. Run the delve as a tense close-third from the walls, room by room.
4. **Feed** — what the delve left behind: essence from the fallen or the frightened, dropped gear, a survivor who flees to tell the guild, a corpse the slimes take in a day. Then build again.

Under it all runs **the cleanse clock**: every adventurers' guild treats a growing dungeon as a quest. When the hero's boss becomes a bounty, a real party is coming to break the core. Grow too fast and that party is elite; grow too slow and a rival dungeon or a collapse takes the hero first.

Rhythm: one build decision and one delve beat per session is plenty. The most memorable dungeon-core scenes are moral ones: the child who wandered in, the party that only needs one herb for a dying mother, the old adventurer who comes down every spring to talk.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The dungeon body | `systems-world.md` DUN-01..05, `EXPLORE.md` (`## dungeon`, `## room`, `floors`, `final`, `state`) | The hero's body is a dungeon row. DUN-01 outlines 1–5 floors of 1–8 rooms once; the `final` room is the core chamber, and its "boss" is the hero's guardian. Growth past that outline is a NEW dungeon row (a deeper wing: `dungeon:<core>-depth2`) declared on a committed turn, never a rewrite of the first. |
| Building a room | DUN-03 (`stub` → `filled`, then locked) | When the hero builds a room, its design (`desc`, `foes` ≤ 4, `items` ≤ 3, `keys` ≤ 2, `traps` ≤ 3) is the fill: the room goes `filled` and is locked. To change it the hero must collapse it in the fiction and build a new room elsewhere. Design is permanent; that is the genre's weight. |
| Keys and gates | DUN-02 (`key`), DUN-05 (traps = engineer, locks = lockpick, search = perceive) | Gated rooms protect the core. Intruders test traps with `engineer`, locks with `lockpick`, secret doors with `perceive`; roll THEIR checks honestly per LITE-03. A trap the hero built is not an auto-kill. |
| The core as holding | `systems-pastimes.md` HOME-01..05; `HOUSING.md` `## holding`, `## upgrade`, `## stash` | The dungeon is an owned holding (`tenure own`). The hoard is the `stash`; HOME-04 upgrades are how the core matures: `storage` (a deeper hoard), `rest` (faster recovery after a raid), `craft` (better trap work), `income` (a steady trickle of essence or tolls). |
| Minions and monsters | `HOUSING.md` `## staff` (`role`, `tier`) and `## animal` (`kind`, `species`, `personality`); HOME-05 (staff = lead, pets = tame) | A thinking lieutenant (the kobold chief, the dungeon sprite) is a staff row with a `RELATIONSHIPS.md` edge. Bred beasts are `animal` rows. Commanding them uses `lead` and `tame`; a nest of nameless rats is prose, not rows. |
| Essence | `STATE.md` `tracks` (numeric `name=value/max`) | Essence is a track, e.g. `essence=6/10`. Gained when intruders bleed, fear, die or simply linger; spent to build. The Director names the cost of each build before the hero commits; never a free room. |
| The lure | `systems-quests-loot.md` LOOT-01..07 (`rarity`, `identified`), LOOT-06 | Treasure placed in rooms is proposed and clamped by the `loot` helper like any drop. A legendary blade in room one brings legends to the door. LOOT-06 still caps every bonus at +3, for intruders and minions alike. |
| Bounties on the hero | `systems-quests-loot.md` QUEST-01..06 (`kind bounty`, `rank`, `deadline`) | The guild's board posts quests against the dungeon ("Slay the Grey Warden of Hollowmere"). The hero sees a posting only if a captured scout, a spy or overheard talk reveals it. Bounty rank tells the hero how strong the next party will be. |
| Surface standing | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The guild, the nearby village, the crown and the temple are factions. A dungeon that pays out fairly is "pleased" (a boomtown); one that slaughters rookies is "outraged" (a cleanse). |
| Parties as fronts | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `tag`, `stage`) | Each known party is a front with tag `—` that ticks on the surface: training, recruiting a cleric, buying fire oil. A rival dungeon in the same hills is a `rivalry` front (`competition` → `feud` → `vendetta`); the crown deciding to seal the hills is `political`. |
| Walls are eyes, nothing more | `living-world.md` C5 knowledge firewall; `KNOWLEDGE.md` statuses | The hero knows only what happens inside its stone. Surface news arrives as `rumor` from intruders' talk and becomes `known` only when confirmed. Never narrate a guild meeting the core could not hear. |
| Shattered | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival`; `systems-pastimes.md` LEG-01..04 | The core breaking is death. With `revival`, a cracked core may regrow at a terrible price (a floor lost, a minion's life). Ironman cores leave a legend: how many floors, how many fell. |

---

## NPC Emphasis

- **Adventurers are people, seen from the ceiling.** Give each party a leader, a liability, a secret and a reason to be poor enough to come down here. Per C0, they plan without the hero: they map, retreat, return with better gear, and sell the map to others.
- **The minion lieutenant is the hero's voice in the dark (C2c).** A loyal sprite, a scheming goblin, a golem that asks questions. An independent lieutenant argues with cruel designs; a reliant one obeys and suffers for it. They are the hero's only conversation most days.
- **The town that grows.** Innkeepers, smiths and healers settle at the dungeon mouth because the dungeon pays them. Kill too many customers and the town empties; feed it well and it defends the hero against the crown.
- **Rival cores and old powers.** Another dungeon in the hills poaches adventurers. Something older sleeps beneath the deepest floor, and digging down wakes it.
- **The returning one.** One adventurer comes back again and again: to train, to grieve a friend lost on floor two, or because they have started talking to the walls. Let that bond be slow and real (C1).

---

## Optional Presets

```
core_role: core           # or: keeper | sprite
core_ethic: balanced      # or: benevolent | predator
```

- **`core`** — the hero is the crystal itself: no body, senses through stone. **`keeper`** — a person bound to a core, who can walk its halls and die in them. **`sprite`** — the hero is the core's fairy companion, and the core is a strange, hungry partner.
- **`balanced`** — the classic loop: lure, test, take a toll, let most leave. **`benevolent`** — a training dungeon that rarely kills and wants the town to thrive (pair with [`cozy.md`](./cozy.md)). **`predator`** — the dungeon feeds on death and grows fat on it.

**Ceiling by rating.** `all-ages`: traps that sting and send intruders running, a party that never comes back, the fear of being shattered. `standard`: blood on the spikes, adventurers killed on screen, grief at the inn above, a charged bond with the keeper's visitor and a kiss in the torchlight. **`mature-18` goes to the limit:** trap deaths narrated in full from the walls (a pit of stakes and the slow death in it, acid that takes skin and then the rest), slimes digesting the fallen over days, a party broken by a maze until they turn on each other, a cleanse army burning every floor and the hero feeling each room die, intruders captured and kept, cults that throw sacrifices down the shaft, and the core's own appetite growing monstrous. Adult desire between adult characters (a keeper and a returning adventurer, a lieutenant's devotion) can run charged to the threshold; any sex scene fades per `integrity.md §7`. Sexual violence never appears on screen.

---

## Tropes to Embrace and to Avoid

**Embrace:** a first room so stupid it works, the mimic chest, the boss with a name and a personality, the dungeon town economy, a loyal rookie who comes back as a veteran, a rival core's sabotage, the "this floor is a puzzle, not a fight" room, a cleanse party that the hero has to respect.

**Avoid:** essence that never runs short, rooms rewritten after they are built, adventurers who walk blindly into every trap, a core that knows the whole surface world, and growth with no attention from the guild.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The party of four that fled floor two last week does not come back. Instead a lone woman in grey enters room one, ignores the chest, and spends an hour tapping the walls with a silver rod, writing in a book. On her way out she speaks to the ceiling: "You're young. They'll send people for you before the thaw." Nothing has happened yet; the hero has been told.

**Hard move (consequence).** The hero kept building upward and baited room one with an epic shield. The cleanse front `front:guild-cleanse` matures: the guild posts `quest:slay-hollow-warden` at rank 3, and a hardened party arrives with a cartographer's copy of the grey woman's map. They bypass both traps on floor one and burn the goblin nest in room 1-4. The minion chief's staff row is struck; the stash loses the shield to the party. The move is committed with a `[Tnnnn]` and shown; the hero chooses: seal floor two, bargain through the sprite, or spend the last essence on a guardian.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Delves are watched from every wall; cut between rooms like a heist. |
| `scene_length` | `standard` | One build, one delve beat, room for an intruder's voice. |
| `content_rating` | `standard` | Real deaths in real traps; raise to `mature-18` for a predator dungeon and its full carnage (sexual content fades per `integrity.md §7`). |
| `tracks` | `{ essence: 10, integrity: 5 }` | Essence to build; integrity is how close the core is to cracking. |
| `mortality_mode` | `STANDARD_RISK` | The cleanse party must be a real threat. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-world.md` — DUN-01..05 floors, rooms, keys and traps.
- `systems-pastimes.md` — HOME-01..05 the core as a holding, staff, animals, stash; LEG-01..04 Ironman cores.
- `systems-quests-loot.md` — LOOT-01..07 the lure, QUEST-01..06 bounties, LITE-03 checks.
- `systems-trade-party.md` — REP-01..03 surface factions.
- `state-files/checkpoint-and-character.md` — `STATE.md` `tracks`, `## Death profile`.
- `state-files/engine-ledgers.md` — `## Story fronts`, `## Hidden facts`. `state-files/world-and-belief.md` — `KNOWLEDGE.md`, `FACTIONS.md`.
- `living-world.md` — C0 forward motion, C1 emotion, C2c personality gating, C5 knowledge firewall. `integrity.md` — §7.
- Related lenses: [`tower.md`](./tower.md), [`litrpg.md`](./litrpg.md), [`dark-lord.md`](./dark-lord.md), [`shopkeeper.md`](./shopkeeper.md) (the inn at the dungeon mouth), [`horror.md`](./horror.md).
