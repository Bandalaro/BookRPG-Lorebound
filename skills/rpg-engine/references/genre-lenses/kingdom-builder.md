# Kingdom Builder Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: kingdom-builder` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The kingdom-builder lens covers **the ruler as developer**: the disinherited third son handed a frontier barony of mud and debt, the knight granted a ruined keep, the modern mind reborn as a lord who wants to fix irrigation, the village headwoman whose hamlet becomes a city. The fantasy is **making a place work** — fields, roads, mills, walls, laws, schools — and watching people's lives change because of it. The threat is everyone else: rival domains, greedy guilds, a crown that taxes success, raiders, plague, and advisors with plans of their own. The lens leans on **HOME-01..05** (the ruler's own estate, land yields, staff and upgrades), **`FACTIONS.md` / reputation** (peasants, guilds, neighbouring lords, the crown), **PARTY-05 advisors' quests**, and **`political` / `rivalry` story fronts** (rival domains and court pressure). No new mechanics: the realm's wider economy is narrated through factions and fronts; only the estate itself has numbers.

**How it differs from its siblings.** *Dark Lord* ([`dark-lord.md`](./dark-lord.md)): holding power by fear. *Political intrigue* ([`political-intrigue.md`](./political-intrigue.md)): winning the court. *Kingdom builder:* **building** — the payoff is a granary full in winter, and the drama is what it costs and who wants it.

---

## Pacing

Kingdom Builder runs on **survey → project → season → reckoning**:

1. **Survey** — the ruler sees the domain as it is: failing fields, a bandit-held ford, a mill nobody can fix, a treasury of IOUs. The Director shows problems through people (a farmer's dead ox, a widow's petition), not spreadsheets.
2. **Project** — the ruler picks something to build or change: drain the marsh, open a market, found a militia, write a law. Every project has a price in coin, labour, goodwill or someone's tradition.
3. **Season** — time passes in blocks. The project grows or stalls; the domain reacts. Visitors arrive, rivals take notice, the crown's tax collector does arithmetic.
4. **Reckoning** — success attracts trouble: a richer neighbour wants the land, the guild wants a monopoly, raiders smell grain, a drought tests the new canals. The ruler defends what they built, bargains, or loses some of it.

Rhythm: management beats are short and concrete (one decision, one visible ripple); crisis beats are long and personal. **Show the change on the ground**: the first winter nobody starves, children reading at the new school, the old headman who now bows a little lower. Prosperity must be felt, not just reported — and it must always be worth stealing.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The ruler's estate | `systems-pastimes.md` HOME-01, HOME-02 (land use × acres, ≤ 50; price = yield × 150) | The demesne the ruler personally owns — farm, orchard, quarry, mine — runs on real yields. Buying land is how the personal treasury grows. The wider realm is factions, not acres. |
| Bills, debts, upkeep | `systems-pastimes.md` HOME-03 | Income pays bills first; `owed` builds; warn first. A ruler who overspends sees staff leave and creditors circle — the opening crisis of many a barony. |
| Staff and improvements | `systems-pastimes.md` HOME-04, HOME-05 | Wages by tier (menial / skilled / expert) and the four upgrade lines (rest, craft, storage, income) are the estate's built projects. HOME-05 names who runs them (engineer, lead). |
| Advisors | `systems-trade-party.md` PARTY-01..05 (`loyalty` bands, personal `quest`) | Up to three advisors — steward, marshal, scholar, spymaster — ride as companions. Each has a personal `quest` (a reform, a revenge, a family's restored name); serving it keeps them, ignoring it is how they leave or betray. |
| The people and the powers | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Peasants, the merchant guild, the temple, each neighbouring lord and the crown are factions. A fair law makes the commons "grateful"; breaking a guild monopoly makes the guild "outraged". REP-02 caps daily swings: loyalty is built by seasons. |
| Rival domains | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) and `tag: political`; house-level gate reads `FACTIONS.md` | A neighbour's envy is a rivalry front that climbs as the domain prospers. A marriage alliance or vassal oath is `political`. House-vs-house fronts tick off-screen and fire at maturity. |
| Projects with milestones | `systems-quests-loot.md` QUEST-01, QUEST-02 (objectives, states, `deadline`) | A big project (the canal, the walls) may be tracked as a `quest:` row with 1-6 objectives the ruler posts for themself; a `deadline` (before the spring floods) makes it real. Payment comes only if a patron funds it. |
| Market days and festivals | `systems-world.md` CAL-01..03 | Founding a weekly market or a harvest festival is a calendar entry; NPC routines shift on those days and visitors arrive. A festival is a stage for envoys, assassins and proposals. |
| Leverage over vassals | `### Dependencies` (`material`, `protection`, `obligation`) in `state-files/world-and-belief.md` | A village fed through winter is `material` dependent; a minor house sheltered from raiders owes `protection`. Leverage cuts both ways: what the ruler gives, the ruler can withhold. |
| Feudal mindset | `living-world.md` C4 genre mentality (noble/feudal) | Subjects think in lineage, duty and custom. A modern reform meets real resistance; the setting pushes back until the results speak. |
| Time skips between seasons | `living-world.md` C3 time and age | Long projects cross months. Advance `world_date`, age the cast, and let C3's world change land: children grown, a steward retired, a rival's heir come of age. |

---

## NPC Emphasis

- **Advisors argue (C2c).** The steward wants coin saved, the marshal wants walls, the priest wants the temple roof fixed first. Each is independent and right about something. Voice council scenes as real disagreement, not yes-men.
- **The commons have faces.** A miller, a midwife, a veteran with one leg, a sharp girl who keeps the tally. Recurring commoners are how the ruler sees their realm change — and the first to suffer when it fails.
- **Rivals are competent.** The neighbouring count copies the ruler's best idea and does it cheaper; the guild lobbies the crown; the raider chief has scouts. Never let opposition be stupid.
- **The crown is a weather system.** Distant, capricious, always taking a share. A royal summons, a new tax, a demand for levies — the ruler cannot ignore it and cannot control it.
- **Desperation moves people (C2d).** A famine village, an indebted vassal, a merchant on the edge of ruin: high need makes NPCs steal, rebel, or sell the ruler out.

---

## Optional Presets

```
kingdom_scale: barony     # or: village | march | kingdom
kingdom_style: reformer   # or: steward | expansionist | merchant-prince
```

- **`kingdom_scale`** — how big the realm starts. `village` is cosy and personal; `barony` is the classic frontier fief; `march` is a border land under constant threat; `kingdom` starts the ruler on a throne with every problem at once.
- **`reformer`** — the ruler brings new ideas (often a reborn modern mind): crop rotation, schools, sanitation. Drama is resistance to change.
- **`steward`** — keep an old domain alive through decline; drama is triage and loyalty.
- **`expansionist`** — grow by claiming land and vassals; drama is war and overreach.
- **`merchant-prince`** — grow by trade routes and markets; drama is guilds, debt and envy.

**Content ceiling.** At `standard`, ruling hurts: a hanging for banditry shown with a cut-away, a village lost to raiders, a famine with real graves. At **`mature-18`** this lens delivers **the price of a realm in full**: border war with sacked towns and what soldiers do in them shown through the survivors, plague pits, famine and its desperation, public executions and torture in the old keep's cellar, a rival lord's family purged, crude barracks and court profanity, and political marriages and seductions as instruments of state written to the door and faded per `integrity.md §7`. Sexual violence stays off the page, and no under-18 heir is ever in a romantic or sexual frame — child betrothals, if the culture has them, stay political paperwork only.

---

## Tropes to Embrace and to Avoid

**Embrace:** the ruined fief and a stubborn plan, the first harvest festival, the steward who was secretly embezzling, the neighbour who sends "gifts" and spies, a bridge that changes everything, the old knight who swears fealty after seeing the granary, modern ideas that half-work, envoys at the gate the year the domain becomes worth taking.

**Avoid:** spreadsheet narration, instant prosperity, reforms with no losers, rivals who never react, and a ruler who never has to choose between the realm and one person in it.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The new watermill runs, and the barony sells flour for the first time in a generation. At the market the ruler notices two clerks in the neighbouring count's colours buying a sack each, asking the miller how deep the race is cut and who built the gears. Nothing has happened yet; the ruler has been shown who is paying attention.

**Hard move (consequence).** The ruler did nothing. The `rivalry` front `front:count-mill` reaches `stage: feud`: the count dams the shared river upstream "for his own fields". The mill stops, the commons' standing drops a step, and the marshal Odrin Hale — whose personal `quest` is to win the land back by the sword — pushes for war at council. The move is committed with a `[Tnnnn]` and shown; the ruler chooses: petition the crown, march on the dam, or buy the count's goodwill with a share of the flour.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | A chronicle voice for seasons; close and personal for crises. |
| `scene_length` | `standard` | Decisions stay brisk; council and crisis scenes get room. |
| `content_rating` | `standard` | Ruling has real costs; standard shows them. `mature-18` shows war, famine and statecraft at full weight (see the content ceiling); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ treasury: 3, unrest: 2, prestige: 1 }` | Treasury for the coffers, unrest for the commons' mood, prestige for how the crown and rivals see the domain. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `systems-pastimes.md` — HOME-01..05 estate, land, staff, upgrades.
- `systems-trade-party.md` — REP-01..03, PARTY-01..05 advisors. `systems-quests-loot.md` — QUEST-01/02 projects. `systems-world.md` — CAL-01..03.
- `state-files/world-and-belief.md` — `FACTIONS.md`, `### Dependencies`, `RELATIONSHIPS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` `tag` / `stage`.
- `living-world.md` — C2c personality gating, C2d desperation, C3 time and age, C4 genre mentality.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`dark-lord.md`](./dark-lord.md), [`political-intrigue.md`](./political-intrigue.md), [`shopkeeper.md`](./shopkeeper.md), [`military.md`](./military.md), [`isekai.md`](./isekai.md).
