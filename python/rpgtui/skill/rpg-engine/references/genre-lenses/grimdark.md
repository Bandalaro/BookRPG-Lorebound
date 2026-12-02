# Grimdark Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: grimdark` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The grimdark lens covers worlds where **moral ruin is the default and hope is expensive**: endless wars between factions that are all rotten, mercenary companies that burn villages for pay, inquisitions, plague, famine and kings who are worse than the monsters. There are no clean sides. Every faction has done something unforgivable, and the hero will too. Its siblings are distinct: **seinen** is about one person's slow inner damage and costs that persist; **dystopian** is about one oppressive system and the hope of resisting it. **Grimdark is about a whole world at war with itself**, where the question is never "how do I win?" but "what will I do to survive, and who pays for it?" The lens leans on **many compromised factions** (`FACTIONS.md`, REP-01), **betrayal on the `trust` axis**, **fronts that keep killing whether the hero acts or not**, the **C2d desperation override** (people break under scarcity), and **negative character arcs** (ARC-01). Use original names and places. No new mechanics.

---

## Pacing

Grimdark runs on a **bargain → atrocity → betrayal → survival** cycle:

1. **Bargain** — the hero needs something (food, coin, a safe road, a hostage back) and the only people offering are bad. Every deal is with a faction that has blood on it.
2. **Atrocity** — the war happens around and through the hero: a sacked town, a hanging tree, a well poisoned by the "good" side. The hero witnesses it, profits from it, or does it.
3. **Betrayal** — the bargain turns. An ally sells the hero, the employer defaults, the hero's own captain decides they are a liability. Trust is the most expensive currency in the world.
4. **Survival** — the hero lives, at a cost that stays: a comrade dead, a name blackened, a choice they cannot undo. Then the next bargain, worse than the last.

**Hope is expensive, not absent.** Kindness exists and it costs: sharing bread in a siege means going hungry; sparing a prisoner means he may ride back with friends. Let the player buy hope at a real price and let it matter when they do. A grimdark world where nothing good can happen is just noise; one where good things cost everything is the genre.

**Key discipline:** **no faction is the good guys.** If the player picks a side, show them that side's crimes within a few scenes. Never invent cruelty without consequence; atrocity in this lens always lands on someone the story remembers.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Every faction compromised | `FACTIONS.md` and `systems-trade-party.md` REP-01..03 | Several factions, all with crimes. Standing with one costs standing with another; REP-02 caps the daily swing, so the hero's reputation as a butcher or a traitor builds and sticks. There is no faction the hero can be "pleased" with for free. |
| Betrayal as currency | `RELATIONSHIPS.md` `trust` and `obligation` axes (`state-files/world-and-belief.md`) | Trust rises slowly and collapses in one committed turn. An NPC with high `obligation` and low `trust` toward the hero is the classic knife in the dark. Record the drop; never let a betrayal be forgotten. |
| The war does not wait | `GM_SECRET.md ## Story fronts` (clock, `matures at >= max`) and `turn-loop.md` Stage 6 | Sieges, purges, plagues and marches are fronts that tick whether the hero acts or not. When one matures, a town falls offscreen and the hero hears about it, or walks into the ashes. |
| Feuds that become vendettas | `## Story fronts` `rivalry` tag, `stage:` `competition` → `feud` → `vendetta` | Grudges between captains, houses and the hero escalate to blood. A `vendetta` stage means someone dies; de-escalation to `reconciled` is rare and costs a great deal. |
| Desperation breaks people | `living-world.md` C2d desperation override (`need:` at `high` tier) | Starving, hunted, cornered NPCs do things they would normally refuse: sell a friend, take an exploitative contract, kill for a coat. The rule fires on scarcity, which this world supplies in plenty. |
| Scarcity and dependence | `### Dependencies` `material` and `protection` types; `systems-trade-party.md` SHOP-01..04 | Food, medicine and safe passage are scarce and priced cruelly. Whoever feeds a village owns it; a `protection` Dependency on a warlord is a leash. |
| Ruin as a character arc | `living-world.md` C5b (ARC-01) `negative` arcs: disillusion, fall, corruption | Allies and villains often walk negative arcs. The hero may too, but the player chooses each step; the GM never narrates the hero into cruelty. |
| Lethal and lasting | `CAMPAIGN.md ## Death profile` `mortality_mode` and `injury_persistence` (`resolution.md` §7) | Death is close and wounds stay: the missing hand, the cough from the plague camp. Telegraph lethal fights, then let the committed result stand. |
| Hidden crimes | `GM_SECRET.md ## Hidden facts`; `KNOWLEDGE.md` `gm-secret` class | The patron's massacre, the saint's ledger of bribes: secrets the hero can dig up and use, or bury for a price. |
| Iron-age mindset | `living-world.md` C4 genre mentality | People are hard, superstitious and practical. Mercy reads as weakness; oaths are only as good as the next payday. Nobody expects justice. |

---

## NPC Emphasis

- **Everyone has done something.** The kindly healer sold plague-dead to the body-collectors; the young lieutenant hanged deserters at a word. Give each important NPC one crime and one reason (C2c): they are survivors, not villains in capes.
- **Villains win sometimes.** A warlord who is smarter and better supplied beats the hero and lives. Let it stand; the defeat becomes the next arc's grudge.
- **Allies are real and fragile.** A comrade who shares the last of the brandy and dies on the next ridge. Give the hero people worth losing, then let the war decide.
- **Mercy has witnesses.** When the hero spares someone, someone else sees it and judges: a rival calls it weakness, a villager calls it a miracle. Kindness has consequences like everything else.
- **The powerful speak calmly.** The worst people in grimdark are reasonable: a bishop explaining the burnings as arithmetic, a quartermaster pricing a child's ration. Voice cruelty as policy.

---

## Optional Presets

```
grimdark_flavour: free-company   # or: inquisition | plague-years | fallen-crown
```

- **`free-company`** — the hero rides with mercenaries in a war that never ends: contracts, pillage, captains who sell the company out.
- **`inquisition`** — a church or order hunts heretics, witches and monsters, and the hunters are as bad as the hunted. Fear, confessions, pyres.
- **`plague-years`** — sickness, famine and collapse; the enemy is scarcity and what people do for bread.
- **`fallen-crown`** — a succession war among rotten heirs; the hero is a pawn who might become a piece.

**Content ceiling.** At `all-ages` the lens is not recommended (the genre is moral ruin); if used, losses stay offscreen and felt. At `standard`: battlefield violence with blood and injury, hangings, grief, cruelty shown through its aftermath, mild profanity. At **`mature-18`** this lens delivers **atrocity and betrayal in full**: massacres and sacked towns shown through what they do to the people in them, executions, torture and the broken body after, battlefield gore in anatomical detail (opened throats, crushed skulls, amputation in a field tent), slavery and the trade in people, cults of despair, addiction, heroes who commit war crimes and live with it, villains who win, and harsh profanity. Desire in the ruins — a mercenary's night before battle, a dangerous alliance sealed in bed — is written right up to the fade (`integrity.md §7`). Sexual violence is never on the page and never eroticised (it may exist as backstory with weight, offscreen); no minors in any sexual or romantic frame; poisons and plagues kill in the fiction, never with a usable recipe.

---

## Tropes to Embrace and to Avoid

**Embrace:** the lesser-evil choice, the hanging tree at the crossroads, a contract that turns into a massacre, the loyal sergeant who breaks, a saint with a hidden ledger, the town that welcomes the hero and is burned for it, one small mercy that costs everything and is remembered for years.

**Avoid:** cruelty without consequence, a secretly good faction, despair so total the player's choices stop mattering, gore as mere wallpaper, villains who are evil for no reason, and nihilism that punishes every kind act automatically.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The free company has camped outside Hollowmere for three days, waiting for the contract to clear. This morning the paymaster rode out without his strongbox. Captain Verrow is sharpening his sword in silence, and the sergeant, Dunna, has started counting the villagers who come to sell eggs. Nothing has happened yet; the hero has been told the pay is not coming and the captain has another plan.

**Hard move (consequence).** The hero said nothing at the fire. At dawn Verrow orders the village "taxed": the company takes what the paymaster owed them. The `front:hollowmere-tithe` matures, the hero's standing with the valley folk in `FACTIONS.md` drops to "hostile" (witnesses saw the company's colours), and Dunna, whose `trust` in Verrow just broke, comes to the hero at the edge of the burning lane. The move is committed with a `[Tnnnn]` and shown; the hero chooses: take a share, help Dunna get the children out the back road, or put a blade in the captain while his back is turned.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` or `literary` | Hard, plain, unsentimental prose; literary for grief and aftermath. |
| `scene_length` | `standard` | Room for the cost of each choice to sink in. |
| `content_rating` | `mature-18` | The genre is moral ruin; `standard` keeps it bloody but restrained. Sexual content always fades per `integrity.md §7`. |
| `## Death profile` `mortality_mode` | `HIGH_LETHALITY` | Death is near and fair; `STANDARD_RISK` for a gentler table. |
| `story_type` | `institutionalized` or `dude-with-a-problem` | Join, flee or topple a rotten company; or an ordinary survivor in a war too big for them. |
| `tracks` | `{ supplies: 3, hope: 2 }` | Scarcity in one track; hope as the expensive thing in the other. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` `trust` / `obligation` axes, `### Dependencies`, `KNOWLEDGE.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` (`rivalry` tag, `stage`), `## Hidden facts`.
- `state-files/checkpoint-and-character.md` — `## Death profile`, `story_type`, `tracks`.
- `resolution.md` §7 — death profile and `injury_persistence`.
- `systems-trade-party.md` — REP-01..03, SHOP-01..04.
- `living-world.md` — C2c personality gating, C2d desperation override, C4 genre mentality, C5b negative arcs.
- `turn-loop.md` — Stage 6 world simulation.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`seinen.md`](./seinen.md) (one person's lasting damage), [`dystopian.md`](./dystopian.md) (one system and resisting it), [`military.md`](./military.md), [`sword-and-sorcery.md`](./sword-and-sorcery.md), [`post-apocalyptic.md`](./post-apocalyptic.md).
