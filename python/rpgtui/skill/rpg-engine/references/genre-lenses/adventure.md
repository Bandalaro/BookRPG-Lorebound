# Adventure Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: adventure` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

This lens tunes Director emphasis for campaigns centered on travel, locale discovery, and world variance. Adventure leans on **Director move-menu bias to reveal/opportunity** (Stage 1), **lexical-route recall-rag** for location keywords, **elevated JOURNAL salience on discovery-deeds**, **world-news distant-channel NPCs**, and **sensory prose D1–D3 environmental detail**. The core discipline: journey and locale variance, not combat escalation.

---

## Pacing: Departure → Waypoint → Arrival → New Departure

Adventure cycles through discovery. Each location is a waypoint, not a destination:

1. **Departure** — hero leaves known locale. Rumors are gathered; route sketched; NPCs joined or met. World expands outward.
2. **Waypoint discovery** — each new locale presents three-to-five distinct elements: a landmark, an NPC, a cultural practice, a danger, a rumor about further places. Not every element requires a roll; observation and curiosity drive discovery.
3. **Obstacle or choice** — travel obstacle (weather, puzzle, moral bind, NPC demand). Adds cost to moving forward or cost to staying. Choice matters.
4. **Arrival and pivot** — destination reached. New questions emerge. Arrival is new departure point, not ending. Loop repeats.

**Vary locales materially.** The lens tunes for environmental contrast: city (vertical, dense, anonymous), then wilderness (open, time-marked by weather), then ruin (layered, alien script), then settlement (tight-knit, everyone knows each other). Each *feels* different — sights, sounds, available resources, NPC culture. If every scene is a tavern, it is not adventure; if each location is a new possibility-space, it is.

**Emphasize map and time.** Track travel distance, direction, absolute_day progression (per `CAMPAIGN.md` calendar and `living-world.md` C3). Hero's position in world matters. A map (literal or narrative) helps Director seed locations and NPCs the player may revisit with new context. Revisit opportunities are discovery opportunities.

---

## Engine Hooks

This genre leans on:

| Hook | Field/Axis/Stage | Concrete Tuning |
|------|------------------|-----------------|
| **Director move-menu (reveal/opportunity bias)** | `turn-loop.md` Stage 1, Director soft moves | Director leans toward reveal moves over obstacle moves. Reveal: "As you crest the ridge, the river valley appears—a city you did not know existed." Opportunity: "A merchant convoy offers to share camp." |
| **Recall-RAG lexical route** | `state-files/memory-and-scenes.md` recall-rag location keywords | When the hero revisits a location, salience decays but location keywords remain. Lexical route prioritizes location names, landmarks, NPC names tied to place over abstract plot points. |
| **JOURNAL discovery-deed salience** | `state-files/memory-and-scenes.md` JOURNAL salience base | Discovery-deeds (visited new location, learned rumor about distant place, mapped waypoint) carry base salience ~0.8 instead of ~0.6. Discoveries stick in memory longer. |
| **Reward weights discovery** | `CAMPAIGN.md` `reward_weights: discovery` | Discovery-deeds yield advancement points. Finding a new location, learning a rumor, meeting an NPC with new knowledge — these reward mastery. Combat or simple resource acquisition reward less. |
| **World-news distant-channel** | `turn-loop.md` Stage 6 world-news surfacing (NEWS-01 / NEWS-02) | NPCs the hero meets carry news from distant places via the news-queue. Tavern gossip, merchant tales, wanderer rumors — these seeding distant events (fronts maturing elsewhere) keep the world alive while the hero travels. |
| **Absolute day + C3 travel/time** | `living-world.md` C3 time and age; `CAMPAIGN.md` calendar | Travel takes time. Days pass; NPCs age a week while hero crosses the desert. Seasonal change is real (summer → autumn). Age matters; a 3-month journey is not instant. |
| **Prose D1–D3 sensory environment** | `prose-craft.md` D1 panels, D2 sensory detail, D3 pacing | Each new location *shows* distinct sensory signature. Violet flowers in the temple meadow, salt-smell of the port city, dust-taste of the merchant quarter. Contrast makes discovery tangible. |

---

## NPC Emphasis

In adventure campaigns, every NPC is rooted in place and carries knowledge of routes. The lens recommends:

- **Drives connected to geography** — companion or guide NPCs should have explicit ties to locations: hometown, destination, place they fear or long for. `drives: to reach my sister in the western settlements` is portable across the campaign; `drives: to be useful` evaporates when removed from utility context. Geographic drives tie NPC agency to the hero's travel.
- **Foreknowledge of the world** — at least one NPC should carry knowledge the hero lacks. Their `speaks_about` block (per `NPCS.md` card) references places not yet visited, people not yet met, rumors about routes ahead. They are a living map; their caution or enthusiasm shapes the hero's readiness.
- **Travel voice shift** — same NPC sounds different in tavern, wilderness camp, ruined tower. Reload `NPCS.md` card + `current_emotion` before each location change, especially if they have traveled multiple zones with the hero. Cumulative weariness, wonder, or wariness should be *audible* in how they speak.
- **Localized relationships** — NPCs have connections to specific places. Innkeeper in town A estranged from sibling in town B. These ties create continuity when hero returns and subplot-resolution opportunities across campaign arcs.

---

## Optional Presets

Add to `CAMPAIGN.md` (optional field — absent means the Director chooses):

```
adventure_scale: intimate   # or: vast | episodic
```

- **`intimate`** — campaign explores single region deeply. Many revisits to same locations. NPCs densely interconnected. Distance between towns = 1–3 days. Suitable for focused regional story where the world contracts, not expands.
- **`vast`** — hero crosses continents or worlds. Each new location appears once, maybe twice. World is wide; new zones are years apart. Suitable for high-travel stories where scope is distance itself.
- **`episodic`** — hero visits distinct regions, each with local story arc, before moving on. Each zone semi-closed. Regions are weeks apart. Suitable for "journey across the world, solving local problems" campaigns.

**Rating ceiling.** At `standard`, the road is genuinely lethal: a companion dies of fever on screen, a rope bridge takes a porter, a village is found burned. At `mature-18`, adventure delivers the frontier at its worst — slave caravans and the auction block seen up close, cannibal tribes and their larders, explorers frozen into the ice with their last journal entries, plague towns, a guide who sells the party to bandits, the hero amputating their own frostbitten toes, and the charged tension of road-companions sharing one bedroll before a fade per `integrity.md §7`. Discovery stays the engine; the world it uncovers is allowed to be savage.

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **`turn-loop.md` Stage 1 (Director)** — bias toward reveal/opportunity moves over obstacles.
- **`living-world.md` C3 (time and age)** — travel takes absolute_day time; aging and seasonal change are real.
- **`turn-loop.md` Stage 6 (world-news surfacing, NEWS-01/02)** — distant events reach the hero via rumor/messenger channels, never omniscient narration.
- **`state-files/memory-and-scenes.md` ## JOURNAL salience and `recall-rag.md` lexical route** — discoveries stick in memory via location keywords.
- **`state-files/world-and-belief.md`** — track location cards and NPC relationships per place.
- **`prose-craft.md` D1–D3** — sensory and environmental detail is the lingua franca of adventure.

---

## Example: Discovery-Rich Waypoint vs. Thin Arrival

**Thin waypoint (no discovery):**
> You reach the ancient temple. It is a ruin, overgrown and quiet. You camp and move on.

**Discovery-rich waypoint (layered impression, opens questions):**
> The temple rises from a meadow of violet flowers—poisonous, you learn from a hermit camping nearby. The doors are sealed with wax that is not old; someone has closed them recently. Deeper in, pillars are carved with a script you do not recognize, but the hermit reads it—barely. They tell you it is a trade language spoken by merchants five kingdoms away. In the nave, you find offerings left this week: incense, bread, a child's wooden carving — and behind the altar, a dry well floored with the bones of the last people who broke the wax. Someone tends this place. No one you have met yet, but someone. The temple is not dead; it is waiting.

Each detail opens a question: Who sealed the doors? What trade routes pass here? Who comes here? These questions feed the hero's next waypoint-choice and the Director's next location-seed. The discovery itself becomes a thread (location card, waypoint memory, potential returning point with new context).

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` | Wide establishing shots for new locales; cinematic cuts between travel legs. |
| `scene_length` | `standard` (auto-escalate to `cinematic` on a major discovery) | Journey legs breathe; a new place earns a longer scene. |
| `content_rating` | `standard` (or `mature-18` for a savage frontier) | `standard` = real lethal peril, on-screen death; `mature-18` = slavery, cannibalism, plague, betrayal and graphic survival injury at full weight (see Rating ceiling). Sexual content fades per `integrity.md §7`. |
