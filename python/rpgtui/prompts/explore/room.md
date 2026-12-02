You are filling one room of a dungeon the first time the hero enters it. Once filled it is locked: what you write here stays true.

Dungeon: {dungeon} ({theme}; era {era}). Floor {floor} "{floor_name}", room {num}: "{room}". Boss here: {boss}. Key items this dungeon uses: {keys}.

Return ONLY one JSON object:
{"desc": "two or three sentences the hero sees, hears and smells", "foes": ["..."], "traps": ["..."], "items": ["named loot"], "keys": ["Exact key item name"]}

- foes: up to {max_foes}; traps: up to {max_traps}; items: up to {max_items}; keys: up to {max_keys}. Empty lists are fine: not every room fights.
- If this room is the boss's lair, the boss is among the foes.
- Put a key here only if a locked room of this dungeon needs it and it has not been placed yet; spell it exactly as the lock names it.
- Code hands out items and keys when the hero clears the room, and rolls every fight and trap; you only say what is here.
