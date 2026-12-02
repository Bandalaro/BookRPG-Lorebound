# Superhero Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: superhero` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The superhero lens tunes Director emphasis for campaigns about power, the duty it creates, and the
people who pay when it is used. It leans on four hooks: the **KNOWLEDGE split** (secret identity),
**`FACTIONS.md` standing** (the public's trust), **story fronts** (villains with reasons) and the
**`trust` axis** (the people behind the mask). It is distinct from `shonen.md` (self-made mastery
cycles) and `action.md` (pressure cascade): here the question is never "can I win" but "what did
winning cost, and who saw." No new dice, no new state, no core-loop change.

---

## Pacing

Superhero campaigns run an **incident → fallout → mask-life → pressure** loop. The fight is the
shortest beat; the consequences are the story.

1. **Incident** — a crisis demands the powers. Keep it concrete: a collapsing bridge, a hostage floor,
   a rogue experiment. Hard moves belong here. Power resolves normally (`resolution.md`); the lens only
   asks that every use of power leave a mark.
2. **Fallout** — the same turn or the next. Collateral is counted: a wrecked storefront, a bystander
   who saw a face, a news clip that frames it wrong. A victory with no fallout drains the genre.
3. **Mask-life** — the civilian frame. Rent, a boss, a friend who asks where you vanished. Soft moves
   dominate: an NPC notices a bruise, a coincidence of timing, a missed birthday.
4. **Pressure** — the villain's scheme advances off-screen, the public's mood shifts, and someone close
   comes within a step of the truth.

**Rule of cost:** each power use buys the hero something and costs the world something. Name both in
the same beat. Do not punish the hero for succeeding (`integrity.md §6`); the cost is consequence,
not retaliation.

---

## Engine Hooks

| Hook | Field | Tuning |
|------|-------|--------|
| **Secret identity** | `KNOWLEDGE.md` classes `character-known` / `actor-known` / `gm-secret` (`integrity.md §2`) | The hero's identity is `character-known`; no NPC perceives it unless a `KNOWLEDGE.md` row says so. Near-misses are soft moves; an actual reveal is a committed knowledge change keyed `[Tnnnn]`. |
| **Dramatic irony** | `audience-known` cutaways (`integrity.md §2`) | Show the villain's private reasoning in a cutaway so the player sees the tragedy coming; the hero still cannot act on it. |
| **Villains with reasons** | `GM_SECRET.md` story fronts (`state-files/engine-ledgers.md`) | Give each villain front an understandable `goal` and a specific `next`. The clock advances on the villain's own plan, not on the hero's idleness. |
| **Rivalry ladder** | front `tag: rivalry`, `stage:` (`living-world.md` C2e) | A recurring nemesis can climb `competition` to `feud` to `vendetta`; a rare `reconciled` ending is available. |
| **The public's trust** | `FACTIONS.md` allegiance/standing | Track city, press, police and a rival hero group as factions. Collateral lowers standing; visible rescues raise it slowly. |
| **People behind the mask** | `RELATIONSHIPS.md` `trust`, `affection`, `fear` axes | Allies' `trust` is spent by secrecy; a friend's `fear` of the hero can rise without the hero being a villain. |
| **Open obligations** | `THREADS.md` | Keep collateral and unmet civilian promises as open threads; they do not decay. |
| **Tracks (optional)** | `STATE.md tracks` | A `strain` or `exposure` track beside health gives secrecy a visible cost. A pacing aid only. |

---

## NPC Emphasis

- **The villain has a reason.** Write the card (`NPCS.md`) with `drives` and `values` a reasonable
  person could share: a wronged scientist, a protector who went too far. The villain is wrong in
  method, not stupid. Per C2c, they act on their values consistently.
- **The civilian circle.** Two to four NPCs who love the hero without knowing. Give each a routine and a
  stake in the hero's absences. Their questions are the engine of mask-life scenes.
- **The authority figure.** A detective, official or mentor whose `trust` can shatter or deepen on a
  reveal. Respect C2d: a cornered NPC acts on need, not plot convenience.
- **The bystander.** One named person per incident who is changed by it. Return to them later.
- **Avoid:** villains who exist only to be hit; allies who forget the hero's last three disasters;
  the whole city instantly forgiving or condemning in one turn. Public opinion moves in small steps.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses tone freely):

```
superhero_tone: grounded   # or: bright | gritty
```

- **`bright`** — optimistic, clear moral lines, collateral is repairable, the public mostly cheers.
  Villains scheme and can be redeemed. Suits `all-ages` or `standard`.
- **`grounded`** — powers are rare and costly, institutions respond realistically, trust is slow to
  earn and quick to lose. The default if unsure.
- **`gritty`** — collateral is lasting, the press and police are adversaries, victories are partial.
  At `mature-18`: powers shown doing what they would do to a body, a villain's torture den, heroes
  who kill and vigilantes who maim, a city block crushed with people inside, supers abusing power
  over the powerless, and adult desire behind the mask (fades per `integrity.md §7`).

---

## Example: Soft Move vs. Hard Move

**Soft move (mask-life, secrecy under pressure):**
> Dana slides your coffee across the counter and does not let go of the cup. "You left the
> fundraiser at nine. The bridge went down at nine-ten." She smiles. It is a good smile, a joking
> one, and she holds it half a second too long. "Funny timing."

**Hard move (incident with a bill attached):**
> The girder holds because you hold it. Forty-one people walk out under your arms, and when the
> last one clears, the span you were braced against folds into the river and takes the ferry
> terminal with it. Cameras find you in the dust. In every frame you are lifting something heavy
> and, behind you, something is falling.

The soft move uses a friend's `trust` as pressure without revealing anything. The hard move delivers
the win and its collateral in one breath, to be counted in the next scene.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | cinematic (or manga for a four-colour feel) | Splash-page moments for rescues; quiet panels for mask-life. |
| `scene_length` | standard, cinematic on set-piece rescues | Fallout and civilian scenes need room as much as the fight. |
| `content_rating` | standard | Standard: real blood, bystanders who die, a villain who frightens. `mature-18` (natural with `gritty`) is the deconstruction: graphic super-violence, corporate-owned heroes covering up atrocities, a nemesis who wins and makes it public, strong language, sex appeal and seduction among adult heroes written right to the fade (`integrity.md §7`). |
| `tracks` | `{ strain: 5 }` (optional) | Visible cost of secrecy and heroics beside health. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `living-world.md` (C2c, C2d, C2e) — NPC consistency, desperation, the rivalry ladder.
- `integrity.md` — §2 knowledge classes, §6 non-retaliation, §7 content rating.
- `state-files/engine-ledgers.md` — story fronts and tags; `state-files/world-and-belief.md` — RELATIONSHIPS and KNOWLEDGE.
- `resolution.md` — degrees of success; a partial win is the genre's native outcome.
- Sibling lenses: [`shonen.md`](./shonen.md), [`action.md`](./action.md), [`mystery.md`](./mystery.md).
