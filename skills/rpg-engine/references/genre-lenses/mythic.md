# Mythic Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: mythic` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The mythic lens covers campaigns where gods walk the world: patrons and divine favour, trials set by immortals, prophecy and fate, offerings, rival pantheons, and realms beyond the mortal one. Gods are **characters, not scenery**. They have domains, pride, grief, appetites and duties, and any of them can be a patron, a rival or a villain. The lens leans on **`FACTIONS.md` / reputation** (a god's favour is a standing), **`RELATIONSHIPS.md` `respect` / `obligation` axes** (patron and devotee), **`### Dependencies`** (a blessing is a debt), and **`rivalry` story fronts** (divine feuds). No new mechanics: favour is reputation, a boon is a skill-tree node, a curse is a condition the world already tracks.

The pantheon itself is data, not lens text: pick a **pantheon pack** (see Optional Presets) and the Director reads it at genesis for deities, realms, creatures and taboos.

---

## Respect Rules (always on with this lens)

Gods MAY be antagonists. The myths are full of jealous, cruel and scheming gods, and modern stories use this well: gods as "constellations" who sponsor and bid on mortals and are often selfish or hostile (Omniscient Reader's Viewpoint), gods who descend, lead familias and feud with each other (DanMachi). Respect is not "gods are always good". It is:

1. **Gods have reasons.** A villain-god acts from their myth: domain, pride, grief, a cosmic duty, an old wrong. Never cardboard evil, never a punchline.
2. **Mock the character, never the faith.** The story may judge a god's choices. It never ridicules the religion, its believers, its rituals or its sacred symbols.
3. **No sexualised deities, no desecration for shock, no slurs about believers.** This holds at every `content_rating`.
4. **Living traditions get extra care** (Hindu, Shinto, orisha, Chinese folk religion and others still practised). Any god may test or oppose the hero, but the most widely worshipped supreme figures (for example Vishnu, Shiva, Krishna, Amaterasu) are written as vast, ambiguous or testing powers, not petty villains. Myth-native antagonists (asuras, rakshasas, Ravana, oni, tricksters) carry the outright villainy. Historical pantheons (Greek, Norse, Egyptian, Mesopotamian) get more latitude, with the same dignity.
5. **Frame it once at genesis:** "Inspired by mythology; the gods here are characters in a story."

---

## Pacing

Mythic runs on a **favour → trial → hubris → reckoning** cycle:

1. **Favour** — a god notices the hero: a sign, a dream, a debt offered. Accepting it ties the hero to that god's wants.
2. **Trial** — the god (or a rival god) sets a task with rules: fetch, endure, outwit, refuse. Trials are puzzles with a cost, not fights alone.
3. **Hubris** — success tempts the hero to overreach: boast, bargain past their station, cross a taboo. The Director lets the temptation sit in plain view.
4. **Reckoning** — the gods answer. A reward that is also a burden, a curse that is also a lesson, or a feud that drags the hero's patron in.

Prophecy rides over the whole campaign: tell it early, in images, and let it come true in a way nobody expected. Never let a prophecy remove the player's choice; it names *what* happens, never *how* the hero meets it.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Divine favour as standing | `systems-trade-party.md` REP-01 (standing per faction, −100..100) and `FACTIONS.md` | Each god (or each familia / court) is a faction. An offering or a trial won is "pleased"; a broken taboo is "outraged". REP-02 caps the daily swing, so a god's anger builds over days, not one line. |
| Patron and devotee | `RELATIONSHIPS.md` `respect` and `obligation` axes (`state-files/world-and-belief.md`) | A patron edge runs high `obligation` both ways: the god protects, the hero serves. Defying a patron drops `respect` and is remembered by every god who watched. |
| Blessings are debts | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `material` types) | A boon is an `obligation` Dependency: the god may call it in. A secret bargain lives in `GM_SECRET.md ## Hidden facts` until revealed. |
| Boons and divine gifts | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-04 INVOKE | A blessing is a skill-tree node with `requires` (a trial passed, a standing reached). Narration never grants it; it is bought on a committed turn. A god's relic is loot with a tag. |
| Divine feuds | `GM_SECRET.md ## Story fronts` `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | Two gods' rivalry is a front that ticks whether the hero acts or not. Siding with one patron advances the other's clock. |
| Prophecy | `GM_SECRET.md ## Arc objective` and `living-world.md` C5 knowledge firewall | The prophecy is the arc's dramatic question told in riddles. The firewall keeps the hidden meaning in `GM_SECRET.md`; the hero learns it only through play. |
| Myth-age mindset | `living-world.md` C4 genre mentality | Mortals in a mythic age fear the gods, read omens, honour guests and oaths. No modern scepticism unless the hero brings it. |
| Rebirth and the underworld | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | A descent to the underworld is a real place with rules, not a free reset. If `revival` exists, a god's price is attached. |

---

## NPC Emphasis

- **Gods are independent (C2c).** A god never solves the hero's problem for free and never waits on the hero. They pursue their own aims off-screen; the hero sees the ripples.
- **Gods speak from their domain.** A sea god bargains like a tide (patient, then sudden); a war god respects a bold refusal more than a polite yes. Voice them through what they want, not through grand adjectives.
- **Villain-gods are coherent.** A god who hunts the hero has a grievance the hero can learn, and sometimes answer. Defeating a god is rare; outwitting, appeasing or out-waiting one is the usual win.
- **Mortals carry the faith.** Priests, oracles, pilgrims and sceptics give the gods weight. Treat their devotion sincerely, even when the god they serve is the antagonist.
- **Sponsor model (optional).** In a `sponsor` preset, gods watch the hero like an audience: they send gifts, messages and grudges, bid against each other, and some want the hero to fail.

---

## Optional Presets

```
mythic_pantheon: greek      # a pack in ./pantheons/: celtic | chinese-heavenly-court | egyptian | greek | indian-epic | japanese | mesoamerican | mesopotamian | norse | polynesian | slavic | west-african
mythic_structure: patron    # or: sponsor | familia | pilgrim
```

- **`mythic_pantheon`** — names the pantheon pack the Director reads at genesis: [`celtic`](./pantheons/celtic.md), [`chinese-heavenly-court`](./pantheons/chinese-heavenly-court.md), [`egyptian`](./pantheons/egyptian.md), [`greek`](./pantheons/greek.md), [`indian-epic`](./pantheons/indian-epic.md), [`japanese`](./pantheons/japanese.md), [`mesoamerican`](./pantheons/mesoamerican.md), [`mesopotamian`](./pantheons/mesopotamian.md), [`norse`](./pantheons/norse.md), [`polynesian`](./pantheons/polynesian.md), [`slavic`](./pantheons/slavic.md), [`west-african`](./pantheons/west-african.md). Several packs may be listed for a crossroads world; each pack keeps its own taboos.
- **`patron`** — one god chose the hero; classic hero myth (trials, quests, the patron's enemies become the hero's).
- **`sponsor`** — many gods watch and sponsor mortals for their own ends; rewards are public, grudges too (pairs with a tower or a system-apocalypse world).
- **`familia`** — the hero serves in one god's household beside other followers; rival households, the god's blessing grows with the hero's deeds.
- **`pilgrim`** — no patron yet; the hero travels between shrines and realms and chooses whom to serve, or none.

The presets change who watches the hero and why; the engine loop is unchanged.

---

## Tropes to Embrace and to Avoid

**Embrace:** gifts with strings, riddling oracles, hospitality laws, a god in disguise at the inn, trials with clever answers, the price of looking back, rival pantheons meeting at a crossroads, mortals who defy a god and are remembered for it, divine punishment as terrible as the myths make it, a hero's whole city paying for one boast.

**Avoid:** gods as vending machines, prophecy that railroads the player, smiting with no warning, curses with no teeth, a hero who out-powers gods by mid-campaign, and anything the Respect Rules forbid.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero wins the chariot race and, flushed, tells the crowd that not even the goddess of the hunt could have caught them. The wine in every cup turns to water. An old priestess quietly pours hers out on the ground and will not meet the hero's eye. Nothing has happened yet; the hero has been told a god heard.

**Hard move (consequence).** The hero made no offering. Three days later the goddess's standing in `FACTIONS.md` has fallen to "hostile" and her `rivalry` front `front:hunt-grudge` reaches `stage: feud`: a great boar is loosed on the hero's home valley, and the hero's own patron, bound by an old oath to her, will not interfere. The move is committed with a `[Tnnnn]` and shown; the hero chooses: hunt the boar, seek her temple, or ask another god for help at a price.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | Myth wants a grand voice, with plain mortal moments beside it. |
| `scene_length` | `standard` | Room for omens and bargains without slowing trials. |
| `content_rating` | `standard` | Myths are violent and standard shows it: monsters that kill, heroes who bleed. `mature-18` goes as far as the myths do: a hero torn apart by maenads, a liver eaten daily, flaying, kin-slaying, cannibal feasts served to gods, divine curses that rot the body, mortal lovers whose desire is written to the door and faded per `integrity.md §7`. The Respect Rules apply at every rating: no sexualised deities. |
| `tracks` | `{ favour: 5, hubris: 0 }` | Favour mirrors the patron's standing; hubris rises with boasts and broken taboos. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mythic** (gods and world-shakers; scale x10: a city / a mountain). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Arc objective`.
- `systems-trade-party.md` — REP-01..03 reputation. `systems-quests-loot.md` — TAG-04 INVOKE.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5 arc objective.
- Pantheon packs: [`celtic`](./pantheons/celtic.md), [`chinese-heavenly-court`](./pantheons/chinese-heavenly-court.md), [`egyptian`](./pantheons/egyptian.md), [`greek`](./pantheons/greek.md), [`indian-epic`](./pantheons/indian-epic.md), [`japanese`](./pantheons/japanese.md), [`mesoamerican`](./pantheons/mesoamerican.md), [`mesopotamian`](./pantheons/mesopotamian.md), [`norse`](./pantheons/norse.md), [`polynesian`](./pantheons/polynesian.md), [`slavic`](./pantheons/slavic.md), [`west-african`](./pantheons/west-african.md).
- Related lenses: [`fantasy.md`](./fantasy.md) (magic as cost; mythic adds gods as characters with standing), [`supernatural.md`](./supernatural.md), [`transmigration.md`](./transmigration.md).
