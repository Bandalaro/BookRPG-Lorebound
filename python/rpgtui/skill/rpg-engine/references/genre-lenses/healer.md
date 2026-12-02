# Healer Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: healer` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The healer lens covers campaigns where the hero is a **doctor, surgeon, herbalist or holy healer in a world of fighters**. Everyone else solves problems with swords and spells; the hero gets what is left afterwards. The story lives in the clinic, the field tent, the plague ward and the party's back line: who to save first, who cannot pay, which warlord's son is on the table, and what it costs to keep healing people who go straight back out to kill. The lens leans on **the wound state the engine already keeps** (`STATE.md` `tracks` and `conditions`), **the `medicine` and `faith` tags** (TAG-01..04), **the clinic as a holding** (HOME-01..05), **medicine as wares** (SHOP-01..04), **companions** (PARTY-01..05) for the party healer, and **story fronts** for plagues and wars. No new mechanics: a cure is a check, a clinic is a holding, an epidemic is a front.

**How it differs from its siblings.** *Shopkeeper* ([`shopkeeper.md`](./shopkeeper.md)) sells consumables; *Crafter* ([`crafter.md`](./crafter.md)) brews them. *Healer*: the body on the table is the scene, and the hero's power is to give time, not take it.

---

## Pacing

Healer runs on **arrival → triage → treatment → aftermath**, with a contagion or war clock behind it:

1. **Arrival** — someone is carried in: a raider with an arrow in the gut, a duchess with a fever nobody can name, three children from a burning mill. The first beat is who, and how bad.
2. **Triage** — there is never enough: hands, light, salve, time. The hero chooses who goes first, and the Director makes the choice cost something. A rich patient offers gold to jump the line.
3. **Treatment** — the work, told by feel and consequence: steady hands, the smell of a turning wound, the moment the breathing changes. One roll decides; the result is honest.
4. **Aftermath** — the saved go home and do something with their life (or someone's death). The lost leave families. The hero carries both, and the stress shows.

Behind it runs **the bigger sickness**: a plague moving town to town, a war that sends wagons of wounded, a cult that poisons wells. It ticks whether the hero acts or not, and the hero learns about it first from the bodies.

Rhythm: one patient in focus per scene. Make injuries specific to how they happened. Let a recovery take days on the calendar; a cured patient who stands up in a minute breaks the genre.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Wounds the engine keeps | `STATE.md` `tracks` (numeric `name=value/max`) and `conditions` (`state-files/checkpoint-and-character.md`) | The hero's own injuries are the `health` track and named `conditions` (`fevered`, `lamed`, `cracked ribs`). Healing changes these only on a committed turn. Patients' wounds live on their NPC cards and in narration, never invented as new fields. |
| Treating | `systems-quests-loot.md` LITE-03 (2d6 + rank + mods vs T), TAG-01..04 (`medicine`, `faith`, `forage`, `read_people`, `endure`) | Surgery and remedies use `medicine`; prayer-healing uses `faith`; finding herbs uses `forage`; spotting a lying patient uses `read_people`. Mods: light, tools, a clean room, an assistant, exhaustion (±3 total). Degrees: failure = worse, partial = saved at a price (a limb, a scar, a lingering fever), full = stable, exceptional = no lasting harm. |
| Techniques | TAG-04 INVOKE, `SKILLTAGS.md` techniques; `CHARACTER.md ## Skill tree` (`requires`, `cost_dp`, `status`) | A named method ("Lantern Stitch [medicine 3]", "Breath of the Saint [faith 2]") unlocks one move at its rank. Miracles are skill-tree nodes bought on a committed turn, never granted by narration. |
| Mastery | CLASS-01..03 (class rank by practice, titles by deeds), TAG-03 (efficiency 10–40 %, info at rank 2 / 4 / 5) | Rank comes from patients treated, not books read. At `medicine` rank 2 the hero reads the odds; at 4, the best move; at 5, the hidden cause. A title ("She Who Walked the Fever Ward") gives a `renown` or `lore` perk. |
| Disease lore | `systems-world.md` CODEX-01..03 (`kind lore`, `kind beast`) | Each sickness, poison or monster venom is a codex entry; its sections (signs, spread, cure) unlock only when the hero learns them. A wrong diagnosis because the lore was locked is a fair consequence. |
| Medicine as wares | `systems-trade-party.md` SHOP-01..04 (class `medicine` = 10 units, grades), HAG-01..03 | Salves, bandages and rare reagents are wares with stock that refills slowly (SHOP-03). In a plague the apothecary's stock runs dry, and haggling over the last vial is a scene. |
| The clinic | `systems-pastimes.md` HOME-01..05; `HOUSING.md` `## holding`, `## staff`, `## stash`, `## upgrade` (`rest`, `craft`, `income`) | The clinic is a holding: a back room, a house of healing, a temple ward. Nurses and orderlies are staff with wages; supplies are the stash; the `rest` upgrade is clean beds. HOME-03 still runs: charity does not pay rent. |
| The party healer | `systems-trade-party.md` PARTY-01..05 (`loyalty`, `quest`, watch at ≥ 30) | When the hero travels with fighters, they are the one everyone needs and nobody thanks. Companions' loyalty rises when the hero saves them and drops when the hero refuses to patch them up for a fight the hero thinks is wrong. |
| Arena and war | `systems-pastimes.md` ARENA-02 (injuries only from rolled exchanges) | The pit doctor sees the results of every bout. The injury comes from the rolled exchange; the healer decides how much of it the fighter keeps. |
| Debts of life | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `protection`, `vice` types); `RELATIONSHIPS.md` `trust`, `obligation` axes | A life saved creates an `obligation` edge; a warlord who needs the hero alive is `protection`. A patient hooked on the hero's painkiller is a `vice` Dependency. |
| Plague and war | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `tag`, `stage`); `living-world.md` C2d addiction arc | An epidemic or a campaign of war is a front with tag `—`; its `next` step arrives as new patients. An addicted veteran is an `addiction` front that follows the C2d four-stage cycle. |
| The healer's own death | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | Healers die of what they treat: infection, exhaustion, a desperate patient's knife. If `revival` exists, a healer may know its price better than anyone. |

---

## NPC Emphasis

- **Patients are people at their worst (C1).** Pain makes the brave cry and the gentle curse. A noble begs; a mercenary jokes until he can't. Show fear in hands and breath, not labels.
- **Fighters undervalue the hero until they don't.** The knight who calls healing "women's work" is on the table next week. Let respect arrive through need, never through speeches.
- **Families wait outside.** Every patient has someone in the corridor: a wife, a squad, a creditor. Their reactions to the outcome are the scene after the scene.
- **Rival healers have doctrines.** The temple says the hero's surgery is blasphemy; the court physician bleeds everyone; a back-alley healer is better than both and has no licence. Rivalries can become `rivalry` fronts.
- **Power wants the healer owned (C2c).** A warlord, a crime boss, a prince: each wants a private healer who keeps secrets. An independent hero refuses and pays; a reliant one accepts and becomes complicit.
- **The enemy on the table.** Sooner or later the man who burned the hero's village needs saving. Never decide for the hero; make the oath and the grief both real.

---

## Optional Presets

```
healer_kind: physician    # or: field-surgeon | herbalist | holy | plague-doctor
healer_world: town        # or: war | plague | adventurers
```

- **`physician`** — a learned doctor with rivals at court. **`field-surgeon`** — the army's saw and needle. **`herbalist`** — village remedies, forage and folk wisdom. **`holy`** — healing by faith; the god's favour can be withdrawn (pair with [`mythic.md`](./mythic.md) and its Respect Rules). **`plague-doctor`** — masks, quarantine and fear.
- **`town`** — a clinic, regulars and local politics. **`war`** — triage on a front line. **`plague`** — a sickness spreading and a city closing its gates. **`adventurers`** — the hero is the party's healer, in dungeons and on the road.

**Hard line, all ratings.** Medicine is fiction only. Treatments use invented remedies and described craft (stitches, splints, a poultice of ash-root); never real drug names with doses, real procedures as usable steps, or self-harm methods. A drug or poison may kill or addict in the story; how to make or use it never appears.

**Ceiling by rating.** `all-ages`: a patient lost despite everything, a plague village, a choice between two lives. `standard`: blood, broken bones, a death on the table, battlefield wounds shown with restraint, charged romance with an adult patient or colleague and a kiss after a long night shift. **`mature-18` goes to the limit:** amputations and field surgery narrated in full (the saw, the screaming, the stump that rots), gangrene and plague pits, torture victims brought in for the hero to fix so the torture can continue, a healer forced to keep prisoners alive for interrogation, mercy killings carried as moral weight (never as method), medical body horror from curses and monster venom, addicts wrecked by the hero's own painkillers, and frank adult desire between adult characters (the surgeon and the mercenary who keeps coming back wounded; the scene fades per `integrity.md §7`). Sexual violence is never shown; survivors of it may be patients, treated offscreen with dignity and weight.

---

## Tropes to Embrace and to Avoid

**Embrace:** the impossible save that costs the hero a day of their life, the patient who returns a favour years later, a triage choice that haunts, the arrogant fighter humbled by needing help, the healer who refuses to heal a tyrant, quiet scenes of washing hands at dawn.

**Avoid:** instant full heals, healing as a vending machine, a plague solved in one scene, real-world drug or surgical instructions, and a hero with no stress after watching people die.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Three dockhands come in on the same day with the same grey rash on their wrists. Each says it is nothing. The harbourmaster's clerk arrives at dusk, asks the hero not to "frighten the town before the grain fleet sails", and leaves a purse on the table. Nothing has happened yet; the hero has been told.

**Hard move (consequence).** The hero took the purse and kept quiet. The plague front `front:grey-wrist` matures: forty sick by the week's end, the clinic's stash of salve is gone, two nurses (staff rows) walk out, and one of them is coughing. The temple blames the hero's "unclean" surgery; its standing drops to "angered". The hero's own `conditions` gain `fevered`. The move is committed with a `[Tnnnn]` and shown; the hero chooses: close the docks by force, go public, or ride for the herb that only grows in the marsh.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Bodies, breath and quiet aftermath need room. |
| `scene_length` | `standard` | One patient fully, the corridor briefly. |
| `content_rating` | `standard` | Real blood and real death; raise to `mature-18` for war surgery, plague pits and medical horror in full (sexual content fades per `integrity.md §7`). |
| `tracks` | `{ health: 5, stress: 6 }` | Stress is the healer's real enemy; every loss marks it. |
| `mortality_mode` | `RARE_AND_TELEGRAPHED` | Death hangs over patients more than the hero, until contagion. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-quests-loot.md` — LITE-03 checks, TAG-01..04 `medicine` / `faith` / `forage`, CLASS-01..03 mastery and titles.
- `systems-trade-party.md` — SHOP-01..04 medicine wares, HAG-01..03, PARTY-01..05 the party healer.
- `systems-pastimes.md` — HOME-01..05 the clinic; ARENA-02 pit injuries.
- `systems-world.md` — CODEX-01..03 disease and venom lore.
- `state-files/checkpoint-and-character.md` — `STATE.md` `tracks`, `conditions`; `## Skill tree`; `## Death profile`.
- `state-files/world-and-belief.md` — `### Dependencies`, `RELATIONSHIPS.md`. `state-files/engine-ledgers.md` — `## Story fronts`.
- `living-world.md` — C1 emotion, C2c personality gating, C2d addiction arc. `integrity.md` — §7.
- Related lenses: [`military.md`](./military.md), [`mythic.md`](./mythic.md), [`shopkeeper.md`](./shopkeeper.md), [`crafter.md`](./crafter.md), [`survival.md`](./survival.md), [`post-apocalyptic.md`](./post-apocalyptic.md).
