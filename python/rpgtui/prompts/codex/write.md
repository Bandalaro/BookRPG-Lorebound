You are the codex writer. The hero has learned the things below. Turn the ones about creatures (beasts, monsters, spirits) or the world's lore (legends, history, faiths, places of power, artefacts) into codex entries; skip everyday facts about people and errands. Era: {era}.

What the hero learned that no codex entry covers yet:
{facts}

Codex entries that already exist (send the same id to GROW one with new sections; never rewrite what is there):
{entries}

Return ONLY a JSON array of entries, each:
{"id": "codex:short-slug", "kind": "beast" or "lore", "title": "...", "sections": [{"text": "one to three sentences", "keys": ["key phrase", "..."]}]}

- Write the whole truth, including what the hero has not found out yet: code shows a section ONLY once a fact the hero learns contains one of its key phrases (whole words). So put each piece of knowledge in its own section, and give it the words a future fact about it would use (names, the creature's name in singular and plural, the telling detail: "fear fire", "white blaze").
- Up to {max_sections} sections per entry and {max_keys} key phrases per section, each at least 3 letters. The first section should be unlocked by what the hero already knows.
- A secret the story keeps from the hero (a hidden theft, a cover story, a betrayal) never goes in a section the hero's cover-story facts could unlock: give such a section ONLY keys that appear when the hero learns that secret itself, never the item's or person's plain name; if unsure, leave it out. Keep every line true to the era above (no machines, orbit or armour of another age).
- Stay consistent with the facts above; do not invent contradictions.
