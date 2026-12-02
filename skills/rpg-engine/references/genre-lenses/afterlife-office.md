# Afterlife Office Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: afterlife-office` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The afterlife-office lens covers campaigns set **on the far side of death, run like a civil service**: reapers with quotas, a soul-intake desk that never closes, tribunals that weigh a life, ferry permits, misfiled souls, and departments that hate each other. The hero is usually staff (a new reaper, a clerk, a defence advocate for the dead) or a soul who refuses to be processed. The comedy and the horror come from the same place: eternity has paperwork, and the paperwork decides where you spend it. The lens leans on **`CODEX.md`-style case files and quest boards** (QUEST-01..06, CODEX-01..03), **reputation per department** (REP-01), the **KNOWLEDGE split** (what a dead soul actually did versus what the file says), and **`rivalry` / `political` story fronts** (inter-office feuds, a promotion race). No new mechanics: a judgement is a scene, a quota is a track, a soul is an NPC with a past.

It is a sibling of [`mythic.md`](./mythic.md). If the campaign's afterlife belongs to a real tradition (a Greek underworld, a Norse hall, Yama's court), the **mythic Respect Rules apply in full** and the relevant pack is read at genesis (see Optional Presets).

---

## Respect Rules (inherited, always on)

This lens follows the [`mythic.md`](./mythic.md) **Respect Rules** without exception: gods and judges of the dead have reasons, the story may mock an office or a bureaucrat but never a faith or its believers, no sexualised deities at any rating, and living traditions (for example Yama and Chitragupta, the Ten Kings of Diyu, Shinto and Buddhist afterlives) get extra care: their supreme judges are vast and impartial, not petty villains. Satire aims at **the invented bureaucracy** (forms, middle managers, quotas), never at real rites of mourning or real beliefs about the dead. Frame it once at genesis: "Inspired by many afterlife myths; this office is fiction."

---

## Pacing

The afterlife office runs on **intake → case → ruling → fallout**, an episodic loop under a slow arc:

1. **Intake** — a soul arrives (or fails to): a reaping goes wrong, a file is missing, a soul is listed as dead who is still breathing. Each case is one episode with its own person at the centre.
2. **Case** — the hero investigates a life: visits the living world as a ghost or a reaper, interviews the dead, reads the ledger against the truth. The file is always incomplete and sometimes forged.
3. **Ruling** — a tribunal, a weighing, a stamp. The hero argues, bargains, bends a rule, or follows it and watches what it costs. The verdict is the episode's climax and it is rarely clean.
4. **Fallout** — the ruling moves the office: a department is pleased or furious, a quota tightens, a soul the hero spared turns up again. Episodes feed the long arc: a conspiracy to steal souls, a corrupt judge, a war between heaven's and hell's administrations, or the hero's own forgotten death.

**Key discipline:** every soul is a full person, not a form. Give each case one concrete, human detail (a burnt letter, an unpaid debt, a dog waiting at a door) and let that detail decide the episode. Alternate grim cases with absurd ones; the office's tedium is the frame that makes the grief land.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Case files | `systems-quests-loot.md` QUEST-01..06 and `systems-world.md` CODEX-01..03 | Each soul is a quest posted to the department board; the life record is a codex entry that stays gm-secret until a hero `KNOWLEDGE.md` row matches its key. The hero learns the truth of a life by playing it, not by reading the file. |
| What the soul did vs. what the file says | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | The official record starts `known`; the hero's findings move facts to `confirmed` or `false`. A forged ledger is a `false` entry the hero can prove. |
| The real story of a death | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Murders disguised as accidents, a soul swap, a clerk taking bribes: decided at intake, revealed only through play (`living-world.md` C5 knowledge firewall). |
| Departments | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Intake, Reaping, Judgement, Records, Appeals, the Ferry Authority, and the rival afterlife next door are factions. A ruling that pleases Judgement may anger Records. REP-02's daily cap means a reprimand lands in a day and a reputation takes weeks to rebuild. REP-03 gates permits and promotions at a standing tier. |
| Office politics | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) and `tag: political` | A rival reaper races the hero for a promotion; two directors feud over jurisdiction. Fronts tick between cases whether the hero acts or not. |
| Debts across death | `### Dependencies` in `state-files/world-and-belief.md` (`obligation`, `informational`, `emotional` types) | A soul the hero spared owes them; a clerk who fixed a file holds it over them. Hidden ones live in `GM_SECRET.md ## Hidden facts`. |
| Colleagues and the dead | `RELATIONSHIPS.md` `trust`, `respect`, `obligation`, `fear` axes; `living-world.md` C2, C2c | A partner reaper's `trust` is the long relationship of the campaign. The dead may `fear` the hero's scythe; a judge's `respect` is hard won. |
| Quota and conscience | `CAMPAIGN.md` `tracks` (live values in `STATE.md`) | A visible quota track (souls owed this cycle) and a strain track (mercies granted against the rules). No new mechanic: the GM names consequences when either runs out. |
| The hero's own death | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | For staff who are already dead, "death" is erasure, reassignment or a fall to a worse circle; set `mortality_mode` to match. A return to life is `revival` with a price and a form. |
| Afterlife mindset | `living-world.md` C4 genre mentality | The dead keep the beliefs they died with: a medieval soul expects a ferryman, a modern one expects nothing. The office adapts its forms; the dead react in character. |

---

## NPC Emphasis

- **Every soul has a life, a lie and a want (C5b).** The dead argue for themselves. A murderer may be sincerely sorry; a saint may have done one unforgivable thing. Let the hero meet the person, then read the file.
- **Bureaucrats are people under pressure.** The clerk who stamps "denied" has a quota of her own, a superior who threatens her, and one soul she still thinks about. Per C2c, some cling to the rulebook (reliant), some break it quietly (independent).
- **Judges are impartial, not cruel.** Tribunal judges, especially those drawn from living traditions, weigh rather than punish. Corruption lives in the middle layers: a deputy, a records chief, a ferry broker.
- **The living still matter.** Families, killers and witnesses remain on the other side of the veil and keep acting (C0). A reaper's case is often decided by someone who has not died yet.
- **Partners are the heart.** A cynical senior reaper, a cheerful demon accountant, a ghost who will not move on. Give the hero one partner whose own unfinished death becomes a front.
- **Ages and the dead.** Child souls may appear as cases with full weight and grief; they are never in any romantic or sensual context at any rating. Romance between staff or between dead adults follows the `standard` / `mature-18` ceiling below; record ages per `living-world.md` C3 (age at death for souls).

---

## Optional Presets

```
afterlife_tradition: invented   # or: a pantheon pack in ./pantheons/ — greek | norse | indian-epic (several may be listed)
afterlife_role: reaper          # or: clerk | advocate | soul
afterlife_tone: wry             # or: melancholy | infernal
```

- **`afterlife_tradition`** — `invented` builds a fictional underworld office from scratch. A pack name reads [`pantheons/greek.md`](./pantheons/greek.md), [`pantheons/norse.md`](./pantheons/norse.md) or [`pantheons/indian-epic.md`](./pantheons/indian-epic.md) at genesis for realms, judges, creatures and taboos; the office is then grafted onto that cosmology with its Respect Rules.
- **`reaper`** — field work: collecting souls, chasing runners, the living world seen from the edge. **`clerk`** — the desk, the files, the conspiracy found in a ledger. **`advocate`** — the hero defends the dead at their weighing; every case is a trial. **`soul`** — the hero is dead and unprocessed, appealing their own verdict or escaping.
- **`wry`** — workplace comedy with grief underneath. **`melancholy`** — slow, kind, every case a short story about a life. **`infernal`** — the lower office: punishment is the department's product and the hero works inside it.

**Ceiling by rating.** `all-ages`: death as loss and peace, ghosts who are sad not gruesome, a villain who steals souls. `standard`: the manner of a death shown with blood and injury, a reaping gone wrong, a soul shredded by a rogue reaper, grief in full, a charged romance between colleagues with a kiss at the ferry gate. **`mature-18` goes to the limit:** deaths replayed in anatomical detail at the weighing (the drowning, the knife, the fire), the punishment circles shown as they work on a soul, a soul unmade screaming, suicide and murder as cases with full weight (never a method), torturers who are bored civil servants, an office that sells souls and a hero who signs the transfer, crude gallows humour, and adult desire between adult staff or adult souls (the after-hours drink, the door closing, the morning shift; the scene fades per `integrity.md §7`). The Respect Rules hold at every rating; no sexualised deities.

---

## Tropes to Embrace and to Avoid

**Embrace:** the misfiled soul, the reaper who misses one on purpose, the forged ledger, a ghost's last request, the departments at war over a single file, the final weighing of the hero's own life, mercy that costs the hero a promotion, a living detective who can see the hero.

**Avoid:** souls as paperwork props, a real faith played as the punchline, judges of living traditions as villains, endless office gags with no grief beneath, death that never costs anything, and anything the Respect Rules forbid.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero's reaping is clean, but the soul's file lists a heart attack and the man's collar is wet. In the queue at Intake, he keeps asking whether his daughter got home. A Records clerk takes the file back a little too fast and stamps it "closed" before the hero can read the cause of death twice.

**Hard move (consequence).** The hero let it go. Two cases later, the daughter arrives at Intake with the same wet collar. The `rivalry` front `front:records-cover-up` reaches `stage: feud`: the Records chief files a misconduct report, standing with Records drops to "hostile", and `KNOWLEDGE.md` marks "Records is hiding drownings" `suspected`. The move is committed with a `[Tnnnn]` and shown; the hero chooses: take it to Appeals, steal the ledger, or go back across the veil and find the killer.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `manga` | A dry, kind voice for the dead, or reaction-beat workplace comedy. |
| `scene_length` | `standard` | One case per few scenes; room for a life story and a ruling. |
| `content_rating` | `standard` | Deaths are shown and grief is real. Raise to `mature-18` for anatomical deaths, punishment circles and adult staff romance (fades per `integrity.md §7`). Respect Rules at every rating. |
| `tracks` | `{ quota: 5, strain: 0 }` | Souls owed this cycle; mercies granted against the rules. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md` axes, `### Dependencies`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts` (`rivalry` / `political` ladders).
- `systems-quests-loot.md` — QUEST-01..06. `systems-world.md` — CODEX-01..03. `systems-trade-party.md` — REP-01..03.
- `living-world.md` — C0, C2/C2c, C3 time and age, C4 genre mentality, C5 knowledge firewall, C5b character arcs. `integrity.md` — §7.
- Pantheon packs: [`pantheons/greek.md`](./pantheons/greek.md), [`pantheons/norse.md`](./pantheons/norse.md), [`pantheons/indian-epic.md`](./pantheons/indian-epic.md).
- Related lenses: [`mythic.md`](./mythic.md) (parent: gods as characters, Respect Rules), [`supernatural.md`](./supernatural.md), [`mystery.md`](./mystery.md), [`comedy.md`](./comedy.md).
