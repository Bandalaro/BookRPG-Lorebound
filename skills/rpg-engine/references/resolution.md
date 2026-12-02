# Resolution — portable 2d6, progression, death, combat

Authoritative source: external pack `docs/custom-gpt/scribble-quest/13`. The **portable default is 2d6**. A
campaign's GDC may replace the profile, but unless it does, use this. Every roll is recorded in the
append-only `DICE.md` ledger AND in the turn file.

## 1. Dice & the DICE.md ledger (honest determinism)

Rolls are auditable through an **append-only `DICE.md`** — not by re-deriving arithmetic by hand.
`STATE.md rng_cursor` is the count of dice drawn so far (the next index into `DICE.md`).

Each roll: draw the needed dice, then APPEND one line to `DICE.md` and never edit a past line:
```
# DICE   (append-only; index = rng_cursor position; never edit or reorder)
[T0007] d6 -> 4 ; d6 -> 2 ; 2d6 = 6
[T0008] d6 -> 5 ; d6 -> 5 ; 2d6 = 10
```
Advance `rng_cursor` by the dice drawn. The turn file repeats the dice for local audit. This is the
source of truth for "what did the dice say" — two sessions reading the same `DICE.md` see the same
history. On recovery, if `STATE.rng_cursor` disagrees with the count of `DICE.md` entries, the **`DICE.md` ledger wins** — re-derive `rng_cursor` as the total count of rows in `DICE.md` and set `integrity: unverified` until reconciled.

> `ponytail:` the earlier LCG promised hand-reproducible dice from the seed; that doesn't hold up by
> hand across a long campaign, so the ledger is authoritative instead. `rng_seed` stays in
> `CAMPAIGN.md` as flavor/anchor; if you later wire the real backend, its Mulberry32 stream replaces
> the ledger. Roll with reasonable, unbiased variety; never pick a die result to force an outcome.

## 2. The check

> **When the BookRPG app runs the game**, its code owns the date and time (`absolute_day`, `world_date`), hunger and fatigue, rest quality and night danger, practice and skill ranks, prices and coins, and the situational part of each roll target. It hands them to you as a CODE FACTS block and as `[clock]` / `[rest]` / `[needs]` / `[practice]` notes: narrate from them, never write or change them.

```
RESULT = 2d6 + CAPABILITY + SITUATIONAL
```
- **Ratings are a fixed 0–5 scale** (bounded, human-readable). CAPABILITY = the relevant attribute +
  skill + specialization/ability rank that apply to THIS action (from `CHARACTER.md`). Only terms the
  action engages (`C(s) = wa·A + ws·S + wx·X + wp·Prep + wi·Info`). Typical CAPABILITY totals 2–8.
  A realm past Master (`realm:` on `CHARACTER.md`) never raises a rating; it multiplies SCALE (POWER-02, [`power.md`](./power.md)).
- **SITUATIONAL** = preparation/position/leverage/assistance minus environment/opposition/pressure,
  **bounded to ±3 total**, from established fiction, never invented after the roll.

Compare against **target T** (fixed bands):

| T | band | ≈ success for a competent PC |
|---|---|---|
| 6 | routine under pressure | very high |
| 8 | favorable challenge | high |
| 10 | standard challenge | ~55–80% |
| 12 | difficult | ~30–55% |
| 14 | severe | low (telegraph) |
| 16+ | extraordinary | desperate (telegraph) |

2d6 ≥ anchors: 6+ 72%, 8+ 42%, 10+ 17%, 12+ 2.8%. Phase 2 sets stat budgets (see
`personalities.md`) so an ordinary competent task lands ~T10 at ~55–80%.

## 3. Degrees of success

```
margin = RESULT - T
```
| margin | degree |
|---|---|
| ≥ +5 | exceptional success |
| ≥ 0 | full success |
| -1..-3 | partial / success-at-cost (when fiction supports it) |
| ≤ -4 | failure with consequence |
| (profile-permitted only) | catastrophic |

**The numbers are internal (CODE-01).** `margin`, `degree`, `T`, `CAPABILITY` are OOC machinery — the shown
scene renders the *lived* result (the blade bites, the lie half-lands, the lock gives with a complaint),
**never the number, nor the words "margin" / "partial success" / "degree"**. And `partial` is not the
default: a clean `full`/`exceptional` result LANDS clean — do not retrofit a cost onto a margin ≥ 0 outcome
to stay safe (that is the median-drift bug, FAMINE-02).

## 4. When to roll (and when NOT)

Roll only when ALL hold: outcome materially uncertain · both success and failure matter · the action
is plausible · no locked fact already decides it. **Automatic success is valid.** Establish fictional
position before numbers; if the player changes position cleverly, update difficulty BEFORE rolling. A clever approach may
also swap WHICH attribute rolls (presence talks past the guard instead of force): T stays, the player's idea
picks the path. Ruling a new effect, reuse the nearest earlier ruling and add one twist that fits this scene.
Legitimately-held knowledge the hero plausibly possesses — source-memory / foreknowledge, player-established
canon (RECALL-01, [`recall-rag.md`](./recall-rag.md)) — is itself valid positioning: it earns concrete leads
and a favorable T, and is never dismissed as mere flavor. It never auto-grants the reward (the hero still
reaches, qualifies, and acts, and a divergent world may have moved), but it must *matter* at the table.

**RESOLVE-01 — Overriding another character's beliefs, behavior, or psychology always requires a
roll.** Manipulation, persuasion that dictates another character's inner outcome, planting a conviction,
or any action whose goal is to make another character believe, feel, or decide something they would not
have otherwise — is a materially-uncertain action and MUST route through a roll. It is NOT covered by
"Automatic success is valid": a player may position cleverly and earn a favorable T, but the outcome
must be resolved by dice. The GM narrates the attempt and the fictional position, LOCKS
CAPABILITY/SITUATIONAL/T as required by §4 prospective fairness, then rolls. The GM never narrates
another character "falling completely into the trap," adopting a planted belief, or capitulating to a
manipulation arc as author-fiat success — even across multiple turns. Each turn's attempt is its own
roll; a partial success may improve position for the next turn, but it does not convert the remaining
steps into automatic successes.

**Prospective fairness (mandatory order):** snapshot state → compute CAPABILITY/SITUATIONAL/T → LOCK
them → roll (append `DICE.md`) → apply result → update any learner AFTER. Never compute a modifier
after seeing the dice. Never raise T because the player is succeeding. Hidden info is allowed; hidden
retroactive rules are not. **Retries** need a new approach, a cost, a changed position, or elapsed time.

## 5. Harm & resource tracks

Phase 2 declares the genre's tracks in `CAMPAIGN.md tracks` (e.g. `{ health: 5, stress: 5 }`); live
values live in `STATE.md tracks`. The genre may replace HP with stress, morale, supply, influence,
heat, position, or control. Keep a handful, human-readable.
```
Harm = max(0, wh*RawHarm - wr*Resistance + wc*ContextPressure)
```
Apply harm to the named target's track. Protagonist harm reduces a track and can trigger the death
profile — never silently kill; telegraph lethal risk first.

**Pools (code-kept).** Each track has a POOL ROLE: `vital` (health / HP — zero = down, death rules unchanged),
`power` (the genre's word — mana, qi, nerve, composure — what supernatural or signature skills spend), `stamina`
(stamina / endurance; with no such track, the `fatigue` need), optional `strain` (stress, heat, sanity, corruption —
rises with use, bites at the top). CODE FACTS `POWER` names the hero's pools and which one a skill pays from: use
those words, never invent a new bar mid-campaign. Without the app, tag the tracks at genesis and charge them by hand
(POWER-01/03, [`power.md`](./power.md)).

## 6. Progression — DP (the ONLY way to advance)

Checkpoint DP from **significance, risk, discovery, consequence, mastery** — NOT enemy kills.
This excludes automatic points per corpse; it does **not** devalue combat. Defeating a dangerous foe,
mastering a combat technique, or changing a battle can satisfy the same factors as investigation or
craft. Never reward nonviolence more merely because it is nonviolent, nor impose a morality penalty
for the player's in-genre violence. Respect the accepted campaign's actual reward rules.
```
RewardDP = w_sig·Sig + w_risk·Risk + w_disc·Disc + w_cons·Cons + w_mastery·Mastery   (each 0..1)
```
**Advancement costs** (portable defaults; GDC may override):
```
skill: 2 + 2*r   attribute: 6 + 4*r   specialization: 3 + 3*r   ability tiers: 4 / 8 / 14 / 22 DP
```
Spend DP only when prerequisites are met; a failed purchase names the exact missing requirement.
When the save has a `CHARACTER.md` `## Skill tree`, a purchase is a tree node: prerequisites = its `requires`,
cost = its `cost_dp` (from `advancement_costs`); the node turns `owned` and the sheet row gains it (with `desc`).
New nodes appear when the story offers a path (teacher, relic, discovery), by practice or seclusion (POWER-04), or
when a `predicted` node is reached, as `locked`/`available`. Realms are `realm:` on `CHARACTER.md`, never tree nodes.
Write it as a committed turn; update `CHARACTER.md` with `[Tnnnn]` provenance. The progression outcome (DP award, attribute/skill change) is locked at **stage 4** alongside all other deltas; `CHARACTER.md` is not written until **stage 9** when the Bookkeeper applies the turn envelope's ops. **Narration never
grants DP, powers, items, or advancement.** Track `VelocityError = ObservedGrowth - DesiredGrowth`;
drift gently to correct it, NEVER revoke earned progression. A *sustained negative* VelocityError — the player
banking nothing across a comfort-zone window — is a **reward famine**: correct it through PACE-01's
escalation-as-gain ([`living-world.md`](./living-world.md) C6), not as advisory drift. Score RewardDP
generously; a whole arc of investigation that yields only clues and prerequisites, never a banked gain, is
under-rewarding. Famine polices HOW OFTEN; **how BIG** a reward must be for how big the deed was is the
reward floor (REWARD-01..05 in [`systems-quests-loot.md`](./systems-quests-loot.md)): a 100-floor tower is a
legendary deed, never paid with a small utility passive.

## 7. Death profile (Phase 2 defines it before lethal play)

`mortality_mode`: `DISABLED` · `RARE_AND_TELEGRAPHED` · `STANDARD_RISK` · `HIGH_LETHALITY`. Fields:
lethality, revival_possible, revival_cost, checkpoint_behavior, legacy_transfer, injury_persistence,
information/resource_loss, reputation_effects, world_time_advance, anti_loop_rules.
- Death has meaningful cost but **never erases all progress by default**.
- Never trap the player in worsening repeated deaths; never make death a farming loop.
- Revival obeys canon + a defined cost. Permadeath established BEFORE lethal stakes. Never a surprise rule.

## 8. Combat & opposed actions

For combat-led encounters, use [`genre-fidelity.md`](./genre-fidelity.md) GENRE-02: active opponents
make concrete moves, telegraphed attacks require responses, and meaningful exchanges change the fight.
Terrain and clever solutions remain valid, but a promised fight must not become indefinite compulsory
machinery setup. Preserve player-chosen avoidance and decisive earned victories.

Use opposed resolution only when another active agent materially resists; passive difficulty uses a
fixed T. Keep it 2d6 and bounded.

- **Opposed check:** both sides roll `2d6 + CAPABILITY + SITUATIONAL`; higher total wins, the margin
  sets severity (ties → a complication or brief stalemate). Record both rolls in `DICE.md`.
- **Multi-actor scene (initiative):** order actors by the relevant trait (or an opening 2d6). Resolve
  one meaningful exchange per actor per round; apply harm to tracks; advance a bounded slice of time.
  STOP for the player before any voluntary hero choice. NPCs act from their `NPCS.md` profile and
  knowledge, never omnisciently, never to spite the player.
- **Scale up (armies/duels of influence):** resolve at the scale the player commands — morale,
  position, supply, casualties as tracks — not blow-by-blow unless the fiction zooms in.
- Fairness holds: telegraph lethal danger, no retroactive modifiers, success keeps its payoff.

## 9. Worked example

```
state snapshot -> CAPABILITY = stealth 3 + body 1 = 4 ; SITUATIONAL = +prep1 -opposition1 = 0 ; T=10
LOCK, then roll: DICE.md [T0007] d6->4 ; d6->2 ; 2d6=6   (rng_cursor 3 -> 5)
RESULT = 6 + 4 + 0 = 10  vs T=10 -> margin 0 -> full success
record dice + result in TURNS/0007.md ; apply committed deltas
```
The rule that matters: the **`DICE.md` ledger is the auditable record**; every number also lands in
the turn file so any session can re-verify the outcome.
