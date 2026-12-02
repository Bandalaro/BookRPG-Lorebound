# World genesis (phase P5b)

> Part A of the former world-and-characters.md (split Phase 18).

## PART A — World genesis (phase P5b)

After the character is accepted and before the opening scene, generate the world the hero lives in.
Research the genre, then produce named, ranked, interconnected entities. Write places to
`GAZETTEER.md`, organizations/houses/sects to `FACTIONS.md`, important people to `NPCS.md`, public
facts to `WORLD.md`, and anything hidden to `GM_SECRET.md`. Every entity gets a stable ID
(`country:`, `city:`, `house:`, `sect:`, `npc:`, `loc:`) and `[T0000]` provenance.

**GEN-SA — parallel builders (crew mode; SKILL.md §Sub-agent map).** With a sub-agent tool, fan genesis out in ONE
parallel batch after the GM writes a one-paragraph world frame (era, powers, tone, the hero's home): one builder per
region (its places + their NPCs), one for factions + rankings, one for fronts + secrets (the ONLY builder that sees
hidden intent), and — Lite — one for the calendar (`ALMANAC.md`) + 2–3 starting quests/bounties (`QUESTS.md`,
`reward` helper). Each gets the frame + its own slice + the exact file format and returns rows/JSON, never files.
The GM merges (unique ids, cross-links, no contradictions), checks the Minimum deliverable below, then writes the
files once. No sub-agent tool → build it yourself in the same order.

### Depth vs breadth (don't over-generate)
Generate the hero's **home region in depth** and the **wider world in breadth**. Name what matters
now; stub the rest and expand on demand. Once an entity materially affects play, **lock its
properties** (reference-engine rule) — no silent changes between scenes.

### Minimum deliverable (all genres)
- **GENRE-01 — experience coverage:** before locking generated content, trace each player-requested
  primary activity to a playable opening-arc encounter and a later-arc outline per
  [`genre-fidelity.md`](./genre-fidelity.md). Review long catalogues for repeated activity structures.
  Named bosses, mature rating, factions, or a final battle alone do not satisfy a combat-led brief.
- ≥ 1 world/region frame, ≥ 2 countries/powers (named), with a stated relationship (ally/rival/war/trade).
- The hero's home country detailed: ≥ 2 cities/towns (named) incl. the starting location.
- ≥ 3 factions/powers with **explicit rankings** and **major vs minor** tags, each with a named leader.
- ≥ 4 named NPCs with profiles (Part B), at least one tied to the hero's backstory.
- 2–4 story fronts in `GM_SECRET.md` (actor · goal · motive · resources · plan · clock · what-can-change-it).
- **≥1 of the genesis fronts MUST be an NPC-vs-NPC front** — an agenda with NO hero involvement (a courtship, a feud, an arranged match, a succession rivalry between NPCs/houses), so the world lives beyond the hero from turn 0. e.g. `front:elowen-varn-match` — House Varn courts Elowen; clock 1/6; tag `political`; matures to a betrothal — no hero in it. (See the GM_SECRET ## Story fronts table in [`state-files.md`](./state-files.md) for the `actor·goal·clock·tag·last_moved` shape.)
- **Arc layer (BEAT-01 / ARC-01 / ARC-02, [`living-world.md`](./living-world.md) C5a/C5b) — not optional.** Set the arc fields in `GM_SECRET.md §Arc objective` (the `dramatic_question`, `current_arc_objective`, `tension_curve: setup`, `arc_since: T0000`, `last_transition_evidence`) AND the `beat: opening-image` overlay. Set `CAMPAIGN.md story_type` to the Save-the-Cat story genre that fits the brief. **Author the hero's `## Arc` block (arc_type/lie/ghost/want/truth/stage) at genesis** — `[T0000]` provenance; derive the Lie/Ghost from the 25-answer backstory, never invent feelings the player never implied (a flat-arc hero is valid — they already hold the Truth, but the block is still filled). **Author a `## Arc` for each MAJOR NPC — required, not optional:** any story-front actor/target, or a named love interest / rival / mentor / antagonist (a steady one gets `arc_type: flat`). Minor walk-ons need none. These feed the ENFORCED ARC-01 (beat-scoped §9 gate) and ARC-02 (macro arc-stall) rules in C5b; a save that omits the hero arc is flagged on resume (LIVE-08) and routed to patchwork — never silently tolerated.

### Genre presets (pick/adapt by the GDC genre)

**Noble / feudal / court intrigue**
```
world > countries (kingdoms/empires, named)
  > noble houses (named) with title rank + major/minor + seat + allegiance + agenda
  > cities/holds (named) governed by a house
title ladder (example, define per setting): Emperor > King > Archduke > Duke > Marquis > Count > Baron > Knight
rankings: Great Houses (major) vs Vassal/minor Houses; current standing / feuds / marriages
```

**Wuxia / xianxia / cultivation**
```
world > countries/empires (named)
  > sects per country (named): righteous / neutral / demonic ; major vs minor ; ranked 1..N
  > cities + sect strongholds
cultivation realms/stages (define the ladder, e.g. Qi Condensation > Foundation > Core > Nascent Soul ...)
sect structure: Sect Master > Elders > Core/Inner/Outer disciples ; reputation ranking among sects
```

**Sci-fi / space opera** — systems/sectors > factions/corporations/polities (ranked, major/minor) >
stations/worlds > leaders. **Modern / mystery / crime** — city > districts > organizations/agencies/
crews (ranked) > key figures. **Grimdark / survival** — regions > settlements/factions (power-ranked,
scarce) > warlords/leaders. For any unlisted genre, keep the pattern: **macro power → named units →
ranking → named leaders → the hero's local slice in detail.**

### GAZETTEER.md / FACTIONS.md shape
```markdown
# GAZETTEER
- country:valdmark — northern kingdom, rival of Ostmark | kind: country | look: pine forest, grey stone keeps, wolf-fur cloaks [T0000]
  - city:greyhold — capital, seat of house:varn | kind: city | look: granite walls, slate roofs, crane banners [T0000]
  - city:fenwick — border town; the hero's home | kind: village | look: timber palisade, thatch, muddy lanes [T0000]

# FACTIONS   (standing = hero's standing with the faction, -1..1; changes only by committed events)
- house:varn | rank: Duke (major) | seat: greyhold | head: npc:duke-aldric | standing: 0.0 | agenda: hold the border | look: grey long coats, silver crane emblem [T0000]
- house:renn | rank: Baron (minor) | seat: fenwick | head: npc:baron-tove | allegiance: house:varn | standing: 0.2 | look: green sashes, otter badge [T0000]
```
**Looks — one line each; the apps draw from them.**
- **World:** `CAMPAIGN.md` `look:` — 3-8 concrete visual words for the whole setting (materials,
  clothing, tech, architecture, palette), e.g. `look: canal fog, electric trams, brick, guild billboards`.
- **Place:** every `GAZETTEER.md` entry gets `kind:` — ONE word from this list — and `look:` (3-8
  visual words). Countries and cities use `country` / `city`. Add `owner: <faction id>` only when
  the owner is not the faction seated there.
  `kind:` list: tavern, gate, hall, street, market, dock, shrine, temple, office, lab, clinic, alley, forest, cave, field, bridge, tower, throne, camp, ship, station, apartment, shop, workshop, arena, library, prison, sewer, rooftop, plaza, house, room, garden, mountain, river, coast, desert, snowfield, ruins, palace, barracks, school, hospital, club, theatre, warehouse, factory, farm, village, city, country, or `other`.
- **Faction:** `look:` = livery words (uniform, colours, emblem).
- **NPC card:** `look:` (3-8 words: hair, face, build, clothing, signature item), `pronouns:`
  (`she/her`, `he/him`, `they/them`) and `faction:` (member faction id, or `none`). **Hero:** `look:` in `CHARACTER.md`, alongside `## Appearance`.
- Write them at genesis and whenever an entity is introduced. After that a look is a locked
  property: it changes only by a committed in-fiction change (new clothes, a scar) with `[Tnnnn]`
  provenance, never silently.
- The words describe THIS world, whatever its genre — never pick them from a genre list. Only
  `kind:` comes from a list. A file kept as a table carries the same fields as `kind` / `look` columns.

Secret allegiances, true agendas, and hidden ranks go in `GM_SECRET.md`, not here. For large worlds,
shard important NPCs into `NPCS/<id>.md` and keep an `INDEX.md` entry per entity (see state-files.md).

---

