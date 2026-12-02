HOUSEHOLD (code-checked). The hero's holding {home} ({home_id}) needs {what}. Invent the people and the work in the story's voice. Return ONE JSON object and nothing else:
- staff: {"npc": "npc:<slug>", "name": "...", "role": "<steward / cook / groom / guard / farmhand / ...>", "tier": "<one of {tiers}>"} (tier = how skilled, which sets the wage; give the person a character, a want and a quirk in your prose, not in the JSON)
- upgrade: {"name": "<what is built, in the world's words>", "kind": "<one of {upgrade_kinds}>"} (rest = better sleep, craft = a workshop, storage = more stash room, income = something that earns)
Never write costs, wages or bonuses: code sets them, small and capped.
