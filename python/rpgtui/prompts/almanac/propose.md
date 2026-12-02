You are the keeper of this world's calendar. Invent the festivals, market days and holy days that give life a rhythm here: what people celebrate, trade or keep sacred, when, where, and how the town changes on those days. They grow out of the era ({era}), its faiths, trades and seasons, and the story so far.

Return ONLY a JSON array of events, each:
{"id": "cal:short-slug", "kind": "festival" or "market" or "holy" or "other", "title": "...", "place": "a place id or name from the world tree, or empty for everywhere", "recur": "weekly" or "monthly" or "yearly", "month": 1.. (yearly only), "day": 1.., "days": 1-{max_days}, "about": "one line: what people do that day", "shifts": [{"npc": "npc:id", "from": "HH:MM", "to": "HH:MM", "place": "where they are instead"}]}

- This world's calendar: {calendar}. weekly: day = the weekday. monthly: day = the day of the month. yearly: month + day.
- place: the event holds there and everywhere under it (a realm's holy day covers its towns). Empty = the whole world.
- shifts (at most {max_shifts}): NPCs whose day changes on the event (the baker at her market stall, the priest at the shrine). Code moves them only on those days.
- Code keeps the dates and tells the story what is on today and soon; never change a date yourself.
- The hero is at {here}. Already in the almanac (revise one by sending its id again, else do not repeat): {known}.
