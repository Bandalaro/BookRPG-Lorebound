# Sports Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: sports` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The sports lens emphasizes **collective team effort**, **institutional authority**, and **competition as a scheduled event**. This lens leans on five core hooks: (1) a **`team` resource track** representing collective capability or morale, distinct from the hero's personal health (CAMPAIGN.md `tracks`); (2) a **coach NPC on the `obligation`/`respect` axes** (authority figure, not mentor), whose decisions shape the team's strategy; (3) the **match as a story-front clock maturity event** — a scheduled competition that matures the `tag: rivalry` or institutional front when the clock reaches max, creating a fixed deadline; (4) **`reward_weights: mastery`** gating DP to skill and team contribution, not solo heroics; (5) **rival→reconciled via rivalry ladder**, parallel to shonen but team-bound (the rival team or rival athlete), not solo. The genre moves authority upward (coach, institution, league rules) and play sideways (team dynamics, shared pressure). No new dice, no new state, no core-loop change.

---

## Pacing

Sports campaigns are **institution-driven with scheduled climaxes**. The match is the fixed point; everything else orbits it:

1. **The stakes reveal** — the team (or athlete on a team) learns what winning means: tournament advancement, league standing, pride, survival of a struggling program, personal redemption, or peer loyalty. The hero understands what they are sacrificing to compete. Coach delivers this in a scene (Stage 1 or Stage 2 context).
2. **Training cluster** — a sequence of 4–8 scenes alternating preparation with pressure. The hero drills a weakness, a teammate bonds over shared frustration, the coach makes a demanding call, a rival team's player trash-talks at a public event, injuries or personal drama threaten team cohesion. Time is compressed (calendar skips weeks in Stage 2 context). **Team track depletes** on setbacks, injuries, or internal conflict; **refills** on morale-building scenes or victories in warm-up matches. Minimum 2–3 turns before the match.
3. **Rivalry pressure** — the opponent materializes. A scouting report reveals they are better, or faster, or exploiting a weakness the team has not fixed. A rival player makes a public challenge. The team doubt grows visible. This beat can be in a Stage 7 (story-front advance) or Stage 2 context.
4. **The match** — the climactic competition. Full resolution (Stage 4 + 5). Pressure scenes (player sweating, coach calling time, rival making a play) alternate with moments of flow (the team executing perfectly, one player finding their rhythm). The outcome is earned, not given. The match is *one turn*—focused, high-stakes, no rushing.
5. **Aftermath** — win or lose, the team and individuals reckon with the result. Teammate dynamics shift (respect, resentment, shared pride). The coach's authority is affirmed or questioned. A loss triggers a new ambition (next season, revenge match, personal growth in defeat). This is 1–2 scenes post-match.

**Scheduled rhythm:** Sports campaigns are calendar-bound. The match is set (known date in advance). The team prepares for *that date*, not an open-ended journey. This creates planning ahead (player can know "we have 8 turns to prepare") and urgency (the deadline is locked).

**Tension curve mapping:** Setup (pre-season, team formation) → Rising (training, rival visibility) → Turn (final preparation, doubt creeps in) → Climax (the match week) → Resolution (aftermath, reflection, next-season setup). Each complete season is one tension-curve pass.

---

## Engine Hooks

| Hook | Field | Tuning | Notes |
|------|-------|--------|-------|
| **Team resource** | `STATE.md / CAMPAIGN.tracks` | `team: max=5` or `morale: max=6` | Collective pool. Depletes on setbacks, injuries, internal conflict, losses. Refills on victories, team bonding, coach inspiration. Distinct from health; hero can be injured (`health: 2`) while team morale is high (`team: 4`). |
| **Coach NPC** | `RELATIONSHIPS.md / obligation + respect axes` | Coach initial `obligation: 0.5` (authority); `respect: 0.3–0.5` (earned). Reload at Stage 2 before team scenes. | Coach's `drives` reflect institutional need (`drives: to build a championship team`, `drives: to save the program`). Coach makes *authority calls*, not suggestions: lineup changes, strategy pivots, criticism. Hero can refuse, but it costs `obligation` axis and team morale. C2c gates apply: hero's values may conflict with coach's demands. |
| **Match as clock maturity** | `GM_SECRET.story-fronts` | `front:championship-match / tag:rivalry / stage: competition` | Scheduled event with a fixed `clock: 0/N` (N = turns until match). Clock does NOT advance per Stage 6 social moves; it advances per calendar tick (CAMPAIGN.cadence). Matures when `clock >= max`. Match resolution happens at turn T_match, full resolution (Stage 4 + 5). |
| **Rival team / athlete** | `GM_SECRET.story-fronts / rivalry front` | NPC or NPC team; `rivalry` axis measures respect/antagonism. Ladder `competition` → `feud` → `vendetta` → `reconciled` (terminal de-escalation). **Sports distinction:** Rivalry advancement/reconciliation happens ONLY through match context. The match is a story-front clock maturity event (front matures when clock reaches max). Rivalry changes bind to the team's `team: max` track — collective reconciliation via team effort, not individual relationship swings. | Rival's NPCs have `drives` (not "stop the hero" but "prove we are the best team"). Post-match, if `team` track is high (team played well together) and clock matures, front resolves to `reconciled` (mutual respect, friendly rivalry, scheduled rematches). |
| **Mastery weight** | `CAMPAIGN.reward_weights` | `mastery: 1.0` (highest) | DP rewards prioritize skill improvement, team contribution, and game performance. Discovery/significance lower. Enforces: advancement through play, not plot pacing. |
| **Institutional authority** | `CAMPAIGN.narration_style` + Coach voice | Coach's decisions are *binding* unless hero pushes back (Stage 3 actor input). Lineup changes, strategy calls, playing time are coach's realm. Hero can argue (role-play), but accepts the decision (mechanical: can refuse, costs team morale + obligation axis). | De-blur vs. shonen: coach is *authority*, not mentor. Mentor teaches; coach commands. Team track is collective (shared vulnerability), not personal mentor bond. |
| **Match as clock maturity** | `GM_SECRET.story-fronts / match front` | Match front clock advances per calendar (fixed date), NOT per social moves. When clock reaches max, the match resolves in full (Stage 4 + 5 resolution). The match is the **structural spine** of the sports lens: all pressure (coach authority, rival respect, team morale) culminates in this single committed event. Win or lose, the world recalibrates from the match outcome. | Sports distinction from shonen: shonen has cyclical rival tests at player discretion (goal → training → test → breakthrough). Sports has a FIXED SCHEDULED match that everyone orbits. |

---

## NPC Emphasis

**Coach NPC (authority, not friend):**
- **`obligation` and `respect` axes primary.** Coach's relationship to the hero is institutional (the hero *must* obey) and meritocratic (the hero earns coach's respect through performance and effort). Affection is rare and inappropriate. A cold coach who demands excellence is thematic; a warm buddy-coach who avoids hard calls is a failure.
- **Authority calls** — coach makes decisions that affect play: lineup, strategy, playing time, substitutions. These are not suggestions. Hero can argue (Stage 3 input), but arguing costs `obligation` axis and (if they refuse) team morale. The hero's `values` may conflict with coach's strategy (e.g., hero values `self-reliance`; coach benches them to teach humility). This is feature, not bug.
- **Reloaded voice block per scene.** Before every team scene, load coach card: `drives`, current tactical stance (aggressive? defensive? conservative?), one piece of feedback tied to the hero's performance in the last match/drill. A coach who repeats the same speech is boring; a coach who adapts strategy and adjusts critiques feels alive.
- **Consistency under pressure.** If the coach is cold in good times, they stay cold under pressure. If the coach is fiery, they stay fiery. Coach's emotional consistency is what makes them credible authority.

**Rival team / athlete:**
- **Collective `drives`.** If rival is a team, each rival player has their own `drives` (not "beat the hero" but "prove our style", "protect our league standing", "show we belong"). If rival is a single athlete, their drive is peer ambition, not antagonism.
- **`rivalry` axis measures respect over time.** Early matches: `rivalry: 0.3–0.5` (competitive, dismissive, or eager). Late matches after mutual improvement: axis can climb (`rivalry: 0.6+`) or drop (axis < 0.3) depending on respect-building. Reconciliation happens when axis drops AND a match/event cements mutual acknowledgment.
- **Consistent performance.** Rival team shown losing in the early-season match should show marked improvement by the championship match—either matching the hero's team's growth or surpassing it. A rival who stays weak is boring.
- **Dialogue reflects competitive respect.** Even in antagonistic matches, rival dialogue can include acknowledgment: "Your defense is tighter than last time" or "You're pushing us harder; we like it." This is not friendship; it is competitive acknowledgment.

**Teammates:**
- **Each has a personal arc.** The lens recommends giving each teammate 1–2 small personal stakes: one is fighting to stay on the team, another plays to impress a parent or mentor, a third is recovering from an injury, a fourth is a senior playing their last season. Shared pressure builds bonds.
- **Relationships deepen through shared struggle.** Team bonding is not a social bonus; it is a mechanical effect (team track refills, confidence bonds peer safety). The best bonding scenes are shared setbacks and recovery.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field):

```
sports_structure: individual   # or: team | underdog
sports_season: single          # or: multi-season | dynasty
```

**Competition structure:**
- **`individual`** — hero is a standout athlete on a team (but still team-bound). Personal rivalry with one standout opponent. Coach pushes the hero personally. Tension: personal excellence vs. team need.
- **`team`** — collective effort is foregrounded. Hero is one piece of five (or eleven, or nine). Team bonding and chemistry matter as much as individual skill. Tension: serving the team vs. personal growth.
- **`underdog`** — hero or team is outmatched. The arc is about proving doubters wrong, not perfecting technique. Scrappiness, heart, and belief matter more. Coach is a figure fighting for the team against institutional pressure (budget, prestige).

**Season structure:**
- **`single`** — one championship match, one season arc (8–12 turns total). Tight, focused campaign.
- **`multi-season`** — 2–3 seasons, each with its own match and arc (3 × 8 turns = 24-turn campaign). Heroes age, retire, or move to new teams. Institutions change.
- **`dynasty`** — 3+ seasons building toward a legacy championship. Early seasons are training; late season is the payoff. Good for long campaigns.

**Rating ceiling:**
- **Teen cast (high-school / youth league)** — the cost is physical and emotional, never sensual: a torn ACL on the court, a concussion that ends a season, a coach who screams a player into tears, a parent who lives through their kid. Romance stays at `standard` (a confession after the final, a kiss) whatever the rating.
- **Adult cast (pro, college, combat sports)** at `mature-18` — sport at its most brutal and corrupt: a compound fracture with bone through the sock described in full, a fighter's face opened by an elbow and the cutman working the blood, career-ending brain damage, painkiller addiction, a doping scandal (shown by consequence, never a usable regimen), match-fixing for the mob, an abusive coach exposed, locker-room swearing, and the after-party seduction played to the fade per `integrity.md §7`.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mundane** (ordinary people: no superpowers; a top skill is a signature technique; scale x1: one person / one room). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **C2c personality-gating** (`living-world.md`) — hero's values (self-reliance, ambition, loyalty) may conflict with coach's authority. These conflicts are feature.
- **C2d desperation** (`living-world.md`) — high unmet `need: belonging` or `need: recognition` creates natural pressure. Team-oriented campaigns lean into this.
- **Story fronts, rivalry ladder** (`state-files/engine-ledgers.md`) — rival team/athlete anchored in `tag: rivalry` front; ladder progression is deterministic. Match is a clock maturity event (front matures when clock reaches max).
- **`CAMPAIGN.tracks`** (`state-files/checkpoint-and-character.md`) — team track is optional; Director adds it if team morale is mechanical.
- **`reward_weights: mastery`** — DP rewards prioritize performance, teamwork, and skill demonstration.
- **Resolution degrees** (`references/resolution.md`) — match outcome is resolved once (full success = victory; partial = narrow victory or moral win in a loss; catastrophic = devastating loss with team-wide consequences).

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `tracks` | `team: max=5` | Collective resource; depletes on setbacks/conflict, refills on victories/bonding. Distinct from health. |
| `scene_length` | standard | Training clusters compress time; match week runs cinematic. Standard balances prep and climax. |
| `narration_style` | cinematic | Sports live through camera focus: hero's perspective, crowd energy, coach's sideline, rival's expression. |
| `reward_weights` | mastery: 1.0 | DP rewards skill demonstration, teamwork, and play performance. Discovery/significance lower. |
| `content_rating` | `standard` (or `mature-18` for adult pro / combat sports) | `mature-18` = graphic injury, addiction, doping, match-fixing and adult desire up to the fade, adult cast only (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Example: Institutional Pressure vs. Solo Victory

**Without sports lens (hero-centric):**
> You train alone. Your coach approves your strategy. You win the match. The team celebrates. You are the hero. Season over.

**Sports pacing (institutional structure + collective cost):**

**Pre-match (T1–T3):** Coach calls a mandatory lineup change. Hero (standout athlete) is moved to a position they've never played—a tactical shift to counter the rival's strengths. Hero argues: "I'm best at forward. You're benching me." Coach: "I'm asking you to trust the team." Hero's `obligation` axis is tested. Hero can refuse (damage team morale, cost obligation), or accept (personal discomfort, but team morale +1).

**Rival emerges (T4):** Scouting report: the rival team has a new player, faster than anyone the hero's team has faced. Rival is hungry; they beat a defending champion last week. Team morale dips. Coach makes another call: "We play defense first. Speed is their advantage. We take it away." Hero (moved to position) must execute that defense, not try to outscore.

**Match (T5):** Hero plays the assigned position. Early, rival's new player scores—hero's defense isn't enough. Hero's `stress` ticks up. Coach calls a timeout: adjusts the defensive scheme. Hero tries again; this time it works (barely), and the collision that stops the rival splits the hero's lip to the gum and leaves them spitting red on the turf. The hero does not score; a teammate does. Hero's contribution is invisible to the crowd but visible to the coach and team. Team track stays positive.

**Victory (T5 resolution):** Hero's team wins by one goal (hero prevented the rival from scoring twice). Hero gets no highlight. Coach pulls hero aside after: "That's what I needed you to do." Hero's `respect` for coach ticks up (0.5 → 0.6). Hero's `obligation` axis stays high (hero accepted the hard call). Rival team's respect for hero's position play ticks up slightly (rivalry axis: competition with undertone of "they know how to play").

**Aftermath (T6):** Rival athlete finds hero post-match. "You shut me down. Well done. I'll be ready next season." Not friendship; competitive respect. Rivalry front does not resolve yet (needs axis drop + clock maturity on the season front), but the door to `reconciled` opens.

The sports lens holds the hero as a piece of a system, not its center. Winning is collective; cost is shared; authority flows from the coach. That constraint is what makes individual brilliance shine when it appears.

