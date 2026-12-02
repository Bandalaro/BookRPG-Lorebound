# Isekai Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: isekai` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns where the hero has been transported to an unfamiliar world and must learn its rules, culture, and hidden logic to survive and thrive. Isekai leans on **KNOWLEDGE asymmetry both ways** (hero holds `character-known` the world lacks; world holds `actor-known` the hero lacks), **world_type: game_system preset workflow**, **C3 fluency-over-time**, and **fluency track advancement**. The core discipline: hero's ignorance is genuine; learning is active, costly, earned through risk.

---

## Pacing: Disorientation → Rule Discovery → Adaptation → Integration or Resistance

Isekai cycles through learning stages:

1. **Disorientation** — hero arrives unable to understand basic things. Language barriers, unfamiliar social cues, wrong assumptions about how the world works. They are helpless in ways they did not expect. Early scenes emphasize what the hero *cannot* do, not what they can. NPCs do not automatically explain; they assume shared knowledge.
2. **Rule discovery** — gradually, through NPCs, observation, and failed attempts, the hero learns how the world works. Magic is real. Currency is strange. Social hierarchy is inverted. Time moves differently. Each discovery is a scene; Director shows the rule through consequence, not exposition. Hero must *ask* or *fail* to learn.
3. **Adaptation** — hero begins to move through the world with growing competence. They speak the language better. They understand what is taboo. They know which NPCs lie and which are reliable. Growth shows through small moments of ease: a conversation that flows, a shortcut now known, a cultural reference finally understood.
4. **Integration or resistance** — hero chooses whether to adapt further (become part of the new world) or maintain their original identity (remain an outsider who is fluent but not native). Either path is valid; do not force the hero to "become local." Both paths carry costs.

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **KNOWLEDGE asymmetry (bidirectional)** | `state-files/world-and-belief.md ## KNOWLEDGE.md` class: `character-known\|actor-known` | Hero holds `character-known` facts the world (NPCs) do not know (hero's origin, hero's previous world's rules). World holds `actor-known` facts the hero does not know (magic system details, cultural taboos, NPC hidden motives). This asymmetry is the engine: hero is not privileged; they are just as blind as any NPC to half the world's rules. |
| **World_type: game_system preset workflow** | `CAMPAIGN.md` `world_type: game_system\|magical\|historical\|hybrid` | When set to `game_system`, the world operates on mechanics similar to a game: levels, stats, clear progression. **New workflow:** Track explicit world-rules in `state-files/world-and-belief.md ## WORLD.md` (campaign world facts) and/or a dedicated `WORLD-GENESIS.md` card naming levels, stat axes, resource currencies, and progression thresholds. Hero learns these rules same as any NPC would—trial, error, NPC explanation (when generous). Hero has NO special access to a tutorial; they learn like anyone else. |
| **C3 Fluency-over-time (absolute_day + aging)** | `living-world.md` C3 time and age; `CAMPAIGN.md` calendar | Hero's fluency with the world improves over absolute_day time. A 3-month stay = basic fluency in language; a 1-year stay = cultural competence. Time is real; fluency compounds. Aging NPCs as time passes; the world moves while hero learns. |
| **Fluency track advancement** | `CAMPAIGN.md` `tracks: { fluency: N }`; optional | A `fluency` track (optional) advances as hero learns major rules, passes cultural tests, or demonstrates understanding. When track reaches thresholds (Director's choice), hero gains new capability: navigate alone, others assume they are native, earned community trust. Track resets or reframes if hero enters a new region with different rules. |
| **SKILL.md rule 7 knowledge classification** | `SKILL.md` rule 7; `integrity.md` player fairness | The lens reinforces: a hero-visible fact is available to the hero by fair play standards. A hidden fact (`gm-secret`) is never discovered through passive knowledge—hero must *ask*, *investigate*, or be *told* by an NPC. No info withheld unfairly; world's ignorance of hero is as real as hero's ignorance of world. |

---

## Fluency-Gated SITUATIONAL Penalty (Optional Mechanical Depth)

When the hero attempts an action requiring fluency they lack (negotiating in an unfamiliar market, navigating a strange hierarchical ritual, deciphering a magical system's cost), the Director MAY apply a **SITUATIONAL penalty (−1 to −2, within the ±3 bound per `resolution.md`)** on the roll. This penalty **decrements as the `fluency` track advances** — reflecting the hero's growing competence in the world's logic.

This is **opt-in guidance only**: it uses the existing SITUATIONAL mechanism, adds no new mechanic, and serves as an advisory rule for Directors who want learning to have mechanical teeth. It makes the cost of ignorance concrete and the progress of understanding quantifiable, without creating new subsystems. The Director offers the penalty before the roll ("Your unfamiliarity with this market's customs costs −1 to negotiate here") — the player knows what they are paying and can choose to attempt anyway, accept the penalty, or find another path.

---

## NPC Emphasis

Isekai NPCs are the hero's primary teachers and mirrors of their own blindness. The lens recommends:

- **Mentors and guides have motives** — an NPC who teaches the hero should have a reason: self-interest, curiosity, pity, obligation. An NPC who helps the hero without motive is a missed opportunity. Is the NPC trying to recruit the hero? Studying them? Using them as a tool? All are valid. Their `drives` encode their actual reason, not just generosity.
- **NPCs assume shared knowledge; they do not explain automatically** — when an NPC speaks, they skip over things everyone local knows. The hero must *ask* to learn. Director should not auto-explain; if the hero does not know a word, they encounter it in dialogue and must deduce it or ask for help. This keeps learning *active* (hero agency in choosing what to investigate) and *costly* (hero exposes their ignorance, social friction).
- **Cultural difference creates friction** — an NPC who is kindly should still become impatient when the hero asks the hundredth obvious question. An NPC invested in the hero should show fatigue sometimes. Consistent NPCs do not have infinite patience; they have their own lives and frustrations. Reload their `current_emotion` before scenes where they re-explain basic things; weariness or affection should be audible.
- **Some NPCs will not accept the hero** — a xenophobic or isolationist NPC should *remain* xenophobic; their resistance to the hero is not an obstacle to overcome but a reality to navigate. Hero may prove their worth through action, but the NPC's initial prejudice is their authentic stance. Not every NPC bridge is crossable.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
world_type: game_system   # or: magical | historical | hybrid
```

- **`game_system`** — world operates on mechanics similar to a game: levels, stats, clear progression. Hero must figure out and exploit the logic. NPCs equally bound by the rules; hero has no special access. Workflow: author the explicit world-rules at genesis per `world-genesis.md`, recorded as `WORLD.md` facts (documented in `state-files/world-and-belief.md`), name stat axes and progression thresholds. Hero learns by trial, error, NPC explanation.
- **`magical`** — world is magical or fantastical; rules less codified and more cultural. Hero learns through observation and relationship. Magic may be common knowledge or rare secret. No explicit stat system.
- **`historical`** — world is an alternate or historical earth; rules grounded in culture, technology, and politics. Hero's unfamiliarity is a language/custom barrier, not a rules barrier.
- **`hybrid`** — combine elements. A magical world with game-like progression systems, or a historical setting with magical elements the hero must learn.

**Rating ceiling.** At `standard`, the new world bleeds: the first goblin fight leaves the hero shaking over a corpse, a party member dies in the dungeon and does not respawn. At `mature-18`, isekai shows its darkest form — a world where the hero wakes in a slave collar, summoned-hero programs that are really weapons conscription, demon lords and kings who torture and massacre, the hero's modern conscience breaking as they learn to kill and loot like a local, dungeon deaths described in full, and adult-companion seduction (the succubus contract, the noble's bargain) written up to the fade per `integrity.md §7`. Reincarnation-as-a-child arcs keep every romantic or sensual beat until the hero and partner are adults; no exceptions.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **mythic** (gods and world-shakers; scale x10: a city / a mountain). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`SKILL.md` rule 7 (knowledge classification)** — gm-secret facts require active investigation; no passive discovery. This rule is central to isekai fairness.
- **`living-world.md` C3 (time and age)** — if isekai involves time manipulation or a different time-scale world, track how hero's understanding of time shifts.
- **`state-files/world-and-belief.md ## WORLD.md`** — track what hero knows (`character-known`) vs. what is common knowledge locally (`actor-known`). For `world_type: game_system`, track world-rules (levels, stat axes, progression rules, resource currencies) in WORLD.md facts or a dedicated WORLD-GENESIS.md card.
- **`state-files/memory-and-scenes.md` JOURNAL salience** — discoveries of world-rules carry elevated salience (stay in memory longer).
- **`integrity.md` § player fairness** — player agency preserved; hero's learning and choices determine their path, never information withheld unfairly.
- **`prose-craft.md` D1–D3** — sensory detail on the new world grounds its strangeness in feeling; cultural friction is shown, not told.

---

## Example: Exposition vs. Authentic Discovery

**Rushed (world explained immediately):**
> A local tells you the magic system. You now understand how to cast spells. You cast a spell successfully.

**Isekai pacing (discovery through consequence and active learning):**
> You cast what you thought was a simple spell—you saw another mage do it. But you mispronounced the word, or used the wrong gesture, or did not understand the *cost*. The spell backfires: the fire runs up your own arm and cooks the skin to the elbow, or it summons something that takes the guide's hand off at the wrist before it can be banished. An NPC rescues you, exhausted. Later, they explain (vaguely) that magic requires more than words. You have questions they do not answer. Over sessions, through trying and failing, you begin to understand. A gesture matters. Intent matters. Cost matters. No one explained this to you; you learned it because you had to, and that knowledge is yours, earned through risk.

**Game-system workflow note** — if `world_type: game_system`:

Track the explicit rules the hero must learn as world facts in `WORLD.md` or a dedicated world-card:

```markdown
# World-genesis (game system rules)
| rule | value | discovered_turn |
|------|-------|-----------------|
| Character levels | 1–20; gain XP from quests; level threshold 100XP | T0000 (witnessed NPC level up) |
| Stat axes | STR / DEX / CON / INT / WIS / CHA (−1 to +3); derived from level | T0003 (hero measured by guide) |
| Mana pool | mana = level × 5; recovers 5/rest; spells cost 5–15 mana | T0005 (hero casts and depletes) |
| Crafting | recipe discovery drops from enemies; recipes teach in anvil NPC's shop | T0008 (hero finds first recipe) |
```

This discipline ensures the hero's learning is grounded in *actual* discovered mechanics, not hand-waved assumptions. Every rule is earned, not gifted. This reflects isekai's core: the world has its logic, and the hero must crack it.

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `manga` or `cinematic` | Fish-out-of-water reactions read well in paneled or cinematic framing. |
| `scene_length` | `standard` | Space to show the hero misreading, then learning, the new world. |
| `content_rating` | `standard` (match the destination world's tone; `mature-18` for dark isekai) | Set to the world you drop the hero into; `mature-18` = slavery, conscription, torture and graphic dungeon death at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`. |
| `tracks` | `{ fluency: 5 }` | The fluency meter the SITUATIONAL penalty decrements against as the hero adapts. |
