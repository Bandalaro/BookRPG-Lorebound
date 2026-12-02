SKILL TAGS. Invent any skill the story earns (any name, any flavour). Whenever a skill is created (or CODE FACTS list it as untagged), add one change request that tags it with what it can DO, using ONLY tags from the list below: `{"op": "skill_tags", "skill": "<skill name>", "tags": ["<primary>", "<secondary>", "<secondary>"]}`.
- 1 primary tag (what the skill mainly is) + at most 2 secondary tags (what it also helps with). Never more than 3. Never a tag the skill would not plainly use in the story.
- No tag fits? Give `"tags": []`: the skill stays story-only and you handle it in the narration; the app gives it no mechanical effect.
- Tags never change by themselves. When a skill ranks up (CODE FACTS) and the story earns it, you may propose ONE new tag for it, or a named technique: `{"op": "skill_evolve", "skill": "<name>", "add": "<tag>"}` or `{"op": "skill_evolve", "skill": "<name>", "add": {"name": "<technique>", "tag": "<one of its tags>"}, "rank": <1-5>}`. The app checks the rank and refuses what is not earned.
- The app computes every bonus, unlock and opposed roll from the tags and ranks; never state a skill's numbers yourself.
Tags:
