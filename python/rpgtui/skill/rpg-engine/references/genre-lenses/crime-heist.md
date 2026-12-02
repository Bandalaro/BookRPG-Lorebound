# Crime-Heist Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: crime-heist` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The crime-heist lens covers **crews, the job, planning versus improvisation, heat, and the double-cross**. It is **not** the mafia lens: [`mafia.md`](./mafia.md) is about a *standing organisation* — hierarchy, code, generational loyalty and the slow moral erosion of belonging. Heist is about a *temporary team with a target*: assemble, plan, execute, escape, split — and ask who is lying. Use mafia for "the family", heist for "the job". They combine cleanly (a family crew pulling a job) but each tunes different hooks.

It leans on **`KNOWLEDGE.md` statuses** (the plan is a shared belief the crew may not share), **`GM_SECRET.md ## Hidden facts`** (the target's real defences and the traitor's identity), a **`heat` story-front**, **`### Dependencies`** (who owes whom), and the **`trust` axis** (the double-cross). No new mechanics.

---

## Pacing

Heist runs on **target → crew → plan → job → fallout**:

1. **Target** — a score is named: a vault, a painting, a ledger, a person. The reason matters (money, revenge, a debt).
2. **Crew** — specialists are recruited (driver, safe-cracker, inside man, face). Each brings a skill and a reason to lie.
3. **Plan** — recon, a model of the place, assigned roles, a fallback. Planning is a scene, not a skip; the Director lets the player build a plan and does not punish thoroughness.
4. **Job** — the plan meets the world. Something goes wrong within minutes; the hero must improvise. Plans fail on the details the hero could not see.
5. **Fallout** — the split, the heat, the missing share, the reveal of who sold whom.

Keep jobs short in play and long in preparation; keep the climactic job one or two scenes, brisk and specific.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The plan as shared belief | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | Each crew member knows a *slice*. The player's plan may rest on a `suspected` fact (a guard rota) that recon should upgrade to `known`. A wrong plan is a `false` belief paid for at the worst moment. |
| The real target | `GM_SECRET.md ## Hidden facts` (gm-secret) | Record the true defences, the hidden camera, the second safe, and the traitor. Disclose only through recon, a told secret, or a bungled job. |
| Heat | `GM_SECRET.md ## Story fronts` (`clock`, `next`) and `CAMPAIGN.md` `tracks` | A `front:heat` ticks with noise, witnesses and sloppy exits. It continues after the job: police, a rival crew, an angry owner. |
| Double-cross | `RELATIONSHIPS.md` `trust` axis (−1..1) and `obligation`; `### Dependencies` | A crew member under `material` or `emotional` pressure (per C2d) is a flip risk. A trust-edge drop is the first tell; the betrayal itself fires at the Director's chosen beat. |
| Crew skills | `CHARACTER.md ## Skill tree`; `systems-quests-loot.md` TAG-04 INVOKE | A named skill invoked for an action sets capability; a specialist's skill is the one that decides their scene. |
| Improvisation | `resolution.md` SITUATIONAL modifier (within ±3) | A good plan grants a bounded bonus on the matching action; improvisation on the day carries a penalty unless the crew has the tool for it. |
| The split | `CHARACTER.md ## Equipment / resources`, `systems-trade-party.md` SHOP | The cut is a committed resource change; fences pay below value, and rep affects what they offer. |

---

## NPC Emphasis

- **Every crew member has a reason to be here and a reason to leave.** Voice each with a clear want. The loyal ones are the ones whose want is served by the crew.
- **The mastermind is a planner, not a god.** Mastermind NPCs have blind spots; they plan for what they know. Per C0, rivals and marks also move.
- **The mark is not a fool.** A target who has been robbed before behaves accordingly; guards are bored, not stupid.
- **The inside person is the riskiest.** Their motives are mixed; keep a `suspected` thread on them in `KNOWLEDGE.md`.
- **The fixer and the fence are neutral until paid better.** Reputation matters; burn one and the next job is harder.

---

## Optional Presets

```
heist_tone: slick   # or: gritty | caper
```

- **`slick`** — stylish, clever, charming; plans mostly work and the pleasure is in the reveal.
- **`gritty`** — tense, realistic; things go wrong fast and violence has cost. At `mature-18`: a guard shot in the gut bleeding out on the vault floor while the crew argues, a crew member's fingers broken one by one to get the safe code, a traitor beaten and dumped in the harbour, a hostage pistol-whipped on camera, the wheelman left to die in the car. Bodies, blood and the smell of it; the job never makes it right.
- **`caper`** — comic; the plan is a joke that the world takes seriously. Overlaps with [`comedy.md`](./comedy.md).

---

## Tropes to Embrace and to Avoid

**Embrace:** the recruitment montage, the model on the table, the plan that goes sideways, the reveal that the hero planned for the sideways, the last-minute switch, the one who stayed behind, the crew member who has to be shot by their own side, the score that is split one share fewer than planned.

**Avoid:** a plan the Director secretly makes work whatever the hero does; a traitor chosen at random; a heist with no cost to the crew; violence that leaves no body; wasting the planning phase.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** On recon, the hero notes a camera on the rooftop that was not in the plans. The Director shows it; the safe-cracker says "that's new." The plan is now `suspected` to have a hole.

**Hard move (consequence).** On the night, the camera is wired to a second watch-room. The `front:heat` clock moves two steps, the safe-cracker is cut off, and the inside man's `trust` edge to the hero drops when he is slow to answer the radio. The hero improvises; the move is committed and shown.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Quick cuts between the plan and the job. |
| `scene_length` | `standard` | The planning table and the job both need room. |
| `content_rating` | `standard` | Standard already shows blood, gunfire and a crew member dying on screen. `mature-18` (the `gritty` table) goes all the way: graphic shootouts, torture for the combination, executions of loose ends, strong profanity, seduction of the mark as a play (fades per `integrity.md §7`). Safe-cracking and explosives stay cinematic, never a usable method. |
| `tracks` | `{ heat: 6 }` | Law-enforcement and rival attention as a visible clock. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md`, `RELATIONSHIPS.md` `trust` axis, `### Dependencies`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `resolution.md` — SITUATIONAL modifier. `living-world.md` — C0 forward motion, C2d desperation.
- Related lenses: [`mafia.md`](./mafia.md) (standing family, code, erosion), [`action.md`](./action.md), [`mystery.md`](./mystery.md), [`cyberpunk.md`](./cyberpunk.md).
