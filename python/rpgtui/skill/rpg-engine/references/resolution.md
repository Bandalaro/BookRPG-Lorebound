# Resolution — portable 2d6, progression, death, combat

Authoritative source: `docs/custom-gpt/scribble-quest/13`. The **portable default is 2d6**. A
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
history.

> `ponytail:` the earlier LCG promised hand-reproducible dice from the seed; that doesn't hold up by
> hand across a long campaign, so the ledger is authoritative instead. `rng_seed` stays in
> `CAMPAIGN.md` as flavor/anchor; if you later wire the real backend, its Mulberry32 stream replaces
> the ledger. Roll with reasonable, unbiased variety; never pick a die result to force an outcome.

## 2. The check

> **When the Lorebound app runs the game**, its code owns the date and time (`absolute_day`, `world_date`), hunger and fatigue, rest quality and night danger, practice and skill ranks, prices and coins, and the situational part of each roll target. It hands them to you as a CODE FACTS block and as `[clock]` / `[rest]` / `[needs]` / `[practice]` notes: narrate from them, never write or change them.

```
RESULT = 2d6 + CAPABILITY + SITUATIONAL
```
- **Ratings are a fixed 0–5 scale** (bounded, human-readable). CAPABILITY = the relevant attribute +
  skill + specialization/ability rank that apply to THIS action (from `CHARACTER.md`). Only terms the
  action engages (`C(s) = wa·A + ws·S + wx·X + wp·Prep + wi·Info`). Typical CAPABILITY totals 2–8.
  A realm past Master (`realm:` on `CHARACTER.md`) never raises a rating; code multiplies SCALE by it.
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
`world-and-characters.md`) so an ordinary competent task lands ~T10 at ~55–80%.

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

## 4. When to roll (and when NOT)

Roll only when ALL hold: outcome materially uncertain · both success and failure matter · the action
is plausible · no locked fact already decides it. **Automatic success is valid.** Establish fictional
position before numbers; if the player changes position cleverly, update difficulty BEFORE rolling. A clever approach may
also swap WHICH attribute rolls (presence talks past the guard instead of force): T stays, the player's idea
picks the path. Ruling a new effect, reuse the nearest earlier ruling and add one twist that fits this scene.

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
those words, never invent a new bar mid-campaign.

**Karma (code-kept).** When the hero does something this world would judge, send `{"op":"karma","deed","kind":"merit|sin","weight":1-5,"why"}` after its `deed` op. You weigh it by who is hurt or helped (cheating a poor farmer
weighs more than fleecing a crooked casino); code caps the weight by the deed's size, keeps `KARMA.md`, decays it
toward neutral and shows a felt band in CODE FACTS under the genre's word (KARMA / HONOR / SIN / HEAT / ALIGNMENT;
no line = this world has none: never mention it). Play the band as a feeling, never a hidden punishment: its only
effects are the ones that line names (±1 world luck, ±1 tribulations, how sensitive types read the hero at a first
meeting, open gates for holy or demonic gear and arts).

**Fame (code-kept).** Faction standing is what a faction thinks; fame is who has HEARD of the hero, place by place.
Quests done, deeds, breakthroughs, test placements and foes slain become news by themselves; a failed test is infamy.
A public deed code can't see (a crime, a public shame, a song) -> `{"op":"renown","what","sign":1|-1,"tier"?}`
(minor / major / epic). News travels at the era's speed and fades slowly; a title carries it further. CODE FACTS
`Fame at ...` says how known the hero is where they stand and how those who recognise them react: play exactly that
(a warmer or warier first word, a crowd, ±10% prices at famous, an audience). A `Notice:` line = one challenger seeks
the hero (you invent who, bring them on stage once: a hook, never a wall). Fame never blocks a choice.

**Appearance (code-kept).** Code reads what the hero wears (equipped gear, the /look parts, its finish, torn gear,
wounds, `grime` in tracks) against the place's dress code and writes one CODE FACTS line: `Appearance: ... - <place>
expects ...: ±N presence` (+ prices, `guards may refuse (ways in ...)`, `stands out: mugging risk`, `blends in`,
`disguised: ...`) and `First looks: Name (TYPE) word`. The shift is already in presence check targets and prices: never
add it again. Play every reaction consistent with the line (a sniff, a closed door, a thief's eye, an easy welcome);
a refused entry always offers its ways in (bribe, disguise, escort, another door). A disguise holds at a glance; a
close look is a deception roll (presence / finesse), exposure = −2 and alarm. A narrated bath or wash sets
`grime=0/100` in tracks; never raise grime yourself.

## 6. Progression — DP (the ONLY way to advance)

Checkpoint DP from **significance, risk, discovery, consequence, mastery** — NOT enemy kills.
```
RewardDP = w_sig·Sig + w_risk·Risk + w_disc·Disc + w_cons·Cons + w_mastery·Mastery   (each 0..1)
```
**Advancement costs** (portable defaults; GDC may override):
```
skill: 2 + 2*r   attribute: 6 + 4*r   specialization: 3 + 3*r   ability tiers: 4 / 8 / 14 / 22 DP
```
Spend DP only when prerequisites are met; a failed purchase names the exact missing requirement.
With a `## Skill tree`, buy a node: prereqs = `requires`, cost = `cost_dp`; it becomes `owned` and the sheet
gains the row (with `desc`). New nodes when the story offers a path, by practice or seclusion, or a predicted node reached, as `locked`/`available`;
realms are `realm:` on `CHARACTER.md`, never tree nodes. Breakthroughs, tests and finds (forage) are code-run:
narrate the seclusion, insight, tribulation, placement or find CODE FACTS report, never decide them.
FORAGE: "search the ruins" / "forage for herbs" = `{"op": "forage", "focus"?, "approach", "role"?, "set_name"?}` (one a turn;
`/search` is memory); code rolls rarity / count / category, you name WHAT inside them in the genre's words (loot op).
LADDER + TRIALS (code-kept): on `Breakthrough ready` in CODE FACTS tell the player the risk it shows; only if they
choose seclusion send `{"op": "breakthrough", "duration", "resources"?, "help"?, "confirm": true}` (no confirm = odds
only). An institution's test is `{"op": "trial_start", "institution", "grade", "kind"}`, then one `{"op":
"trial_stage", "approach", "role"?}` per turn (an approach naming another role's word may swap the stage's role).
Never write `## Realm`, `ASCEND.md` or `TRIALS.md`; narrate the wounds, retry date, placement and rivals CODE FACTS give.
Write it as a committed turn; update `CHARACTER.md` with `[Tnnnn]` provenance. **Narration never
grants DP, powers, items, or advancement.** Track `VelocityError = ObservedGrowth - DesiredGrowth`;
drift gently to correct it, NEVER revoke earned progression. Reward SIZE has a floor too (REWARD, code-kept):
a finished deed is sized minor / major / epic / legendary (quest rank, a boss, an arc climax, depth: a 100-floor
tower is legendary, days invested); a big story deed the app can't see goes in as an `{"op": "deed", "what",
"depth", "boss", "climax", "days"}` request. Pay at least its floor (DP, an item or skill at the tier, a title at
epic+) in any flavour; a legendary deed's skill reward is signature-grade, never a small utility passive. A realm breakthrough is an
epic deed (the first realm past Master legendary), a test placement its tier; a consumable counts at half toward
the floor and is never an epic+ headline alone. An
`owed` deed in CODE FACTS is paid next turn, or code lifts the numbers itself.
LEARNING ITEMS (code-kept, LEARNING.md): a manual / skill book / chip / grimoire / legacy is a loot op with a `learn`
block (`{"kind": "manual|instant|grimoire|inheritance|memory", "teaches": [{"name"?, "atoms", "effect"}], "memory"?}`),
named in the world's own words (CODE FACTS `LEARNING words`: jade slip, skill chip, course, scroll...); its rarity is
its grade (harder study, bigger skill, a realm gate at epic+). Study is time: `{"op": "study", "item", "duration"}`
(code rolls comprehension per 4-hour session); a chip goes in with `{"op": "install", "item"}` (slots, a glitch risk)
and out with `{"op": "remove", "item"}`; a rune on gear or a mark on the body (tattoo, brand, sect mark, gang ink) is
`{"op": "inscribe", "item"|"place", "skill"?, "mark"?: {"kind", "group"}, "curse"?, "materials"}`. An inheritance needs
a deed first (its tier sizes it). Leave `name` out and the name stays hidden until studied. Never write the learned
skill or LEARNING.md yourself; narrate the progress, the glitch, the ink CODE FACTS reports.
SYNERGY + FUSION (code-kept): two skills in ONE action go in as one `{"op": "skill_combo", "skills": [lead, partner]}`
request: code rules the reaction (opposites cancel = the lead's effect one envelope step smaller, feeders amplify =
one step bigger inside every cap, two states merge = narrate the combined effect) and both skills pay. A fusion of two
Adept+ skills is a `{"op": "skill_fuse", ...}` request: you invent the new skill's name and effect; code puts it on
the sheet at the lower parent rank − 1, and both parents stay; each parent fuses once per rank it holds. Never write
the fused skill onto `CHARACTER.md` yourself. To fix a defined skill's tags without a rank-up (once per rank):
`{"op": "skill_tag", "skill", "atoms": [...]}`.

## 7. Death profile (Phase 2 defines it before lethal play)

`mortality_mode`: `DISABLED` · `RARE_AND_TELEGRAPHED` · `STANDARD_RISK` · `HIGH_LETHALITY`. Fields:
lethality, revival_possible, revival_cost, checkpoint_behavior, legacy_transfer, injury_persistence,
information/resource_loss, reputation_effects, world_time_advance, anti_loop_rules.
- Death has meaningful cost but **never erases all progress by default**.
- Never trap the player in worsening repeated deaths; never make death a farming loop.
- Revival obeys canon + a defined cost. Permadeath established BEFORE lethal stakes. Never a surprise rule.

## 8. Combat & opposed actions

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
