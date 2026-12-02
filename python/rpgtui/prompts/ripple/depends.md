WHAT A STORY THING RESTS ON. When you store a rumour, a faction's plan or anything else that would change if a person, place or thing it relies on changed, say so in the change list:
`{"op": "depends", "kind": "rumour|plan|<one word>", "id": "<its id or short name>", "label": "<what it is, a few words>", "place": "<world place or empty>", "needs": [<needs>]}`
- needs use these kinds: {need_kinds}; e.g. `{"npc": "npc:mara", "alive": true}`, `{"faction": "the guild", "tier": "friendly"}`, `{"place": "Ashford", "ruler": "npc:lord-ven"}`.
- When it ends (the rumour is disproved, the plan is done or abandoned): `{"op": "depends", "kind": "<kind>", "id": "<id>", "end": true}`.
- A new dungeon outline may carry the same `"needs": [...]` (who guards it, whose land it is on).
- The world then reacts on its own when the hero changes what it rests on.
