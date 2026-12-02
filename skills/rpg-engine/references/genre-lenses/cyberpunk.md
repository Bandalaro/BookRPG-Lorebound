# Cyberpunk Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: cyberpunk` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The cyberpunk lens covers **high tech, low life**: megacorporations that outrank governments, street-level survivors, augmentation with a bodily and moral price, and data as the real currency. It leans on **`FACTIONS.md` and the reputation meter** (street rep versus corp standing), **`### Dependencies` of type `material` and `vice`** (debt, chrome and drugs as leashes), **`KNOWLEDGE.md` statuses** (data is power only if you know who knows), and **`GM_SECRET.md ## Story fronts`** (corporate programs that advance in the dark). No new mechanics.

It sits beside [`science-fiction.md`](./science-fiction.md) (idea-driven futures, tech consequence); this lens is the **gritty, personal, street-level** slice: the cost falls on a body and a rent bill.

---

## Pacing

Cyberpunk runs on **gig → blowback → debt → crack**:

1. **Gig** — a job from a fixer: steal, find, smuggle, protect. Short, specific, paid in cash or favours.
2. **Blowback** — the job touched something bigger. A corp notices; a contact is burned; the payload is not what was described.
3. **Debt** — the hero patches up: a ripperdoc, a loan, a favour. Each fix tightens a leash.
4. **Crack** — the hero gets a chance to break the pattern: expose the program, sell out, burn it down, disappear. No option is clean.

Neon, rain and noise are texture, not plot. The Director keeps the world dense and indifferent: the city does not care about the hero's plan, and every shortcut has a toll.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Corp vs street standing | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each corp, gang and fixer network is a faction with its own meter. Corp rep opens doors and closes alleys; street rep does the reverse. REP-02's daily cap makes reputations slow to rebuild. |
| Chrome and debt as leashes | `### Dependencies` in `state-files/world-and-belief.md` (`material`, `vice`) | A hero with augments on credit has a `material` Dependency on the clinic or corp; a stim habit is `vice`. Secret ones (a back-door in the implant) stay in `GM_SECRET.md ## Hidden facts` until discovered. |
| Corporate programs as clocks | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | A "district clearance", a product launch, a purge — each is a front ticking in the dark. Exposure and sabotage tick it down; hero noise ticks it up. |
| Data as currency | `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false`; `RELATIONSHIPS.md` `obligation` axis | A secret has value only as a `known` item someone will pay for. Selling it creates an `obligation` edge; leaking it moves other NPCs' beliefs. |
| Augmentation cost | `CHARACTER.md ## Weaknesses`, `## Equipment / resources`, `## Skill tree`, `advancement_costs` | Each augment is a gear / ability row with a matching `## Weaknesses` entry (maintenance, glitch, rejection, a kill-switch). The upgrade is real; so is the cost. |
| Stress and the body | `CAMPAIGN.md` `tracks` (`health`, `stress`) | Use `stress` for cyber-psychosis pressure: overclocking, noise, loss of self. |
| Shopping and haggling | `systems-trade-party.md` SHOP-01..04, HAG-01..03 | Black-market prices swing with rep; a hated rep means fakes and refusals. |

---

## NPC Emphasis

- **Fixers are middle-men with their own agenda.** A fixer's cut is never only money; they trade in who owes whom. Voice with a smooth, transactional tone.
- **Corp people are polite and total.** A corp exec does not shout; they offer. The threat sits behind a contract clause, per C4's genre mentality.
- **Street allies are short on time.** Crew members have `need` pressure: rent, a sibling's medical bill, a habit. Per C2d, desperation overrides loyalty at a price.
- **Ripperdocs are moral mirrors.** A good one warns about what the augment will cost; a cheap one does not.
- **AIs and netrunners think differently.** Keep their speech patterns distinct; an AI's "kindness" has a logic the hero cannot audit.

---

## Optional Presets

```
cyberpunk_grit: street   # or: corporate | post-human
```

- **`street`** — gangs, fixers, rent. Stakes are personal and local: a kneecapping over a debt, a friend found in a bathtub of ice with the kidneys gone.
- **`corporate`** — the hero is a corp asset or a defector. Stakes are legal, political and contractual, enforced by wetwork teams and memory wipes.
- **`post-human`** — augmentation has blurred the human line; identity and consent are the central questions. Body horror is on the table: flesh rejecting chrome, a mind overwritten, a self sold piece by piece.

---

## Tropes to Embrace and to Avoid

**Embrace:** the job that goes wrong, chrome with a catch, the burned contact, a neon-lit moral grey, the hero doing something unforgivable for rent, small human moments inside a huge machine.

**Avoid:** a hero who beats a corporation by shooting its logo, tech as a free power-up, and style with no cost. Do not let "hacking" become a magic word; it is a job with traces, tools and a price.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero's new cybereye is a bargain. The Director shows a clinic receipt that mentions "firmware licence, recurring" and a cheerful tech who does not meet the hero's eye. The leash is visible but not yet tight.

**Hard move (consequence).** Two weeks on, the licence lapses; the eye goes grey in the middle of a gig. The hero now has a `material` Dependency on the clinic, a `stress` tick, and a decision: pay, steal the key, or go back to flesh. The move is committed and shown; the hero chooses.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` | Clipped, wet, ironic; sensory neon and noise. |
| `scene_length` | `standard` | Gigs are tight; the aftermath needs breathing room. |
| `content_rating` | `mature-18` | The genre's home rating, used fully: chrome ripped out of living bodies by organ-leggers, cyber-psychos turning a bar into an abattoir, corp black-ops clearing a block, braindance snuff, stim addiction and withdrawal shown raw, bodies sold by the hour, street profanity. Sex-work and seduction are part of the city's economy; scenes fade per `integrity.md §7`. Drugs and hacks stay fictional, never a recipe. |
| `tracks` | `{ health: 5, stress: 5, heat: 6 }` | Body, mind and corp attention as visible meters. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — Dependencies, `KNOWLEDGE.md`, `RELATIONSHIPS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts`, `## Hidden facts`.
- `systems-trade-party.md` — REP, SHOP, HAG. `living-world.md` — C2d desperation, C4 genre mentality.
- `integrity.md` — content rating and the fade-to-black rule.
- Related lenses: [`science-fiction.md`](./science-fiction.md), [`mafia.md`](./mafia.md), [`seinen.md`](./seinen.md), [`crime-heist.md`](./crime-heist.md).
