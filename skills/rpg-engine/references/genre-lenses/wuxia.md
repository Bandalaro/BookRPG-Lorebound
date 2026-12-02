# Wuxia Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: wuxia` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The wuxia lens covers wuxia, xianxia and murim campaigns: sects, masters, cultivation realms, martial techniques, and the web of face, honour and grudge that binds the jianghu (the martial world). It leans on **`respect` and `obligation` axes** (master-disciple, sworn brotherhood, debts of life), the **`FACTIONS.md` / reputation meter** (face), the **`## Skill tree` and `TAG-04` INVOKE** (techniques unlocked by rank, never by narration), and **`rivalry` fronts** (feud → vendetta). No new mechanics: techniques are ordinary skill-tree nodes and `advancement_costs`; realms are `realm:` on `CHARACTER.md`, crossed by a breakthrough (`power.md` POWER-04 / app code), never extra 0–5 ranks.

---

## Pacing

Wuxia runs on a **cultivate → test → grudge → breakthrough** cycle, with a long grudge-clock under it:

1. **Seclusion / training** — the hero studies under a master or alone. Time passes via `/timeskip`; the Director shows what training costs (years, injuries, a debt to the sect) rather than skipping it blind.
2. **Test of face** — a duel, a tournament, a public insult. Winning or losing matters less than *how*; a win by a dirty trick costs standing.
3. **Grudge turn** — a wrong done (a master slain, a manual stolen, an elder slighted) opens a `rivalry` front that ticks across many sessions. Revenge is patient; the Director lets it simmer.
4. **Breakthrough** — a realm advance, earned by a crisis, an enlightenment or a sacrifice — or by long closed-door seclusion alone (`power.md` POWER-04; the app runs it in code). Missions, insights and treasures make it faster and safer, never mandatory; seclusion pays in time and risk.

Rhythm: quiet scenes (tea, sword-polishing, sect gossip) alternate with sudden, brisk fights. Duels are short and decisive; the lead-up and the aftermath carry the weight. Mountains, rain, bamboo, inns, and the rule that a stranger at an inn is never just a stranger.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Master / disciple / sworn kin | `RELATIONSHIPS.md` `respect` and `obligation` axes (`state-files/world-and-belief.md`) | Master-disciple runs high `respect` + `obligation`. Betraying a master drops both sharply and is remembered. Sworn brotherhood is a mutual high `obligation` edge. |
| Debts of life and sect ties | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `material`, `emotional` types) | A rescued life is a `obligation` Dependency that gates what the saved NPC may refuse. Secret ones (a hidden sect allegiance) live in `GM_SECRET.md ## Hidden facts` until discovered. |
| Face as reputation | `systems-trade-party.md` REP-01 (standing per faction, −100..100) and `FACTIONS.md` | Each sect is a faction. Insulting a sect's elder is "outraged" (−20); a magnanimous win over a lesser rival is "pleased" (+5). REP-02 caps movement per day, so scandals take days to spread. |
| Realms and techniques | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-04 INVOKE | Realms are `realm:` on `CHARACTER.md` (ranks 0–5 restart inside each realm; a realm multiplies scale, never the rating — `resolution.md` §2); techniques are `ability` / `skill` nodes with `requires` chains; a named technique is bound to a tag and rank and unlocks one move when the rank is met. Buying is a committed turn — narration never flips a node to owned. |
| Grudge and vendetta | `GM_SECRET.md ## Story fronts` `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | A slain master seeds a `rivalry` front. The Director advances its clock via stage 7; at maturity the vendetta fires. |
| Breakthrough crisis | `living-world.md` C5b character arc (`lie` / `ghost` / `want` / `truth`) | A realm breakthrough is the moment the hero's `truth` is tested. Pair it with a real cost. |
| Dying without ending | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | Telegraph lethal duels. If `revival` is a campaign choice (reincarnation, rebirth pill), it is a world fact, not a free reset. |

---

## NPC Emphasis

- **Masters are demanding, not kind.** A master tests with silence, a chore, a koan. Respect is earned; approval is rationed. Per C2c, a master is independent: they do not rescue a hero who must learn the lesson.
- **Face drives behavior.** An elder will let a minor wrong stand rather than lose face by punishing it publicly, and will punish a small slight savagely if it was public. Voice this in what they refuse to say.
- **Rivals carry honour.** A great rival keeps a code: no attacking the wounded, no ambush at a funeral. Breaking the code (by the rival or the hero) is itself a plot event.
- **Sect politics are many-sided.** Elders have factions, juniors have patrons, and a sect's friendly face hides a ledger of favours. Use `FACTIONS.md` standings to decide who offers hospitality and who sends an assassin.
- **Non-martial NPCs matter.** Innkeepers, healers, caravan guards and beggar-clan eyes are the jianghu's gossip network; a tip often travels faster than a sword.

---

## Optional Presets

```
wuxia_register: classic   # or: xianxia | murim
```

- **`classic`** — grounded martial arts: qinggong leaps, internal energy, no gods. Cultivation is "internal skill".
- **`xianxia`** — immortal cultivation: realms named by the world (Qi Gathering, Foundation, Core and up), tribulation, lifespans stretched by realm. Store the hero's realm as `realm:` on `CHARACTER.md` (not as skill-tree nodes) and the ladder in `WORLD.md` as world facts.
- **`murim`** — regional martial alliance politics: orthodox / unorthodox / demonic factions, a tournament order, ranked heroes. Leans hardest on `FACTIONS.md` and the reputation meter. The demonic cult is truly monstrous, and the orthodox sects can be nearly as bloody.

The preset changes tone and the realm vocabulary only; the engine loop is unchanged.

---

## Tropes to Embrace and to Avoid

**Embrace:** the humble start, a master with a secret, a manual with a cost, tournament arcs, the righteous-vs-heterodox blur, a hard-won breakthrough, "face" as a currency, the extermination of a clan and the lone survivor's revenge, a qi deviation that wrecks the body.

**Avoid:** the hero out-levelling everyone off-screen, realms gained by narration, a master who solves each crisis, honour that is only decoration, and fight scenes with no stakes after the opening exchange.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero shames a visiting junior of the Azure Crane Sect at the market, winning handily. The Director shows the junior's elder watching from the tea-house and a pair of sect sandals lined up outside the inn that night. Nothing has happened yet; the hero has been told that face has been spent.

**Hard move (consequence).** The hero ignored it. At dawn the `rivalry` front `front:crane-grudge` matures to `stage: feud`: the elder challenges the hero's master to a public duel, and the master's standing in `FACTIONS.md` drops a tier. The hero's obligation to their master now outranks their own wish to run. The move is committed with a `[Tnnnn]` and shown; the hero chooses what to do.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `literary` | Brisk duels, still tea-house scenes, weather as mood. |
| `scene_length` | `standard` | Room for the exchange of courtesies before the blades. |
| `content_rating` | `standard` | Standard: blood on the snow, a master slain, duels to the death. `mature-18` is grim murim / dark xianxia: severed limbs and meridians crippled for good, a whole sect massacred down to the cooks, demonic arts fed on blood, torture to extract a manual, cultivators who treat mortals as livestock, dual-cultivation seduction between adults written to the door (fades per `integrity.md §7`). |
| `tracks` | `{ qi: 5, face: 5 }` | A visible energy pool and a standing meter, mirrored from the reputation rows. |

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** supernatural (scale x4: a district / a battlefield)
- **roles:** Martial might -> force · Footwork -> finesse · Comprehension -> mind · Meridians -> vigor
- **pools:** health = vital · qi = power · stamina = stamina
- **ladder:** Qi Condensation, Foundation, Core Formation, Nascent Soul, Soul Transformation, Void Refinement, Integration, Great Ascension, Immortal (`realm:` on `CHARACTER.md`; ranks 0–5 restart in each realm, each realm doubles scale)
- **tests:** sect entrance · inner-disciple trial · martial tournament
- **learning:** manuals · pills · inheritances
- **finds:** herbs · spirit stones · ruins

---

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes, `### Dependencies`, `KNOWLEDGE.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` `tag` and `stage`.
- `systems-trade-party.md` — REP-01..03 reputation. `systems-quests-loot.md` — TAG-04 INVOKE.
- `living-world.md` — C2c personality gating, C5b character arc.
- Related lenses: [`shonen.md`](./shonen.md) (training loops and rivals; wuxia adds sect politics, face and long grudges), [`fantasy.md`](./fantasy.md), [`action.md`](./action.md).
