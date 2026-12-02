# Tamer Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: tamer` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The tamer lens covers **beast and monster tamer** campaigns: the hero's power is not their own arm but the creatures who choose to stand with them. A runt nobody wanted, a wounded wyvern, a slime that follows the hero home. The story is the bond: earning trust, feeding and healing, learning each creature's temper, raising young, entering shows and races, and refusing the people who cage, fight and butcher beasts for coin. The lens leans on **mounts, pets and familiars** (MOUNT-01..03 and `HOUSING.md` `## animal`, `## animal_limit`), **the ranch as a holding** (HOME-01..05), **companions with loyalty** (PARTY-01..05) for creatures with minds, the **`tame` and `beasts` tags** (TAG-01..04), and **beast codex entries** (CODEX-01..03). No new mechanics: a bond is loyalty, a beast is an animal row, the ranch is a holding.

**How it differs from its siblings.** *Xuanhuan* ([`xuanhuan.md`](./xuanhuan.md)): beasts are hunted and their rings absorbed; a beast is a resource. *Tamer*: a beast is a partner; killing one for power is what the villains do. *Shonen* ([`shonen.md`](./shonen.md)): the tournament can borrow from it, but the bond, not the win, is the point here.

---

## Pacing

Tamer runs on **meet → earn → raise → test**, with care as a daily undertow:

1. **Meet** — a creature crosses the hero's path, usually at its worst: trapped, hunted, starving, furious. The first scene is never "capture"; it is a choice to help, flee or walk away.
2. **Earn** — trust is built in small, specific acts: the right food, a splint, staying still while it decides. A `tame` check can open the door; only time walks through it.
3. **Raise** — daily life: feeding, grooming, training a trick, a sick night, an egg that will not hatch, two creatures who hate each other in the same barn.
4. **Test** — the bond meets the world: a show, a race, a hunt where the beast must hold back, a poacher's net, a noble who wants to buy the hero's best friend.

Under it runs **the care clock**: board is paid every day, sick animals get worse, and a ranch that cannot pay loses creatures (HOME-03). The Director makes the hero feel the weight of every mouth.

Rhythm: one creature in focus per session. Give every beast a body language the player learns to read: ear flicks, a tail that stops, the sound it makes only for the hero. Never let a creature become a stat block with fur.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Animals kept | `systems-pastimes.md` MOUNT-01..03; `HOUSING.md` `## animal` (`kind`, `class`, `species`, `personality`, `kept`, `active`) | Every named creature is an `animal` row with a `personality` the Director voices. MOUNT-01: one `active` mount, one pet and one familiar travel with the hero; the rest are `kept` at the ranch or boarded. |
| What they give | MOUNT-02 (mount speed feeds TRAVEL-02; pet +1 on matching checks), the mount and pet-class tables | A `scout` pet helps stealth, a `guard` pet watches the camp, an `arcane` familiar helps ritual. The +1 counts inside LOOT-06's +3 cap. A flyer changes the map; a great beast carries the whole party. |
| Where they can go | MOUNT-03 `## animal_limit` (`cap 0` at a place) | The city bans wyverns inside the walls; the temple forbids familiars. These rows are the world's rules; breaking them is a scene, not a loophole. |
| Taming and handling | `systems-quests-loot.md` TAG-01..04 (`tame`, `beasts`, `medicine`, `track`), LITE-03; HOME-05 (pets = tame) | Calming, training and reading a creature use `tame`; knowing a species uses `beasts`; treating a wound uses `medicine`. A technique ("Whistle-Call [tame 2]") unlocks one move. Every check is rolled. |
| Minded companions | `systems-trade-party.md` PARTY-01..05 (`loyalty`, `quest`) | A creature that thinks (a talking fox, a dragon hatchling, a beastfolk partner) can be a companion with its own NPC card. Loyalty bands are the bond's depth; PARTY-05 its personal want (find its flock, avenge its mother). PARTY-03: a wavering beast warns before it leaves. |
| The ranch | `HOUSING.md` `## holding` (`stable` slots by kind), `## staff`, `## stash`; HOME-02 (pasture), HOME-03, HOME-04 | Stables are capped by the holding's kind. Pasture land feeds the herd; a stablehand is skilled staff. HOME-03 is the care clock: unpaid board means a boarded animal is sold. Never wave it away. |
| Beast lore | `systems-world.md` CODEX-01..03 (`kind beast`) | Each species is a codex entry whose sections (diet, moods, mating season, sickness signs) unlock only when the hero learns them. Feeding a creature the wrong thing because the hero skipped the lore is a fair consequence. |
| Shows and races | `systems-pastimes.md` ARENA-03..05 (race rating, mount bonus, odds) | A beast race uses ARENA-04: `ride` rank plus the mount's speed bonus. Beast-fighting pits are the villain's trade; the hero can enter them only as a choice with weight. |
| Breeding and young | `HOUSING.md` `## animal`; `living-world.md` C3 time and age | The engine has no breeding rule: the GM handles it in prose. A pairing is a decision; the wait is real calendar time; a hatchling is a NEW `animal` row on the committed turn, with traits described from both parents. Never more young than the stables hold. |
| Poachers and rivals | `GM_SECRET.md ## Story fronts` (`tag`, `stage`) | A poaching ring working the hero's valley is a front with tag `—`. A rival tamer is `rivalry` (`competition` → `feud` → `vendetta`). They advance whether the hero acts or not. |
| Price on a friend | `systems-trade-party.md` SHOP-02 (`mount` class); `systems-pastimes.md` mount and pet-class tables (`value`) | Buyers offer the table value or more. Selling a bonded creature is allowed and remembered: by the creature, by the ranch hands, and by the companion who watched. |

---

## NPC Emphasis

- **Creatures are characters (C2c).** Each has a temper: a proud griffin that is independent and must be asked, a clingy slime that is reliant and panics alone. Their reactions follow that grain every time.
- **Animals talk with their bodies.** Unless the species speaks, show feeling through posture, sound and distance, never inner monologue. Per C1, let fear, joy and grief land without explaining them.
- **The beast trade is a cast.** Dealers who love animals and dealers who don't, a farrier who drinks, a noble collector, a circus master with whips, a temple that keeps sacred beasts. Supply is politics and cruelty is profitable.
- **Other tamers mirror the hero.** The one who breaks beasts with pain and wins; the old woman whose wolves came to her wild; the child prodigy whose bond is too strong for her to survive.
- **People are jealous of beasts.** A partner who feels second to a dragon, a village that blames the hero's wolf for every lost sheep. Bonds cost human relationships.

---

## Optional Presets

```
tamer_scale: ranch        # or: wanderer | monster-league
tamer_bond: earned        # or: contract | soul-link
```

- **`ranch`** — a home with stables, a herd, seasons and neighbours (pair with [`cozy.md`](./cozy.md)). **`wanderer`** — the hero travels with a small pack; every region has new creatures and new laws. **`monster-league`** — a world of licensed tamers, ranked shows and races, sponsors and scandal.
- **`earned`** — every bond is built by care over time. **`contract`** — beasts bind by a spoken pact with terms either side can break. **`soul-link`** — one bond is magical and deep: the hero feels the beast's pain, and its death wounds the hero too (`STATE.md` `conditions`).

**Hard line, all ratings.** Never any sexual or romantic content involving animals or animal-minded creatures. Romance is only possible with fully sapient, adult beastfolk or shapeshifters who are people in every sense; feral and pet creatures are never romantic. Any under-18 tamer is never in a romantic or sexual context.

**Ceiling by rating.** `all-ages`: a creature lost in a storm, a poacher's cage, an old beast's peaceful death felt by everyone. `standard`: wounds and blood, a bonded beast killed on screen and the grief after, cruel trainers, charged romance between adult tamers and a kiss in the hayloft. **`mature-18` goes to the limit:** blood pits where beasts tear each other apart for bets, poachers' camps full of skinned trophies and caged young, a bonded creature dying slowly in the hero's arms, the hero forced to put down a rabid friend, monster attacks that maul villagers in full detail, beast-cult sacrifices, and frank desire between adult human or sapient characters (the morning after at the ranch; the scene fades per `integrity.md §7`).

---

## Tropes to Embrace and to Avoid

**Embrace:** the runt who becomes the strongest, the egg the hero carries for weeks, the beast that saves the hero against orders, the first time a wild creature eats from the hero's hand, a rival who learns kindness, a creature too dangerous to keep and too loved to release.

**Avoid:** collect-them-all creatures with no personality, bonds made by one roll, feed and board that cost nothing, beasts as weapons the hero aims, a herd bigger than the stables, and cruelty to animals played for laughs.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Thistle, the hero's grey hound, stops eating the morning a stranger buys a pony at the market. That night the hens are silent and there is a cut wire in the north fence. The stablehand mentions a man in a red coat asking which ranch keeps "the blue-scaled one". Nothing has happened yet; the hero has been told.

**Hard move (consequence).** The hero fixed the fence and went to the race. The poaching front `front:redcoat-ring` matures: the ranch is raided at night, the hatchling Skerry's `animal` row is struck as stolen, and Thistle is wounded defending the stable (`conditions: lamed`). The `tame` roll to calm the panicked herd came up partial; two goats are gone too. The move is committed with a `[Tnnnn]` and shown; the hero chooses: track them now with a lame hound, go to the watch, or call in the debt the beast dealer owes.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Body language, weather and quiet care carry this genre. |
| `scene_length` | `standard` | Room for a creature to react before the next beat. |
| `content_rating` | `standard` | Real wounds and real loss; raise to `mature-18` for blood pits and poachers in full (sexual content fades per `integrity.md §7`; never with animals). |
| `tracks` | `{ health: 5, bond: 5 }` | Health for the hero; bond mirrors how the lead creature trusts them. |
| `mortality_mode` | `RARE_AND_TELEGRAPHED` | Danger lands on the creatures more than the hero. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-pastimes.md` — MOUNT-01..03 mounts, pets, familiars, limits; HOME-01..05 the ranch; ARENA-03..05 races.
- `systems-trade-party.md` — PARTY-01..05 minded companions, SHOP-02 beast prices.
- `systems-quests-loot.md` — TAG-01..04 `tame` / `beasts` / `medicine`, LITE-03 checks, LOOT-06 cap.
- `systems-world.md` — CODEX-01..03 beast lore, TRAVEL-02 mount speed.
- `state-files/checkpoint-and-character.md` — `STATE.md` `tracks`, `conditions`. `state-files/engine-ledgers.md` — `## Story fronts`.
- `living-world.md` — C1 emotion, C2c personality gating, C3 time and age. `integrity.md` — §7.
- Related lenses: [`xuanhuan.md`](./xuanhuan.md) (beasts as power), [`cozy.md`](./cozy.md), [`slice-of-life.md`](./slice-of-life.md), [`survival.md`](./survival.md), [`healer.md`](./healer.md).
