# Mafia Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: mafia` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The mafia lens tunes Director emphasis for campaigns centered on organized-crime families, loyalty codes, territory, and the cost of the life. It centers on three core hooks: **`trust` axis as primary (betrayal)**,  **`obligation` + `vice` Dependencies gating access to family business**, and **a `heat` story-front** tracking law-enforcement pressure. It reinforces existing rules (C2, C4 genre mentality) with crime-family-specific pacing for favor-debt cycles and the progressive moral erosion of loyalty tests. No new mechanics; violence intensity is governed by `content_rating` (at `mature-18`: graphic, on the page), while sexual content always fades per `integrity.md §7`. No behavior widens that fade.

---

## Pacing

The mafia lens structures campaigns by **loyalty tests and betrayal thresholds**, not linear plot beats. Build pressure through escalating moral choice:

1. **Initiation** — the hero is drawn into the family (born into it, recruited, or forced in). They learn the code: silence, obedience, loyalty to the hierarchy. The code is explicit.
2. **First test** — a small order (deliver a message, collect a debt, warn a rival) that forces the hero to choose the family over a personal loyalty or their own conscience. The hero passes or fails; either way, they are marked.
3. **Escalating pressure** — each order is more costly. The hero must choose between a personal loyalty and a family obligation, or between two conflicting obligations within the family itself. A debt is called in. A rival makes a move. The hero's position solidifies or destabilizes.
4. **Reckoning** — the hero acts: they betray, they double down, they try to escape, or they preserve a code in the face of extinction. The choice has permanent consequences.

**Key discipline:** every order is a choice that *closes a door and opens a darker one*. The hero's internal calculus shifts across turns as their thresholds for what they will do steadily lower. By mid-campaign, actions the hero would have refused early feel routine. That erosion *is* the story.

---

## Engine Hooks

This lens leans on trust-axis betrayal, obligation/vice Dependencies gating access, and a heat story-front. Concrete mechanics:

| Hook | Tuning |
|---|---|
| **`trust` axis as primary** | The hero's relationship to family members tracks on the `trust` axis (−1..1). Betrayal (real or suspected) drops trust sharply. An order that requires the hero to hurt someone they trust tests whether trust holds or shatters. Family members with `trust` ≥ 0.5 are allies; below 0.5 are liabilities or rivals. Track trust edges carefully; each member's loyalty is a tactical position. |
| **`obligation` + `vice` Dependencies** | Who-knows-family-business is gated by Dependencies. An NPC with `obligation:high` to the boss knows the boss's secrets; an NPC with `vice:high` (e.g., gambling debt, substance dependency) is under the family's control via that vice. Dependencies are *secret at genesis* (held in `GM_SECRET.md` as concealed edges) and revealed on `[Tnnnn]` when the hero discovers them in-fiction. This models the family's leverage: they know dirt on their own; the hero must learn it. |
| **`heat` story-front** | Required: a front in `GM_SECRET.md` tracking law-enforcement pressure (e.g., `front:fbi-investigation`, `clock: 0/6`, `tag: —`). Advances per exposure: a robbery, a witnessed deal, a turncoat informant, surveillance, media attention. Heat reaching max forces action: federal indictment, RICO prosecution, forced relocation, or war with a rival family. The hero's actions can tick heat up (risky move in public) or down (a family clean-up, eliminating a loose mouth). Heat is the external pressure that forces internal reckoning. |
| **C4 crime-code mentality** | All NPCs in the family operate under explicit code: honor (debts are sacred), silence (omertà — the family comes before law/friends/outsiders), loyalty (hierarchy is absolute). An NPC acting *against* their code is either desperate (C2d desperation, need axis high) or plotting betrayal. Respect that the code is coherent and held sincerely; NPCs are not villains, they are constrained by oath. |

---

## NPC Emphasis

Family members and rivals carry weight disproportionate to their appearance. Per C2, C2d, and C4:

- **The boss is bound by their own code.** The boss enforces code consistently; their orders flow from logic the hero must learn to understand. They may be ruthless, but they are not arbitrary. Respect and obligation axes both matter; a boss who is feared but not respected is vulnerable to mutiny. A boss who inspires both fear and respect holds power through loyalty, not just threat.
- **Crew members are brothers, but ambition divides them.** Affection with crew is genuine and fragile. A loyal soldier from yesterday becomes a rival tomorrow if position shifts or a better offer arrives. Betrayal is possible from anyone; it is what makes the life dangerous. Track trust carefully; never assume permanent loyalty.
- **Desperation creates liability.** A crew member with `need: material` (money debt) or `need: emotional` (family member in danger) becomes a lever. The family may exploit their need or protect them; either choice is a play for loyalty. C2d addiction/vice arc applies: a member spiraling into vice becomes unreliable, then dangerous, then disposable. These arcs unfold over many turns.
- **The civilian connection is the weak point.** If the hero has family, friends, or lovers outside the life, the family's awareness of them is leverage. The hero will sacrifice territory before sacrificing a civilian loved one — and the family knows this. An order to harm a civilian loved one is an ultimate test: comply and the hero is fully made; refuse and the hero is finished.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
mafia_code: strict   # or: pragmatic | honor-bound
```

**`strict`** — the family code is absolute and non-negotiable. Violations are punished harshly and visibly (demotion, beating, death). The hero is constantly aware of the rules and their enforcement. No exceptions, no mercy. Suitable for campaigns where the family is a tight hierarchy. Difficulty: the hero's choices are constrained; rule violations have immediate consequences.

**`pragmatic`** — the family survives first; code is secondary. Rules bend if necessary. The boss makes exceptions if loyalty has been proven or profit is high. More moral gray area; the hero can sometimes negotiate or find loopholes. Suitable for campaigns where the family is a business as much as a culture. Difficulty: the hero must learn which rules bend and which do not; the cost of miscalculation is high.

**`honor-bound`** — the family's code is a personal honor system. Loyalty is sacred; betrayal is *unforgivable*. The code itself is the identity of the family — not law, not profit, but *who we are*. Suitable for campaigns where the family is defined by a historical code (an old Sicilian family, a tightly-knit crew with decades of history). Difficulty: the hero's choices have moral weight; violations damage the family's identity, not just its rules.

All three presets follow the same KNOWLEDGE gating (secret Dependencies) and heat front mechanics; the difference is how strictly the code is enforced and whether exceptions exist.

**Rating ceiling.** At `standard`, the life is bloody: a beating in an alley, a body in a trunk, a hit shown in the instant it lands. At `mature-18`, mafia delivers what the genre is known for, on the page — torture in a meat locker to find the rat, executions in the back of the car, a made man's hands broken with a hammer for skimming, bodies taken apart for disposal, a rival's family massacred at a christening, drug dens, extortion and protection rackets crushing ordinary people, strong profanity and slurs in gangsters' mouths only, and the mistress-and-wife double life played to the bedroom door and faded per `integrity.md §7`. Trafficking and sexual violence may exist as the rival's backstory or the hero's line not to cross — offscreen, with weight, never eroticised. No drug synthesis or weapon recipes.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **RELATIONSHIPS.md** (`state-files/world-and-belief.md`) — trust axis primary for family loyalty; fear, respect, obligation also track. Affection with crew is possible and real; betrayal damages affection but may not eliminate it.
- **Dependencies** (`state-files/world-and-belief.md`) — obligation-type (family oath, family debt) and vice-type (addiction, gambling) are the family's leverage. Secret Dependencies in `GM_SECRET.md` until revealed in-fiction.
- **Story fronts** (`state-files/engine-ledgers.md`) — heat front is required. Advances per exposure; max triggers external crisis (indictment, rival war, forced action).
- **C4 genre mentality** (`living-world.md`) — crime-code worldview. All NPCs operate under oath to the family; the code is coherent and held sincerely.
- **C2d desperation** (`living-world.md`) — addiction/vice arcs and high-need scenarios apply. A crew member spiraling into desperation becomes unreliable, then a liability, then a target.
- **content_rating** — violence is governed by content_rating (`standard` = bloody but brief; `mature-18` = graphic torture and executions). Organized-crime violence is subject to the same rating line as any violence. Sexual content fades-to-black regardless of rating per **integrity.md §7**.

---

## Example: Loyalty Test

**First test (the choice that changes everything):**
> Your boss looks at you across the table. "The kid in the west-side crew — he's moving product on our territory without permission. He has to be dealt with." You know who he means. You taught him to drive when he was seventeen. His mother sent you a gift basket at Christmas two years ago. You also know that refusing this order is impossible. Your refusal costs you standing, or costs you more. So you nod. That night you do it with a wire in the back seat of his own car, and he kicks the windshield out before he stops. The weight of that nod is the engine of the story. You have passed your first test. You are no longer an outsider; you are made.

**Escalating pressure (each order closes a door):**
> The second order is easier. You do not hesitate. The third order involves someone from your neighborhood. The fourth involves someone who trusts you. By the fifth order, the person you are being asked to harm feels like a detail, not a human. That is when you realize: the orders are not getting worse. *You* are getting worse. The family is not changing you; you are changing yourself to fit the family. That is the real terror — not what they ask you to do, but what you become willing to do.

The lens guides the Director to track the hero's moral erosion across turns, making each choice visible and cumulative.

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` or `literary` | Terse, loaded dialogue; subtext over exposition; sound carried in prose (D5.1). |
| `scene_length` | `standard` | Sit-downs and quiet threats need room; the violence is brief and sudden. |
| `content_rating` | `mature-18` | Torture, executions, body disposal and moral collapse on the page (see Rating ceiling); sexual content always fades per `integrity.md §7`. |
| `tracks` | `{ heat: 6 }` | Law-enforcement pressure as a visible clock (mirrors the `heat` story-front). |
