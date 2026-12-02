# Magical Girl Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: magical-girl` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The magical-girl lens tunes Director emphasis for campaigns about ordinary people handed extraordinary power: a talking familiar, a contract, a transformation phrase, a team, and monsters born from human grief. The heart of the genre is **friendship as power** and **the cost behind the sparkle**: every gift has terms, and someone usually hid them. The lens leans on **the contract as a Dependency with gm-secret terms**, **the team as `PARTY.md` companions with loyalty**, **secret identity as a `KNOWLEDGE.md` split**, **powers as `CHARACTER.md ## Abilities (powers)` bought on the skill tree**, and **despair as a track**. No new mechanics.

---

## Age and Framing Rules (always on with this lens)

Magical-girl heroes are often under 18. These rules hold at every `content_rating` and never move:

1. **No sexualisation and no romance of anyone under 18.** A character with `life_stage` `child` or `youth` (`state-files/checkpoint-and-character.md`) gets friendship, loyalty, admiration and rivalry, never a romantic arc, never allure, never a love front. Their emotional weight comes from the team. `integrity.md §7` already forbids allure under 18; this lens extends it to romance.
2. **Transformations are never fan service.** Narrate the transformation as light, music, armour and resolve: the phrase, the flash, the weapon in hand, the pose on the rooftop. The camera stays on the face, the hands and the power. No silhouette nudity, no lingering on the body, at any age or rating.
3. **`mature-18` requires an adult cast.** Only with `magical_cast: adult` (every hero and teammate 18+) does the campaign go to `mature-18`. A teen cast caps at `standard`, and its darkness comes from cost and despair, not from adult content.

---

## Pacing

Magical girl runs on an **ordinary day → monster → transformation → bond → hidden cost** cycle:

1. **Ordinary day** — school, work, family, a friend who is sad and will not say why. The ordinary life is what the power protects, so spend real time in it.
2. **Monster** — the threat is born from someone's pain: a jealous classmate, a grieving father, a city's loneliness made flesh. The monster is a person's wound.
3. **Transformation** — the hero chooses to fight. Make the moment ceremonial and earned; a transformation the player calls in a crisis should feel like a vow, not a menu option.
4. **Bond** — the win comes from the team or from reaching the person inside the monster, not from power alone. Friendship is a real force with real rules: a teammate whose `trust` is broken cannot lend her strength.
5. **Hidden cost** — after the win, something the familiar did not mention: a memory missing, a gem darker than yesterday, a teammate who did not come back from the last fight the same. The cost escalates across the campaign until the truth of the contract is the arc.

Bright and dark tones alternate on purpose. Sparkle makes the cost hurt; cost makes the sparkle mean something.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The contract | `### Dependencies` (`obligation` type) in `state-files/world-and-belief.md`; `GM_SECRET.md ## Hidden facts` | The power is an `obligation` Dependency on the familiar or its masters. Its real terms live in `## Hidden facts` until discovered. The familiar never lies outright; it omits. |
| Transformation and powers | `CHARACTER.md ## Abilities (powers)`, `## Skill tree`, `## Progression` `advancement_costs` | The transformation and each signature attack are listed powers with ranks. New forms and finishers are skill-tree nodes with `requires` (a bond deepened, a truth faced), bought on a committed turn. |
| The team | `systems-trade-party.md` PARTY-01..05 | Up to three teammates as companions with loyalty bands. Each has a personal `quest` (PARTY-05): a sick brother, a lost sister, a wish she made. Serving it is how loyalty grows; ignoring it is how teammates leave. |
| Friendship power | `RELATIONSHIPS.md` `trust` and `affection` axes | Team attacks and rescues lean on high `trust`. A betrayal, a lie about the contract, a teammate left behind drops `trust`, and the Director narrates the combined power faltering. |
| Secret identity | `KNOWLEDGE.md` `character-known` / `actor-known` split | Who knows the hero's identity is a row per owner. Parents, the rival, the class gossip each act only on rows they own. A reveal is committed, not assumed. |
| Rival magical girls | `## Story fronts` `tag` `rivalry`, stage `competition → feud → vendetta` (`state-files/engine-ledgers.md`) | A rival team is a front that ticks offscreen, gated on the `rivalry` axis. It can step down to `reconciled`, which is the genre's favourite ending. |
| Despair | `CAMPAIGN.md tracks`, `resolution.md` §5 | Suggested track `hope`. Losses, lies and witnessing the monsters' origins drain it. In the `dark` preset, hope at zero is the trigger for the contract's hidden clause: the Director has seeded it, and it fires as a telegraphed consequence. |
| The monster's origin | `living-world.md` C5 arc objective, knowledge firewall | What the monsters really are (and what the girls become) is the arc's dramatic question, gm-secret until earned. |
| Everyday mentality | `living-world.md` C4 genre mentality | Classmates, teachers and parents live in an ordinary world and judge by its rules: grades, curfews, friendships. Magic does not excuse missing dinner. |

---

## NPC Emphasis

- **The familiar is charming and has an agenda.** It may be kind, it may be a recruiter, it may be something far older. Voice it warmly and let its omissions do the work. C2c gating decides whether it ever asks the hero for help.
- **Teammates are full people.** Each has a reason she said yes, a fear, and a way she fights. One is reckless, one is careful, one is hiding that she is dying. No interchangeable sidekicks.
- **Monsters were people.** Show the person inside: the girl who wanted to be seen, the man who could not let his wife go. Saving them is often the real victory; failing to is the real loss.
- **Villains believe.** The organisation behind the contracts thinks the cost is worth it: the universe, the city, the greater good. They can be argued with and still be wrong.
- **Adults are present.** Parents, teachers and police notice bruises and missed nights. Treat their worry sincerely.

---

## Optional Presets

```
magical_tone: bright      # or: bittersweet | dark
magical_cast: teen        # or: adult
```

- **`bright`** — monsters can always be saved, friendship always matters, costs are real but survivable. `all-ages` or `standard`.
- **`bittersweet`** — some cannot be saved; graduations, goodbyes and sacrifices; the cost is paid and remembered.
- **`dark`** — the contract is a trap, the monsters are what the girls become, and hope is a resource the enemy harvests. Cost, despair and body horror lead. With a teen cast this stays at `standard`: deaths on screen, grief, fear, bodies changed by the corruption, no gore detail.
- **`teen` / `adult`** — the cast's age band. See the Age and Framing Rules: only `adult` unlocks `mature-18`.

**Rating ceiling.** At `standard` with any cast, magical girl shows teammates dying, corruption visibly changing a body, despair that nearly wins, and monsters who were classmates. At `mature-18` with an **adult cast only**, the `dark` preset goes to the limit: corruption written as body horror in full (skin cracking into crystal, a woman's body rebuilt into the thing she hunted while she is still aware), a teammate's death lingered on, the familiar's masters harvesting despair from a city, a mentor who feeds her own team to the contract, memory erasure that leaves a woman not knowing her own child, and self-destructive despair given its weight (never a method). Adult teammates' desire runs to the door and fades per `integrity.md §7`. Transformations stay non-sexual at every rating.

---

## Tropes to Embrace and to Avoid

**Embrace:** the transformation as vow, the rival who becomes a friend, the team photo, the monster saved by being heard, the familiar whose cute face never changes even when the news is terrible, the wish that came true wrong, the last stand together.

**Avoid:** fan-service transformations, romance or allure for under-18s, a familiar who explains everything up front, power without cost, monsters with no person inside, and a dark preset that is only shock with no hope at all.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** After the fight, the hero's heart-gem is a shade darker. The familiar, Pell, tilts its head. "That happens when you're tired! Sleep and it'll clear." It does not look at the gem while it says this. Teammate Rin's gem has been dark at the edges for a week; she has started wearing gloves.

**Hard move (consequence).** The hero kept the truth about the gem from the team. `hope` hits 0 for Rin, as seeded in `## Hidden facts`; the clause fires, committed with a `[Tnnnn]`. Rin does not collapse. She changes, on the rooftop, in front of them, into the same kind of monster they fought last night. The team's `trust` toward the hero drops when they learn she knew. The hero chooses: fight her, reach her, or demand the truth from Pell while there is still time.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` | Transformations, team poses and splash-panel finishers are the genre's language. |
| `scene_length` | `standard` | Room for school life and fights; finales auto-escalate. |
| `content_rating` | `standard` (teen cast); `mature-18` only with `magical_cast: adult` | Teen casts cap at `standard`. Adult `dark` campaigns reach body horror and despair at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`; under-18s are never sexualised or romanced. |
| `tracks` | `{ health: 5, hope: 5 }` | The body and the heart the contract feeds on. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `### Dependencies`, `KNOWLEDGE.md`, `RELATIONSHIPS.md` axes.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `state-files/checkpoint-and-character.md` — `life_stage`, `## Abilities (powers)`, `## Skill tree`.
- `systems-trade-party.md` — PARTY-01..05. `living-world.md` — C2c, C4, C5.
- `integrity.md` — §7 content rating (allure only 18+, fade to black).
- Related lenses: [`shojo.md`](./shojo.md), [`superhero.md`](./superhero.md) (secret identity, public heroism), [`horror.md`](./horror.md) (for `dark`), [`academy.md`](./academy.md).
