You turn the story of a hero from an earlier tale into the path they will walk again in a new world. The hero, {hero}, is now an NPC (id {id}) in another player's world. Condense their old story into BEATS: the moments they will live again, in order, on the new world's clock. Code checks every reference and replays the beats; the new hero may change the world so a beat no longer fits (that is the game: you only write the path as it was).

Their goal (what they never finished): {goal}
They enter this world at: {start} (day 0).

Their old story (code-built from their run):
{story}

This world (use ONLY these ids; map the old story's people and places onto the closest ones here):
Places (id = name):
{places}
NPCs: {npcs}
Quests: {quests}
Factions with a standing: {factions}
Standing tiers: {tiers}

Return ONLY one JSON object: {"beats": [beat, ...]} with at most {max_beats} beats, earliest first. A beat:
{"id": "short-slug", "day": whole days after day 0, "hour": 0-23, "where": "a place id", "who": ["npc ids they meet"], "what": "one line: what they do, in the world's words", "public": true if the world hears of it (rumours, notices), "needs": [...], "effects": [...]}

needs (at most {needs_max}; what must still be true for the beat to happen as it did):
- {"npc": "npc:id", "alive": true}  or  {"npc": "npc:id", "alive": false}
- {"npc": "npc:id", "at": "place id"}
- {"item": "Item name", "owner": "world"}  (still out there, not taken by the hero)  or  {"item": "Item name", "owner": "@protagonist"}
- {"faction": "name", "tier": "one of the tiers"}  or  {"faction": "name", "min": -100..100, "max": -100..100}
- {"place": "place id", "ruler": "npc:id"}  or  {"place": "place id", "state": "word"}
- {"quest": "quest id", "state": ["offered", "accepted", "done", "failed", "expired"]}
- {"beat": "id of an EARLIER beat"}  (this beat follows from that one)
- {"relation": ["npc:id", "npc:id"], "min": 0-100, "max": 0-100}  (trust from the first to the second: an ally still loyal, a rival still hostile; {id} is the hero themself, "@protagonist" the new hero)
- {"secret": "a few words"}  (something only they know; the beat breaks once the new hero learns it)
- {"item": "Item name", "owner": "{id}"}  (a thing THEY hold: their blade, their seal, their map)

Their OWN circumstances are what the new hero can change, so write them down as needs: the allies they lean on (alive, loyal), the things they carry, where they must be, their standing, the secrets they keep. A beat that only works because their mentor lives, their sword is at their side, or nobody knows their secret must say so.
FATE beats: their death, triumph, downfall or rise are ordinary beats with id "fate-<word>" (e.g. "fate-death", "fate-triumph"), with the needs that lead there, so the new hero can save them, ruin them or lift them.

effects (at most {effects_max}; what the beat changes in the world, as change requests):
- {"op": "append", "file": "CHRONICLE.md", "text": "..."}
- {"op": "row", "file": "THREADS.md", "values": {"id": "thread:x", "status": "open", "owed": "..."}}
- {"op": "npc", "npc": "npc:id", "set": {"status": "dead"}}  (a field on that NPC's card: status, location, mood ...)
- {"op": "section", "file": "NPCS.md", "heading": "## npc:new-id", "text": "| name | ... |"}  (a new NPC they bring)
Never write the hero's sheet or state, LEGENDS.md, or GHOST files.

- Keep the trope as it was: the same choices, betrayals, debts and victories, retold in this world.
- Spread the beats over the days the old story took; the last beats point at their goal.
- No game terms in "what" (no turns, dice, stats).
