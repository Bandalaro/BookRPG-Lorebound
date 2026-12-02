# Urban Fantasy Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: urban-fantasy` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The urban-fantasy lens covers magic hidden inside the modern city: a wizard who takes cases from a back office above a laundromat, fae courts that hold session in a closed subway station, vampire families that own half the nightclubs, a werewolf pack that runs a towing company, and a **Masquerade** — the rules every hidden being keeps so the ordinary world never finds out. It is the sibling of [`supernatural.md`](./supernatural.md) but not the same thing: supernatural is *the unknown intruding* (belief thresholds, one entity, dread). Urban fantasy is *a hidden society that already exists* — with politics, jobs, rent, contracts, turf and a bureaucracy. The hero is usually inside it from the start, working for a living. The lens leans on **`FACTIONS.md` / reputation** (courts, covens, packs, the human authority that covers it up), **`### Dependencies`** (fae debts, blood-bonds), **`KNOWLEDGE.md`** (who knows the Masquerade), and **`QUESTS.md`** (the job board). No new mechanics.

---

## Pacing

Urban fantasy runs on a **job → complication → politics → fallout** cycle, like a crime procedural with spells:

1. **The job** — a client walks in: a missing changeling, a cursed heirloom, a ghost in a tech start-up, a vampire who wants a rival's daylight schedule. The job has a fee and a deadline.
2. **Complication** — the job touches somebody's turf. The missing kid is a fae lord's tithe; the heirloom belongs to a coven. Now two factions care.
3. **Politics** — the hero must deal: bargain with the Summer envoy, call in a pack favour, testify before the Conclave, or break a rule and hope nobody files a report.
4. **Fallout** — the city remembers. Standing moves, a debt is owed, the Masquerade strains, and next week's client was sent by someone the hero annoyed.

Rhythm: rain, neon, takeout, the commute through a park that is three miles longer at night. Mundane life and hidden life rub against each other: the hero misses a sister's birthday because a troll toll-bridge needed paying. Keep a cast of recurring contacts (the fixer, the cop who half-knows, the fae who is always too polite) and let the city feel lived in.

**Masquerade discipline:** breaking it is always possible and always costly. A spell on a crowded street is a scene with witnesses, phones, and a cleaner sent by the authority the next morning.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Courts, covens, packs | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each hidden power is a faction: the Seelie and Unseelie courts, the vampire families, the pack, the wizards' council, the human agency that cleans up. A job done for one often makes another "annoyed". REP-03 gates who will even hire the hero. |
| The job board | `systems-quests-loot.md` QUEST-01..06 (`QUESTS.md`, deadlines, gm-secret `plot`) | Cases arrive as quests with a fee and a deadline. The real story behind a case (who actually hired the hero) lives in the quest's gm-secret `plot` until uncovered. |
| Fees, gear, the black market | `systems-trade-party.md` SHOP-01..04 and HAG-01..03 | A goblin market, an occult bookshop, a fixer who sells silver rounds. Prices are real; haggling with a fae merchant is a dangerous game of words. |
| Fae bargains and blood-bonds | `### Dependencies` (`obligation`, `protection`, `informational` types) in `state-files/world-and-belief.md` | A favour from a fae is an `obligation` Dependency that will be called in at the worst moment. A vampire's thrall is bound by `obligation:high`. Secret terms stay in `GM_SECRET.md ## Hidden facts`. |
| The Masquerade | `KNOWLEDGE.md` classes `player-visible` / `character-known` / `gm-secret` (`state-files/world-and-belief.md`) | Who knows what: the hero's mundane friends, the half-aware cop, the city at large. A breach puts a fact into many holders at once and the hidden factions react. |
| Turf war | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) and `tag: political` | Court against court, pack against family. Fronts tick off-screen; the hero sees bodies in the river and a new name on a club's liquor licence. |
| Contacts and partners | `RELATIONSHIPS.md` `trust` and `obligation` axes; `systems-trade-party.md` PARTY-01..05 | The fixer runs on `trust`, the fae envoy on `obligation`. A partner on cases is a PARTY companion with their own `quest` (find the coven that cursed her brother). |
| Spells and talents | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-04 INVOKE | A ward, a glamour, a tracking charm: skill nodes with `requires`. A hex-bag or enchanted lighter is loot with a tag. Never granted by narration. |
| Modern mind, hidden rules | `living-world.md` C4 genre mentality | Mundanes think like people today; hidden beings follow old laws (hospitality, true names, invitation thresholds) inside modern lives. Both are sincere. |

---

## NPC Emphasis

- **Everyone has a day job.** The vampire is a tax attorney; the selkie is a lifeguard; the oracle works the night shift at a convenience store. Hidden NPCs are people with rent, not only monsters.
- **Fae never lie and always cheat.** Voice them with precise, polite, loaded wording. A fae thank-you is a debt; a gift is a hook. Let the player catch the trap if they read closely.
- **Factions are independent (C2c).** No court waits for the hero. The Unseelie move while the hero sleeps; the council passes a ruling about the hero in absentia.
- **The cleaner is always coming.** The agency (or the council's wardens) handles breaches. They are not villains; they are tired civil servants of secrecy, and they keep files.
- **Mundane people anchor the stakes.** A roommate, a parent, an ex who almost saw. Protecting them from the hidden world, or choosing to tell them, is a real story beat.
- **Monsters are not all evil, people are not all good.** A ghoul who runs a soup kitchen; a human hunter who burns innocents. Let the player judge.

---

## Optional Presets

```
urban_mode: freelancer      # or: agency | court | hunter
```

- **`freelancer`** — the hero runs their own practice: wizard-for-hire, PI, fixer. Rent is due, cases are uneven, every faction is a client or a threat. The classic register.
- **`agency`** — the hero works for the Masquerade's enforcer: cases come with orders, paperwork and a boss. Cover-ups are the job.
- **`court`** — the hero belongs to one power (a fae court, a vampire family, a pack). Loyalty, rank and inner politics; outsiders are rivals.
- **`hunter`** — the hero hunts hidden things. The hidden society is the enemy, until the hero meets the first monster who did nothing wrong.

**Content ceiling.** At `standard`: blood on the alley wall, a vampire's bite on screen, charged tension in a smoky club, mild profanity. At **`mature-18`** this lens delivers **the dark city in full**: graphic monster kills and the forensic aftermath, feeding scenes that are both predatory and seductive, addiction to blood or glamour as a plot with weight, cult rites in parking garages, torture by fae and by agencies, strong street profanity, and desire and seduction (fae glamour, vampire allure, the morning after) written right up to the fade (`integrity.md §7`). Sexual violence never on the page; no minors in any sexual or romantic frame; no real-world harmful instructions.

---

## Tropes to Embrace and to Avoid

**Embrace:** the office above the shop, the fae contract read twice, true names, invitations at the threshold, iron and silver, the neutral ground bar, the council hearing, a city's genius loci, the call at 3 a.m., a case that is two cases.

**Avoid:** magic with no cost and no secrecy, a hidden world with no economy, every faction united against the hero, fae who speak plainly, and drifting into pure dread (that is [`supernatural.md`](./supernatural.md) or [`horror.md`](./horror.md)).

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero finds the missing girl in a hollow under the Fifth Street bridge, asleep among hawthorn. A courteous man in a grey suit is already there, holding an umbrella over her. "She was promised," he says pleasantly. "But you've come all this way. Shall we discuss terms?" Nothing has happened yet; the hero has been told whose turf this is.

**Hard move (consequence).** The hero snatched her and ran. The Unseelie court's standing in `FACTIONS.md` drops to "hostile" (`betrayed` −30). By dawn the hero's office lease has been bought by a shell company, the fixer won't take calls, and a `tag: rivalry` front `front:grey-suit` sits at `stage: feud`. The girl's mother, grateful, is now an `obligation` edge pointing at the hero. The move is committed with a `[Tnnnn]` and shown; the hero chooses: seek the Summer court's protection, pay the tithe another way, or go to the council.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` or `cinematic` | A first-person-ish case voice with rain and neon; cinematic for big set pieces. |
| `scene_length` | `standard` | Room for bargaining and banter; fights stay quick. |
| `content_rating` | `standard` | Blood, bites and charged nights; raise to `mature-18` for the dark city. Sexual content always fades per `integrity.md §7`. |
| `tracks` | `{ masquerade: 5, rent: 3 }` | The secret's strain and the hero's very mundane money trouble. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies`, `KNOWLEDGE.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`.
- `systems-trade-party.md` — REP-01..03, SHOP-01..04, HAG-01..03, PARTY-01..05. `systems-quests-loot.md` — QUEST-01..06, TAG-04.
- `living-world.md` — C2c personality gating, C4 genre mentality.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`supernatural.md`](./supernatural.md) (the unknown intruding; urban fantasy is the hidden society already running), [`mystery.md`](./mystery.md) (case structure), [`mafia.md`](./mafia.md) (turf and favours), [`fantasy.md`](./fantasy.md).
