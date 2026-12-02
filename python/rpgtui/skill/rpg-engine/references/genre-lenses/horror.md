# Horror Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: horror` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The horror lens tunes Director emphasis for campaigns built on dread, cost, and the encounter
with something genuinely threatening. No new dice, no new state, no core-loop change.

---

## Pacing

Horror follows a **dread → encounter → cost → aftermath** arc. The critical discipline is
sequence: dread comes first, before the encounter, not during it.

1. **Dread** — build the sense that something is wrong before anything happens. Soft moves:
   a sound out of place, an absence where something should be, a character who stops
   mid-sentence and listens. The player should feel the wrongness before the Director names it.
2. **Encounter** — the threat manifests. Reserve hard moves for here, after the dread is built.
   An encounter without preceding dread is a combat scene. An encounter after sustained dread
   is horror.
3. **Cost** — the encounter leaves a mark. Tracks deplete, relationships are damaged, something
   is known that cannot be unknown. The lens recommends the Director never let an encounter
   pass without a real cost. A close call with no consequence drains the genre's tension.
4. **Aftermath** — the world after the encounter. NPCs react to what happened. The threat's
   scope may expand (a new front clock advances). The hero carries what they saw.

**Reserve hard moves for after dread is built.** The most effective horror beat is often the
soft move that does not land yet. The Director should hold the hard move until the tension
has nowhere left to go.

---

## Recommended Tracks

The lens recommends considering one or both of the following optional tracks alongside health:

- **`sanity` or `dread` track** — represents the hero's psychological exposure to the threat.
  Depletes on encounter and cost beats. May recover slowly between arcs (Director's call).
- **`stress` or `fear` track** — a shorter-term track that rises during a scene and partially
  resets between scenes, representing immediate terror rather than long-term damage.

These are suggestions for campaigns where psychological toll is a central theme. Either, both,
or neither may be used — the Director adds them to `STATE.md tracks` if they serve the
campaign. If absent, the existing health track is sufficient.

---

## NPC Emphasis

Horror NPCs fall into two roles. The lens recommends the Director assign each NPC a primary role:

- **Victim** — reveals the threat's scope through what has happened to them, or is happening.
  A victim NPC's value is in what they know, what they fear, and what they can no longer do.
  They make the threat real and measurable.
- **Manifestation** — embodies the threat directly. A recurring monster or entity in this role
  benefits from a profile with a single, relentless drive (e.g., `drives: prey`, `drives: to
  consume`, `drives: to return to what was taken`). The lens recommends NOT giving manifestation
  NPCs complex social agendas — the single drive, pursued without deviation, is more frightening
  than a villain with grievances.

An NPC may shift between roles as the campaign progresses (a victim who becomes a manifestation
after being changed by the threat). When that happens, update their `NPCS.md` card and log
the shift with `[Tnnnn]` provenance per hard rule 10.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
horror_mode: psychological   # or: visceral | cosmic
```

- **`psychological`** — the threat may be internal, ambiguous, or uncertain. The horror is in
  what the characters believe and what the player cannot verify. Dread scenes outweigh
  encounter scenes.
- **`visceral`** — the threat is physical and graphic. Encounter scenes carry explicit cost;
  the body is not safe. At `content_rating: mature-18` this is body horror and gore at full
  strength: flesh that splits and re-knits wrong, parasites under the skin, a friend flayed and
  still breathing, the killer's workshop and its trophies, mutilation narrated in anatomical
  detail and lingered on, survivors who must cut a limb off to escape. The monster wins scenes,
  and sometimes the campaign.
- **`cosmic`** — the threat is indifferent, incomprehensible, and larger than the campaign's
  world. Individual encounters are symptoms. The cost is existential: knowledge itself is
  damaging. The hero cannot win in the conventional sense; survival and understanding are the
  available victories.

---

## Sound

Horror relies more heavily on sound than almost any other genre. The creak before the door
opens, the held breath, the silence where birds should be — these beats land in prose exactly
as they do in film, when rendered with care.

For non-manga `narration_style` campaigns (literary, noir), the lens recommends loading and
applying the techniques in **D5.1** (`references/prose-craft.md`). D5.1 covers:
ambient sound layers, sensory audio anchors, action sounds rendered without onomatopoeia, and
silence as a dramatic beat. Horror campaigns on a literary or noir narration style depend on
these techniques to deliver the genre's signature tension.

Cross-reference: **D5.1** — Sound for literary and noir styles (`prose-craft.md`).

---

## Example: Soft Move vs. Hard Move

**Soft move (dread built before anything happens):**
> The hallway beyond the door is exactly as you left it. That is the problem. You left a
> candle burning on the table. The candle is out. The wax is cold.

**Hard move (encounter — after the dread):**
> It is already in the room. You understand this in the half-second before your lantern
> finds it — the shape against the far wall that does not belong to the furniture, the
> quality of stillness that is not the stillness of an empty room. It turns toward the light.
> It is wearing your brother's face. Not like a mask. It is wearing it the way you wear skin,
> and the seams at the jaw are still wet.

The soft move communicates threat through an absence — something that should be there is
not. The player's imagination supplies the explanation. The hard move follows after dread has
done its work; the encounter lands because the player was already afraid.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or noir | Horror dread depends on prose restraint and sound design (D5.1); manga panels and lettered SFX undermine the uncanny. Literary or noir enforces the silence and ambient detail that make horror visceral. |
| `scene_length` | standard | Horror benefits from paced revelation — neither compressed (brief) nor spectacle (epic). Standard length allows dread to build before encounter and aftermath to settle in. |
| `content_rating` | standard (psychological/eerie) or mature-18 (visceral/cosmic) | `standard` = blood, real death on screen, terror that marks; `mature-18` = graphic body horror, gore, torture and its aftermath, madness and despair with no rescue (see `visceral`). Sexual content fades per `integrity.md §7`. |

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.
