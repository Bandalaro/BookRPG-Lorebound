# Legal-Drama Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: legal-drama` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The legal-drama lens covers **the fight over what can be proven**: an advocate, a client, a courtroom, and the gap between the truth and the verdict. The hero's weapons are evidence, witnesses, procedure and nerve; the enemy is opposing counsel, a hostile judge, a bought witness, and the secret the client never told. It leans on **`KNOWLEDGE.md` statuses as admissibility** (what the hero believes versus what a court will accept), **`GM_SECRET.md ## Hidden facts`** (the client's secret and what really happened), **a verdict story front** (the trial date and the other side's case), and **`RELATIONSHIPS.md` `respect` and `trust`** (judge, jury, client).

**How it differs from its siblings.** *Legal-drama:* the question is **what can be proven, and what the advocate will do with it** — the hero may know the client is guilty and still owe them a defence. *Detective-fiction* ([`detective-fiction.md`](./detective-fiction.md)) ends when the truth is clear; legal-drama begins there. *Police-procedural* ([`police-procedural.md`](./police-procedural.md)) builds the case; legal-drama tears it apart or holds it together in the room. *Political-intrigue* ([`political-intrigue.md`](./political-intrigue.md)) may be the backdrop when a case threatens the powerful.

---

## Pacing

Legal-drama runs on **intake → discovery → trial → verdict**:

1. **Intake** — the client walks in (or is assigned). Their story has a hole. The hero takes the case for money, conscience, ambition or a debt.
2. **Discovery** — evidence is gathered, witnesses found and prepared, the other side's case learned. The client's secret starts to show at the edges. A deal is offered.
3. **Trial** — the courtroom is a battlefield of set pieces: opening statements, direct and cross-examination, objections, the surprise witness, the exhibit that should not exist. Each day in court is a scene with its own swing.
4. **Verdict** — the jury (or judge) decides. The verdict is often not justice; the ending scene is what the hero does with that.

**Key discipline:** **the truth and the proof are tracked separately.** The Director knows what happened; the court knows only what was admitted. Wins come from the player's preparation and choices in the room, rolled honestly; a clean cross-examination lands clean (`resolution.md` §3).

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The client's secret | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | At genesis, write what really happened and what the client is hiding (guilt, a lover, a worse crime, someone they protect). Never leaked. It surfaces only when the hero finds it in fiction — ideally at the worst moment. |
| Belief vs admissible proof | `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false`; `source` column | Treat `rumor` and `suspected` as what the hero believes; `known` as proven to the hero; `confirmed` as firsthand or documented — the only things worth putting before a court. The `source` column is the chain of custody: hearsay is weak, a signed ledger is strong. |
| The trial date and the other side | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | One front is the opposing case (`front:prosecution-case`, `front:the-firm's-defence`): it advances as they find witnesses and file motions. A second, optional front is the clock to trial. Fronts mature at `>= max` whether the hero is ready or not. |
| Judge, jury and client | `RELATIONSHIPS.md` axes `respect`, `trust`, `fear` | The judge's `respect` toward the hero rises with sound procedure and falls with theatrics and sanctions. The client's `trust` decides what they confess and when. Move axes only on committed witnessed events. |
| Witnesses with strings | `RELATIONSHIPS.md ### Dependencies` types `material`, `obligation`, `protection`, `informational` | A witness who depends on the defendant's employer for their job, or on the police for protection, has a reason to lie. Keep the edge secret until uncovered; reveal on `[Tnnnn]`. |
| Cross-examination | `resolution.md` §2 the check, §3 degrees | A cross is an opposed exchange: the witness's composure against the hero's preparation. A `failure with consequence` is a witness who comes out stronger, or an objection sustained in front of the jury; the narration never says "margin" or "partial". |
| Courtroom texture | `prose-craft.md` D4 dialogue and subtext, D3 pace | Let a cross-examination breathe: question, answer, silence. Read what the witness does not say. Slow down for the moment the room turns. |
| Institutional mentality | `living-world.md` C4 | Judges, clerks and partners reason by procedure, reputation and precedent, not fairness. A brilliant argument made out of order loses. |

---

## NPC Emphasis

- **The client is a person, not a puzzle.** They are frightened, proud, lying for a reason. The hero's duty to them is real even if they are guilty; the genre's best scenes are when that duty and the hero's conscience collide.
- **Opposing counsel is competent.** Give them a theory of the case, a strategy, and a life (a mortgage, an ambition, a conscience of their own). They never collapse for convenience. Per C0, they always file the next motion.
- **The judge has a temperament.** Impatient, pedantic, political, fair. The hero learns how to argue in front of *this* judge.
- **Witnesses are honestly unreliable.** Most are not lying; they remember wrongly, protect someone, or are afraid. The bought witness is rare and devastating.
- **The jury is felt, not polled.** Show their faces — a juror who stops taking notes, one who cries at the photographs. The Director does not reveal their votes before the verdict.

---

## Optional Presets

```
legal_side: defence   # or: prosecution | civil
```

- **`defence`** — the hero defends the accused. The state has more resources; the client's secret is the bomb under the table; the moral question is how far to go for someone who may be guilty.
- **`prosecution`** — the hero represents the state or the victim. Pressure from above to win or to lose quietly; the moral question is whether the hero is sure enough to destroy a life.
- **`civil`** — the hero fights a corporation, a will, a divorce, a negligence case. Money and power are the stakes; settlement offers are the temptation.

**Rating ceiling.** At `standard`, the cases are grave and adult: a murder trial with the autopsy photographs described, a widow breaking on the stand, a beaten witness, a threat left on the hero's car. At `mature-18`, legal-drama goes where the darkest cases go — crime-scene evidence read into the record in full anatomical detail, a serial killer client describing what he did with a smile, a cartel witness found hanged in his cell, a hero who suborns perjury or buries evidence to win and lives with it, a disbarment and a suicide, strong profanity in chambers and holding cells, and a forbidden affair with opposing counsel or a witness played to the door and faded per `integrity.md §7`. Cases involving abuse or sexual violence are tried with weight through testimony and consequence, never depicted or eroticised. No real-world instructions for any crime, however it is discussed in court.

---

## Tropes to Embrace and to Avoid

**Embrace:** the client's secret revealed on the day before closing, the surprise witness, the exhibit that ruins the hero's theory, the deal offered at the courtroom door, the mentor on the other side, the cross-examination that turns on one word, the win that feels like a loss.

**Avoid:** the confession on the stand as a cheap ending, a judge who ignores procedure for drama, opposing counsel as a fool, evidence that appears without having been found, and verdicts the Director announces before the trial is played.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** During preparation, the client's sister mentions that he "always parked behind the pharmacy that winter." The client said he never went near the pharmacy. The Director adds the sister's remark to `KNOWLEDGE.md` as the hero's `rumor`, source `npc:sister (testimony)`, and moves on. The hero can chase it or not.

**Hard move (consequence).** The hero did not chase it. On day three, the prosecution calls the pharmacist, who saw the client's car at 11:40 p.m. The `front:prosecution-case` clock advances, the client's `trust` toward the hero drops when he realises the hero did not know, the judge's `respect` dips when the hero's objection is overruled, and in the hallway the client finally says: "I was there. But not for her. For him. Don't make me say his name."

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | Courtroom scenes live in dialogue, faces and silence. |
| `scene_length` | `standard` or `epic` | A cross-examination needs room to build; `epic` for big trial days. |
| `content_rating` | `standard` | Grave crimes without lingering gore. `mature-18` for full forensic testimony and a hero who crosses ethical lines (see Rating ceiling); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ case: 6 }` | How strong the hero's side looks to the court; a visible pressure gauge. |
| `mortality_mode` | `RARE_AND_TELEGRAPHED` | Lawyers rarely die in court; danger comes from outside it. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses and `source`, `RELATIONSHIPS.md` axes and `### Dependencies`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `resolution.md` — §2 the check, §3 degrees of success.
- `prose-craft.md` — D3 pace, D4 dialogue and subtext.
- `living-world.md` — C0 forward motion, C4 genre mentality.
- `integrity.md` — §7 content rating and the fade.
- Related lenses: [`detective-fiction.md`](./detective-fiction.md), [`police-procedural.md`](./police-procedural.md), [`political-intrigue.md`](./political-intrigue.md), [`noir.md`](./noir.md), [`mystery.md`](./mystery.md).
