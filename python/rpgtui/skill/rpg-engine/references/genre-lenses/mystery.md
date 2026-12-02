# Mystery Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: mystery` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The mystery lens tunes Director emphasis for campaigns built around investigation, secrets, and
revelation. It reinforces the knowledge-classification rules (SKILL.md rule 7, `integrity.md`)
with genre-specific clue-seeding, NPC-secret emphasis, and pacing guidance. No new dice, no
new state, no core-loop change.

---

## Pacing

Mystery follows a **clue-seeding → false lead → revelation → consequence** arc. The lens
recommends structuring each mystery around:

1. **Clue-seeding** — plant at least **three independent clues** per mystery (the 3-clue rule).
   At least two must independently lead to the truth without requiring the third. This prevents
   the investigation from stalling if the hero misses one.
2. **False lead** — introduce one plausible but wrong interpretation early. The Director
   telegraphs it honestly — it fits some of the evidence — before the real clue supersedes it.
3. **Revelation** — the moment the truth becomes clear. This is a scene, not just a fact dump.
   The revelation changes the hero's relationship with what they thought they knew.
4. **Consequence** — the revelation matters. Someone is caught, endangered, or changed by it.
   A mystery that resolves without consequence is a puzzle, not a story.

**Alternate revelation and pressure scenes.** The lens recommends the Director not stack clue
scenes back-to-back. After a clue lands, advance a front clock or let a deadline tick — put
the hero under pressure — before the next clue becomes available. This maintains tension and
prevents the investigation from feeling like a scavenger hunt.

---

## Recommended Tracks

- **Suspicion or heat track** — the lens suggests a `suspicion` or `heat` track on relevant
  faction standing to represent how close official scrutiny or antagonist awareness is.
  This is optional; the Director may use a named thread instead.
- **Evidence thread in THREADS.md** — the lens recommends creating one `evidence` thread per
  active mystery. Each discovered clue advances the thread. When the thread resolves, the
  mystery resolves. This uses the existing `THREADS.md` mechanism; no new structure needed.

---

## NPC Emphasis

In a mystery campaign, every NPC has a secret. Not necessarily the crime's secret — but
something they are hiding, omitting, or shading. The lens recommends:

- **Source each NPC's voice from their motive in `GM_SECRET.md`.** The Director knows why
  each NPC lies or withholds. The NPC's dialogue should be shaped by what they are protecting,
  not by what the plot needs the hero to learn.
- **NPCs lie, misdirect, and omit — per their own interest.** A witness who adored the
  victim and feels guilty will omit differently from one who resented the victim and feels
  defensive. The lie's shape reveals character even when the content is false.
- **No NPC should feel like a clue dispenser.** The lens recommends NPCs pursue their own
  agendas in every scene — even scenes that exist to deliver a clue. An NPC who is only
  present to expose information is a missed chance for pressure or misdirection.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
mystery_style: procedural   # or: noir | cozy
```

- **`procedural`** — focus on method and evidence. Interviews, forensics, institutional
  friction. NPCs are professional; lies are tactical. The revelation is logical.
- **`noir`** — focus on moral ambiguity and atmosphere. The truth is ugly or inconvenient.
  NPCs have personal loyalties that override ethics. Rain is implied.
- **`cozy`** — focus on community and character. The stakes are local and human. The hero is
  known in the community; the investigation involves relationships. Violence is mostly
  off-screen; resolution restores social harmony.

**Rating ceiling.** At `standard`, the corpse is found and described, blood and all, and the
killer may strike again on screen. At `mature-18` (natural home of `noir`), mystery goes all the
way down: the mutilated body in the bathtub, a killer's ritual staged across a series, blackmail
built on an affair (its lead-up written to the fade per `integrity.md §7`), a respected family
hiding generations of abuse (offscreen, with weight), corrupt cops and the people they buried,
and a reveal where the guilty walk free. Poisons are named and their effects shown, never a
usable method or dose.

---

## Example: Telegraphing a False Lead Before the Real Clue

**False lead scene:**
> The innkeeper's ledger shows a room paid for in cash three days before the fire — no name,
> but the handwriting matches the steward's. He had the means, the opportunity, and a grudge
> you already knew about. It fits.

**Pressure scene (front advances; deadline ticks):**
> The governor's men arrive at dawn. They are not here about the fire — not yet — but the
> deadline tightens: if you cannot name someone before the memorial, the steward will be
> arrested by default. He is the obvious suspect. That is the problem.

**Real clue (supersedes the false lead):**
> In the ash, beneath where the false wall stood, you find a second ledger. The entries are
> in the same handwriting — but they go back four years, and the amounts are wrong by exactly
> the margin the merchant house reported missing. Beside it, curled in the corner where the
> false wall kept the flames off, is the clerk who kept them — hands wired to the pipe, still
> alive when the smoke came. The steward did not start the fire.
> He was covering for whoever did.

The false lead (handwriting match, motive, opportunity) was honestly planted and genuinely
fit the evidence. The real clue does not contradict it — it reveals a deeper layer.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Mystery emphasizes atmosphere and NPC motive; literary or noir prose carries the mood. Manga panels break the investigative rhythm. |
| `scene_length` | standard | Mystery benefits from deliberate pacing — neither rushed (brief) nor bloated (epic). Standard length allows clue scenes and pressure scenes to breathe separately. |
| `content_rating` | standard (cozy/procedural) or mature-18 (noir) | `mature-18` = graphic murder scenes, serial ritual, blackmail, corruption and guilty-walk-free endings (see Rating ceiling). Violence and tone are governed by the mystery_style preset and content_rating; sexual content fades per `integrity.md §7`. |

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.
