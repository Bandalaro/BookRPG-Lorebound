# Dystopian Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: dystopian` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The dystopian lens tunes Director emphasis for campaigns set under oppressive systems: surveillance,
rationed truth, small rebellions, complicity, and hope as an act of resistance. It overlaps with the
`dystopian` worldview preset in [`science-fiction.md`](./science-fiction.md), but is not tied to
technology: a theocracy, a company town or a post-war ration state all qualify. It leans on the
**KNOWLEDGE split**, **`FACTIONS.md` standing**, a **pressure story-front**, and the **`trust`/`fear`
axes** between neighbours. No new dice, no new state, no core-loop change.

---

## Pacing

Dystopia runs on a **comply → crack → risk → consequence** cycle, with hope rationed.

1. **Comply** — establish the system by routine: the queue, the checkpoint, the slogan, the
   "voluntary" form. Make the hero's compliance feel reasonable. Oppression is mostly paperwork.
2. **Crack** — a small thing does not fit: a neighbour vanishes, a ration is short, a message is
   scrubbed. Soft moves: someone says too much, a stamp is a day late, a door is not locked.
3. **Risk** — the hero is offered a small act of resistance: pass a note, hide a book, look away.
   Frame it as a real choice with a real price; do not hide the cost.
4. **Consequence** — the system notices, or does not yet. Hard moves are *attention*, not ambush:
   an inspection, a summons, an informant's smile. Tracks and the pressure front advance.

**Hope is an act, not a reward.** A victory is small and local (a family fed, a name remembered, a
message delivered), and the system is still there afterward. The campaign can end in escape,
quiet endurance or a crack in the wall, but never a clean, cheap revolution.

---

## Engine Hooks

| Hook | Field | Tuning |
|------|-------|--------|
| **Pressure front** | `GM_SECRET.md` story fronts (`state-files/engine-ledgers.md`) | Keep one front tracking the regime's attention to the hero (e.g. `front:the-warden-review`, `tag: —`). It advances on witnessed rule-breaking, informants and audits; at maturity it forces a summons, relocation or arrest scene. |
| **Concealed knowledge** | `KNOWLEDGE.md` classes (`integrity.md §2`) | The hero knows only what they have seen. Official truth is `player-visible`; the real story is `gm-secret` until earned. |
| **Informants** | `actor-known` rows, `RELATIONSHIPS.md` `trust` axis | Who reports whom is NPC-private. A neighbour's `trust` can hide a quota to inform. Reveals are committed with `[Tnnnn]`. |
| **Fear and obligation** | `RELATIONSHIPS.md` `fear`, `obligation` axes (`state-files/world-and-belief.md`) | Authority holds people through `fear` and `obligation`, not just force. A moderate `trust` that survives pressure is rare and valuable. |
| **Dependencies** | Dependencies (`state-files/world-and-belief.md`) | Ration cards, medicine, a sick child: an NPC dependent on the system is leveraged through it. |
| **Regime and resistance factions** | `FACTIONS.md` allegiance/standing | Track the ministry, the underground and the neutral crowd. Standing moves with visible acts. |
| **Complicity as choice** | `THREADS.md`, `JOURNAL.md` | Record small compromises as threads so their cost returns later. Never shame the player; show the consequence. |
| **Tracks (optional)** | `STATE.md tracks` | `suspicion` or `hope` beside health: a visible measure of attention and morale. A pacing aid only. |

---

## NPC Emphasis

- **The system has faces.** Clerks, wardens and teachers are not cartoon villains. Under C2c they act
  from `values` and `need` (C2d): a guard follows orders to keep a child fed. The oppression is
  banal, and so more frightening.
- **The believer.** An NPC who sincerely thinks the regime protects them. Do not play them as a fool.
- **The quiet resister.** A baker, a librarian, a tram driver whose small acts keep others alive.
  Reveal them slowly; their `trust` is earned, not asked for.
- **The informer.** Someone the hero likes. Their betrayal has a reason (leverage, fear), and
  forgiveness is a choice the hero may or may not make.
- **Avoid:** a single evil dictator to shoot; a chosen-one who topples the state in three turns;
  resistance members who are all pure; punishing the player for ordinary success (`integrity.md §6`).

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
dystopian_mode: bureaucratic   # or: soft | brutal
```

- **`soft`** — comfort as control: pleasant, curated, mildly coercive. The horror is how little
  force is needed. Suits `standard`.
- **`bureaucratic`** — forms, queues and quotas; oppression through procedure and the wrong stamp.
  The default if unsure; suits `standard`.
- **`brutal`** — open force, disappearances and reprisals. At `mature-18` show it in full: interrogation
  cells and what they leave on a body, public hangings in the square, a family shot for one son's
  leaflet, labour camps, re-education that breaks people, the hero forced to inform or watch.
  Sexual coercion by the regime may exist as weight and aftermath, never on the page (`integrity.md §7`).

---

## Example: Soft Move vs. Hard Move

**Soft move (a crack in the routine):**
> The loudspeaker plays the morning anthem, and on the third line it skips. Nobody looks up.
> Nobody breathes either. When it resumes, the verse has changed one word, and the woman in
> front of you in the ration queue smiles at her shoes.

**Hard move (attention arrives):**
> The inspector does not shout. He reads out your address, politely, and then your neighbour's, and
> your neighbour's neighbour's. "Three households on this floor have registered a surplus of
> candles," he says. "Citizen, I am only asking who is using them at night."

The soft move shows the system's grip and a tiny resistance without anyone being named. The hard
move is attention from the pressure front: no violence, only the sense of a net closing.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Restraint, subtext and ordinary detail make oppression felt. |
| `scene_length` | standard | Room for tense queues and hushed conversations; brief for routine compliance. |
| `content_rating` | standard (mature-18 for `brutal`) | Standard: menace, beatings, a disappearance with blood on the stairs. `mature-18`: torture, executions, camps and moral collapse shown through what they do to people; the regime can win. |
| `tracks` | `{ suspicion: 6 }` (optional) | Mirrors the pressure front as a visible clock. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- [`science-fiction.md`](./science-fiction.md) — dystopian worldview preset for tech-driven regimes.
- [`mafia.md`](./mafia.md) — contrast: obligation and code under a criminal family vs. a state.
- `living-world.md` (C2c, C2d) — NPC consistency and desperation.
- `integrity.md` — §2 knowledge classes, §6 non-retaliation, §7 content rating.
- `state-files/engine-ledgers.md`, `state-files/world-and-belief.md`, `state-files/memory-and-scenes.md`.
- Siblings: [`psychological.md`](./psychological.md), [`seinen.md`](./seinen.md).
