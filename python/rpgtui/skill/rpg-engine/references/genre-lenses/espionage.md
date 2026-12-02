# Espionage Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: espionage` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The espionage lens tunes Director emphasis for spy fiction and thrillers: false identities, handlers and assets, information as currency, and the slow poison of not knowing whom to trust. It leans on the `trust` axis, the `KNOWLEDGE.md` status ladder (`suspected` / `rumor` / `false` versus `confirmed`), `informational` Dependencies, and a hidden burn-clock front. No new dice, no new state, no core-loop change. Violence stays governed by `integrity.md` §7.

---

## Pacing

Espionage runs on a **cover → contact → exposure → burn** cycle, repeated at rising stakes.

1. **Cover** — the hero is inside a false identity or a legitimate role with a secret purpose. Establish the daily routine, the people who believe the cover, and the one small lie that is already straining.
2. **Contact** — a handoff, a meeting, a message through a dead drop. Scenes are quiet, procedural, and tense because of what could go wrong, not what does. Tradecraft (checking a tail, choosing a route, reading a room) is the action.
3. **Exposure** — something slips: a face recognised, a story that does not add up, a source who asks one question too many. The hero must act on incomplete information, or choose which truth to protect.
4. **Burn** — a cover, an asset or a source is lost. The Director spends the loss: someone is compromised, an operation closes, a handler offers a reassignment that smells like a purge.

**Key discipline:** information is the only real currency. Every scene should end with the hero knowing something new *and* not knowing whether it can be believed. A clean, certain win is rare and should feel earned.

---

## Engine Hooks

| Hook | Tuning |
|---|---|
| **`trust` axis as a resource** | `RELATIONSHIPS.md` `trust` is spent and earned like money. A handler with high `trust` shares more; an asset with low `trust` lies by omission. Lower `trust` on every unexplained absence or contradiction. Never change it from prose alone; commit the axis change by `[Tnnnn]`. |
| **KNOWLEDGE status ladder** | `KNOWLEDGE.md` carries `status: confirmed \| known \| suspected \| rumor \| false`. Intelligence arrives as `rumor` or `suspected` and only becomes `confirmed` through a second source. Planted disinformation is a `false` row the hero holds as true. Who knows what is the whole game; honour the per-owner split. |
| **`informational` Dependencies** | In `state-files/world-and-belief.md` Dependencies, `informational` is a valid `type:strength`. An asset that depends on the hero for protection, or a handler who depends on one source for access, creates leverage in both directions. Keep these edges secret until the hero discovers them in-fiction. |
| **Burn-notice story front** | A front in `GM_SECRET.md` such as `front:cover-unravelling` (`clock: 0/6`, `tag: —`). Advances on near-misses, contradictions in the cover story, a hostile service closing in. At max the cover is blown or the hero is recalled. The hero's choices can tick it up (a careless meeting) or down (a convincing cover event). |
| **Hostile-service front** | A second front for the opposing agency (`front:counter-intel`) moving on its own cadence per `state-files/engine-ledgers.md` Story fronts. It does not wait for the hero; it closes a net a step at a time. |

---

## NPC Emphasis

Per C2 and C4, every NPC in this genre holds a stake and a secret.

- **Handlers are people with careers.** They protect the operation, sometimes at the hero's expense. Give them a `drives` value (the mission, their own promotion, a lost agent they will not repeat) and let it surface in what they leave unsaid.
- **Assets are not tools.** A source has fear, family, and a price. An asset under high `need: emotional` or `need: material` pressure (C2d) is a candidate to be turned, to panic, or to sell out. Make them sympathetic enough that burning them hurts, and let burned assets die badly where the hero hears of it.
- **Opposite numbers are mirrors.** The counter-intelligence officer is competent, patient, and not a villain. Shared respect with an enemy is better drama than clean hatred.
- **Everyone has a legend.** NPCs maintain their own covers. The Director may reveal at the right beat that an ally was never what they claimed, but only if the clues were left on the table; never manufacture a counter to player success.
- **Loyalty is conditional.** Betrayal should be foreshadowed through `trust` and `KNOWLEDGE` mismatches, never sprung from nowhere.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field, before `LOCKED: true`):

```
espionage_tone: cold-war   # or: modern-thriller | caper
```

- **`cold-war`** — slow, grey, bureaucratic. Moral compromise is the price of every success. Many scenes are conversations; the climax is often a decision, not a firefight.
- **`modern-thriller`** — faster, technological, higher body count. Surveillance, data and extraction scenes dominate; the front clock runs shorter. At `mature-18`: black sites, kill teams, a family used as leverage, the hero torturing for a location and finding out it was the wrong man.
- **`caper`** — stylish and lighter. The cover is a performance, betrayals are reversible, and the plan going wrong is half the fun.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `trust` axis, `KNOWLEDGE.md` statuses, `informational` Dependencies.
- `state-files/engine-ledgers.md` — Story fronts (burn-notice and hostile-service clocks).
- `living-world.md` — C2 NPC autonomy, C2d desperation override (turned assets), C4 genre mentality.
- `integrity.md` — information-spill rules; §7 for violence and sexual content.
- `resolution.md` — action resolution for tradecraft checks.
- Related lenses: [mafia.md](mafia.md), [detective-fiction.md](detective-fiction.md), [political-intrigue.md](political-intrigue.md).

---

## Example: Soft Move vs. Hard Move

**Soft move (a crack in the cover):**
> The man at the next table orders in your language, flawless, without an accent. You ordered in the local dialect. He has not looked at you once, and that is the thing you cannot stop noticing.

**Hard move (the burn):**
> The courier does not come. At the safe house, your key turns easily in a lock that should have been changed. On the table, your own passport, the one from the lining of a coat you left a continent away.

The soft move plants a doubt the player can chase or ignore. The hard move lands only after that doubt has had time to grow: the world was already closing in.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` or `literary` | Subtext, spare dialogue and sensory tradecraft detail suit restrained prose (D5.1). |
| `scene_length` | `standard` | Meetings and tails need room; violence is brief and consequential. |
| `content_rating` | `standard` | Standard: a garrotte in a stairwell, a source found floating, blood on the tradecraft. `mature-18` delivers the genre's dark core in full: enhanced interrogation and the body it leaves, a turned asset executed in front of the hero, wet work done up close, honey-traps and seduction as tradecraft (the scene fades per `integrity.md §7`), and a service that discards its own people. Poisons and devices stay fictional, never a method. |
| `tracks` | `{ cover: 6 }` | A visible cover-integrity track mirrors the burn-notice front. |
