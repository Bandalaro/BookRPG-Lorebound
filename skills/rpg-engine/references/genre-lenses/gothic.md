# Gothic Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: gothic` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The gothic lens tunes Director emphasis for campaigns of decaying grandeur, family secrets, and a past
that will not stay buried. It is **not** horror: read [`horror.md`](./horror.md) first, then note the
difference. Horror builds dread toward an encounter with a threat; gothic builds **atmosphere toward a
revelation**, and the revelation is usually about a person or a lineage, not a monster. Beauty and
dread share every scene. It leans on the **KNOWLEDGE split**, **`GM_SECRET.md`**, **JOURNAL/CHRONICLE
recall** and **prose craft D2.1 / D5.1**. No new dice, no new state, no core-loop change.

---

## Pacing

Gothic is a **slow-burn descent**: arrival → habituation → disclosure → reckoning.

1. **Arrival** — the hero enters the house, estate, village or inheritance. Establish grandeur and
   decay together: gilt peeling, a portrait gallery with one gap, a locked wing. Nothing is wrong yet,
   but everything is *old*.
2. **Habituation** — routines form (meals with the family, the housekeeper's rounds). Soft moves:
   a detail repeats, a story is told two ways, a servant avoids one room. Scenes run long; the
   pause is a beat (D3 in `prose-craft.md`).
3. **Disclosure** — a piece of the past surfaces: a letter, a ledger, a name scratched from a tomb.
   Each disclosure re-colours earlier scenes. Hard moves are *revelations*, not attacks.
4. **Reckoning** — the secret is confronted. Someone must choose between the family and the truth.
   The house may fall, be freed, or claim another generation.

**Pace by accumulation:** the Director knows the secret from the start (`GM_SECRET.md`) and feeds it
out in at least three layers, each recontextualising the last. The dread is dramatic irony of the
*past*: the player senses the shape before the hero does.

---

## Engine Hooks

| Hook | Field | Tuning |
|------|-------|--------|
| **The buried secret** | `GM_SECRET.md` (`state-files/engine-ledgers.md`) | Author the family's central secret and its layers at genesis. It stays `gm-secret` until a deliberate reveal. |
| **Who knows what** | `KNOWLEDGE.md` classes `character-known` / `actor-known` / `audience-known` (`integrity.md §2`) | Each family member holds a different shard (`actor-known`). A cutaway may give the player a shard the hero lacks (`audience-known`), never promoted silently. |
| **Past as present** | `CHRONICLE.md`, `JOURNAL.md` (`state-files/memory-and-scenes.md`) | Seed old events as `[T0000]` genesis facts; later disclosures cite them. The haunting is canon that returns. |
| **Open questions** | `THREADS.md` | Keep each unexplained oddity as an open thread. Threads do not decay, so the house remembers. |
| **Lineage and obligation** | `RELATIONSHIPS.md` `obligation`, `trust`, `fear` axes (`state-files/world-and-belief.md`) | Family bonds are heavy: high `obligation` with low `trust` is the genre's signature edge. |
| **Dependencies** | Dependencies (`state-files/world-and-belief.md`) | A relative who depends on the estate (money, medicine, a vice) is bound to its secret. |
| **Slow family fronts** | `GM_SECRET.md` fronts, `tag: political` or `vice` (`state-files/engine-ledgers.md`) | Inheritance, a marriage of convenience, a decline into drink: use a long `max` (6+) so decay is felt. |
| **Sound and sense** | `prose-craft.md` D2.1, D5.1 | Draughts, clocks, rain on glass, silence in a corridor, rendered without onomatopoeia. |

---

## NPC Emphasis

- **The family is a cast of constraints.** Each member's `values` (honour, name, silence) and `drives`
  explain why they keep the secret. C2c: they do not confess out of turn; when one finally does, it
  matters because it breaks their consistency.
- **The keeper.** A housekeeper, steward, priest or old nurse who knows more than they say. Their
  reticence is loyalty or fear (C2d), not a puzzle for its own sake.
- **The absent presence.** A dead mother, a vanished brother, a portrait. Make an absent NPC the
  centre of at least two scenes through what others say and avoid saying.
- **The outsider.** A newcomer or doctor who can ask the questions the family never will.
- **Avoid:** villains who confess in a monologue; a ghost that is only a jump scare; a secret with
  no human cost; a secret too polite to horrify; every relative being sinister. Some are merely tired, and some are kind and doomed.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
gothic_mode: romantic   # or: haunted | decayed
```

- **`romantic`** — beauty first; the secret is tragic love, lineage and obsession. Dread is
  melancholy, candlelit and elegiac. At `mature-18`: forbidden adult desire, a seduction in the
  locked wing, obsession that turns possessive and violent (scenes fade per `integrity.md §7`).
- **`haunted`** — the past has a presence (ghost, curse, echo). Whether it is *real* may stay
  ambiguous (compare [`supernatural.md`](./supernatural.md)). At `mature-18`: the drowned aunt's
  bloated body in the cistern, a suicide replayed nightly, a murder relived in full.
- **`decayed`** — the grandeur is rotting visibly: money gone, the family's bodies failing, the
  house itself giving way. The cost is inheritance and the line's sanity. At `mature-18`: inbred
  madness, a relative kept chained in the attic, laudanum addiction, a corpse walled up for years.

---

## Example: Soft Move vs. Hard Move

**Soft move (a repeated detail, nothing named):**
> The portrait gallery is hung in order: grandfather, great-uncle, the aunt who drowned. After the
> aunt there is a long pale rectangle, and then the frame of your host. The wallpaper behind the
> rectangle has not faded at all. Someone took this one down recently, and the nail is still bright.

**Hard move (a revelation, not an attack):**
> The ledger is in his hand, and it is dated a year after the funeral. *Paid to Mrs Alder for her
> keeping of the child.* You read it twice. Downstairs the dinner bell begins, and your host's
> daughter, who has never been introduced to you by any name, is already on the stairs.

The soft move is atmosphere with a missing piece. The hard move rewrites the meaning of earlier
scenes; it does not harm the hero's body, it harms their picture of the house.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary | Ornate, sensory prose (D2.1, D5.1) carries the beauty-and-dread blend. |
| `scene_length` | standard to cinematic | Atmosphere needs room; disclosure scenes may run long. |
| `content_rating` | standard | Standard: real death, a corpse in the chapel, charged and dangerous attraction. `mature-18` (any preset) shows the family's sins in full: murder, incest and abuse as buried backstory with weight (never on the page), madness, decay of the body, a dead lover exhumed; adult desire written to the door, then faded per `integrity.md §7`. |
| `tracks` | `{ health: 5 }` plus optional `dread` | Optional, per `horror.md`; the central cost is knowledge, not hit points. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- [`horror.md`](./horror.md) — contrast: dread toward encounter vs. atmosphere toward revelation.
- `living-world.md` (C2c, C2d) — consistency and desperation for family NPCs.
- `integrity.md` — §2 knowledge classes, §7 content rating.
- `prose-craft.md` — D2.1 sensory richness, D3 pacing, D5.1 sound in prose.
- `state-files/engine-ledgers.md`, `state-files/memory-and-scenes.md`, `state-files/world-and-belief.md`.
- Siblings: [`supernatural.md`](./supernatural.md), [`mystery.md`](./mystery.md), [`psychological.md`](./psychological.md).
