# Magic / Hero Academy Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: academy` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The academy lens covers campaigns set inside a school for the gifted: magic academies, hero colleges, knight and officer academies, cultivation sect schools, adventurers' colleges. The school is **a whole world**: a ranking board everyone reads, exams that decide futures, houses and clubs with politics, teachers with pasts, noble heirs and scholarship kids, and a secret under the oldest building. The lens leans on **the school calendar** (`ALMANAC.md`, CAL-01..03), **rankings** (QUEST-05 and the `ARENA.md` ladder), **exams as quests with deadlines** (QUEST-01..02), **`FACTIONS.md`** (houses, clubs, noble families), **`rivalry` fronts**, and **titles** (CLASS-03). No new mechanics: a term is calendar time, a class rank is quest rank, a duel is an arena bout.

---

## Age and Content (always on with this lens)

Academy casts are often teenagers. **Any romantic or sensual content involving a character under 18 is forbidden at every `content_rating`** — no exceptions, no "looks older", no framing. Teen characters can have friendships, rivalries, loyalty and grief at full strength; romance among them stays off the page entirely.

If a campaign wants adult romance or adult content, the **`adult-college` preset** sets the whole cast as adults (university, officer academy, adults' adventurers' college; first-years are 18 or older) and this is written into `WORLD.md` at genesis. The `mature-18` rating is only offered with that preset.

---

## Pacing

Academy runs on the **school year**: **term opens → rivalry rises → exam → results and fallout**, with a festival or tournament at the midpoint.

1. **Term opens** — new roommates, the ranking board posted, a teacher who singles the hero out, a club recruiting fair. Seed one friend, one rival, one mystery.
2. **Rivalry rises** — class duels, practical lessons gone wrong, a house feud, a noble heir's contempt. Daily life carries the drama: the dining hall, the library after curfew, the practice field at dawn.
3. **Exam** — a set-piece with stakes: a practical in a sealed forest, a written exam with a cheating scandal, a team trial where the ranking decides partners. Failing is real: probation, a lost scholarship, expulsion.
4. **Results and fallout** — the board updates in public. Rank rises cost friendships; rank falls cost standing. Then the next term.

**Midpoint event** — the school festival, the inter-academy tournament, a field trip into somewhere dangerous. **Year-end** — the school's secret surfaces a little more. A campaign is one to four school years; graduation is a natural finale.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The school calendar | `systems-world.md` CAL-01..03 (`ALMANAC.md`, `kind` festival \| other, `shifts`) | Term dates, exam weeks, festivals and curfews are calendar rows; `shifts` moves teachers and students on those days. CAL-03 keeps the next exam in view every turn. |
| Class ranking | `systems-quests-loot.md` QUEST-05 and LITE-05 board names | Rank 1–5 is the hero's tier on the ranking board (name the tiers in `WORLD.md`: Bronze to Platinum, or E to S class). Postings above rank + 1 — advanced electives, upper-year missions — are visible, not takeable. |
| Exams and assignments | `systems-quests-loot.md` QUEST-01..02 (`deadline`, `failed`, `expired`) | An exam is a `QUESTS.md` row with a hard `deadline`; past it while open = `expired`, and the Director says so. Practical exams can be a sealed dungeon (`systems-world.md` DUN-01..05). |
| Duels and tournaments | `systems-pastimes.md` ARENA-01..02 | Sanctioned duels and the inter-academy tournament use the arena ladder: first to 3 with a lead. Injuries only from rolled exchanges. |
| Houses, clubs, families | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each house, club, faculty and noble family is a faction. REP-03 gates the club room, the restricted library, the duelling hall. REP-02 caps daily swing: a scandal spreads over days. |
| Rivals | `RELATIONSHIPS.md` `rivalry` and `respect` axes; `GM_SECRET.md ## Story fronts` `tag: rivalry` | The rival edge runs high `rivalry` with rising `respect`. The front climbs `competition` → `feud` → `vendetta` — or steps down to `reconciled` when the rival becomes a friend. |
| Study group | `systems-trade-party.md` PARTY-01..05 | Up to 3 classmates as a team; each has a personal `quest` (pass the exam their family demands, find a missing sibling). |
| Earned reputation | `systems-quests-loot.md` CLASS-01..03 | The hero's discipline is a class; practice ranks rise with training (`/train`). Titles are deeds: "the first-year who beat a third-year". |
| Spells and techniques | `CHARACTER.md ## Skill tree`, `systems-quests-loot.md` TAG-04 | Coursework opens nodes (`requires`: exam passed); buying one is a committed turn. A forbidden spell is a node whose `requires` is something the school bans. |
| The school's secret | `GM_SECRET.md ## Arc objective`, `## Hidden facts`; `systems-world.md` CODEX-01..03 | The sealed wing, the founder's crime, the experiment. Codex sections unlock only on learned key phrases. |

---

## NPC Emphasis

- **Teachers are people with careers (C2c).** The kind teacher has a grudge against the headmaster; the cruel one is the only honest grader. A teacher never solves the hero's problem in a way that costs them their post.
- **Students are a society.** Cliques, house loyalty, gossip networks, who sits where at lunch. Voice them through what they want from the ranking.
- **The rival is a mirror.** Give the rival a reason to be right about the hero. Their contempt should sting because it is half true.
- **Nobles and scholarship kids** live in different schools inside the same walls (C4: the noble judges by lineage, the commoner by merit).
- **Staff see everything.** Groundskeepers, librarians, cooks — they know the secret passages and the old scandals.

---

## Optional Presets

```
academy_type: magic          # or: hero | knight | cultivation | adult-college
academy_status: commoner     # or: noble | transfer | failing
```

- **`magic`** — spell schools, familiars, a library that bites. **`hero`** — superpower college with licences, villain attacks on campus (pairs with [`superhero.md`](./superhero.md)). **`knight`** — swords, mounts, chivalry and class. **`cultivation`** — an outer-sect school with disciple ranks (pairs with [`wuxia.md`](./wuxia.md)).
- **`adult-college`** — the whole cast is 18 or older (university, officer academy, adults' adventurers' college), recorded in `WORLD.md`. The only preset under which romance and `mature-18` are offered.
- **`commoner` / `noble` / `transfer` / `failing`** — where the hero starts on the social ladder.

**Content ceiling.** `all-ages` (any preset): exams with real stakes, dangerous practicals, rivals who frighten, a classmate lost. `standard`: blood in duels, cruel hazing, a death on campus, grief; romance with charged tension and a kiss **only between adult characters**. `mature-18` (**`adult-college` only**): the academy as a meat-grinder — officer cadets culled in live-fire exams, forbidden-magic experiments on students shown in their aftermath, a house that ruins rivals for good, a war that drafts the class. Desire, seduction and the morning after between adult students run up to the fade (`integrity.md §7`). The hard lines never move, and no character under 18 is ever in a romantic or sensual frame.

---

## Tropes to Embrace and to Avoid

**Embrace:** the ranking board, the exam that goes wrong, the rival who becomes a friend, the club no one joins, the sealed wing, the festival night, the teacher with a secret, the cheating scandal that is not what it seems.

**Avoid:** school as a backdrop for unrelated fights, exams the hero cannot fail, teachers as tutorials, rivals with no inner life, and any romance or sensual framing of under-18 characters.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The midterm practical is posted for Thursday. The hero spent the week chasing the sealed-wing rumour. In the dining hall, their study partner Mirela slides over her notes without a word, then mentions the examiner is Professor Haldane, who failed half of last year's class. Nothing has happened yet; the hero has been shown the deadline.

**Hard move (consequence).** The hero skipped the review. Thursday's practical row in `QUESTS.md` goes `failed`; the board drops the hero a tier, and the house's standing with them moves by "annoyed". The rival, Corvin, is promoted into the hero's old seat, and `front:corvin-rank` advances to `stage: feud`. Probation means no access to the restricted library — where the sealed-wing key is kept. The move is committed with a `[Tnnnn]` and shown; the hero chooses: beg a re-sit, challenge Corvin to a sanctioned duel for the seat, or break into the library tonight.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Ranking reveals, duels and dining-hall drama. |
| `scene_length` | `standard` | Daily life and set-piece exams both need room. |
| `content_rating` | `standard` | Real stakes, blood in duels; `mature-18` only with `adult-college`. |
| `tracks` | `{ rank: 1, grades: 5 }` | Board tier mirrored from QUEST-05, and an academic standing meter. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** supernatural (scale x4: a district / a battlefield)
- **roles:** Aptitude -> mind
- **pools:** health = vital · mana = power · stamina = stamina
- **ladder:** none (class years and board rank, not realms)
- **tests:** entrance exam · term exams · ranking duel
- **learning:** lectures · grimoires · mentors
- **finds:** reagents · notes · old spells

---

## Cross-References

- `systems-world.md` — CAL-01..03, DUN-01..05, CODEX-01..03. `systems-quests-loot.md` — QUEST-01..06, CLASS-01..03, TAG-04.
- `systems-pastimes.md` — ARENA-01..05. `systems-trade-party.md` — REP-01..03, PARTY-01..05.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Arc objective`, `## Hidden facts`.
- `state-files/world-and-belief.md` — `WORLD.md`, `RELATIONSHIPS.md` axes, `FACTIONS.md`. `integrity.md` §7 content rating.
- `living-world.md` — C2c personality gating, C4 genre mentality, C5 arc objective.
- Related lenses: [`shonen.md`](./shonen.md) (training and rivals), [`slice-of-life.md`](./slice-of-life.md) (daily school life), [`wuxia.md`](./wuxia.md), [`superhero.md`](./superhero.md), [`gate-hunter.md`](./gate-hunter.md).
