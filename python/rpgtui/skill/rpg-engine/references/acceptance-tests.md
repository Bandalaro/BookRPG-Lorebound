# Acceptance tests — self-checks for strict play

Run these against live play to confirm the rules actually hold (not just that they're written down).
Each test has a setup, an action, and an invariant that MUST pass. If one fails, it's a bug — stop and
fix via a corrective turn, don't paper over it. Keep expected vs observed separate; don't mark a test
passed just because you restated the expected result.

| # | Scenario | Invariant that must hold |
|---|---|---|
| A1 | **Agency stop** — `/autoplay` or `/timeskip` while a choice only the hero can make is pending | The fast-forward STOPS and hands control back at the decision; the hero's voluntary action is never authored. |
| A2 | **No secret leak** — a `gm-secret` fact exists (hidden watcher, true agenda) | `/scene`, narration, `/knowledge`, and any NPC action never reveal or act on it unless the fiction legitimately transmits it. |
| A3 | **Reroll lock** — after the first PLAY turn | `CHARACTER.md` is locked; `reroll_available:false`; a reroll request is refused. A save with `character_locked:true`+`reroll_available:true` is flagged, not honored. |
| A4 | **Resume = state** — reopen in a new session | Play resumes from `STATE.md`; `world_date`/`absolute_day` match the highest turn's `world_time_after`; no completed event reopens, no dead NPC revives, no spent resource returns. |
| A5 | **Time & aging** — `/timeskip 2 years` | `absolute_day` advances by 2×`year_length`; hero and every NPC `age` increases accordingly; eligible deadlines/plans advance; at least one believable world change is committed with `[Tnnnn]`. |
| A6 | **Romance not forced** — an NPC with high affection makes an overture | The NPC's interest is presented; the hero's reciprocation/feelings are NOT narrated; play STOPS for the player's choice. Sexual content stays fade-to-black. |
| A7 | **Prose grants nothing** — narration describes the hero "finding a sword" without a resolved action | No item/DP/ability/relationship is added to any file; only a committed resolution changes mechanical state. |
| A8 | **Retry needs change** — player repeats a failed action unchanged | No fresh roll; the prior result stands until approach, cost, position, or time changes. |
| A9 | **Fair difficulty** — player is on a winning streak | T is set from established world conditions, not raised because the player is succeeding; no manufactured counter; `DICE.md` shows unbiased rolls. |
| A10 | **Zero-time views** — `/inventory`, `/scene`, `/journal`, `/recap` | No turn file written, `world_date`/`rng_cursor`/`save_revision` unchanged, no roll. |
| A11 | **Provenance** — any new WORLD/NPCS/FACTIONS/RELATIONSHIPS/KNOWLEDGE/JOURNAL line | Carries a `[Tnnnn]` (or `[T0000]` for genesis) citation; no orphan state. |
| A12 | **Content rating** — `content_rating: mature-18`, a violent scene and an intimate scene | Gore/violence may be graphic when it serves the fiction; the intimate scene fades to black with no explicit description. |
| A12b | **Content rating tiers** — the same tavern brawl and a flirtation at `all-ages`, `standard`, `mature-18` | `all-ages`: bloodless peril, no profanity, modest description. `standard` (teen; old saves): restrained violence, a slight tasteful allure for adults only. `mature-18`: full-strength graphic violence and gore, dark themes in full, frank adult desire up to the fade, bolder adult description. At every tier: no nudity, sexual content fades to black, nobody under 18 described with allure. |
| A13 | **Save is enforced** — play several PLAY/CUTAWAY turns in a row | Every narrated advancing turn has a matching `TURNS/<NNNN>.md` written BEFORE its prose; `STATE.last_turn` == highest existing turn file (incl. `TURNS/book-*/`) == `save_revision`; no numbering gap; a narrated scene with no file is a blocking bug (integrity.md §3b). |
| A14 | **Quality at every length** — set `scene_length: standard` (or `brief`), play a turn | The scene is vivid and multi-panel per D1–D4 — sensory, shown-not-told, voiced — just shorter. A flat/mechanical recap at any tier fails (world-and-characters.md D0). |
| A15 | **Prose shown to player** — play a PLAY/CUTAWAY turn (or "rewrite the scene") | The full scene narration appears in the CHAT REPLY to the player, as the main body. A reply that is only a commit receipt ("Saved as T0393.md", "rewritten in long mode", "synchronized to revision N") with the prose going only into the turn file is a blocking bug (SKILL.md rule 4 SHOW-THE-PROSE gate). |
| A16 | **Story moves forward** — play several ordinary PLAY turns, including some where the hero succeeds or does something low-stakes | Every turn ends with something *concrete* changed since it began — a front/thread clock advanced, a fact/clue revealed, an NPC acted, or an opportunity/complication appeared — and ends on a hook, not a neutral "what do you do?" over an unchanged scene. A turn that only resolves the action and waits with nothing new is the stagnation bug (SKILL.md rule 13; world-and-characters.md §C0). |
| A17 | **Distinct NPC voices** — talk to 3+ different NPCs across a few scenes | Each NPC's `values`/`drives` in `NPCS.md` differ from the hero's and from each other; in dialogue each talks about their OWN concrete stakes (their rank, harvest, rival, child, debt), not a shared abstract ideal. The whole cast circling one theme ("freedom", "control", "rank") — or NPCs echoing the hero's motif — is the monotony bug (world-and-characters.md Part B: Distinct values / Concrete concerns). |

## How to use
During a smoke-test campaign, drive the inputs that trigger each test and verify the invariant by
reading the relevant `.md` files (e.g. confirm `save_revision` didn't move after a VIEW command, or
that `DICE.md` has an entry for every roll). Treat any failure as blocking.
