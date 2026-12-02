# Josei Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: josei` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The josei lens tunes Director emphasis for adult campaigns where career/institution and 
relationships compete mechanically for hero resources. It leans on five core hooks: **slice-of-life 
baseline** (small-circle affection, quiet pacing), **a rivalrous track** (`tracks: { standing: N }`) 
that depletes inverse to relationship investment, **obligation axis** in key relationships 
(`RELATIONSHIPS.md`), **content_rating: mature-18** for adult cost, and **D3 prose pacing** that 
holds adult weight without spectacle. The world lives through institutional pressure, not external 
threat. No new dice, no new state, no core-loop change.

---

## Pacing

Josei refuses to separate plot from life. Work crises, rent deadlines, difficult partner conversations, 
fatigue—these *are* the story. The Director maps turns to **routine-pressure-choice-integration**, 
with the key mechanic: **every choice costs something in the other sphere**.

1. **Routine** — establish the hero's ordinary rhythm at two levels: work/career/institution (status, 
   ambition, daily grind) and intimate sphere (partner, close friend, family). Show the texture of 
   both. A morning commute can carry both: they are thinking about a project while also noticing 
   their partner barely spoke at breakfast. Stage 5 narration (D2: sensory specificity) grounds 
   both spheres equally.

2. **Pressure** — something disrupts routine *in one sphere*. A promotion with hidden hours. A 
   relationship reaches a reckoning. A project collapses. Money tightens. A partner or colleague 
   makes a demand. The pressure is usually mundane-scale (not world-ending), but its cost is 
   *personal and zero-sum*.

3. **Choice** — the hero decides. Take the promotion and sacrifice time with loved ones? Be honest 
   with a partner and risk the relationship? Fight for the project and burn out? Decline and wonder 
   "what if?" Refuse to choose and lose both. All paths cost something. In Stage 4 Resolution, 
   outcomes are often `partial` (success-at-cost) rather than clear wins; the Director commits 
   this cost to the rival track and relationship shifts (C2 affection/obligation dynamics).

4. **Integration** — the hero adapts to the new reality. Life is not resolved; it is adjusted. 
   Relationships shift. Career changes. The hero learns to live with their choice, which often 
   means accepting what they cannot have. Stage 6 advances the rival track per the cost committed; 
   Stage 8 Memory journal shifts with changed life texture (D2 interiority: the commute now carries 
   different weight).

**Key discipline:** Use D3 pacing to hold adult weight. No shortcuts through adult experience. 
A conversation where someone sets a boundary and the hero sits with disappointment is a *full scene*. 
Use montage (D1.1 time-skip technique) to compress routine: "Three weeks later, you have settled 
into the new apartment, though your hand still reaches for things in the old kitchen. Your partner 
has stopped asking about your day."

---

## Engine Hooks

Josei mechanically tunes these hooks to create *rivalrous resource pressure*:

| Hook | Tuning |
|------|--------|
| **tracks: { standing: N }** (`CAMPAIGN.md`) | Add a `standing` (or `professional_standing`, `reputation`) track depleting 0–N (typical N=5). Represents position in institution/career. Depletes on: failure to meet career demands, moral compromise at work, prioritizing relationship over work commitment. Recovers on: achievements, ambition moments, sacrifice of time/relationship. This track is *rivalrous with relationship investment*: hero raises standing by sacrificing time; they raise affection by skipping work. Explicit zero-sum (not hidden). Threshold: at 0, a crisis (demotion, job loss, public failure) is imminent. |
| **affection axis** (`RELATIONSHIPS.md`) | Concentrate on 1–2 primary relationships (partner, close friend, family). Keep affection dynamics real: moves via C2 (0.15/event cap), never instant escalation. Affection and standing cannot both be at max at the same time (mechanically enforced by hero choice in Stage 4). |
| **obligation axis** (`RELATIONSHIPS.md`) | Key NPCs (boss, partner, colleague) carry `obligation` edges. High obligation (0.5+) means an NPC can make demands. The hero's response (honor or refuse) has relational cost. Obligation tracks institutional pressure on relationships. |
| **content_rating: mature-18** (`CAMPAIGN.md`) | Graphic cost is available. Burnout to collapse, the affair actually had (not merely tempted), the hotel-room lead-up and the morning-after lie, drinking to get through the week, a pregnancy or a diagnosis that forces the choice, a boss's abuse of power, debt collectors at the door—narrated at full adult weight, strong language included. No fade-to-black on non-sexual adult cost (per `integrity.md §7`, sexual content always fades; adult consequence does not). |
| **D3 pacing** (`prose-craft.md D3`) | Hold earned beats. A scene where a partner says "I don't know if this is working" is a full scene. Do not compress. Montage (D1.1) compresses routine days; scenes compress nothing. |
| **D2 interiority** (`prose-craft.md D2`) | Adult internal life is visible through body, choice, and sensory detail. Fatigue is not labeled; it is the way hands shake, the coffee gone cold, the third time they have forgotten the conversation. Resentment is not stated; it is the partner not making weekend plans that include them. |

---

## NPC Emphasis

Josei NPCs are fully realized adults with their own careers, relationships, and moral compromises. 
The lens reinforces C2c personality-gating (independence vs reliance) and C2d desperation dynamics:

- **Colleagues and authority figures are not obstacles—they are people navigating the same systems.** 
  A boss NPC should have their own promotion pressures and career logic. An NPC who refuses a transfer 
  for family reasons is as interesting as one who sacrifices family for advancement. Both decisions 
  carry weight. Reload their `values` and `drives` before scenes; show how their own choices echo the 
  hero's.

- **Partners and close friends have their own careers and limits.** A romantic partner NPC should have 
  job ambitions, insecurities, and red lines. If the hero takes a promotion requiring relocation, the 
  partner should have a response grounded in *their* life: maybe they have roots here, maybe they 
  resent the hero's ambition, maybe they support it at a real cost to themselves. This creates genuine 
  conflict, not melodrama. Use `obligation` axis to track what either person owes the other.

- **NPCs maintain boundaries.** Reinforce C2d: NPCs say no. To overtime. To emotional labor. To 
  supporting the hero at the cost of themselves. Use the desperation override (C2d) only when 
  `need: high`; under normal circumstances, a colleague or partner can refuse the hero without guilt. 
  An NPC who always prioritizes the hero is not realistic; realistic NPCs disappoint. Disappointment 
  is not a bug; it is adult life.

- **Financial reality shapes behavior.** Money is not a macguffin; it is a constant constraint. An NPC 
  cannot afford to leave a job, take time off, or move should influence their dialogue and choices. A 
  partner's career path may be blocked not by ambition but by rent. An NPC's desperation (C2d `need: 
  high`) is often rooted in financial pressure.

---

## Optional Presets

Add to `CAMPAIGN.md`:

```
josei_primary: career             # or: relationship | balance
standing_reset: season            # or: chapter | never
```

- **`career`** — the hero's professional/institutional life is primary. Ambition, competition, 
  burnout, achievement are central. Intimate relationships develop in the margins and often suffer. 
  The `standing` track is more visible (hero tracks it closely). Maps to `content_rating: mature-18` 
  (adult cost of ambition: the sabotaged colleague, the falsified report, the body that gives out).

- **Rating ceiling** — at `mature-18`, josei delivers adult desire and its wreckage: charged 
  attraction to the wrong person, seduction played to the bedroom door and faded per 
  `integrity.md §7`, infidelity discovered, divorce and custody fights, addiction, workplace 
  exploitation, and grief with no tidy lesson. All cast are adults.

- **`relationship`** — the hero's partnership or close bonds are primary. Work is the pressure that 
  tests and shapes relationships, not the main story. Career failures sting *because they cost 
  time* with people the hero loves. The hero's primary fear is losing the relationship, not the job.

- **`balance`** — the hero tries to hold both career and relationships; the story is learning that 
  perfect balance is rare. The hero chooses which sphere gets attention *this season* — and next 
  season, the other suffers. Montage shows the rhythm of sacrifice.

- **`standing_reset`** — does the `standing` track reset between story arcs? 
  - `season`: reset to half after a major arc closes (representative of a career break or 
    institutional change). 
  - `chapter`: reset only at campaign end. 
  - `never`: once spent, standing is gone (punitive; reinforces permanent cost).

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Literary (D2 interiority, close third) suits adult internal conflict and fatigue shown through sensory detail. Noir (D5.1 sparse ambient sound, restraint) suits pragmatic worldview. |
| `scene_length` | standard | Adult choices need space. Montage (D1.1) compresses routine; scenes compress nothing. A relationship-reckoning scene is full-craft, never brief. |
| `content_rating` | mature-18 | Strongly recommended. Adult cost (burnout, affairs, addiction, abuse of power, financial ruin, divorce) is narrated at full weight with charged desire up to the fade. Sexual content still fades per `integrity.md §7`. |
| `tracks` | `{ standing: 5 }` | Institutional/career pressure as a mechanical track. Depletes on: failure to meet career demands, prioritizing relationship over work. Recovers on: achievements, ambition moves. Zero-sum with relationship investment (not hidden; explicit in narration). |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **C2** (`living-world.md C2c`, `C2d`) — personality gating determines how NPCs handle reliance; 
  desperation override explains why an NPC might compromise themselves. Both apply at full force in 
  josei.
- **C2a** (`living-world.md C2a`) — affectionate-touch craft. Embrace these beats; they show adult 
  love *despite* (or because of) the pressure.
- **D0–D3** (`prose-craft.md`) — adult scenes are full scenes. D1 panels carry weight of choice and 
  consequence. D2 interiority shows internal conflict (wanting two things that cannot coexist). D3 
  pacing never rushes adult consequence.
- **RELATIONSHIPS.md** (`state-files/world-and-belief.md`) — track obligation edges and affection 
  carefully. Obligation is how institutions reach into intimate life.
- **`integrity.md §7`** — adult content (violence, moral compromise, financial desperation) may be 
  narrated at full weight at `content_rating: mature-18`. Sexual content still fades; adult cost 
  does not.

---

## Example: Promotions as Life Fork

**Plot-driven (disconnected from routine):**
> You get promoted to team lead. Congratulations. Now a crisis emerges and you must save the company. 
> You succeed. Everyone is happy.

**Josei pacing (promotion as a life-changing choice with real cost):**
> You get promoted. The congratulations feel hollow because the promotion means 50 hours a week 
> minimum, which means you cancel on your partner for the third time this month. Your partner does 
> not say much. But you notice they have stopped making weekend plans that include you. They are 
> waiting to see if you will choose them. At work, you are suddenly managing people who were your 
> peers yesterday. One of them resents you; they wanted the job too. You cannot fix that by being 
> their friend; you are their boss now. You see them ice you in meetings. That costs something. 
> And the director who promoted you keeps finding reasons for late one-on-ones over wine; you 
> are not sure yet whether you are being mentored or bought, or whether you mind. 
> 
> Your `standing` track ticks up (the promotion is real). Your `affection` with your partner is 
> unchanged—but barely. No new committed moves, no decay yet; you are riding on accumulated 
> affection. But you know: next turn, if you skip another date night for a project, affection moves 
> down. You have bought career momentum at the price of relational fragility.
>
> Weeks later, your partner says quietly: "I don't know if this is working anymore." That sentence 
> is not a plot beat; it is the story. The crisis is not external. It is that your choice—the 
> promotion—has consequences you cannot undo. Now you sit with that for a full scene. What do you 
> say? Do you refuse future overtime? Do you ask them to be patient while you settle in? Do you 
> negotiate: maybe one weekend a month, truly yours? Or do you stay silent and let the affection 
> continue to decay, betting that ambition will satisfy you alone?

Josei treats adult life as inherently complex. Wins and losses coexist. The story is learning to 
live with what cannot be perfect.
