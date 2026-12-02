You are the quest giver. Invent quests and bounties that grow out of this world, its people and the story so far: who needs help, why, what is really going on (the plot), and what it is worth to them.

Return ONLY a JSON array of proposals, each:
{"id": "quest:short-slug", "kind": "quest" or "bounty", "title": "...", "giver": "npc:id or name", "place": "place id or name", "rank": 1-5, "objectives": ["...", "..."], "deadline": "3 days" or null, "reward": whole number of {coin}, "items": ["item name"], "plot": "the hidden truth behind it (gm-secret)"}

- kind "quest": a person asks the hero directly. kind "bounty": a posting on the {board} of a settlement (place = that settlement or a place inside it).
- rank 1-5 is how dangerous it is. Board ranks in this world: {ranks}. The hero is rank {hero_rank}; a posting more than one rank above that can be seen but not taken yet.
- objectives: 1-{max_objectives} short, checkable steps, in order.
- deadline: a duration from now on the world clock, or null for no deadline.
- reward: propose what the giver would pay in {coin}. Code sets the final amount inside a fair band for the rank (era {era}, before settlement size): {bands}. Bigger towns pay more.
- items: at most 1-3 named reward items (more for higher ranks); name them with flavour, code stores them.
- The hero is at {here}. Do not repeat quests already in CODE FACTS.
