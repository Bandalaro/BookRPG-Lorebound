# Shonen Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: shonen` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The shonen lens emphasizes **solo ambition driven by self-reliance**, pursuit through **cyclical training loops**, and **earned mastery**. This lens leans on five core hooks: (1) `reward_weights: mastery` gates progression to demonstrable skill, not luck; (2) a **mentor NPC on the `respect` axis** (distinct from friendship or affection) whose growth mirrors the hero's; (3) a **rival as structural mirror** — same journey, different pace — mapped to the `rivalry` ladder resolving from `competition` → `feud` → `vendetta` down to `reconciled` (not defeated); (4) **hero values** set to `[self-reliance, ambition]` in character genesis (C2c), locking NPC pressure that contradicts those values; (5) `tension_curve` progression through repeating **goal → training → test → breakthrough** cycles, not a linear narrative arc. No new dice, no new state, no core-loop change.

---

## Pacing

Shonen campaigns are **cyclical, not linear**. Each arc repeats a four-beat structure; arcs stack vertically (each breakthrough reveals a higher ambition):

1. **Goal declaration** — hero names a concrete, measurable target: master a technique, defeat a ranked opponent, earn a title, reach a threshold in skill. The ambition is *player-chosen*, not forced by world events. This beat lives in Stage 1 (Director's resolve).
2. **Training struggle** — Scenes focus on *practice with failure*. The hero attempts the technique, fails, tries a variant, makes marginal progress, faces a setback that forces rethinking. Time passes in montage or compressed scenes (Stage 2 context: calendar tick, NPC emotional reload, front-clock advance on drama, not on training). Minimum 3–5 scenes before the test. **Earned power rule:** never show a technique working in critical moments without first showing scenes of the hero practicing it, failing, adapting.
3. **Rival test** — the hero's rival (same training arc, different philosophy or pace) appears. The encounter is not a final battle—it is a **mirror match**: the rival is where the hero could be, or where the hero *was* three cycles ago. Outcomes: hero wins (and the rival respects it), hero loses (and must retrain), or draw (both advance). The rival *never* disappears after one test; they reappear in the next cycle, further along.
4. **Breakthrough** — success earned through the training, not granted. This is a full resolution (Stage 4). The hero *demonstrates* mastery in a high-stakes scene. The goal is achieved. The lens enforces: no luck, no external rescue, no dramatic save by the mentor.
5. **New frontier** — Immediately (same or next scene), the hero encounters a stronger opponent, a harder technique, or recognizes a gap in their mastery. The cycle restarts at a higher level. This prevents the "winning means the story ends" trap.

**Seasonal pacing:** Shonen campaigns naturally fit a **three-to-six turn mini-arc per cycle**. One cycle is: goal (T1), training cluster (T2–T5), rival test (T6), breakthrough (T7), frontier reveal (T8). Then cycle restarts at T9. Over a full campaign, 3–4 complete cycles per arc (9–28 turns = one major ambition cycle; 3 cycles = a full campaign arc).

**Tension curve:** Each cycle sits on a different `tension_curve` stage. Cycle 1 = `setup`. Cycle 2 = `rising`. Cycle 3 = `turn`. Final cycle of the arc = `climax`. Only at arc end does `resolution` arrive. De-blur: cyclical local pacing + linear global tension.

---

## Engine Hooks

| Hook | Field | Tuning | Notes |
|------|-------|--------|-------|
| **Progression weight** | `CAMPAIGN.reward_weights` | `mastery: 1.0` (highest) | All DP rewards prioritize skill demonstration. Discovery/risk/consequence lower. Reinforces "training matters." |
| **Mentor bond** | `RELATIONSHIPS.md / respect axis` | Initial `respect: 0.3–0.5`; grows on scene observation | Mentor NPC loaded at Stage 2 with `values: [mastery, clarity]` and `current_emotion: encouraging` or `skeptical`. Respect track (not affection) gates mentor advice credibility. No romance. |
| **Rival mirror** | `GM_SECRET.story-fronts / rivalry front` | `tag: rivalry` on named rival NPC; ladder `competition` → `feud` → `vendetta` → `reconciled` (terminal de-escalation) | Rival's `drives` reflect hero's ambition (`drives: to master the form`, not `drives: to stop you`). Ladder advances on clock maturity + `rivalry` axis threshold (≥0.3 `competition`, ≥0.55 `feud`, ≥0.75 `vendetta`). **Reconciliation terminal:** rival reaches `reconciled` stage when rivalry axis *drops below 0.3* AND a matured clock commits mutual respect. Not defeat; mutual acknowledgment. |
| **Hero values lock** | `CHARACTER.md / C2c values field` | `values: [self-reliance, ambition]` | Sets motivation anchor. NPC pressure that contradicts these (overprotective ally, mentor who demands obedience) triggers C2d desperation gates. Hero resists outside rescue; prefers earned solutions. |
| **Cyclical arc** | `GM_SECRET.arc / tension_curve` | Repeating cycle: per-cycle `tension_curve` stages (`setup` → `rising` → `turn` → `climax` per arc) | `dramatic_question` remains stable across cycles; each cycle tests it from a new angle (not "can I master this?" but "how far can ambition take me?"). Use `last_transition_evidence` to mark each cycle's breakthrough. |
| **Training track (optional)** | `STATE.md tracks` | `mastery: max=5` or named progression meter | Advances on *completing* training scenes (not winning matches). Depletes on setbacks or major losses. Purely a pacing aid; does not gate resolution outcomes. |
| **Skill consistency** | `NPCS.md` (rival/mentor cards) | Reload full voice+capability before each scene | Rival's demonstrated skill must improve at same rate as hero's (or faster; or slower, showing the hero catching up). No sudden reversals. Track this in turn notes. |

---

## NPC Emphasis

**Mentor NPC (authority figure, not father):**
- **Respect axis primary.** The mentor's relationship to the hero is built on `respect` (hero respects mentor's mastery; mentor respects hero's commitment). Affection is secondary or absent. A cold mentor who teaches well is thematic; a warm mentor who teaches poorly is a failure.
- **C2c gate:** Mentor advice that contradicts the hero's `self-reliance` value triggers a C2d desperation check. If the hero has high unmet `need: autonomy`, forcing them to obey rankles. This is feature, not bug—it creates scenes where the hero must choose between the mentor's wisdom and their own drive.
- **Reloaded voice block per scene.** Before every mentor scene, load the card: `drives`, `values`, `current_emotion`, and one concrete piece of advice or feedback tied to the hero's current goal. A mentor who repeats the same line is boring; a mentor who tracks the hero's progress and adjusts their feedback feels alive.
- **Mortality is possible.** If the campaign tone allows, the mentor can be wounded, age, or die. When it happens, the hero inherits the mentor's unfinished ambition—a new goal. This is not punishment; it is inheritance.

**Rival NPC (mirror, not villain):**
- **Same drives, different methods.** Rival's `drives` mirrors hero's (`drives: to master the form too` or `drives: to prove my style is strongest`). Rival is *not* trying to stop the hero; they are pursuing the same ambition. Opposition is a side effect.
- **Rivalry axis tracks the relationship.** Every significant encounter (training observation, direct match, conversation) potentially shifts the `rivalry` axis. Early cycles stay competitive (`rivalry: 0.3–0.5`). Late cycles, if the hero respects the rival's effort, can shift toward `reconciled` (axis drops; respect replaces competition).
- **Consistent skill progression.** Rival shown losing to hero in Cycle 1 should show marked improvement by Cycle 3—either matching the hero's growth or surpassing it. A rival who stays weak is boring; a rival who gets stronger validates the hero's own struggle.
- **Dialogue reflects admiration-through-opposition.** Even in competitive or combative scenes, rival dialogue can include grudging respect: "Your footwork is sharper" (not "I'll crush you"). This is not friendship; it is acknowledgment.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
shonen_ambition: personal   # or: tournament | legendary
shonen_pacing: cyclical     # or: accelerating (cycles shorten as hero grows)
```

**Ambition scale:**
- **`personal`** — goal is internal: master a forbidden form, overcome a personal fear, become worthy. Rival is intimate, known for years. Mentor is a figure the hero chose.
- **`tournament`** — goal is ranked: win a league, climb a standings ladder, earn a belt. Rivals are numerous; each cycle faces a new opponent at higher rank. Mentor is a trainer, institution-adjacent.
- **`legendary`** — goal is mythic: surpass a legendary figure, reach a place of power, restore a lost art. Rivals are legendary-adjacent or become legendary through the campaign. Mentor is ancient or dead (communicated through their legacy).

**Pacing speed:**
- **`cyclical`** — each cycle takes 5–7 turns. Steady, predictable rhythm. Good for character development.
- **`accelerating`** — cycles shorten: first cycle 7 turns, second 5, third 3. Intensity ramps. Good for campaigns building to a climax.

**Rating ceiling:**
- **`standard`** — fights draw real blood: broken ribs, a blade through the shoulder, a mentor who dies on screen and stays dead.
- **`mature-18`** — modern dark-shonen register (Chainsaw Man / Jujutsu Kaisen / Attack on Titan): limbs torn off mid-fight, cursed body horror, giants eating townsfolk whole, a friend killed in the hero's arms with the wound described, torture by the villain's lieutenants, massacres that scar the whole arc, and a power-up whose cost is the hero's own flesh. Crude banter and swearing are open.
- **Romance follows the cast's age** — teen heroes stay at `standard` (charged tension, a kiss) no matter the rating; adult cast (pro hunters, the older mentor's generation) may play seduction and fan-service allure up to the fade per `integrity.md §7`.

---

## Power profile

> Data for POWER-01 (`power.md`): store it in `CAMPAIGN.md` once at genesis. The apps read the same entry from `power_profiles.json`; it adds no rolls.

- **power:** supernatural (scale x4: a district / a battlefield)
- **roles:** Guts -> spirit
- **pools:** health = vital · aura = power · stamina = stamina
- **ladder:** none (mastery titles); a realm-style breakthrough uses POWER-04, a technique breakthrough (Pacing beat 4) stays a normal check
- **tests:** hunter exam · tournament
- **learning:** masters · training arcs
- **finds:** scrolls · weights · rivals

---

## Cross-References

- **C2c** (`living-world.md`) — personality-gating enforces the hero's `self-reliance` value; mentors and allies cannot "rescue" the hero from dilemmas rooted in autonomy.
- **C2d desperation** (`living-world.md`) — high unmet `need: autonomy` or `need: mastery` creates natural tension. The lens leans into this.
- **Story fronts, rivalry ladder** (`state-files/engine-ledgers.md`, `state-files/world-and-belief.md`) — the rival NPC is anchored in a `tag: rivalry` front; ladder progression is deterministic (axis threshold + clock maturity).
- **`reward_weights: mastery`** (`state-files/checkpoint-and-character.md`) — DP rewards prioritize skill demonstration, earning progression through play, not plot pacing.
- **Resolution degrees** (`resolution.md`) — breakthrough moments resolve as "full success" (hero passes the test) or "partial" (hero passes but discovers a gap). Rare catastrophic losses; if hero fails, the next cycle is about avenging or relearning.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `reward_weights` | mastery: 1.0 | DP rewards prioritize skill demonstration, training, and earned breakthroughs. Discovery/risk lower. Hero advances through play, not plot pacing. |
| `scene_length` | standard | Cyclical pacing: brief for training montages, standard for training scenes + rival encounters, cinematic for breakthroughs. |
| `narration_style` | manga | Panel-framing and moment-focus emphasize training repetition, failure-recovery cycles, and breakthrough epiphanies. Cinematic works too. |
| `content_rating` | `standard` (or `mature-18` for dark shonen) | `mature-18` = dismemberment, body-horror powers, on-screen massacre and torture (see Rating ceiling); teen-cast romance stays `standard`. Sexual content fades per `integrity.md §7`. |

---

## Example: Cyclical Training vs. Linear Victory

**Without shonen lens (plot-driven):**
> The hero practices the sword form once. The Director narrates that they master it. Next scene, they face the master swordsman. Victory. Story advances. The rival is gone.

**Shonen pacing (earned cycles):**

**Cycle 1: Goal declaration (T1)** — Hero watches the master swordsman defeat three opponents. "I want to move like that." Rival appears, also watching, nods agreement.

**Cycle 1: Training (T2–T4)** — T2: Hero attempts the form. Clumsy footwork; the mentor corrects stance. Hero tries three times, marginal progress. T3: Hero drills the form while the rival trains *their own* variant nearby—different footwork, same goal. Both are struggling. T4: Hero lands the form once. Mentor nods. Not perfect, but *possible*.

**Cycle 1: Rival test (T5)** — Hero faces the rival in a casual match. Rival uses the new form. Hero's version is fresher; hero wins. Rival's `rivalry` axis = 0.4 (`competition` stage). Rival: "You're sharper. I'll be faster next time." Respect begins.

**Cycle 1: Breakthrough (T6)** — Hero faces the master swordsman in an exhibition. Hero uses the form—and it breaks under pressure (mentor expected this). Hero improvises, combines the form with their native style. Unexpected victory, paid for with a split brow pouring blood into one eye and two cracked ribs. Form is *integrated*, not memorized. New frontier: "There's a counter-form I've never seen. Master hints at it—master used it once, years ago, in a duel."

**Cycle 2: Goal (T7)** — "I want to learn the counter-form." Rival overheard and echoes: "Me too." Ambition level up; rivalry is now deeper.

**Cycle 2: Training (T8–T10)** — Mentor warns the counter-form is dangerous, rarely taught. Hero and rival both seek alternative sources (an old warrior, scattered texts). Training is collaborative now (respect growing, `rivalry` axis shifting). Hero reaches the form slightly first; rival learns a variant.

**Cycle 2: Rival test (T11)** — Hero and rival spar with the new forms. Both land clean hits. Draw. Mutual respect spike. `rivalry` = 0.5 (still competition, but admiration is present).

**Cycle 2: Breakthrough (T12)** — A threat appears that demands both forms together. Hero and rival fight *back-to-back* against a common foe. Triumph. The rival is no longer an obstacle; they are a peer. `rivalry` axis begins decline toward `reconciled` (no clock maturity yet, but the narrative supports it).

**Cycle 3 onward** — Ambition scales higher. Rival remains a mirror, now friendly-rival. Eventually, the rivalry front matures toward `reconciled` (axis drops + clock maturity commit the de-escalation). Not defeat; partnership earned through mutual growth.

The shonen lens holds cycles rigidly: if a breakthrough lands in T6, the next cycle starts T7, not T9. Pacing is predictable, rhythmic, and players know a rival test is coming. That certainty is comfort; the weight of the training arc builds because the shape is known.

