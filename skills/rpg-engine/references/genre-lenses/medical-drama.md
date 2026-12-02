# Medical Drama Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: medical-drama` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The medical-drama lens tunes Director emphasis for campaigns set where people come to be saved and some are not: a city hospital, a trauma bay, a field hospital behind a front line, a plague ward, a starship sickbay. The hospital is a **battlefield with rules**: the enemy is time, the weapons are skill and judgement, and every win is provisional. The lens leans on **patient story fronts with visible clocks** (a body deteriorating on its own schedule), **the diagnostic mystery as a `KNOWLEDGE.md` climb** (`suspected` to `confirmed`), **hospital hierarchy on `RELATIONSHIPS.md` `respect` / `obligation`**, and **the `medicine` skill tag** for capability. No new mechanics.

**Real-world safety line (all ratings).** The fiction shows medicine as drama, never as a manual. Name the drug class, the procedure and the outcome ("she pushed the paralytic", "he cracked the chest"); never give doses, dilutions, step-by-step technique or anything a reader could act on. This is the intensity brief's hard line on harmful instructions, and it holds for poisons and overdoses in the plot too.

---

## Pacing

Medical drama runs on a **shift**: **intake → crisis → decision → outcome → the hallway**.

1. **Intake** — the doors open. Several cases at once, not one: the Director always brings more patients than the hero can personally save. Triage is the first choice of every shift.
2. **Crisis** — one case turns. A pressure drop, a wrong reaction, a symptom that does not fit. The clock on that patient's front jumps.
3. **Decision** — the ethical knot: operate without consent or wait; tell the family or the board; follow the attending's plan or the hero's own read; spend the last bed on the drunk driver or his victim. No option is clean.
4. **Outcome** — the body answers, on a committed roll. Good medicine can still lose. Bad medicine can get lucky, and that is worse.
5. **The hallway** — the human beat after: telling a family, a cigarette on the loading dock, a rival who saw the mistake, a lover in the on-call room. The shift ends; the cost goes home with the hero.

A campaign strings shifts into seasons: a hospital merger, a lawsuit, an outbreak, a war. Between shifts, time skips (`world_date` advances) and recovery, burnout and grief move offscreen.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Patients as clocks | `GM_SECRET.md ## Story fronts` (untyped `tag: —`, `matures at >= max`) | Each critical patient is a front: `front:bed-4-sepsis 2/4`, goal "the patient crashes". It ticks whether the hero attends or not (`turn-loop.md` LIVE-01 keeps the world moving). Three fronts on one shift is triage made concrete: the hero cannot stop every clock. |
| The diagnostic mystery | `KNOWLEDGE.md` status ladder `rumor → suspected → known → confirmed` (`state-files/world-and-belief.md`) | The true cause sits in `GM_SECRET.md ## Hidden facts`. Tests, history and observation earn the hero `suspected`, then `confirmed`. A family member who lies about what the patient took holds an `actor-known` row the hero must earn. |
| Clinical capability | `systems-quests-loot.md` TAG-01 `medicine` tag, TAG-04 INVOKE | Surgery, diagnosis and emergency care are skills carrying the `medicine` tag; rank gates what the hero can attempt alone. Rank 4 reveals the best move, rank 5 the hidden one (TAG-03). Narration never grants a technique. |
| The ladder of rank | `RELATIONSHIPS.md` `respect` and `obligation` axes | Attendings, chiefs and residents form a chain. Overruling a senior drops `respect` both ways even when the hero is right; covering for a peer builds `obligation` that will be called in. |
| Rivalry and romance on staff | `## Story fronts` `tag` `rivalry` / `love`, stage ladder per `state-files/engine-ledgers.md` | Two residents competing for one fellowship is a `rivalry` front (`competition → feud`). The on-call-room affair is a `love` front that runs between NPCs whether the hero watches or not. |
| The board, the insurer, the press | `systems-trade-party.md` REP-01 / REP-02, `FACTIONS.md` | The hospital administration, the nurses' union, a pharmaceutical company and the city press are factions. A saved celebrity is "grateful"; a buried error that surfaces is "betrayed". REP-02 caps the swing per day, so a scandal grows over a week. |
| Burnout | `CAMPAIGN.md tracks` and `resolution.md` §5 Harm & resource tracks | Suggested tracks `stamina` and `composure`. A double shift drains stamina; a dead child drains composure. At zero the hero makes mistakes the Director may narrate as consequence, never as railroading. |
| The impaired healer | `living-world.md` C2d §6 addiction arc; `## Story fronts` `tag: addiction` | A colleague diverting painkillers, a surgeon drinking before rounds: an addiction front climbing its stage cycle. The hero may notice, report, cover or ignore it, and each choice costs. |
| Hospital mentality | `living-world.md` C4 genre mentality | NPCs judge by the hospital's code: rank, liability, outcomes, "see one, do one, teach one". A modern-fairness argument does not move a chief who fears a lawsuit. |

---

## NPC Emphasis

- **Patients are people, not puzzles.** Give each a want beyond survival: to make the wedding, to hide the diagnosis from a spouse, to refuse treatment for faith. Respect a refusal; the drama is in the hero's response, not in overriding it.
- **Families carry the pressure.** A mother in the waiting room has `fear` and `trust` edges toward the hero; she remembers the doctor who lied to her.
- **Seniors are constrained, not cartoon tyrants.** The chief protects the hospital because the hospital protects a thousand patients. Voice them through what they fear losing. C2c personality gating decides who asks for help and who bleeds out of pride.
- **Nurses and techs know first.** The night nurse noticed the rash two hours before the resident. Ignoring the people who see the patient most is how heroes kill people.
- **Death is a colleague.** Keep a running memory of who died on the hero's watch; later shifts should echo them (a name on a chart, a family in the chapel).

---

## Optional Presets

```
medical_setting: city-general   # or: trauma-center | field-hospital | outbreak | frontier
```

- **`city-general`** — the classic: many departments, politics, romance, the long season. Ethics and hierarchy lead.
- **`trauma-center`** — the emergency room and the operating theatre; shorter shifts, more fronts per shift, triage every scene.
- **`field-hospital`** — a war or disaster zone; supply is a front, the generator is a front, the enemy may shell the tents.
- **`outbreak`** — one disease, a quarantine, a city's fear; the diagnostic mystery becomes the campaign's arc objective (`living-world.md` C5).
- **`frontier`** — one healer and no backup (a colony, a ship, a mountain village); every case is the hero's alone.

**Rating ceiling.** At `standard`, patients die on the table, blood is on the gloves, families scream, and the mistake that killed someone is shown. At `mature-18`, medical drama delivers its full weight: open surgery and trauma written in anatomical detail, a mass-casualty triage where the hero tags children black, burns and crush injuries lingered on, a botched procedure covered up by the board, organ trafficking, a mercy killing the hero must decide on, a surgeon's addiction ruining a life on screen, war-zone amputations without anaesthetic, and patients whose abuse arrives as injuries the hero must document (the abuse itself offscreen, never depicted). Staff desire between adults runs to the door and fades per `integrity.md §7`. Never a usable dose or technique at any rating.

---

## Tropes to Embrace and to Avoid

**Embrace:** the impossible case only the hero sees, the brilliant ruined attending, the patient who lies, the shift where everything goes wrong at once, the family who sues, the save that cost someone else their bed, the colleague the hero once failed, the quiet death the hero sits with.

**Avoid:** medicine as magic that always works, ethics with a right answer, patients as interchangeable props, a hero who is never wrong, procedures written as instructions, and grief resolved by the next scene.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The man in bed six says he is fine, just tired. His daughter keeps glancing at the door. When the hero asks what he took, she answers too quickly: "Nothing." The nurse quietly turns his monitor so the hero can see the rhythm stutter, then steadies.

**Hard move (consequence).** The hero went to the trauma bay first. Front `front:bed-6-overdose` reaches 4/4 while they are scrubbed in elsewhere: the man codes, the resident runs it alone, and he comes back with no one able to say how long his brain went without oxygen. The daughter's `trust` toward the hero drops to −0.6, committed with a `[Tnnnn]`. She finally tells the truth, to the resident, not to the hero. The hero chooses: face her, face the chief, or go back to the case only they can still save.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | Grounded drama; cinematic for trauma-bay pace, literary for the hallway beats. |
| `scene_length` | `standard` | Several patients per shift need tight scenes; the engine auto-escalates on the crisis. |
| `content_rating` | `standard` or `mature-18` | `standard` shows blood and death; `mature-18` adds anatomical surgery, mass-casualty triage, cover-ups, addiction and mercy killing at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ stamina: 5, composure: 5 }` | The two things a shift spends. |
| `mortality_mode` | `RARE_AND_TELEGRAPHED` | Patients die often; the hero rarely, except in `field-hospital`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`, `## Arc objective`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md` axes, `FACTIONS.md`.
- `systems-quests-loot.md` — TAG-01..04 (`medicine`). `systems-trade-party.md` — REP-01..03.
- `living-world.md` — C2c personality gating, C2d addiction arc, C4 genre mentality, C5 arc objective.
- `resolution.md` — §5 harm and tracks, §7 death profile. `integrity.md` — §7 content rating.
- Related lenses: [`police-procedural.md`](./police-procedural.md) (institution and procedure; medical trades the suspect for the disease), [`slice-of-life.md`](./slice-of-life.md), [`military.md`](./military.md) (for `field-hospital`), [`horror.md`](./horror.md) (for `outbreak`).
