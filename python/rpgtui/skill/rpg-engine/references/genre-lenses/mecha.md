# Mecha Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: mecha` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns centered on piloting large machines in military or paramilitary contexts. Mecha leans on **war/supply/command story-fronts with visible clocks** (Stage 7), **chain-of-command NPCs on obligation axis**, **machine-integrity track depletion**, **content_rating war cost**, and **C2c anti-flatten pilot humanity** (enemies are pilots, not robots). The core discipline: honor both machine scale and pilot fragility; embed pilot in hierarchy.

---

## Pacing: Briefing → Sortie → Synchronicity → Cost → Fallout

Mecha cycles through sortie structure, emphasizing command embedding:

1. **Briefing** — hero receives orders, intelligence, objectives from commander. Hero may disagree but operates within chain of command. Show the bureaucracy and politics—not all missions make sense from pilot's perspective. Orders constrain (hero cannot freely choose objective), but *how* to achieve orders is hero's tactical domain.
2. **Sortie** — hero pilots the machine into combat or conflict. Combat is large-scale; pilot's decisions affect geography, civilian zones, or strategic position. Machine amplifies pilot's agency *and* risk simultaneously.
3. **Pilot-machine synchronicity** — a scene where pilot's bond with machine is tested or deepened. Machine may be damaged, requiring repair or sacrifice from pilot. Or pilot achieves perfect synchronization and feels the machine as an extension of themselves. This moment is emotional, not mechanical.
4. **Cost** — sortie leaves marks. Wingmate dies. Civilians caught in crossfire. Machine is crippled. Pilot is injured. Lens enforces: **war costs**. No sortie passes consequence-free.
5. **Command fallout** — back at base, pilot answers to superiors or handles aftermath of their choices. Orders are questioned. Supply lines are cut. A comrade resents a decision the pilot made. Pilot is never alone; always embedded in hierarchy.

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **War/supply/command story-fronts (visible clocks)** | `GM_SECRET.md ## Story fronts` tag: `—` (untyped, visible), or named fronts for `war\|supply\|command` | War-fronts track territorial control or military objectives; supply-fronts track logistics (repair, ammo, fuel depletion); command-fronts track hierarchical pressure (command standing, conflicting orders, political fallout). All visible clocks; pilot knows the pressure. |
| **Front-clock maturity & sortie consequence** | `GM_SECRET.md` front `clock >= max` maturity; `turn-loop.md` Stage 6 (world-sim move advances clock), Stage 7 (story-fronts processes maturity) | Each sortie advances a war or supply-front by one tick (Stage 6 LIVE-01). At maturity (clock >= max), a consequence manifests: wingmate dies, supply line cut, command orders contradicted. Sorties are *not* consequence-free. |
| **Chain-of-command NPCs on obligation axis** | `state-files/world-and-belief.md` RELATIONSHIPS.md `obligation` axis (−1..1); `living-world.md` C2d desperation | Commander NPCs carry high `obligation` axis (hero → commander ≥ 0.5 gates obedience; < 0 gates active disobedience). When pilot disobeys, `obligation` axis drops; command standing suffers (Stage 9 commit). Desperation moves (protecting a wingmate over objective) lock when `need: emotional ≥ high`. |
| **Machine-integrity track** | `CAMPAIGN.md` `tracks: { machine-integrity: N }`; optional | Unlike health (resets between scenes), machine-integrity persists. Damage in T5 sortie still affects T9 performance. A machine at 50% integrity is measurably weaker. Repair requires an action with cost (time, supply-front tick, pilot's own durability risk). |
| **Content_rating war cost** | `CAMPAIGN.md` `content_rating: standard\|mature-18` | Mecha campaigns centered on war benefit from mature-18 rating to depict graphic battlefield cost: a pilot cooked alive in a breached cockpit, a wingmate's last screams on open comms, civilians crushed underfoot. Standard rating still shows blood, injury and on-screen death, for mecha where the story is hero-and-machine bonding more than war's price. |
| **C2c anti-flatten: enemies are pilots** | `living-world.md` C2c personality-gating; NPCS.md antagonist-pilot cards | Enemy pilots are NPCs with `drives`, values, survival records. They are fighting for something they believe in, not evil robots. When hero defeats an antagonist pilot, it lands as *tragedy*, not triumph. Mechanical edge (better machine) does not flatten the pilot's humanity. |

---

## NPC Emphasis

Mecha NPCs exist in chains of command and bonds of survival. The lens recommends:

- **Pilot NPCs are wingmates or rivals, never interchangeable** — a fellow-pilot NPC should have their own machine, tactics, survival record. Wingmates should have nicknames, haunts, routines. A rival pilot should push the hero to improve; respect can coexist with competition. When a wingmate dies, the story should *feel* the absence in later sorties (reloaded voice-blocks carry reference to their death; other pilots' `current_emotion` shifts). Cumulative loss matters.
- **Commanders are constrained by politics** — a commander NPC should be caught between high-command pressure and pilot welfare. A good commander wants to protect their pilots but receives impossible orders. A bad commander sacrifices pilots for advancement. Either way, commanders have agendas the pilots may not share. Reload their `current_emotion` before briefings; conflicted emotions show in how orders are framed.
- **Support crew is skilled and weary** — mechanics, medics, logistics NPCs keep the operation running. They should be shown working under pressure: a mechanic pulling an all-nighter to repair a damaged machine, a medic triaging injuries. Hero depends on these NPCs; respect that. Their morale (via RELATIONSHIPS.md, implicit) affects repair speed or supply availability.
- **Enemies are pilots** — antagonist pilot NPC should have a machine, a history, motivations grounded in their side's logic. They are not evil; they are fighting for something they believe in. Their `drives` encode their faction's cause, not villainy. When hero defeats them, record the cost: pilot injured, machine destroyed. Tragedy, not triumph.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
conflict_scope: tactical   # or: strategic | existential
```

- **`tactical`** — sorties are small-scale skirmishes or defense missions. Hero's impact is local. Victory or defeat matters to their immediate unit but not broader war.
- **`strategic`** — sorties determine regional control, supply lines, or military balance. Hero's actions have consequences beyond the battlefield. Victories and defeats shift the war's trajectory.
- **`existential`** — war is for survival or the fate of a civilization. Hero's sorties are desperate, last-stand moments. Every mission carries weight proportional to the stakes.

**Rating ceiling.** At `mature-18`, mecha is war atrocity at machine scale — cockpits breached and pilots pulped against the console, a neural link that burns out a pilot's mind on the page, child-soldier *programs* exposed as the regime's crime (the pilots on screen are adults; the horror is the backstory), orbital drops onto cities and the mass graves after, POW interrogation, a commander ordering a friendly-fire purge, and the hero firing on a refugee convoy because the order said to. Pilots who survive drink, break and carry it. Charged barracks intimacy between adult crew fades per `integrity.md §7`.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md` Stage 2 (Context)** — reload briefing and commander mood; Stage 6 (World-sim) — NPC moves and front-clock advances reflect war momentum; Stage 7 (Story-fronts) — war/supply/command fronts advance per sortie consequence.
- **`living-world.md` C2c (personality-gating, values/temperament)** — pilot and enemy-pilot values gate how they react under pressure. High honor = stand-and-fight; high pragmatism = withdraw when outnumbered.
- **`living-world.md` C2d (desperation)** — protecting a wingmate over objective locks when `need: emotional ≥ high`.
- **`state-files/world-and-belief.md` RELATIONSHIPS.md** — `obligation` axis gates obedience; disobedience costs standing.
- **`state-files/engine-ledgers.md`** — war/supply/command fronts visible clocks; command standing track per commitment.
- **`integrity.md`** — player agency is preserved; orders can be disobeyed, but consequences follow. Hero chooses to follow or break the chain of command.

---

## Example: Sortie Consequence Embedded in Command Fallout

**Hero-centric victory (machine separates pilot from world):**
> You sortie. You destroy all enemy machines in the zone. You return to base triumphant.

**Mecha sortie (pilot embedded in command and cost):**
> You sortie with orders to defend the settlement. During the sortie, an enemy machine flanks your wingmate. You could pursue the primary objective or help them. Helping means disobeying orders. You help. Your wingmate lives. You succeed at defense, but not cleanly: a stray round from your rifle went through the school roof on the east edge of the settlement, and the recovery team is still counting. Back at base, command is furious—you deviated from the objective for a personal choice. Your `obligation` axis (hero → commander) drops by 0.2. Your command standing suffers. Your wingmate thanks you quietly and says nothing to command. The settlement is safe. You paid for it in standing and in the knowledge that next time, command will scrutinize your choices harder. The machine carries blast scars from the sortie; machine-integrity drops (repair costs time and supply-front advance). That is the story: not the victory, but the weight it costs you to claim it.

Mecha campaigns hold pilots accountable to the humans around them—both above (command) and beside (wingmates) in the chain of command.

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `manga` | Scale and machine motion read in cinematic cuts or splash-panel framing. |
| `scene_length` | `cinematic` | War set-pieces and command scenes need room. |
| `content_rating` | `mature-18` | The full cost of war: graphic pilot death, atrocity and civilian massacre (see Rating ceiling); sexual content fades per `integrity.md §7`. |
| `tracks` | `{ machine-integrity: 5 }` | The pilot's machine condition as a depleting resource. |
