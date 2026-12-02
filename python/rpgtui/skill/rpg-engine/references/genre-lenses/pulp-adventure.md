# Pulp Adventure Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: pulp-adventure` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The pulp-adventure lens covers two-fisted treasure hunting in the serial tradition: archaeologists and adventurers, lost cities, rival expeditions, fiendish traps, biplanes and tramp steamers, secret societies and a villain one step ahead. Stories run as **chapters that end on cliffhangers**: the rope snaps, the floor tilts, the rival's pistol clicks. It is fast, physical and confident, with **hidden history** at its heart. The genre's old flaw is colonial: "savage natives", white saviours, treasure as something to take home. This lens **drops that**. Locals are people with their own stakes — guides with families and debts, scholars who know more than the visitors, communities guarding sites for good reasons, rival treasure-seekers from every nation — and whether an artefact should leave its home is a real question the story asks. The lens leans on **`EPISODE-01`** (end every Book on a hook), **rival expedition fronts** (`rivalry` tag), **`KNOWLEDGE.md`** (the map, the cipher, the forgery), **loot with provenance** (LOOT-01..07), and **`story_type: golden-fleece`**. Use original names and places. No new mechanics.

---

## Pacing

Pulp adventure runs on a **clue → chase → trap → cliffhanger** cycle, chapter by chapter:

1. **Clue** — a map fragment, a dead colleague's notebook, a cipher in a museum crate, an auction gone wrong. Each clue points to the next place on the map.
2. **Chase** — on foot through a bazaar, by truck along a cliff road, by seaplane over a jungle river. The rival expedition or the secret society is always close.
3. **Trap** — the ruin defends itself: rolling stones, flooding chambers, pressure plates, a puzzle door with a riddle in a dead script. Traps reward knowledge and nerve more than strength.
4. **Cliffhanger** — the chapter ends on peril, a betrayal or a reveal. Next chapter opens resolving it and moving on.

Rhythm: brisk scenes, vivid places, one big set piece per chapter. Breathers (a camp-fire, a hotel bar, a translation session) are short and carry character beats and clues. Globe-trotting is part of the fun: show travel as a quick montage between set pieces.

**Key discipline:** **momentum with fairness.** Cliffhangers are earned by the fiction already on screen, and every trap gives a telegraph (bones, scorch marks, an inscription) before it springs. Never resolve a cliffhanger by cheating; resolve it by something the hero had or did.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Chapter cliffhangers | `living-world.md` EPISODE-01 and `prose-craft.md` D3 | End each Book on a cliffhanger, revelation or open question, never a lull. Within Books, use the per-turn hook discipline to end big scenes mid-peril. |
| Rival expeditions | `GM_SECRET.md ## Story fronts` `rivalry` tag, `stage:` `competition` → `feud` → `vendetta` | The rival archaeologist, the treasure syndicate, the fanatic order: each is a front racing for the same prize. Their clock ticks offscreen; the hero arrives to find a forced door and fresh boot prints. |
| The map and the cipher | `KNOWLEDGE.md` belief `status` (`confirmed`, `suspected`, `rumor`, `false`); `GM_SECRET.md ## Hidden facts` | Clues have status: a legend is `rumor`, a translated stele is `confirmed`, a planted map is `false`. The real location and the trap's key are `gm-secret` until earned. |
| Treasure with provenance | `systems-quests-loot.md` LOOT-01..07 and TAG-04 INVOKE | Artefacts have tags and histories. The idol may be sacred to living people; the hero's choice to take, return or protect it moves standing and story. |
| Selling and smuggling | `systems-trade-party.md` SHOP-01..04 and HAG-01..03 | Fences, museums and collectors pay very different prices and ask very different questions. Haggling with a dealer in a backstreet shop is a scene. |
| Local stakes and standing | `FACTIONS.md` and `systems-trade-party.md` REP-01..03 | Local communities, governments, museums, syndicates and orders are factions. Locals are judged as people with interests; looting a shrine makes a community "hostile", respecting it opens doors no map shows. |
| The team | `systems-trade-party.md` PARTY-01..05 | The pilot, the linguist, the guide, the strongman: companions with their own quest, money worries and loyalty that can break. A local guide is a full companion, never a disposable porter. |
| Allies and betrayers | `RELATIONSHIPS.md` `trust` and `rivalry` axes | The charming fellow scholar with a hidden employer; the rival who becomes a reluctant ally when the temple floods. Track the turns honestly. |
| The quest that changes you | `CAMPAIGN.md` `story_type` `golden-fleece` (`living-world.md` C5a) | The road changes the treasure hunter: from looter to guardian, from loner to someone who belongs. |
| Danger level | `CAMPAIGN.md ## Death profile` `mortality_mode` | Pulp heroes survive by the skin of their teeth: `RARE_AND_TELEGRAPHED` keeps death meaningful and rare; henchmen fall by the dozen. |

---

## NPC Emphasis

- **Locals have their own stakes (C2c).** The village elder who guards the site because the last expedition brought a plague; the young engineer who wants the ruins for a national museum; the smuggler who knows every pass because he has to feed four children. Give each a want and expertise the hero lacks.
- **Local scholars and guides are experts.** They read the script, know the old stories and spot the trap first. The hero earns their help with respect and pays them fairly.
- **The rival is a dark mirror.** Just as clever, better funded, willing to do what the hero will not. Sometimes charming, sometimes an ex-partner. They talk as much as they shoot.
- **Villains are grand.** The mastermind with a mountain lair, the cult leader who believes the artefact will remake the world. Big plans, clear motives, monologues cut short.
- **Avoid colonial tropes outright.** No "savage natives", no faceless tribe, no hero who is better at the locals' culture than they are, no foreign land as mere backdrop. Every culture in play is drawn with the same dignity as the hero's own.

---

## Optional Presets

```
pulp_flavour: serial        # or: weird | spy | high-seas
```

- **`serial`** — classic globe-trotting chapters: map, chase, trap, cliffhanger. Light on horror, heavy on stunts.
- **`weird`** — the treasure is real magic: cursed relics, sleeping guardians, things that should stay buried. More dread.
- **`spy`** — artefacts as strategic prizes: rival governments, double agents, codes, a race against a war.
- **`high-seas`** — sunken wrecks, diving suits, island ruins, pirate syndicates.

**Content ceiling.** At `all-ages`: thrilling peril, punches, near misses, villains who frighten; death offstage. At `standard`: gunfights and fistfights with blood, traps that kill henchmen on screen, mild profanity, romance with banter, charged tension and a kiss in the ruins. At **`mature-18`** this lens delivers **pulp with the gloves off**: traps that impale, crush and dissolve on screen, cult sacrifice in full horror, mummified and half-eaten remains in the tombs, a villain's torture chair and its aftermath, graphic gunfights and knife-work, and steamy, explicit-in-intent romance with the rival or the pilot — the seduction, the hotel room, the morning after — written right up to the fade (`integrity.md §7`). No minors in any sexual or romantic frame; sexual violence is never on the page; no real-world-usable weapon, explosive or poison detail.

---

## Tropes to Embrace and to Avoid

**Embrace:** the map torn in two, the rolling stone, the puzzle door, the rival tipping their hat, the seaplane taking off under fire, the auction gone wrong, the local expert who saves everyone, the artefact returned to the people who kept it, and a cliffhanger to close every chapter.

**Avoid:** "savage natives", white saviours, cultures as scenery, treasure as an automatic right, traps with no telegraph, cliffhangers resolved by cheating, and a hero who never pays a price.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** In the hill-temple at Qeshan, the hero's guide, Marit Sall, stops on the third step and points at the dust: a fresh footprint and a cigarette end in the brand the rival, Dr. Halvane, smokes. Somewhere below, stone grinds on stone. Marit's people have kept this temple's doors shut for three hundred years and she asks, quietly, what the hero means to take. Nothing has happened yet; the hero has been told the rival is ahead and the site has keepers.

**Hard move (consequence).** The hero pushed on without answering. Halvane's `front:halvane-race` matures: he has opened the inner door and triggered the flood channel, and he holds the jade key at gunpoint on the far ledge. Marit's `trust` toward the hero dips, and the local community's standing in `FACTIONS.md` falls a step. Water rises to the hero's waist as the chapter ends. The move is committed with a `[Tnnnn]` and shown; the hero chooses: bargain with Halvane, trust Marit's knowledge of the old drain, or dive for the key.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Serial energy: wide shots, stunts, smash cuts to the cliffhanger. |
| `scene_length` | `brief` or `standard` | Chapters move fast; set pieces earn the long mode. |
| `content_rating` | `standard` | Pulp thrills with blood and banter; `mature-18` for gory traps and steamy romance; `all-ages` for a family serial. Sexual content always fades per `integrity.md §7`. |
| `## Death profile` `mortality_mode` | `RARE_AND_TELEGRAPHED` | Heroes escape by inches; death is rare and meaningful. |
| `story_type` | `golden-fleece` | The quest changes the treasure hunter. |
| `tracks` | `{ funds: 3, lead: 0 }` | Expedition money that runs out; how far ahead (or behind) the rival is. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `living-world.md` — EPISODE-01, C2c personality gating, C5a story types.
- `prose-craft.md` — D3 hooks and pacing.
- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `KNOWLEDGE.md` belief `status`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`.
- `state-files/checkpoint-and-character.md` — `## Death profile`, `story_type`, `tracks`.
- `systems-trade-party.md` — SHOP, HAG, REP, PARTY rules. `systems-quests-loot.md` — LOOT-01..07, TAG-04.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`adventure.md`](./adventure.md) (exploration and discovery; pulp adds serial cliffhangers and rivals), [`sword-and-sorcery.md`](./sword-and-sorcery.md), [`crime-heist.md`](./crime-heist.md), [`espionage.md`](./espionage.md), [`pirate.md`](./pirate.md).
