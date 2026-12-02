# Idol Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: idol` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The idol lens covers campaigns inside the **idol and entertainment industry**: trainee dormitories, monthly evaluations, survival-audition shows, debut stages, fan cafés, rival agencies, variety shows, contract fine print and the scandal that ends a career overnight. It is a story about **work, ambition and being watched**: the stage is three minutes, the practice room is three years, and the public decides what you are worth. The lens leans on **fame as standing** (REP-01 per fandom, agency and broadcaster), **`rivalry` story fronts** (the trainee ranked one place above you), **`vice` / `addiction` fronts** (diet pills, sleeping pills, drink, gambling debts), the **KNOWLEDGE split** (rumour versus confirmed scandal), and **Dependencies** (contract debt, a sponsor's favour). No new mechanics: a performance is a check, a ranking is a front, a scandal is a committed event.

---

## Age Line (always on, read first)

Trainees and rookie idols are often **under 18**. At **every `content_rating`**: no romance, flirtation, sensual description, allure or sexualised framing involving anyone under 18 — not from fans, not from staff, not from co-stars, not in narration. A minor trainee's story is about practice, friendship, family, exhaustion and dreams. Record ages per `living-world.md` C3 and track birthdays: a character who turns 18 mid-campaign changes nothing retroactively. Industry exploitation of minors may exist **only as offscreen backstory or consequence with weight**, never depicted, never eroticised. Romance and adult darkness belong to the **adult cast** (idols 18+, managers, producers, actors, executives).

---

## Pacing

Idol runs on **train → evaluate → stage → aftermath**, a seasonal grind toward debut, then a career:

1. **Train** — the practice room, the vocal coach, the diet, the dorm at 3 a.m. Montage beats with one human moment each (a friend crying in the stairwell, a parent's call).
2. **Evaluate** — the monthly test, the audition round, the vote. Rankings are public and brutal; someone is cut every time.
3. **Stage** — the performance itself, written as a set piece: nerves, the first note, the mistake or the miracle, the crowd's roar or silence.
4. **Aftermath** — clips go viral or get buried, fans split, a rival's agency leaks something, the company renegotiates. After debut, the loop widens: comebacks, tours, variety shows, awards, the long fight to stay relevant.

**Key discipline:** fame is always moving. Every stage changes the numbers, every rumour costs something, and nothing stays won. Show the gap between the shining stage and the room behind it in the same scene when you can.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Fame and fandoms | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | The agency, the fandom, rival fandoms, a broadcaster, the press and a sponsor brand are factions. A great stage is "honored"; a scandal is "outraged" or "betrayed". REP-02's daily cap makes a comeback slow: a scandal breaks in a day, forgiveness takes a season. REP-03 gates castings and endorsements at a standing tier. |
| Rankings and rivals | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) | The trainee one rank above, the group that debuted the same week. Fronts tick between evaluations; at `vendetta`, someone leaks, sabotages or lies. |
| Performance | `systems-quests-loot.md` TAG-04 INVOKE (`perform`, `persuade`, `read_people`, `endure`) and `resolution.md` | A stage is a real check, not narration: `perform` for the song and dance, `endure` for the third show of the day, `read_people` for the interviewer's trap question. |
| Earned names | `systems-quests-loot.md` CLASS-03 `renown` titles | "Rookie of the Year", "the Fancam Queen": a title earned by a committed deed gives +1 among those who know it. |
| Rumour vs. scandal | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | A dating rumour or a bullying accusation starts `rumor`. Proof moves it to `confirmed`; a debunk moves it to `false`. The public may believe a `rumor` anyway. |
| What really happened | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Who leaked the photos, who rigged the vote, what the CEO did: fixed before play, revealed only through play (`living-world.md` C5 knowledge firewall). |
| Contracts and debt | `### Dependencies` in `state-files/world-and-belief.md` (`material`, `obligation`, `informational`, `protection` types) | Trainee debt to the agency is `material:high`; a producer's favour is `obligation`; a sasaeng's photo of the hero is `informational`. Hidden clauses live in `GM_SECRET.md ## Hidden facts`. |
| Vice and burnout | `living-world.md` C2d §6 addiction arc; `GM_SECRET.md ## Story fronts` `tag: addiction` / `tag: vice`; `need:` block | An adult idol's sleeping pills, drink or gambling is a front with escalation, withdrawal, relapse and recovery; the supplier is a `vice` Dependency. Depiction follows C2d §8. |
| Bandmates and staff | `RELATIONSHIPS.md` `trust`, `affection`, `rivalry`, `obligation` axes; `living-world.md` C2, C2c | A group is a family that competes: `trust` and `rivalry` can both be high on the same edge. A manager who protects the hero has high `obligation`. |
| Group members on the road | `systems-trade-party.md` PARTY-01..05 | Up to three bandmates as companions with loyalty bands and a personal quest (a solo debut, a sick parent, leaving the industry). |
| Comebacks and shows | `systems-world.md` CAL-01..03 (`festival`, `other`) | Award shows, music-show weeks, concerts and fan meetings are calendar events; CAL-03 announces them within seven days. |
| Industry mindset | `living-world.md` C4 genre mentality | Seniority is strict, image is the product, apologies are public rituals, and dating bans are real. Characters live by those rules even when they hate them. |

---

## NPC Emphasis

- **Trainees are kids with dreams.** Under-18 trainees are written as young people: funny, scared, stubborn, homesick. Their danger is exhaustion, cruelty from instructors, a cut list, a family's debt. Never sexualise, never romance (Age Line).
- **Rivals are mirrors.** The trainee who beats the hero worked just as hard and wants it just as badly. Per C2c, an independent rival grinds alone; a reliant one leans on a powerful mentor or a scheming parent.
- **Fans are a crowd and a person.** Show the fandom as weather (a trending tag, a boycott) and as one face (a girl who flew across the world, a stalker outside the dorm). Both can change a career.
- **The company has interests, not feelings.** Executives, producers and managers want profit and control. Some protect their idols; some sell them. Give each a stated goal and a real one.
- **The press and the internet act on their own (C0).** A leak, a deep-dive thread, a misquoted interview: the world makes moves even when the hero is asleep.
- **Adults carry the adult story.** Romance, desire, contracts with predatory clauses and addiction arcs involve adult characters only.

---

## Optional Presets

```
idol_stage: trainee         # or: survival-show | rookie | veteran | producer
idol_scale: group           # or: solo | actor-idol
idol_tone: bright           # or: bittersweet | industry-dark
```

- **`trainee`** — the long road to debut inside one agency. **`survival-show`** — a televised competition with weekly votes and edits that lie. **`rookie`** — just debuted, everything to prove. **`veteran`** — the late-career idol facing age, contract expiry and a younger generation. **`producer`** — the hero runs a small agency and makes stars (and choices about them).
- **`group`** — a team that must stay together. **`solo`** — one name on the poster, alone at the top. **`actor-idol`** — stage plus dramas, film sets and casting politics.
- **`bright`** — hope, sweat and friendship win most of the time. **`bittersweet`** — dreams cost something real. **`industry-dark`** — the adult-cast preset described below.

**Ceiling by rating.** `all-ages`: harsh evaluations, a friend cut from the show, a public mistake, a jealous rival. `standard`: injury on stage with blood, an eating disorder shown with weight, a mean-spirited edit, cyberbullying, a stalker outside the dorm, adult idols in a secret relationship with a charged kiss in a parking garage. **`mature-18` (`industry-dark`) goes to the limit, adult cast only:** slave contracts and debt that never ends, a predatory executive whose "dinners" are a known price (exploitation shown through its cost and aftermath, never depicted as sexual content), stalkers who break into apartments, addiction to pills and drink spiralling to an overdose on screen, a suicide in the industry as plot with full weight (never a method), blackmail with leaked photos, an idol who destroys a rival with a fabricated scandal and lives with it, crude backstage language, and adult desire between adult idols and staff (the hotel corridor after an award show, the door, the morning with the manager's missed calls; the scene fades per `integrity.md §7`). Sexual violence never appears on screen. The Age Line never moves.

---

## Tropes to Embrace and to Avoid

**Embrace:** the evaluation that comes down to one note, the ranking reveal, the bandmate who gives up their spot, the viral fancam, the edit that turns the hero into a villain, the comeback stage after a scandal, the manager who quits to protect them, the fan letter that saves a career.

**Avoid:** any romance or allure involving under-18 characters (never), fame earned by narration instead of checks, fans as one faceless mob only, exploitation depicted rather than shown in its weight, real agencies, groups or idols by name, and an industry with no cost.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** After the second evaluation, the hero's rank holds at seven. In the dorm group chat, someone posts a blurred photo of the hero outside a convenience store at 2 a.m. with a man in a cap. It is her older brother. Nobody replies, and the message is deleted within a minute.

**Hard move (consequence).** The hero said nothing. The next morning a fan forum thread has the same photo unblurred. `KNOWLEDGE.md` marks "the hero is dating a staff member" `rumor` for the public, standing with the fandom drops to "unfriendly", and the `rivalry` front `front:rank-six` reaches `stage: feud`, because the photo came from the trainee ranked sixth. The agency summons the hero to write an apology for something she did not do. The move is committed with a `[Tnnnn]` and shown; the hero chooses: apologise, prove it, or expose the leaker.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Stage beats want camera angles and lettered crowd SFX; backstage wants close, quiet framing. |
| `scene_length` | `standard` | Montage for training, `cinematic` auto-escalation for stages. |
| `content_rating` | `standard` | Real pressure, injury and cruelty. Raise to `mature-18` only with an adult cast for `industry-dark` (fades per `integrity.md §7`; Age Line at every rating). |
| `tracks` | `{ stamina: 5, buzz: 2 }` | Stamina drains with the schedule; buzz rises and falls with every stage and rumour. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md` axes, `### Dependencies`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts` (`rivalry`, `addiction` / `vice` tags).
- `systems-trade-party.md` — REP-01..03, PARTY-01..05. `systems-world.md` — CAL-01..03. `systems-quests-loot.md` — TAG-04, CLASS-03. `resolution.md` — checks.
- `living-world.md` — C0, C2/C2c, C2d §6 and §8, C3 time and age, C4 genre mentality, C5. `integrity.md` — §7.
- Related lenses: [`sports.md`](./sports.md) (training and competition structure), [`shojo.md`](./shojo.md), [`josei.md`](./josei.md) (adult working lives), [`slice-of-life.md`](./slice-of-life.md).
