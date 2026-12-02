# Dark Lord Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: dark-lord` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The dark-lord lens covers villain-protagonist campaigns: the hero *is* the Demon Lord, the necromancer-queen, the usurper on the black throne, the overlord whose name mothers use to frighten children. The player runs an evil empire. The story is not "will they become good" (unless the player steers there); it is **how power is held, what it costs, and who is coming to take it**. Reputation is fear. Underlings are loyal, ambitious or plotting, usually all three. Heroes, crusades and rival lords march on the gates. The lens leans on **`fear` and `trust` axes** (dread vs. real loyalty), **`FACTIONS.md` / reputation** (subject peoples, vassal houses, the heroes' alliance), **`PARTY.md` loyalty** for the inner circle, and **`rivalry` / `political` fronts** for plots in the court and crusades outside it. No new mechanics: the empire is factions, the lieutenants are NPCs, dark power is the skill tree.

---

## Pacing

Dark Lord runs on a **decree → ripple → plot → siege** cycle:

1. **Decree** — the lord makes a ruling: a tax, a conquest, an execution, a mercy, a law. Every decree is a player choice with a visible cost. The Director frames the throne-room scene, the petitioners, the lieutenant waiting for an answer.
2. **Ripple** — the empire reacts off-screen. A province obeys out of terror, a vassal quietly hoards grain, a village names its newborns after the lord's fallen rival. The Director shows ripples through reports, rumours and bodies on the road.
3. **Plot** — someone close moves. A lieutenant courts the heroes, a vizier poisons a rival vizier, a concubine of the old regime gathers letters. Plots tick on fronts whether the lord watches or not.
4. **Siege** — the outside answers. A hero party breaches the outer wards, a holy crusade crosses the border, a rival lord declares war. The lord fights, bargains, flees through the bone-gate, or falls.

Rhythm: court scenes are slow and loaded (who stands nearest the throne, who will not meet the lord's eye); war is fast and wide. Let the lord's power be **real** — armies obey, cities burn on command — and make the cost real too: fear breeds traitors, mercy reads as weakness, and every hero slain leaves a sibling with a sword.

**Key discipline:** the player is the villain, not a cartoon. Give their rule a logic (order, revenge, a people saved by being ruled, a prophecy to break) and let the world judge it in its own voice.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| Fear vs. loyalty | `RELATIONSHIPS.md` `fear`, `trust` and `respect` axes (`state-files/world-and-belief.md`) | Every lieutenant edge reads two numbers: how much they fear the lord and how much they trust them. High `fear` + low `trust` = obeys today, betrays the hour the lord looks weak. High `respect` + `trust` = the rare true servant. Terror raises `fear` fast and erodes `trust` slowly. |
| The empire as factions | `systems-trade-party.md` REP-01..03 and `FACTIONS.md` | Each subject people, vassal house, cult and enemy kingdom is a faction. A massacre in one province makes that faction "betrayed" (−30) and its neighbours "annoyed"; REP-02 caps the swing, so rebellion builds over days. REP-03 gates: a province below `min_tier` will not trade with the lord's quartermasters. |
| Inner circle | `systems-trade-party.md` PARTY-01..05 (`loyalty` 0..100, bands, `quest`) | Up to three lieutenants ride with the lord as companions. PARTY-05: each has a personal `quest` (a throne of their own, a dead child avenged, a homeland spared); serving it is the loyalty lever, ignoring it is how traitors are made. PARTY-03 warns before a lieutenant walks. |
| Court plots | `GM_SECRET.md ## Story fronts` `tag: political` / `tag: rivalry`, `stage: competition` → `feud` → `vendetta` | Each plot is a front with a clock. Two lieutenants competing for the lord's favour is a `rivalry` front; a vassal marrying into the heroes' alliance is `political`. They tick per cadence; at maturity the plot fires. |
| Leverage and hostages | `### Dependencies` (`obligation`, `protection`, `vice`, `informational` types) in `state-files/world-and-belief.md` | A vassal's child at court is a `protection` Dependency; a general hooked on the lord's black lotus is `vice`; a spymaster's ledger is `informational`. Hidden leverage stays in `GM_SECRET.md ## Hidden facts` until used. |
| The heroes' advance | `GM_SECRET.md ## Story fronts` `tag: —` and `## Arc objective` | The hero party marching on the citadel is a threat front that ticks every cadence. The arc's dramatic question is about the throne: can it be held, and at what price? |
| Who knows the lord's weakness | `KNOWLEDGE.md` classes `gm-secret` / `character-known` (`state-files/world-and-belief.md`) | The phylactery's location, the true name, the old wound: logged as `gm-secret` facts with holders. A traitor who learns one carries it toward the heroes; the knowledge firewall (`living-world.md` C5) keeps the enemy from knowing what they have not learned. |
| Dark power | `CHARACTER.md ## Skill tree`, `## Progression` `advancement_costs`, `systems-quests-loot.md` TAG-04 INVOKE | Forbidden arts, legions and crowns of command are nodes with `requires` (a soul-pact, a conquered capital). Bought on committed turns, never granted by narration. |
| Villain mindset in the world | `living-world.md` C4 genre mentality | Subjects bow, flatter, lie and survive; nobody lectures the Dark Lord in modern language. Heroes speak like heroes of their world, not like therapists. |
| Falling from the throne | `CAMPAIGN.md ## Death profile` `mortality_mode`, `revival` | Telegraph the hero who can actually kill the lord. A phylactery or resurrection rite is a world fact with a price, never a free reset. |

---

## NPC Emphasis

- **Lieutenants are people with their own thrones in mind (C2c).** The general, the witch, the beast-king, the vizier: each is independent, wants something the lord can give or refuse, and acts off-screen. A lieutenant never waits for orders to scheme.
- **Fear speaks in silence.** Servants who flinch, courtiers who laugh a beat too late, a scribe who writes every word because the last scribe missed one. Voice terror through behaviour, not adjectives.
- **The loyal one is the most dangerous gift.** One servant who truly loves the lord (high `trust`, high `affection`) is a weakness enemies will find. Let the Director put them in harm's way when the lord grows careless.
- **Heroes are not stupid.** The party marching on the citadel has a plan, allies, a reason (the lord burned their village — maybe the lord did). Give the hero leader a voice the player can respect or hate. Some heroes can be turned; some would rather die.
- **Subjects have lives.** A blacksmith who forges for the lord's armies and hates himself; a priestess who prays for the lord's soul out loud and keeps her temple open. The empire is people, not a map colour.
- **Desperation breaks the order (C2d).** A starving province, a lieutenant deep in debt, a hostage's mother: high need makes NPCs reckless, and the Director plays them that way.

---

## Optional Presets

```
dark_lord_rule: iron        # or: cunning | redeemer | monster
```

- **`iron`** — rule by terror and order. Laws are absolute, punishment public. Rebellion is rare and savage when it comes. Leans on `fear`.
- **`cunning`** — rule by intrigue. The lord plays vassals against each other, buys heroes, forges prophecies. Leans on `political` fronts and `informational` Dependencies.
- **`redeemer`** — the lord is the villain of someone else's story and knows it (reincarnated as the final boss, or a demon king defending demonkind). The world still sees a monster; changing that takes deeds, not words.
- **`monster`** — the lord is truly inhuman: a lich, a dragon, an old god's vessel. Mortals are cattle or tools; the drama is what, if anything, the lord still values.

**Content ceiling.** At `standard`, tyranny is felt: executions happen on screen with blood and a cut-away, villages burn, cruelty leaves grief. At **`mature-18`** this lens delivers **tyranny shown from the throne**: public executions in full anatomical detail, impalements and gibbets on the roads, torture chambers and what walks out of them, massacres ordered with a word and walked through after, slave-markets, purges of whole bloodlines, profane court talk, seduction and desire as instruments of power right up to the fade (`integrity.md §7`). Atrocity always has **consequence**: survivors remember, factions crater, heroes rise from the ashes. Sexual violence never appears on the page (backstory weight only), and no minor is ever in a sexual or romantic frame.

---

## Tropes to Embrace and to Avoid

**Embrace:** the throne-room judgement, the traitor in the inner circle, the hero who was once the lord's student, the black castle as a character, monstrous legions with personalities, the lord's single soft spot, mercy that costs more than cruelty, the hero party camping outside the gates and the lord sending them dinner.

**Avoid:** a lord who is never threatened, lieutenants who only say "yes, my lord", heroes as faceless mobs, evil with no logic, atrocity with no ripple, and a forced redemption arc the player did not choose.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The lord hangs the miller's guild for hoarding. Next morning the general Kessa Varn reports the hanging went well, then mentions, lightly, that the northern legion's pay is two weeks late and the men have begun to sing the old king's songs. She does not look at the lord when she says it. Nothing has happened yet; the lord has been told where the crack is.

**Hard move (consequence).** The lord ignored it. The `rivalry` front `front:varn-throne` reaches `stage: feud`: Kessa's `fear` edge stays high, but her `trust` has fallen below zero, and her PARTY loyalty is in the wavering band with `warned_turn` already set. At the winter feast she seats the hero party's envoy at her own table, in full view of the court, and three vassal houses drop to "unfriendly". The move is committed with a `[Tnnnn]` and shown; the lord chooses: execute her before the court, buy her back with the northern crown, or let her run and see who follows.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `noir` | A cold, grand voice for the throne; terse menace for the court. |
| `scene_length` | `standard` | Court scenes need room for silences; battles stay brisk. |
| `content_rating` | `mature-18` | The genre is tyranny seen from inside; `standard` keeps cruelty felt but cut away. Sexual content always fades per `integrity.md §7`. |
| `tracks` | `{ dread: 5, unrest: 0 }` | Dread mirrors how feared the lord is; unrest climbs with every massacre and late payroll. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `RELATIONSHIPS.md` axes (`fear`, `trust`), `### Dependencies`, `KNOWLEDGE.md`, `FACTIONS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Story fronts` `tag` / `stage`, `## Hidden facts`, `## Arc objective`.
- `systems-trade-party.md` — REP-01..03 reputation, PARTY-01..05 inner circle. `systems-quests-loot.md` — TAG-04 INVOKE.
- `living-world.md` — C2c personality gating, C2d desperation, C4 genre mentality, C5 knowledge firewall.
- `integrity.md` §7 — content rating and the fade.
- Related lenses: [`political-intrigue.md`](./political-intrigue.md) (court plots; dark-lord puts the player on the throne), [`mafia.md`](./mafia.md) (loyalty and fear), [`fantasy.md`](./fantasy.md), [`mythic.md`](./mythic.md).
