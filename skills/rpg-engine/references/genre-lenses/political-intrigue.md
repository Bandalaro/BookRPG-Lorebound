# Political Intrigue Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: political-intrigue` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The political-intrigue lens tunes Director emphasis for courts, councils, guilds and senates: factions with competing interests, favours as currency, succession crises, and the long game of alliances. It leans on `FACTIONS.md` allegiance and standing, the `obligation` and `trust` axes, `political`-tagged story fronts, and the KNOWLEDGE split. No new dice, no new state, no core-loop change.

---

## Pacing

Intrigue runs on a **position → move → counter-move → realignment** cycle, slow and cumulative.

1. **Position** — establish who holds what: seats, titles, debts, grudges, who owes whom. The hero learns the board before they can play it.
2. **Move** — a proposal, a rumour, an appointment, a marriage offer, a vote called early. Most moves are social; when one is violent, it is sudden, public and meant as a message.
3. **Counter-move** — rival factions respond on their own clocks, not the hero's. The response is often indirect: a favour called in elsewhere, a leak, a delayed signature.
4. **Realignment** — the balance shifts. Someone gains standing, someone loses it, an old alliance quietly ends. The hero lives with the new map.

**Key discipline:** time is a weapon. Many beats should be *waiting*: for a reply, a session, a death, an heir to come of age. Story fronts advance between scenes (`living-world.md`), so a slow week can still change the world.

---

## Engine Hooks

| Hook | Tuning |
|---|---|
| **`FACTIONS.md` allegiance / standing** | Houses, guilds and councils are `FACTIONS.md` entries. The hero's standing with each is their political capital. Moves that please one faction cost standing with another; make the trade visible and committed by `[Tnnnn]`. |
| **`obligation` axis as favour-ledger** | `RELATIONSHIPS.md` `obligation` records who owes whom. A favour granted raises the other's `obligation` toward the hero; calling it in spends it. Track the ledger carefully: debts are the true currency of the court. |
| **`trust` axis** | Separate from obligation. An NPC can owe the hero and still not trust them. Alliances of convenience hold on `obligation`; real ones need `trust`. |
| **`political`-tagged fronts** | `state-files/engine-ledgers.md` Story fronts supports `tag: political` with a `stage` ladder `interested` → `courting` → `betrothed` → `married`, gated by `obligation` plus `FACTIONS` allegiance and a matured clock. Use it for marriage alliances and treaty courtships. Other fronts here (a succession, a coup) use `tag: —` and plain clocks. |
| **Succession front** | A front in `GM_SECRET.md` such as `front:succession` (`clock: 0/8`, `tag: —`) advances on deaths, illness, scandals and public endorsements. At max the throne, seat or office changes hands, and the hero faces the new regime. |
| **KNOWLEDGE split** | Secrets (a bastard heir, a forged ledger) live as per-owner `KNOWLEDGE.md` rows with `status` `suspected`, `rumor` or `confirmed`. A secret is leverage only to the one who holds it; honour who actually knows. |

---

## NPC Emphasis

Per C2, C2c and C4, courtiers act from interests, not from the hero's convenience.

- **Every faction leader has a stated goal and a real one.** Give them both. The gap between them is where the hero finds leverage.
- **Allies are conditional.** A patron's support lasts while `obligation` and shared interest do. Per C2c a proud NPC resists asking for help; a duty-bound one leans on a patron too readily. Use it.
- **Rivals are not villains.** A rival councillor often wants something reasonable by methods the hero cannot accept. Let them win honest arguments.
- **Go-betweens matter.** Envoys, stewards and secretaries carry messages and read them. A minor NPC who sees everything is the best source and the best leak.
- **Betrayal is arithmetic.** An NPC defects when the ledger tips (loss of standing, high `need`, a better offer), not on a whim. Foreshadow it in dropped `trust` and small hedges.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field, before `LOCKED: true`):

```
intrigue_arena: court   # or: council | guild-city
```

- **`court`** — one throne, many hands. Favour, rank and proximity to the ruler dominate; succession is the long clock.
- **`council`** — votes and quorum. Factions count heads; the hero's skill is assembling a majority.
- **`guild-city`** — trade houses and charters. Leverage is economic (credit, monopoly, blockade); violence is lawsuits, quiet arson, and a debtor found in the canal.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, KNOWLEDGE split, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — Story fronts, `tag: political` and its `stage` ladder.
- `living-world.md` — C2 NPC autonomy, C2c personality gating, C4 genre mentality.
- `integrity.md` — secrets and information spills; §7 for violence and sexual content.
- `resolution.md` — rolls for persuasion and pressure.
- Related lenses: [espionage.md](espionage.md), [mafia.md](mafia.md), [fantasy.md](fantasy.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (the board shifts):**
> The chancellor greets you warmly and uses your title for the first time. Across the hall, Lord Aldren's seat at the high table is a hand's width farther from the dais than it was last month.

**Hard move (the counter-move lands):**
> The regency motion carries by one vote. You counted that vote yours. The man who changed it does not meet your eye; his daughter's betrothal was announced this morning, to the house you have spent a year opposing.

The soft move shows the shift without explaining it; the hard move cashes the hidden arithmetic the player could have read.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` | Subtext, rank and silence carry most of the drama. |
| `scene_length` | `standard` or `epic` | Councils and banquets need room for several voices at once. |
| `content_rating` | `standard` | Standard: an assassination at the banquet, a beheading reported, desire used as leverage. `mature-18` is the throne at its bloodiest: poisonings that take an hour on the floor of the hall, public executions and the crowd that cheers, a rival's family put to the sword, torture in the cells beneath the council, seduction and blackmail as statecraft (scenes fade per `integrity.md §7`), and villains who win the vote and keep it. Poisons stay fictional, never a recipe. |
| `tracks` | `{ standing: 6 }` | A visible standing track mirrors faction capital. |
