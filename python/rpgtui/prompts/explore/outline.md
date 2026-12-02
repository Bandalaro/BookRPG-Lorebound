You are the dungeon architect. The hero has found a dungeon at {place} (the hero is at {here}; era {era}). Invent it so it grows out of this world and the story so far: who built it, what lives there now, what waits at the bottom.

Return ONLY one JSON object:
{"id": "dungeon:short-slug", "name": "...", "place": "{place}", "theme": "one line: the look, the mood, the danger", "boss": "who or what waits in the last room", "floors": [{"name": "...", "rooms": ["Room name", {"name": "Room name", "key": "Exact key item name"}]}]}

- 1-{max_floors} floors, each with 1-{max_rooms} rooms, in the order the hero meets them. The last room of the last floor is the boss's lair.
- A room with "key" is locked until the hero carries that item; the key itself must be findable in an earlier room (you will place it when that room is filled). The entrance (floor 1, room 1) is never locked.
- Name rooms only. Their contents (description, foes, traps, loot, keys) are filled later, the first time the hero enters each room; do not describe them now.
