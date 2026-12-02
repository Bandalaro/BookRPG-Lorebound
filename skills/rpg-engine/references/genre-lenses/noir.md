# Noir Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: noir` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The noir lens covers the **hard-boiled city**: rain on neon, a protagonist with one good quality left, a client who lies from the first line, and a corruption so deep that solving the case changes nothing except the protagonist. It leans on **`RELATIONSHIPS.md` axes pulling against each other** (affection climbing while trust falls — the fatale), **`KNOWLEDGE.md` statuses where lies are the currency** (`false` rows the hero believed), **the protagonist's own `vice` Dependency**, and **a city-rot story front** that the hero can slow but never stop.

**How it differs from its siblings.** *Noir* is about **desire and complicity**: the mystery is the excuse, the moral fall is the story, and the city wins. *Detective-fiction* ([`detective-fiction.md`](./detective-fiction.md)) is about **the deductive chain** — the solution is airtight and it matters. *Mafia* ([`mafia.md`](./mafia.md)) is about **life inside a family** and its code; noir's hero is an outsider the families use and discard. *Police-procedural* ([`police-procedural.md`](./police-procedural.md)) trusts the institution enough to work through it; noir knows the institution is bought.

---

## Pacing

Noir runs on **the job → the hook → the frame → the bill**:

1. **The job** — someone walks in with a simple request (find a husband, deliver a case, look the other way once). The pay is too good. The hero takes it anyway.
2. **The hook** — the fatale, the money, or the hero's own vice pulls them past the point where walking away was free. The first body turns up. The client's story stops adding up.
3. **The frame** — the hero learns they were hired *because* they would fail, or be blamed. Cops, the press and the people who own both close in. Every ally has a price someone else already paid.
4. **The bill** — the truth comes out and the powerful mostly walk. The hero keeps one thing — a life saved, a name cleared, their own self-respect — and pays for it with something else.

**Key discipline:** the city's victory comes from the **choices the hero makes and the fronts that mature**, never from rigged dice. A clean roll lands clean (`resolution.md` §3 degrees — partial is not the default). Noir's cost lives in what the hero *chose* to trade, not in a tax on every success.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The fatale (or homme fatal) | `RELATIONSHIPS.md` axes `affection`, `trust`, `fear` | The genre's signature edge: the hero's `affection` toward the fatale rises while their `trust` stays low or falls. Move axes only from committed witnessed events (~0.15 max per event). The fatale's own edge back to the hero is directed and may be real — or a performance. Keep both readings alive until play decides. |
| Lies as currency | `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false`; class `actor-known` | Every NPC tells the hero a version. Record what the hero was told as `suspected`; when a lie breaks, the row goes `false` under `[Tnnnn]`. The real story sits in `actor-known` rows the hero has to pry loose. |
| The client's real game | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Write the true reason the hero was hired here at genesis (the patsy, the bait, the alibi). The Director never leaks it; the hero digs it out. |
| City rot | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | One standing front is the corruption itself (`front:the-cleanup`, `front:election-fix`). The hero's exposures slow it; it still matures at `>= max` unless broken at its root — usually at a ruinous personal price. |
| The hero's vice | `RELATIONSHIPS.md ### Dependencies` type `vice`; `living-world.md` C2d | Drink, pills, cards, an old debt. Recorded like any `vice` dependency on a supplier; C2d's pacing applies. Enemies learn the lever and pull it. |
| Owned people | Dependencies types `material`, `obligation`, `informational` | Cops on the take, a reporter with a mortgage, an informant who sells to both sides. Keep the edges secret in `GM_SECRET.md` until the hero discovers them in fiction. |
| City mentality | `living-world.md` C4 (modern/crime: cred, turf, loyalty codes, risk/reward) | NPCs reason from street sense, not justice. Nobody helps for free; honesty reads as weakness or a con. |
| The voice | `narration_style: noir`; `prose-craft.md` D5.1, D2, D4 | Terse, sardonic, first-person or close third. Sound lives in the prose (rain, a jukebox through a wall), never lettered SFX. Subtext carries every conversation (D4). |

---

## NPC Emphasis

- **The fatale has an agenda that makes sense.** She (or he) is trapped, ambitious, or surviving a worse man; the seduction is a tool, not a personality. Give them a plan that works without the hero — the hero is a piece, maybe a favourite one. Per C0, they always make a move.
- **Cops come in three kinds:** bought, tired, and the one honest one who will get killed or transferred for it. Never let the honest cop solve the case for the hero.
- **The rich are untouchable on paper.** They speak softly, pay in favours, and never hold the gun. Reaching them costs the hero allies, money or safety — never just a roll.
- **Informants and small fry are human.** The bartender, the shoeshine kid's older sister, the hophead piano player — each wants out of something. A hero who burns them for information carries it.
- **Nobody is innocent, almost nobody is evil.** Everyone has a reason and a price. The villain at the bill is often the person who most loved the city as it was.

---

## Optional Presets

```
noir_city: classic   # or: neon | rural
```

- **`classic`** — 1940s-style: fedoras, trench coats, payphones, the war still in everyone's eyes. Corruption is personal and local; the machine is a mayor, a chief, a club owner.
- **`neon`** — modern or near-future rot: surveillance, crypto ledgers, private security, a city run by a development company. The same arc with better cameras and worse privacy (pairs well with [`cyberpunk.md`](./cyberpunk.md) themes without its tech focus).
- **`rural`** — small-town noir: a sheriff who owns the county, a motel, a marriage gone bad, a car in the lake. Fewer suspects, everyone related, no anonymity.

**Rating ceiling.** At `standard`, noir is grim and adult in mood: a body in the rain with a bullet in it, a beating in a parking garage, a kiss in a stairwell that the hero knows is a mistake. At `mature-18`, noir delivers what the genre is known for, on the page — a woman's face ruined with acid as a message, a man tied to a chair and worked over with pliers for a ledger's location, bodies in the bay with their hands cut off, junkie informants sweating through withdrawal, crooked cops beating a confession out of the wrong man, strong profanity and slurs in thugs' mouths only, a hero who frames an innocent to save someone he loves, and the fatale's seduction in a rain-streaked office written right to the door — then the fade per `integrity.md §7`, and the morning-after lie. Sexual violence may exist as a victim's backstory or the villain's history, offscreen and never eroticised. Poisons and drugs are named and their effects shown; never a usable dose or recipe.

---

## Tropes to Embrace and to Avoid

**Embrace:** the client who lied in the first sentence, the fatale who was telling the truth about one thing, the friend on the force who sold the hero out to keep his pension, the hero's office ransacked, the case that ends with the guilty rich man at the opera, rain as a constant, the hero choosing the smaller decent act when the big one is impossible.

**Avoid:** a fatale who is only a seductress with no plan, a city that rewards virtue, a big-reveal courtroom win that cleans up the town, cartoon gangsters, rigging rolls to make the hero lose, and fade-outs placed earlier than the actual sexual line (a kiss, a confession and a grieving embrace are written at full craft).

---

## Example: Soft Move vs. Hard Move

**Soft move (pressure).** The hero's old partner, now a lieutenant, drops by the office with a bottle and no warrant. "Friendly advice. The Varrow girl's sister isn't missing. She's on a boat. Drop it." He leaves the bottle. The Director notes the visit; the `front:the-cleanup` clock does not move — yet. The hero's `trust` toward the lieutenant is still high. Nothing has been proven.

**Hard move (consequence).** The hero pushes. Two nights later the informant who gave up the boat's name is fished out of the canal, fingers broken one by one. The front advances, the hero's `KNOWLEDGE.md` row "the lieutenant is clean" turns `false` under `[Tnnnn]` when the hero finds the lieutenant's car registered to the shipping company, and the fatale calls from a payphone at 3 a.m.: "They know you know. Come get me or don't."

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `noir` | The genre is the voice: terse, sardonic, sound in prose (D5.1). |
| `scene_length` | `standard` | Long conversations full of subtext; violence short and sudden. |
| `content_rating` | `mature-18` | Torture, mutilation, addiction, police brutality and a moral fall on the page (see Rating ceiling); sexual content fades per `integrity.md §7`. `standard` works for a lighter, mood-first noir. |
| `tracks` | `{ heat: 5 }` | How close the people who own the city are to deciding the hero is a problem. |
| `mortality_mode` | `STANDARD_RISK` | Noir heroes get shot; the threat must be real. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes and `### Dependencies` (`vice`, `informational`), `KNOWLEDGE.md` statuses and classes.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `living-world.md` — C0 forward motion, C2d desperation and addiction, C4 genre mentality.
- `prose-craft.md` — D2 senses, D4 dialogue and subtext, D5.1 sound in noir style.
- `resolution.md` — §3 degrees of success (a clean result lands clean).
- `integrity.md` — §7 content rating and the fade.
- Related lenses: [`detective-fiction.md`](./detective-fiction.md), [`mafia.md`](./mafia.md), [`police-procedural.md`](./police-procedural.md), [`crime-heist.md`](./crime-heist.md), [`psychological.md`](./psychological.md).
