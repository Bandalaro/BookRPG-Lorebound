# Police Procedural Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: police-procedural` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The police procedural lens tunes Director emphasis for campaigns built on investigation as **professional process**, institutional constraint, and teamwork. It is distinct from detective-fiction.md (which centers singular voice and deduction) and mystery.md (which centers clue-seeding and puzzle). Police procedural owns the **case workflow** and the **`scrutiny` front** — institutional pressure from within the department. It centers on three core hooks: **a case story-front with explicit clock**, **a `scrutiny` departmental front** tracking brass confidence, and **KNOWLEDGE distinction** between admissible (`confirmed`) and inadmissible evidence. No new dice, no new state, no core-loop change.

---

## Pacing

Police procedural structures campaigns by **workflow cadence**, not plot beats. The case front advances per Stage 6 social moves (one tick per turn); the scrutiny front advances per institutional pressure (captain's deadline, media attention, rival unit's advancement, serial case pressure). Rhythm is:

1. **Call/dispatch** — crime reported; hero assigned. Initial scene: crime scene, first statement, preliminary observations. Protocol begins.
2. **Canvassing/investigation** — interviews, forensics delays, warrant applications, coordination with other units. Evidence accumulates slowly and procedurally. Bureaucratic friction is a *scene*, not background.
3. **Complication** — jurisdictional conflict, media pressure, suspect's lawyer, captain's deadline, forensics backlog, rival unit or cold-case priority override. The case does not move in a straight line; pressure mounts from inside the institution.
4. **Resolution** — arrest, dismissal, cold-file, or supplement. The resolution is as much administrative as investigative; the case lives or dies by whether the evidence survives legal scrutiny.

**Key discipline:** procedure is drama. A scene negotiating chain-of-custody or arguing with evidence custody over an admissible vs. inadmissible clue is a *valid dramatic beat*. The detective work is secondary to whether the work holds up in court.

---

## Engine Hooks

This lens leans on case-front workflow, departmental scrutiny, and the admissible/inadmissible knowledge split. Concrete mechanics:

| Hook | Tuning |
|---|---|
| **Case story-front** | Required: a front in `GM_SECRET.md` tracking the case clock (e.g., `front:murder-on-fourth` with `clock: 0/8`, `tag: —`). Advances one per Stage 6 social move (interview, forensics check, suspect surveillance, warrant application — any investigative action). Maturity at 8 = case resolved (arrest, dismissal, supplement filed). Hero's actions directly tick this clock. No hidden-clock mystery here; the case is transparent. |
| **`scrutiny` departmental front** | Required: a second front tracking institutional pressure (e.g., `front:brass-heat`, `clock: 0/6`, `tag: —`). Advances per external pressure: media attention, captain's threat to reassign, serial case stealing resources, political pressure, cold-case backlog moving priority. Scrutiny reaching max may force case closure/suspension or reassignment. This front *competes* with case progress; the hero must balance moving the case forward against shrinking scrutiny before the brass yanks them off. |
| **KNOWLEDGE admissible vs. inadmissible** | Track two status values in KNOWLEDGE rows: `admissible` (evidence that holds in court: warrant-backed search, chain-of-custody maintained, voluntary confession on-record) and `inadmissible` (warrantless search, hearsay, coerced statement, broken chain-of-custody). A clue is a clue, but only admissible evidence gets a conviction. The hero may have solid suspicions on an inadmissible clue; they must find a second admissible source or the case collapses in court. This is distinct from mystery's/detective's KNOWLEDGE status; it gates on *legal validity*, not truth. |
| **Team NPCs** | Required: assign 2-3 colleague NPCs in the department (partner, sergeant, detective from another unit, forensics tech, DA liaison). Give each a `drives` value and a stake in the case outcome (career advancement, personal connection to victim, pressure from their own supervisor). These are not obstacles; they are characters with their own goals. A partner who is politically astute but ethically compromised creates ongoing tension. Respect their autonomy and their constraints. |

---

## NPC Emphasis

Colleagues, supervisors, and adversaries are as important as suspects. Per C2 and C4 genre mentality:

- **Partner dynamics.** The hero's partner (or unit) has career stakes, personal codes, and pressure from above. They may disagree on tactics; they may want to cut corners or stand firm on procedure. Honor their perspective; they are working under different constraints. Affection, respect, and obligation axes all shift based on how the partnership weathers pressure.
- **Superiors are constrained.** A lieutenant or captain who wants a quick arrest is not evil — they are under their own pressure. Their orders flow from institutional logic (media attention, brass targets, political pressure). When they tell the hero to move faster or close the case, they are not obstacles; they are expressing real institutional weight. Respect and obligation axes run to superiors; the hero can resist orders but pays a cost (respect/obligation drops).
- **Suspects have rights.** A suspect's right to counsel, access to legal aid, socioeconomic circumstance — these are not obstacles to defeat; they are the rules of the game. A suspect's lawyer is not a villain; they are protecting their client's rights. If the hero violates procedure to arrest, the case falls apart later. Procedure is the skeleton that holds the case.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
procedural_rhythm: rapid-fire   # or: deep-dive | backlog
```

**`rapid-fire`** — new cases arrive regularly. The hero juggles multiple open investigations. Case fronts start at `clock: 1/4` or `clock: 2/5` (shorter cases). Scrutiny front is always active; media attention and brass pressure come faster. Suitable for campaigns where the hero is a busy detective. Difficulty: time management is a real constraint; some cases must be deprioritized or stay cold.

**`deep-dive`** — the hero focuses on one or two cases at a time, seeing them through to closure. Case clock is longer (`clock: 0/8` or higher). Procedure and detail accumulate; each clue is explored thoroughly. Scrutiny front is less active but can spike on political pressure or serial-case overlap. Difficulty: a botched procedure early haunts the hero later; thoroughness matters.

**`backlog`** — the hero is handling cold cases or old files. Time has moved on; witnesses are gone, memories faded, evidence stored wrong. Case fronts may start at `clock: 3/6` (partial progress already made). Scrutiny front may track *lack* of progress on old cases (pressure to close them or abandon them). Difficulty: the hero is racing against institutional indifference and evidence decay.

**Rating ceiling.** At `standard`, the crime scene is real — blood spatter, a body bagged on camera, a cop shot in the line. At `mature-18`, the procedural shows the job at its ugliest: autopsy-table detail, decomposed remains, a serial offender's dump sites, a partner on the take, an interrogation that crosses into coercion and the hero who lets it happen, a suspect beaten in a holding cell, overdoses in a stairwell, crude squad-room language, and the detective's burnout, drinking and wrecked marriage. Abuse and sexual crimes may be the case — investigated with weight, never depicted or eroticised. Adult desire (the affair with the DA liaison) fades per `integrity.md §7`.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Procedural emphasizes detail and procedure; manga panels distract from the investigative rhythm. Literary or noir enforces the plain-spoken professionalism of police work. |
| `content_rating` | `standard` (or `mature-18` for gritty / dirty-cop procedural) | `mature-18` = forensic gore, coercion and brutality, corruption, addiction and burnout at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ case: 8, scrutiny: 6 }` | Case front and scrutiny front are mechanical; tracking them explicitly in CAMPAIGN.tracks makes the rhythm visible: case progress vs. institutional pressure. Adjust max-values per procedural_rhythm preset (rapid-fire: shorter clocks; deep-dive: longer; backlog: mixed). |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **mystery.md** — mystery focuses on clue-seeding and NPC secrets (the 3-clue rule); police procedural focuses on case workflow and institutional friction. Mystery uses front-clock cadence for clue advancement; procedural uses it for case *process*.
- **detective-fiction.md** — detective-fiction centers singular investigator voice and deduction; police procedural centers team, procedure, and institutional constraint. A detective works for themselves; a detective-in-procedural works for the department.
- **KNOWLEDGE.md** (`state-files/world-and-belief.md`) — admissible vs. inadmissible status gates whether evidence survives court. A clue is only useful if it can be presented legally.
- **Story fronts** (`state-files/engine-ledgers.md`) — case front and scrutiny front are both required. Their clock cadence creates the campaign's rhythm: case progress vs. institutional pressure.
- **C2 relationships** (`living-world.md`) — colleague affection, respect, obligation axes shift with case outcomes and partnership decisions. A partner who is cut out of a critical move may lower respect/affection.

---

## Example: Procedure Saves the Case

**Admissible evidence (procedure grounded):**
> The suspect's lawyer is present in the room. You ask the questions carefully, on the record, with the lawyer hearing every word. The suspect answers voluntarily. Their statements match the physical evidence and the independent witness account. It is not dramatic, but it is solid. When the case goes to trial, it will hold because every step is documented and legal.

**Procedural friction (institutional pressure):**
> Your lieutenant wants an arrest by end of day; the second body turned up this morning, opened the same way as the first. The evidence is suggestive — you *know* the suspect did it — but it is not conclusive. A warrantless search of their apartment turned up a key piece of physical evidence, but it is inadmissible. You tell your lieutenant: proceed anyway and it falls apart in court, and the DA's office will blame the department. He does not like it. He makes calls upstairs. You still have four hours. You canvass one more block. A witness comes forward — not because you forced them, but because they saw the suspect's photo on the news and their conscience moved them. Now you have an admissible corroboration. The case holds. The procedure worked. The conviction sticks.

The lens guides the Director to treat procedure not as red tape, but as the skeleton that holds justice itself.
