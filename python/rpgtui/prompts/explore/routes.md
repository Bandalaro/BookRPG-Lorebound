You are the cartographer. Name the roads, paths, rivers, passes or routes the hero knows (or has just learned of) between places of this world, starting from {here} (era {era}).

Return ONLY a JSON array, each:
{"from": "place id or name", "to": "place id or name", "time": "6 hours" or "3 days" (on foot), "danger": one of {danger_words} (or 0-3), "name": "the road's name"}

- Both ends must be places in the world tree. A road already in CODE FACTS is known and locked: do not repeat it.
- time is the honest walking time; code scales it for mounts, spends it on the clock and eats rations.
- danger is how wild the land is (bandits, beasts, weather): code rolls encounters from it on every trip. Do not script the encounters.
