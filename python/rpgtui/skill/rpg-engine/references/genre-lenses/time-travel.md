# Time-Travel Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: time-travel` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The time-travel lens covers heroes who **move between eras as visitors**: tourists in history, agents sent to fix (or break) a moment, refugees from a ruined future, people stranded in a century that is not theirs. Its engine is **causality**: what the past allows to change, what it refuses, and what a change costs. It leans on **`branches.md`** (a changed past is a `what-if` branch; supersession stays branch-scoped), **`timelines.md`** (an era visited while the home era keeps running is a parallel track with a join), **`GM_SECRET.md ## Hidden facts`** (the fixed points and the true causal chain), and **`KNOWLEDGE.md` statuses** (history the hero learned at school versus what really happened).

**How it differs from its siblings.** *Time-travel:* the hero is a **visitor to times not their own** and the subject is cause and effect across eras. *Regression* ([`regression.md`](./regression.md)): the hero **relives their own life** from an earlier point; there is one timeline and it is personal. *Alt-history* ([`alt-history.md`](./alt-history.md)): the world **already** diverged at one event; nobody is travelling. *Isekai* ([`isekai.md`](./isekai.md)): a different world, not a different time.

---

## Pacing

Time-travel runs on **arrival → intervention → ripple → closing the loop**:

1. **Arrival** — the era hits the senses: the smell, the language, the danger of not knowing how to pay, dress, bow. The hero's knowledge of "history" is partial and often wrong.
2. **Intervention** — the hero acts: saves someone, steals something, stops (or causes) an event. The Director decides, from the campaign's causality preset, whether the past bends, resists, or splits.
3. **Ripple** — the consequence arrives somewhere unexpected: a home era that is subtly different, a person who now was never born, an agency that noticed, a version of the hero who got there first.
4. **Closing the loop** — the hero reconciles cause and effect: restores, accepts, or chooses a new present. A good loop ends with "it was always going to be you."

**Key discipline:** **decide the causality rules at genesis and never cheat them.** If the past is fixed, changes fail in ways that fulfil history. If it is mutable, every change sticks. If it branches, the old present still exists somewhere. The player solves puzzles against a consistent law of time.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Fixed points and the true chain | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Write the era's fixed points and the real causal chain here ("the fire of day 220 is set by the hero's own lantern"). Never shown. The Director checks it before resolving any intervention. |
| A changed past = a branch | `branches.md` BRANCH-01, BRANCH-02, kind `what-if`; `STATE.active_branch` | Under the `branching` preset, a major change forks a `what-if` branch. Old-present facts are preserved-inert (BRANCH-01): no NPC in the new present remembers them. Supersession is branch-scoped (BRANCH-02): `alive [T0412 @main]` and `never born [T0860 @what-if-1]` coexist. |
| What crosses with the traveller | `branches.md` BRANCH-03 `carry: hero-memory \| nothing \| item:<id> \| bond:<npc>` | The traveller remembers the old present; the world does not. A carried photograph or a scar is an `item:` or `bond:` carry, decided once at the fork. |
| The home era keeps running | `timelines.md` TIME-01, TIME-02; `GM_SECRET.md ## Timelines`; `STATE.live_timeline` | When the home era advances while the hero is away (a rescue team waiting, a dying patient), register the visited era as a timeline with its own `rate` and `day_cursor`; the return is the `join` (TIME-02 reconcile). Only `STATE.live_timeline` takes player turns. |
| Dates you can do math on | `absolute_day`, `world_date`; `living-world.md` C3 | Keep each era's dates on one `absolute_day` axis so "forty years before the hero's birth" is arithmetic, not guesswork. Ages update from it. |
| School history vs real history | `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false`; class `character-known` | The hero's history knowledge begins as `known` or `rumor` (the textbook, the legend). When the past proves it wrong, the row goes `false` under `[Tnnnn]`. Foreknowledge is the hero's alone; locals never share it. |
| Paradox pressure | `GM_SECRET.md ## Story fronts` (`clock`, `next`) | One front tracks the cost of meddling (`front:the-correction`, `front:agency-sweep`). Each anachronism ticks it; at maturity the timeline (or its police) pushes back. |
| Period mentality | `living-world.md` C4 | Locals reason as their century does. The hero's modern values do not retroactively reshape the era; the setting pushes back. |

---

## NPC Emphasis

- **Locals are the protagonists of their own time.** They are not props for the tourist. A medieval miller has opinions, debts and a daughter's wedding to fund; the hero's arrival is an intrusion into a life.
- **People notice the anachronism.** The wrong coin, the wrong vowel, perfect teeth. Record what an observer saw as their `suspected` belief in `KNOWLEDGE.md`, never as certainty. Witches, spies and madmen are what eras call strangers.
- **The ancestor problem.** Meeting one's own forebears, or the person whose death made the hero's world possible, is the genre's heaviest scene. Let feeling carry it; never resolve it with a mechanic.
- **Other travellers exist** (if the preset allows): an agency that patrols, a rival who wants a different present, an older version of the hero with a warning they cannot give straight.
- **Real historical figures** may appear in the background, treated seriously and never sexualised, never cleaned of their real crimes, never made into mascots for real hate. Keep the leading cast original.

---

## Optional Presets

```
time_causality: fixed   # or: mutable | branching
```

- **`fixed`** — the past cannot be changed; every attempt fulfils it. Play is a puzzle of how. Tragic and elegant; paradox is impossible, irony is constant.
- **`mutable`** — one timeline, and changes overwrite it. The home era the hero returns to is different, and only the hero remembers the old one. High stakes; the paradox front matters most here.
- **`branching`** — changes fork a new branch (`branches.md`, kind `what-if`). The old present still exists, preserved-inert and unreachable without great cost. Lets heroes build a better world without erasing anyone — but they can never go home.

**Rating ceiling.** At `standard`, history is real and dangerous: plague carts, a public hanging seen from the crowd, a battle with blood and the screaming of horses, a romance with someone who will be dead for two hundred years by the hero's birth. At `mature-18`, time-travel goes as far as history did — a siege's end shown street by street, the traveller tortured by an inquisition that thinks they are a demon, executions by period method and their aftermath, plague bodies, slavery seen from inside without softening, a traveller who murders a child's future killer and must live with it (no harm to the child on the page), the hero's own corpse found in the wrong century, and an affair across centuries played to the door and faded per `integrity.md §7`. Real atrocities are shown through what they did to people, never glorified. No real-world weapon, explosive or poison recipes, however "anachronistic" the knowledge.

---

## Tropes to Embrace and to Avoid

**Embrace:** the bootstrap loop the hero closes without knowing, the note in the hero's own handwriting, the person saved who becomes the problem, the home era that is wrong in one small way, the agency that cleans up messes, the farewell to someone who stays in their century.

**Avoid:** causality rules that change to suit the plot, a modern hero smugly "fixing" a culture, history as a theme park, unlimited do-overs, and locals who conveniently already know what the hero means.

---

## Example: Soft Move vs. Hard Move

**Soft move (resistance, `fixed`).** The hero tries to warn the cathedral warden about the fire on day 220. The warden laughs and moves the lantern store — to the north chapel. The `GM_SECRET.md` hidden fact reads "the fire begins in the north chapel." The Director notes the irony, says nothing, and the hero's `KNOWLEDGE.md` row "the fire started in the nave" stays as it is. For now.

**Hard move (consequence, `mutable`).** The hero saves the young printer from the riot. Back home, the hero's sister has a different surname and does not recognise the photograph on the hero's wall. The `front:the-correction` clock advances two steps, the old present's facts are superseded under `[Tnnnn]`, and a woman in a grey coat is waiting at the hero's door: "You've been busy. Sit down."

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `literary` | Each era needs a strong sensory frame; literary suits the tragic `fixed` games. |
| `scene_length` | `standard` | Room to arrive, notice and be noticed. |
| `content_rating` | `standard` | Real history with real blood. `mature-18` for inquisitions, sieges and slavery on the page (see Rating ceiling); sexual content fades per `integrity.md §7`. |
| `canon_policy` | locked facts cannot be reopened | Fixed points must stay fixed; this is what makes the puzzle fair. |
| `tracks` | `{ paradox: 6 }` | A visible measure of how much the timeline is straining. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `branches.md` — BRANCH-01..04, `what-if` and `timeloop` kinds, carry-over at the fork.
- `timelines.md` — TIME-01 independent advancement, TIME-02 join, `STATE.live_timeline`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses and classes.
- `living-world.md` — C0 forward motion, C3 time and age, C4 genre mentality.
- `integrity.md` — §7 content rating and the fade.
- Related lenses: [`regression.md`](./regression.md), [`alt-history.md`](./alt-history.md), [`science-fiction.md`](./science-fiction.md), [`mystery.md`](./mystery.md).
