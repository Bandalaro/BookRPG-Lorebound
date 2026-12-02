# Reverse Isekai Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: reverse-isekai` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The reverse-isekai lens covers **the fantasy being in our world**: a demon lord who falls through a portal into a rainy city and has to work the late shift at a burger counter, an elf knight who wakes in a hospital car park, a dragon who is now a woman with no ID, a hero's party that lands in a school gym mid-assembly. The hero is a stranger with real power and no paperwork. The story is **culture shock → survival → secrecy → the old world follows**: learn trains, money and phones; build a life; hide what you are; and face whoever (or whatever) comes through the gap after you. The lens leans on **`living-world.md` C4** (the hero thinks like their home world; everyone else thinks modern), **`KNOWLEDGE.md`** (who knows what the hero really is), **SHOP-01 era pricing and HOME-01 rent** (money is a real, daily problem), and **`## Weaknesses` / `## Abilities`** (power that works differently, or barely, here). No new mechanics: the modern world is the setting, and its rules are ordinary ones.

**How it differs from its siblings.** *Isekai* ([`isekai.md`](./isekai.md)): a modern person learns a fantasy world. *Reverse isekai:* a **fantasy person learns ours** — and the comedy, menace and pathos come from a being of real power meeting landlords, cameras and bureaucracy. *Urban fantasy* ([`urban-fantasy.md`](./urban-fantasy.md)): a hidden magical world that was always here; in reverse isekai the magic **arrived** — with the hero.

---

## Pacing

Reverse Isekai runs on **arrival → adapt → exposure → crossover**:

1. **Arrival** — the hero lands somewhere mundane and alarming: a convenience store, a motorway verge, a police cell. First scenes are pure culture shock played straight from the hero's point of view (the iron carriage that roars, the glowing slate everyone stares into).
2. **Adapt** — the hero needs food, a roof and money. A kind or cynical local takes them in; a job, a lie and a routine follow. The Director makes ordinary tasks real obstacles: no ID, no bank, no idea what a bus fare is.
3. **Exposure** — the hero's nature leaks: a spell caught on a phone, a mugger thrown through a wall, a dragon's appetite at the supermarket. Someone notices — a journalist, an agency, an online crowd, a local gang.
4. **Crossover** — the old world follows: a pursuer, a rival, a desperate ally, a curse. Now the hero must protect the new life with the old power — and decide which world they belong to.

Rhythm: alternate low-key slice-of-life (learning to cook, a first friendship, a shift gone wrong) with sharp intrusions of the hero's old life. The joke is never that the hero is stupid; it is that a brilliant mind is applying the **wrong rulebook** — and sometimes the wrong rulebook is better.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Two mentalities | `living-world.md` C4 genre mentality | Modern NPCs reason modern (cred, rules, risk, law). The hero reasons like their world (honour, rank, oaths, the sword). Per C4, neither side's worldview reshapes the other by declaration; each change is earned in play. |
| Real-world money | `systems-trade-party.md` SHOP-01, SHOP-02 (era unit = the cheapest meal) | Set the era unit at genesis for the modern city. Prices follow the helper; the hero's gold coin is a `curio` a pawnshop underpays for. Money is a daily problem, not a backdrop. |
| A roof | `systems-pastimes.md` HOME-01, HOME-03 | Rent is paid up front and runs by the day; falling behind warns, then evicts. The hero's first stable home is a victory. |
| Power that works differently here | `CHARACTER.md ## Abilities (powers)`, `## Weaknesses` | At genesis decide what the gap did: magic weakened, needing a rare source, or unchanged but impossible to hide. Write it as Weakness rows that bite ("mana thin: spells above rank 1 need a ley-site"). Recovering power is skill-tree growth, not narration. |
| The masquerade | `KNOWLEDGE.md` classes and statuses (`state-files/world-and-belief.md`); `SKILL.md` rule 7 | That the hero is from another world is `character-known`. Each person who learns it is recorded; footage online is `rumor` for the public and `confirmed` for the agency that bought it. |
| Institutions as factions | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Police, a secret agency, the hero's employer, the neighbourhood, a local gang, the hero's online fans are factions. REP-03 gates: an agency below `min_tier` will not help, and may detain. |
| The household | `systems-trade-party.md` PARTY-01..05 | Up to three companions — the host who took them in, a sceptical sibling, a fellow world-crosser. Each has a personal `quest` (rent, exams, a dead parent's mystery) the hero can serve; loyalty grows when they do. |
| The old world follows | `GM_SECRET.md ## Story fronts` and `## Hidden facts` | Pursuers, a sealed rival and the reason the gap opened are fronts that tick off-screen. Why the hero fell through is a gm-secret the arc reveals. |
| The modern calendar | `systems-world.md` CAL-01..03 (Gregorian weekdays) | Rubbish day, exams, holidays and shift rotas shape NPC routines. A first festival or birthday in the new world is a scene. |
| Learning the world | `systems-world.md` CODEX-01..03 (kind `lore`) | The hero's notes on "lifts", "taxes" and "anime" grow as `lore` entries, unlocked only by what they actually learned — and some notes are confidently wrong. |

---

## NPC Emphasis

- **Locals are not props (C2c).** The convenience-store manager, the neighbour with the dog, the high-schooler who livestreams the hero. Each has a life the hero walks into; each reacts to the stranger from their own needs and fears.
- **The host is the heart.** The person who takes the hero in — out of kindness, debt, loneliness or a camera deal — is the campaign's first real bond. Let them be tired, funny and in over their head.
- **Modern power is power.** A bureaucrat with a stamp, a landlord, a viral post and a police record can stop a demon lord cold. Authority figures are dangerous because the hero cannot fight them the old way.
- **World-crossers are not allies by default.** Another being from home may be a former enemy now working at the same café, a hunter sent to bring the hero back, or someone who prefers this world and will kill to stay.
- **Desperation leaks the secret (C2d).** A host facing eviction may sell the hero's story; a sick child's parent may beg for a miracle. High need drives the masquerade's worst breaks.

---

## Optional Presets

```
reverse_tone: comedy        # or: drama | thriller
reverse_power: weakened     # or: intact | dormant
```

- **`comedy`** — the culture-shock sitcom: the dark lord at the part-time job, the knight vs. the vending machine. Real stakes, light touch.
- **`drama`** — exile and belonging: grief for a lost world, a new family, the choice to stay or go home.
- **`thriller`** — the agency, the pursuers and the press close in; the masquerade is a ticking bomb.
- **`weakened`** — magic is thin here; power is regained slowly. **`intact`** — full power, impossible to hide; drama is restraint. **`dormant`** — powers sleep until a trigger; the hero starts as an ordinary stranger.

**Content ceiling.** At `standard`, the old world's violence intrudes: a pursuer cuts down a security guard, a monster loose in the underground, blood on a station floor, an ordinary person who does not survive. At **`mature-18`** this lens delivers **fantasy brutality on modern streets**: a demon's massacre in a shopping centre, graphic sword and spell wounds in a hospital corridor, a hero's old war-crimes surfacing in a world with cameras, interrogation and vivisection threats in an agency black site, crude modern profanity beside the hero's archaic oaths, and adult desire between the hero and a local written to the door and faded per `integrity.md §7`. Sexual violence stays off the page; no under-18 character (the hosts' teenage kids, school settings) is ever in a romantic or sexual frame.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first ride on a train, overlord-level leadership applied to a fast-food shift, a knight's honour against a shady landlord, phone footage gone viral, the host's tiny flat as a throne room, an old enemy behind the next till, magic that works only in old shrines and car parks at midnight, the moment home calls and the hero hesitates.

**Avoid:** a hero who is merely a joke, locals who all accept magic at once, modern institutions that never react, instant fluency with technology, and a "return home" that erases the new bonds.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero, a deposed sorceress named Ilveth, lights the hob with a spark from her finger because the knob is "insolent". Her host's younger brother, sixteen, is filming on his phone from the doorway and says nothing. Nothing has happened yet; the hero has been shown how the secret will break.

**Hard move (consequence).** Ilveth let it go. The clip spreads overnight; the public now holds a `rumor` about "the fire-finger woman", and a government faction moves to "interested" in the worst way. Two officials in grey arrive at the flat with a warrant about "unlicensed pyrotechnics", and the host's PARTY loyalty drops as their landlord threatens eviction. The move is committed with a `[Tnnnn]` and shown; the hero chooses: go quietly, vanish into the city, or show the officials exactly what they are dealing with.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Culture-shock reactions and sudden action read best framed. |
| `scene_length` | `standard` | Room for daily-life texture and the intrusions that break it. |
| `content_rating` | `standard` | Real menace in a familiar world. `mature-18` lets the old world's brutality land on modern streets (see the content ceiling); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ cover: 5, rent: 3, power: 2 }` | Cover tracks the masquerade, rent the daily struggle, power how much of the old strength has returned. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `living-world.md` — C2c personality gating, C2d desperation, C4 genre mentality.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` classes and statuses, `FACTIONS.md`, `RELATIONSHIPS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`.
- `systems-trade-party.md` — SHOP-01/02, REP-01..03, PARTY-01..05. `systems-pastimes.md` — HOME-01/03. `systems-world.md` — CAL-01..03, CODEX-01..03.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`isekai.md`](./isekai.md) (the mirror image), [`urban-fantasy.md`](./urban-fantasy.md), [`comedy.md`](./comedy.md), [`slice-of-life.md`](./slice-of-life.md), [`dark-lord.md`](./dark-lord.md).
