# Villainess Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: villainess` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The villainess lens covers **"Reborn as the Villainess"** campaigns: the hero wakes as the doomed antagonist of an otome story (a romance novel or dating game they know) and has months to dodge the bad end: exile, a broken engagement in front of the whole court, execution. It is a sibling of [`transmigration.md`](./transmigration.md) and inherits its canon ledger, but it is narrower and more social: the battlefield is the ballroom, the weapons are reputation, etiquette and alliances, and the plot runs on **flags** (the canon events that lead to doom). The lens leans on **`political` and `love` story fronts** (the engagement and the heroine's routes, with their `interested → courting → betrothed → married` ladder), **reputation per noble house** (REP-01), the **canon ledger** in `GM_SECRET.md ## Hidden facts`, and **Dependencies** (favours, debts and blackmail). No new mechanics.

**How it differs from transmigration.** Transmigration is any known story; villainess is specifically the **romance plot seen from the wrong side**. The hero's knowledge is of love routes, not wars; the enemy is not a monster but a fiancé's contempt, a heroine everyone adores, and a court that already decided who the villain is.

---

## Pacing

Villainess runs on **flag → dodge → backlash → new route**:

1. **Wake-up** — the hero realises who they are and when: "the engagement-breaking ball is at the end of the academy year". They take stock: servants, family, fiancé, the heroine, the love interests, and every flag they remember.
2. **Dodge** — a canon flag approaches (the heroine's dress ruined, the stairs, the poisoned tea). The hero changes their behaviour: apologise, stay away, befriend the heroine, break the engagement first.
3. **Backlash** — the court reacts to the change. Old enemies distrust the new kindness; the fiancé is confused, then suspicious; a love interest who should hate the hero becomes curious. Canon pushes back through other hands.
4. **New route** — the hero opens a path the game never had: an alliance with the heroine, a romance with the "wrong" person, a business, a duchy of their own, or exile on their own terms.

Seasons and set pieces structure the arc: the debut, the academy term, the hunt, the royal ball, the trial. Each set piece is a test of reputation. Between them, quiet scenes of letters, tea and servants' gossip.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The canon ledger | `GM_SECRET.md ## Hidden facts` (class: gm-secret) and `## Arc objective` | Record each canon flag as a dated secret entry ("Winter ball: the crown prince breaks the engagement; the villainess is exiled"). The arc objective is the bad end the hero must dodge. Never shown; the Director compares each turn to it, as in `transmigration.md`. |
| Remembered routes | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | The hero's game memory starts `known` but partial (they never played the hidden route). A flag that proves wrong is downgraded to `false`. |
| Flags as clocks | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | Each canon flag is a front. The hero's choices slow or mutate it; a stopped flag may re-seed through another character. |
| The engagement | `state-files/engine-ledgers.md` `## Story fronts` `tag: political`, `stage: betrothed`; house-level gate via `FACTIONS.md` | The arranged engagement is a `political` front at `stage: betrothed`, gated by house standing, not love. Breaking it steps it down toward `parted`; the house fallout is real. If real affection grows, the convergence re-tag turns it `love` with the stage preserved. |
| The heroine's routes | `## Story fronts` `tag: love` (`interested` → `courting` → `betrothed` → `married`) and `RELATIONSHIPS.md` `affection` | Each canon love route is an NPC↔NPC `love` front between the heroine and a love interest. It advances only when both the `affection` threshold and the clock agree (C2e). The hero may help, block or ignore it. |
| Court reputation | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each noble house, the royal family and the church are factions. A public insult is "outraged"; a gracious apology is "pleased". REP-02's daily cap means a ruined reputation takes many days to repair: scandal is fast, redemption slow. |
| Favours and blackmail | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `informational`, `emotional` types) | A rescued maid's loyalty is `obligation`; a secret the hero holds over a count is `informational`. Hidden ones live in `GM_SECRET.md ## Hidden facts` until revealed. |
| Rivals | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) | A jealous lady-in-waiting or the second villainess the story produces once the hero quits the role. |
| Seasons and balls | `systems-world.md` CAL-01..03 (`festival`, `holy`) | The social season is a calendar: debut, the hunt, the founding festival, the ball. CAL-03 announces what is coming within seven days, so the hero feels the flag approach. |
| Characters, not scripts | `RELATIONSHIPS.md` axes; `living-world.md` C2, C2a, C2c | The fiancé, the heroine and the love interests start with canon-shaped edges, then move only on real events. |
| Charm and etiquette | `systems-quests-loot.md` TAG-04 INVOKE (`persuade`, `read_people`, `deceive`, `perform`) and CLASS-03 `renown` titles | Court duels are words: a check with the right tag. A title like "The Duke's Iron Rose" is earned by a deed, with +1 among those who know it. |
| The bad end | `CAMPAIGN.md ## Death profile` `mortality_mode`; `anti_loop_rules` | Execution or exile is a telegraphed front, never an instant fate; earned choices can avoid it. |

---

## NPC Emphasis

- **The heroine is a person, not a trap.** She may be truly kind, secretly a fellow reincarnator, or ruthless behind the smile. Decide in `GM_SECRET.md`, reveal through play. Per C0, she makes her own moves.
- **The fiancé has reasons.** The cold prince was raised to be a weapon, or was humiliated by the old villainess in a way the hero does not remember doing. Make the hero earn understanding, not forgiveness by default.
- **The court remembers the old villainess.** Everyone was hurt by who the hero used to be. Kindness reads as a scheme at first; servants test the hero; a lady she bullied refuses to forgive. That distrust is the genre's friction.
- **Family is the first front.** A doting brother, a father who sees a daughter as a political asset, a mother who taught her cruelty. Household ties are the hero's first assets and first obligations.
- **Love interests notice the change (C2c).** An independent love interest is intrigued by the change and pushes; a reliant one clings to the canon heroine until the hero earns a place. Romance moves only on real events and `affection`.
- **Age line (always on).** Romance, courtship and any sensual content involve **adult characters only**. Academy settings place the romance cast at 18+ (a finishing college, a court debut at majority). Younger siblings, pages and underage students are never in a romantic or sexual context at any rating; record ages per `living-world.md` C3.

---

## Optional Presets

```
villainess_canon: novel     # or: game | drama
villainess_goal: survive    # or: redeem | reign | escape
```

- **`novel`** — narration-voiced canon, twists the hero did not read. **`game`** — visible routes, affection-meter thinking and "flag" language in the hero's head (never in NPC mouths). **`drama`** — a palace or period drama canon: harsher politics, poison and execution.
- **`survive`** — dodge the bad end at any cost. **`redeem`** — win back the people the old villainess hurt. **`reign`** — embrace the role and win as the villain (scheming, power, a throne). **`escape`** — leave the plot entirely: a shop, a farm, another country, with canon trying to pull her back.

**Ceiling by rating.** `all-ages`: public humiliation, exile threatened, a friend lost to the plot. `standard`: poisonings, a duel to first blood, a slap in the ballroom, a kiss on the balcony charged with years of tension. **`mature-18` goes to the limit:** public executions and what the crowd does after, torture in the royal dungeon to extract a confession, a family destroyed in a single scandal, poison (it may kill; never a usable recipe), a villainess who wins by monstrous means and lives with it, cruel aristocratic language, and adult seduction between adult characters at court (a dangerous affair with a married duke, the morning after with the engagement already broken; the scene fades per `integrity.md §7`). Sexual violence never appears on screen. The age line above never moves.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first flag dodged, "this isn't how the game went", the heroine who becomes a best friend, the love interest who was never a route, the villainess who is better at business than romance, the trial turned in her favour, servants loyal to death, a second villainess rising.

**Avoid:** an all-knowing hero, a heroine written as pure evil by default, canon that never resists, every love interest falling for the hero, romance with minors (never), and "flag" or "route" language spoken by NPCs.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero declines the tea party where, in canon, she ruins the heroine's dress. A letter arrives anyway: the heroine's dress was ruined, and the lady who did it wore the hero's colours. At the next lesson, the crown prince looks at her the way the game's cutscene did. Nothing has happened yet; the flag has found another hand.

**Hard move (consequence).** The hero did not investigate. At the founding festival the `political` front `front:crown-engagement` steps down from `stage: betrothed`: the prince announces the engagement is "under review" in front of the court. House standing with the royal family drops to "unfriendly", and `KNOWLEDGE.md` marks "the heroine planned this" `suspected`, because the hero now doubts her own memory. The move is committed with a `[Tnnnn]` and shown; the hero chooses whom to confront.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `literary` | Manhwa-style reaction beats and inner monologue, or a slow, mannered court voice. |
| `scene_length` | `standard` | Room for etiquette, subtext and a cutting line. |
| `content_rating` | `standard` | Court cruelty and poison are real; raise to `mature-18` for executions, torture and adult court affairs (sexual content fades per `integrity.md §7`; adults only). |
| `tracks` | `{ canon: 6, scandal: 0 }` | Canon drift as in transmigration; scandal rises with public missteps. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Arc objective`, `## Story fronts` (`political` / `love` ladders, convergence re-tag).
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md`, `### Dependencies`, `FACTIONS.md`.
- `systems-trade-party.md` — REP-01..03. `systems-world.md` — CAL-01..03. `systems-quests-loot.md` — TAG-04, CLASS-03.
- `living-world.md` — C0, C2/C2a/C2c/C2e, C3 time and age, C5 arc objective. `integrity.md` — §7.
- Related lenses: [`transmigration.md`](./transmigration.md) (parent pattern: the hero who knows the story), [`romance.md`](./romance.md), [`political-intrigue.md`](./political-intrigue.md), [`shojo.md`](./shojo.md), [`reincarnation.md`](./reincarnation.md).
