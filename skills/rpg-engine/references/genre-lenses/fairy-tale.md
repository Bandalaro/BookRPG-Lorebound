# Fairy Tale Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: fairy-tale` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The fairy-tale lens covers campaigns that run on **folklore logic**: things come in threes, a bargain is binding to the letter, a curse has a condition that can break it, the youngest child succeeds where the elders failed, and the fox, the crow and the old woman at the well all talk and all remember how they were treated. The world is **moral but not kind**: courtesy is rewarded, greed and rudeness are punished, and the punishment is often terrible. The tales draw on the public-domain traditions (European household tales, Slavic, Celtic, Near Eastern and other folk stories); the lens uses their *logic*, with original characters and places. It leans on **`KNOWLEDGE.md`** (the true name, the hidden condition), **`### Dependencies` `obligation`** (a bargain is a debt), **`RELATIONSHIPS.md`** (every helper remembers kindness), **`story_type: out-of-the-bottle`** (wish and curse teach a lesson), and **`GM_SECRET.md ## Hidden facts`** (who the beggar really is). No new mechanics: a curse is a condition the world tracks, a bargain is a Dependency, a magic gift is loot with a tag.

---

## Pacing

Fairy tale runs on a **threshold → three trials → the broken rule → the ending** cycle:

1. **Threshold** — the hero leaves home: sent away, lost in the wood, chasing a stolen sister, bound by a parent's foolish promise. The ordinary world closes behind them.
2. **Three trials** — tasks come in threes and escalate: sort the seeds, empty the lake, name the stranger. Helpers met earlier (the ant spared, the old woman fed) return to make the impossible possible. The first two attempts teach the rule; the third tests it.
3. **The broken rule** — every tale has one law: don't look back, don't eat their food, don't speak until the shirts are sewn, be home by midnight. Put it in plain view, then tempt the hero.
4. **The ending** — the curse breaks or binds, the wicked are paid in kind, the hero comes home changed. Endings are emphatic: weddings, crowns, stones, ashes.

**The rule of three is a pacing tool.** Three doors, three brothers, three nights, three questions. Use it to build expectation, then honour it (the third time is different) or break it deliberately for effect.

**Key discipline:** **the rules are fair and absolute.** Tell the hero the law (directly, in a riddle, or through what happened to the last one who broke it) before it can hurt them. Once told, the law holds to the letter, for the hero and the witch alike. A clever hero wins by reading the letter more closely than the villain did.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Bargains bind | `### Dependencies` `obligation` type (`state-files/world-and-belief.md`) | Every bargain with a fey, a witch or a talking beast is an `obligation` Dependency with exact terms. "Your firstborn", "whatever first greets you at the gate": the terms are recorded and called in literally. |
| The hidden condition | `GM_SECRET.md ## Hidden facts`; `KNOWLEDGE.md` `gm-secret` / `character-known` classes | The curse's breaking condition, the stranger's true name, the beggar's real identity are `gm-secret` until play reveals them. A true name moved to `character-known` is power. |
| Rumour and riddle | `KNOWLEDGE.md` belief `status` (`confirmed`, `suspected`, `rumor`, `false`) | Folk wisdom arrives as rumour, some of it false. Village sayings, a song, a dying man's riddle: let the hero sort true from false through play. |
| Kindness remembered | `RELATIONSHIPS.md` `affection`, `obligation` and `fear` axes | The ant, the crow and the old woman are NPCs with edges. Kindness to a helper raises `obligation` toward the hero; they come back when needed. Rudeness raises `fear` or hostility and is repaid. |
| Wish and curse teach a lesson | `CAMPAIGN.md` `story_type` `out-of-the-bottle` or `golden-fleece` (`living-world.md` C5a) | The campaign's change is about what a wish or curse teaches, or what the road does to the traveller. |
| Magic gifts | `systems-quests-loot.md` LOOT-01..07 and TAG-04 INVOKE | Seven-league boots, a comb that becomes a forest, a never-empty purse. A gift has a tag and usually a limit (three uses, never on a Sunday). Used past the limit, it turns. |
| The witch's long game | `GM_SECRET.md ## Story fronts` (clock, `matures at >= max`) | The stepmother's plot, the curse that falls on the sixteenth birthday, the fey court's tithe night: fronts that mature on schedule. |
| Hospitality and courtesy | `living-world.md` C4 genre mentality | People live by guest-right, oaths and luck. Bread offered must be accepted; a promise to a stranger is sacred. The modern shrug does not exist. |
| Folk-tale voice | `prose-craft.md` D1–D3 | Simple, concrete, rhythmic prose: repetition with variation, colours and numbers, the third time told differently. |

---

## NPC Emphasis

- **Talking beasts are people.** The fox is sly and keeps its word exactly; the wolf is charming and hungry; the bear under the enchantment is gentle and ashamed. Each has wants and a memory (C2c).
- **Fey and witches follow rules, not morals.** They cannot lie but they can mislead; they must honour a bargain even when it ruins them. Voice them with precise, courteous, dangerous speech.
- **The old woman at the well is a test.** Strangers in need are often powers in disguise. Treat every beggar as possibly the most important person in the tale.
- **Families are the first danger.** Jealous stepmothers, envious siblings, a father who trades a daughter for a rose. Give them coherent motives (fear, poverty, vanity) so the cruelty lands.
- **Helpers ask for little and want it kept.** Free the bird, share the crust, don't tell where the dwarf hid the gold. Breaking a small promise to a helper is how the hero loses them.

---

## Optional Presets

```
tale_flavour: household     # or: deep-wood | fey-court | old-and-bloody
```

- **`household`** — the familiar register: cottages, kings with three children, glass slippers, thrifty magic. Warm but with teeth.
- **`deep-wood`** — Slavic and northern forest-tale strangeness: the hut on legs, the deathless sorcerer, the winter witch. Older, colder, more dread.
- **`fey-court`** — the Fair Folk as a rival nation: changelings, tithes, glamours, and the rule never to eat their food.
- **`old-and-bloody`** — the oldest versions of the tales, before they were softened. See the ceiling below.

**Content ceiling.** At `all-ages`: real peril and real wickedness (the oven, the wolf, the witch who eats children) with the worst offscreen and justice that frightens. At `standard`: the tales as most people remember them, with blood — a heel cut to fit a slipper, birds that peck out eyes, a wolf cut open. At **`mature-18`** this lens delivers **the old, bloody versions of the tales**: the stepsisters' sliced feet and the doves that blind them, the wicked queen dancing in red-hot iron shoes until she drops dead, the barrel studded with nails, a bridegroom robber's cellar of butchered brides, cannibal witches and the bones under the floor, children baked into pies by an ogre's wife, curses that rot flesh, and the full cruelty of punishments as the old storytellers told them. Desire is old-tale desire — a bargain sealed with a kiss, a beast's bride, a fey lover's glamour, temptation and its morning after — written right up to the fade (`integrity.md §7`). Children are everywhere in these tales; they are in peril, never in any romantic or sexual frame, and every romance is between adults. Sexual violence is never on the page; poisoned apples kill in the fiction, never with a usable recipe.

---

## Tropes to Embrace and to Avoid

**Embrace:** the rule of three, the youngest child, the bargain read to the letter, the true name, a helper repaid, the forbidden door, the curse with a key, the beggar who is a queen, transformation (swan, frog, beast, stone), punishment in kind, and endings that ring like a bell.

**Avoid:** rules that change after they are stated, magic with no cost or limit, cruelty without a moral logic, modern irony that mocks the tale, princesses who only wait, and morals stated as lectures instead of shown.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** On the second night in the house of the Thornwife, the hero has been fed well and told one thing: the copper door at the end of the hall is never to be opened. Tonight a small voice behind the copper door says the hero's name, and the key on the hero's ring has grown warm. Nothing has happened yet; the hero has been told the law twice.

**Hard move (consequence).** The hero opened the door. Behind it hang the cloaks of every guest before them, and the key now bleeds and will not be wiped clean. A `gm-secret` in `GM_SECRET.md ## Hidden facts` — the Thornwife reads guests' fates in the key — moves into play: the hero's `obligation` Dependency to her ("a guest's service for a guest's bed") is now called in, and her `front:thornwife-supper` jumps forward. The move is committed with a `[Tnnnn]` and shown; the hero chooses: confess and bargain, flee before the third night, or call on the crow they freed at the river.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Rhythm, repetition and folk-tale cadence. |
| `scene_length` | `brief` or `standard` | Tales move in clean steps: three nights, three tasks. |
| `content_rating` | `standard` | The tales as remembered, with their blood; `mature-18` for the old and bloody versions; `all-ages` for a bedtime-but-scary table. Sexual content always fades per `integrity.md §7`. |
| `story_type` | `out-of-the-bottle` or `golden-fleece` | Wish and curse as lesson; or the road that changes the traveller. |
| `tracks` | `{ luck: 3, curse: 0 }` | Luck spent on courtesies and gifts; a curse that tightens with each broken rule. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies` (`obligation`), `KNOWLEDGE.md` classes and belief `status`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `state-files/checkpoint-and-character.md` — `story_type`, `tracks`.
- `systems-quests-loot.md` — LOOT-01..07, TAG-04.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5a story types.
- `prose-craft.md` — D1–D3 craft rules.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`mythic.md`](./mythic.md) (gods as characters; fairy tale has rules instead of pantheons), [`fantasy.md`](./fantasy.md), [`gothic.md`](./gothic.md), [`cozy.md`](./cozy.md), [`arthurian.md`](./arthurian.md).
