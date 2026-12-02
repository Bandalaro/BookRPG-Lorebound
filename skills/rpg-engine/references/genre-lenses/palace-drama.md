# Palace Drama Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: palace-drama` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The palace-drama lens covers **inner-court intrigue** (the gongdou form): a closed world of consorts, concubines, eunuchs, maids and physicians behind the palace walls, where everything flows from one person's favour and favour can end in a night. Ranks are ladders, gifts are messages, a cup of tea can be a murder and a pregnancy is a declaration of war. It is the **inward sibling of [`political-intrigue.md`](./political-intrigue.md)**: that lens plays the council and the throne room; this one plays the residences, the gardens, the cold palace, and the corridor between them. The lens leans on **rank as standing** (REP-01 per palace and per patron), **`obligation` and `trust` axes** (every maid is an asset or a spy), **`political` and `rivalry` story fronts** (succession, favour, feuds between residences), the **KNOWLEDGE split** (who knows about the miscarriage), and **Dependencies** (bribes, debts, a held secret). No new mechanics: a promotion is a standing tier, poison is a committed event, favour is a front.

---

## Pacing

Palace drama runs on **favour → envy → plot → purge**, a slow spiral inside walls:

1. **Favour** — the ruler notices someone: a summons, a gift, a new title. Favour is visible to everyone, and everyone recalculates.
2. **Envy** — rivals move quietly: a maid bought, a rumour planted with the Empress Dowager, a gift that is not what it looks like. Most moves here are small and deniable.
3. **Plot** — one move goes lethal: poison in a tonic, a fall on icy steps, a forged letter, an accusation of witchcraft. The hero must survive it, turn it, or launch their own.
4. **Purge** — the truth (or a convenient lie) comes out. Someone is demoted, sent to the cold palace, beaten to death in a courtyard, or given the silk. Every household realigns, and the next season begins with new enemies.

**Key discipline:** nothing in the palace is said directly. Characters speak in courtesies, proverbs, the colour of a hairpin, the order of a seating plan. Let the player read it; a cut line delivered with a bow is the genre's sword stroke. Time moves by **seasons and ceremonies** (the selection, the new year, the hunt, the ruler's birthday, an heir's first month), and the calendar is the board.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Rank and favour | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The ruler, the Empress, the Empress Dowager, each consort's residence and the eunuch office are factions. Favour from the ruler is standing that rises fast ("honored") and falls faster ("betrayed"); REP-02's daily cap means a disgrace lingers for weeks. REP-03 gates who may enter which hall. |
| Rank titles | `systems-quests-loot.md` CLASS-01..03 (CLASS-03 `renown` titles) | A consort rank ("Noble Lady", "Consort of the Pure Hall") is a title earned by a deed or a decree, never by narration alone. |
| Favour as a front | `GM_SECRET.md ## Story fronts` `tag: political` (`interested` → `courting` → `betrothed` → `married`) and `RELATIONSHIPS.md` `affection` | The ruler's attention to a consort is a `political` front gated by house standing and `obligation`; if real feeling grows, the convergence re-tag turns it `love` with the stage preserved (`state-files/engine-ledgers.md`). Steps down to `parted` on disgrace. |
| Residences at war | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) | Two residences' rivalry ticks between scenes. At `vendetta`, someone is meant to die. |
| Succession | `GM_SECRET.md ## Story fronts` with `tag: —` and a plain clock, and `## Arc objective` | Whose child becomes heir is the long clock: it advances on births, deaths, illness, and the ruler's moods. The arc objective is usually the hero's own survival or their child's rise. |
| Who knows what | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | The poisoner, the fake pregnancy, the real father: per-owner rows. A secret is a weapon only for whoever holds it (`living-world.md` C5 knowledge firewall). |
| The truth of each plot | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Decide who really did it before the scene; reveal only through evidence the hero finds or buys. |
| Maids, eunuchs and bribes | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `material`, `informational`, `protection` types) and `RELATIONSHIPS.md` `trust` / `fear` axes | A maid saved from a beating is `obligation`; a eunuch on the payroll is `material`; a secret held over a physician is `informational`. `trust` and `obligation` are separate: a bought servant can still sell the hero. |
| Loyal attendants | `systems-trade-party.md` PARTY-01..05 | A chief maid or a eunuch can be a companion with loyalty bands and a personal quest; PARTY-03 warns before they waver. |
| Seasons and ceremonies | `systems-world.md` CAL-01..03 (`festival`, `holy`) | The selection, the hunt, the ruler's birthday banquet. CAL-03 announces them within seven days so the hero sees the trap coming. |
| Words as weapons | `systems-quests-loot.md` TAG-04 INVOKE (`persuade`, `read_people`, `deceive`, `perform`) | A barbed compliment at tea is a check with the right tag; the stakes are standing, not hit points. |
| Court mindset | `living-world.md` C4 genre mentality | Rank is real, filial duty is real, the ruler's word is law, and a consort's family rises or falls with her. No modern equality talk from period characters. |
| The silk and the cold palace | `CAMPAIGN.md ## Death profile` `mortality_mode`; `anti_loop_rules` | Execution, forced suicide and banishment are telegraphed fronts; earned choices can avoid them. |

---

## NPC Emphasis

- **Everyone wants something modest and fears something total.** A low consort wants a warm room in winter and fears dying forgotten. Give each rival a reason the player can understand, per C2 and C2c (an independent rival schemes alone; a reliant one clings to a patron's faction).
- **The ruler is a person, not a prize.** Moody, lonely, suspicious, capable of real tenderness and real cruelty. Favour moves only on committed events and axis values, never on narration.
- **The Empress and the Dowager hold the keys.** They run the inner court's discipline. They can protect, test or destroy the hero, and they have their own fronts.
- **Servants see everything.** Maids, eunuchs and physicians are the best sources and the best leaks. A minor NPC who changes sides is the most common hard move.
- **Poison is a craft offstage.** A tonic that causes a miscarriage, a powder that kills slowly, a perfume that weakens: named and felt in effect, never a usable recipe, at any rating.
- **Age line (always on).** The consort and romance cast are **adults (18+)**; set the selection at majority and record ages per `living-world.md` C3. Princes and princesses, young maids and pages are never in any romantic or sensual context at any rating. Childbirth fades per `living-world.md` C2d §9.

---

## Optional Presets

```
palace_seat: consort        # or: maid | eunuch | physician | empress
palace_era: imperial        # or: invented | dynastic-fantasy
palace_goal: survive        # or: rise | avenge | escape
```

- **`consort`** — the classic: enter at the selection, climb the ranks. **`maid`** — the bottom of the ladder; invisible, and so dangerous. **`eunuch`** — the office that moves information and money. **`physician`** — the one who knows every pregnancy and every poison, and is the first to be blamed. **`empress`** — already at the top, holding it against everyone.
- **`imperial`** — a historical-feeling imperial court (original names, no real dynasty). **`invented`** — a fantasy palace with its own rites. **`dynastic-fantasy`** — palace drama with spirits, curses and divination added.
- **`survive`** — live through the seasons. **`rise`** — reach the top rank. **`avenge`** — the hero entered to destroy whoever killed her sister. **`escape`** — leave the walls alive.

**Ceiling by rating.** `all-ages`: demotions, the cold palace, a poisoning prevented, a friend lost. `standard`: a poisoning on screen, a beating in the courtyard with blood on the stones, a miscarriage with its grief, a slap before the whole court, a charged night summons that ends at the door. **`mature-18` goes to the limit:** death by poison shown over an hour on the residence floor, a consort beaten to death on the Dowager's order while the others are made to watch, forced abortion and stillbirth as plot with full weight, torture in the eunuch office to make a maid confess, children of a disgraced line killed to clear a succession, a hero who wins by monstrous means (framing an innocent for a killing, letting a rival's tonic be changed) and lives with it, vicious courtly insult, and adult seduction as statecraft between adult characters (the ruler's summons, the lamp turned down, the morning after with a new rank on the door; the scene fades per `integrity.md §7`). Sexual violence never appears on screen. Poisons stay fictional. The age line never moves.

---

## Tropes to Embrace and to Avoid

**Embrace:** the selection day, a gift that is a death threat, the hairpin as a message, the fake pregnancy, the loyal maid who dies for her mistress, the cold palace and the return from it, two rivals who become allies against a worse one, the Dowager's tea, a hero who becomes exactly what she hated.

**Avoid:** villains with no reason, a ruler whose favour is earned by narration, modern speech and ethics in period mouths, poison recipes, any romance involving minors (never), and plots where the hero is never in real danger.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The Noble Consort sends a basket of winter pears to the hero's residence, the gift every lady knows means "you are in my way". That evening the hero's chief maid does not come to dress her hair; a new girl does, and her hands shake.

**Hard move (consequence).** The hero ate the pears and asked nothing. Three days later her tonic tastes of almonds and she spends the night on the floor of the residence while the physicians argue. She lives. The `rivalry` front `front:pear-residence` reaches `stage: feud`, the old chief maid is found in a well, and `KNOWLEDGE.md` marks "the Noble Consort bought my physician" `suspected`. Standing with the Empress drops to "unfriendly", who calls it carelessness. The move is committed with a `[Tnnnn]` and shown; the hero chooses whom to accuse, whom to bribe, or whether to wait.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Courtesies, silences and a seating plan carry the drama. |
| `scene_length` | `standard` | Room for subtext at tea without slowing the plots. |
| `content_rating` | `standard` | Poison, beatings and grief are real; raise to `mature-18` for court killings, torture and adult seduction as statecraft (fades per `integrity.md §7`; adults only). |
| `tracks` | `{ favour: 3, suspicion: 0 }` | Favour mirrors the ruler's standing; suspicion rises with each plot traced back to the hero. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md` axes, `### Dependencies`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Arc objective`, `## Story fronts` (`political` / `rivalry` ladders, convergence re-tag).
- `systems-trade-party.md` — REP-01..03, PARTY-01..05. `systems-world.md` — CAL-01..03. `systems-quests-loot.md` — CLASS-01..03, TAG-04.
- `living-world.md` — C2/C2c, C2d §9, C3 time and age, C4 genre mentality, C5. `integrity.md` — §7.
- Related lenses: [`political-intrigue.md`](./political-intrigue.md) (parent: the throne room; this lens plays the inner court), [`villainess.md`](./villainess.md) (its `drama` canon preset), [`wuxia.md`](./wuxia.md), [`romance.md`](./romance.md).
