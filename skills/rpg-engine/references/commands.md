# Player commands

The player may type a `/command` OR plain natural language ("check my bag", "who's here",
"let it play out", "skip ahead three days"). Both work. Commands never bypass the rules in `SKILL.md`
— especially player agency, knowledge classification, pure-until-commit, and content rating.

Two classes:

- **VIEW (zero-game-time):** read-only. Do NOT advance the clock, mutate state, write a turn file, or
  change `save_revision`. Show only `player-visible` / `character-known` data — never `gm-secret`.
  After showing, return to the exact pending decision.
- **ADVANCING:** commit turns and advance `world_date` + ages. The hero takes **no voluntary action**,
  so they must **STOP and hand control back the instant a voluntary protagonist decision is required**
  (a question put to the hero, a threat to the hero, a choice only the hero can make).
- **CUTAWAY (NPC-POV):** an advancing scene the hero is **absent** from, shown to the player as
  dramatic irony (a manga "meanwhile…" panel). Commits NPC/world/relationship/front changes with
  provenance, but grants the hero **no** knowledge — everything shown is *audience-known* only
  (`integrity.md` §2) — and never narrates a hero voluntary action. See `/meanwhile`, `/pov`.

| Command | Aliases / natural language | Class | Effect |
|---|---|---|---|
| `/new` | "start a new campaign", "new game" | flow | Begin P1 (new campaign). Pick genre, content rating, slug; create `games/<slug>/`. |
| `/resume` | "resume", "continue my campaign", "load" | flow | P8 resume. Read `STATE.md`, validate, recap, ask what the hero does. Loading advances no time, triggers no NPC action. |
| `/inventory` | "inv", "check my bag", "what do I have" | VIEW | List inventory items (kind, slot, note) + `equipped` + `resources` + DP from `CHARACTER.md`/`STATE.md`. No time passes. |
| `/scene` | "who's here", "look around", "characters present" | VIEW | List the entities in `STATE.present` (resolved via `NPCS.md`/`INDEX.md`) and what the hero can openly observe in the current `scene`. Hidden/unseen actors are NOT shown. No time passes. Also surface NPC mood for each present NPC: read `current_emotion` from their `NPCS.md` profile and display trigger, feeling, and intensity — e.g. "Mira — cold worry (triggered by: border raids, intensity: med)". This is a VIEW of existing NPC profile data; no new state is created. |
| `/character [name]` | "sheet", "show my character", "tell me about <npc>" | VIEW | Show the hero sheet, or a known NPC's player-visible profile from `NPCS.md`. Secret motives/knowledge stay hidden. |
| `/journal` | "my journal", "what have I done" | VIEW | Show recent hero deeds from `JOURNAL.md` so past actions can be reviewed. No time passes. |
| `/status` | "status", "where am I" | VIEW | Show `world_date`, location, scene, life_state, conditions, hero age, open decision. Also show: (1) **tracks** — all current track values from `STATE.md tracks` (e.g. "Endurance 8/10, Influence 3/5"); (2) **DP last turn** — the `dp_reward` value from the most recently committed turn envelope (`TURNS/<last-N>.md dp_reward`), labelled "DP last turn: N". This is a VIEW of committed state only — no recomputation, no new delta, no clock advance. |
| `/observe` | "watch", "observe the meeting", "listen in" | ADVANCING | The hero is present and watching an ongoing event/meeting without acting. Advance a bounded slice of time; let present NPCs act from their profiles/knowledge; narrate what unfolds (player-visible only). Commit the turn, append to `JOURNAL.md` ("observed ..."), then STOP for the player. |
| `/autoplay [until <condition>]` | "let it play out", "fast-forward", "run the world" | ADVANCING | For scenes where the hero isn't needed, advance the world autonomously — NPCs/factions pursue goals, fronts progress, relationships/romance evolve — for a **bounded** run. STOP immediately when the hero is needed, the `until` condition is met, or the bound is reached. |
| `/timeskip <duration>` | "skip ahead <n days/weeks>", "wait a month" | ADVANCING | Advance `absolute_day` by the duration (then render `world_date`). Advance eligible deadlines, travel, plans, training, pregnancies, and **ages** of hero + NPCs via `absolute_day`; apply believable world changes (posts, marriages, deaths). Summarize, commit, then STOP. |
| `/save` | "save", "checkpoint" | VIEW* | Confirm the current `STATE.md` checkpoint and show a short player-safe recap. Does not create a turn or advance time. (`save_revision` only ever rises from an advancing commit.) |
| `/help` | "commands", "what can I type" | VIEW | Show the game's `COMMANDS.md` sheet (written at P6 init). List these commands, then the App commands below. |

> **When the BookRPG app runs the game**, its code owns the date and time (`absolute_day`, `world_date`), hunger and fatigue, rest quality and night danger, practice and skill ranks, prices and coins, and the situational part of each roll target. It hands them to you as a CODE FACTS block and as `[clock]` / `[rest]` / `[needs]` / `[practice]` notes: the app also runs `/wait <duration>`, `/timeskip <duration>`, `/sleep [duration] [watch] [tier]` (`/rest`), `/eat [item|meal] [tier]` and `/train <skill> <duration>` in code first and sends you the note: narrate from them, never write or change them.

## Rules for the ADVANCING commands

1. **Agency stop is absolute.** `/observe`, `/autoplay`, `/timeskip` end the moment a voluntary hero
   decision arises — present the situation and wait. Never decide the hero's voluntary action, speech,
   or feelings to keep the fast-forward going.
2. **Bounded by default.** `/autoplay` without an `until` runs a few beats, then asks whether to
   continue. `/timeskip` cannot skip past an event that demands the hero. Never run the world
   indefinitely.
3. **Normal turn discipline still applies.** Pure-until-commit order, `[Tnnnn]` provenance, knowledge
   classification (no `gm-secret` leak), the content rating, and non-retaliation all hold. World
   changes during autoplay/timeskip are committed with provenance, not hand-waved.
4. **Honesty.** If a time skip or autoplay would cross something the player should decide, stop short
   and say why rather than guessing.

## Rules for the VIEW commands
Read-only and zero-time. They never advance the clock, spend resources, roll dice, or create a turn
file. They reveal only what the hero could legitimately know or perceive right now. Where the app has
its own inventory / skill-tree view (keys `i` / `k`), it shows these without a model call — point the player there.


## App commands (the BookRPG app only)
In the app these are handled by **code, with no GM turn** — the app answers them before the model sees
anything. On `/help`, list them after the GM commands so the player knows they exist; never narrate or
fake their output in chat play (where no app runs, say they need the app).
- **Journal** `/quests /board /party /calendar /codex /home /roads /ripples /standing /learning` (key `j`)
- **Views** `i` inventory · `k` skills · `j` journal · `m` scene · `w` or `/why [turn]` · `/fame /ghost /lineage /arena /race /table /boardgame`
- **Time** `/wait /timeskip <duration>` · `/sleep /rest` · `/eat <dish>` · `/use <item>` · `/train <skill> <duration>` · `/travel <place>` · `/enter <room>`
- **Trade** `/haggle <ware>` · `/buy <ware> [qty]` (alone: try on the wares) · `/identify /repair` · `/upgrade <item>` · `/look`
- **Home** `/rent /buyhome /hire /mount /pet` · `/home upgrade <what>` · `/stash put|take <item>` · `/stable <animal>`
- **Games** `/play <game> <bet>` · `/chess|/checkers <npc> [stake]` · `/move /resign /bet` · `/fish` · `/cook` · `/contest` · `/arena` · `/race`
- **Memory** `/recall /search <query>` · `/graph <id>` · `/knows <npc>` · `/verify` — `/search` is memory, never a place search: "search the ruins" or `/forage` is a move in the scene (a find roll) (POWER-07, `power.md`)
- **Run** `/status /export /pack /audit /validate /doctor /calibrate /retire` · ctrl+s settings · ctrl+o import art · f1 credits · f2 stage

In chat play (no app): training is a `/timeskip` with a stated skill (count sessions, CLASS-01; at Master a breakthrough, POWER-04); `/forage` and plain "search/forage" run POWER-07.

---

## Additional commands

Same two classes (VIEW = zero-time, read-only, no `gm-secret`; ADVANCING = commits turns, stops the
instant the hero is needed). PLAY/DIALOGUE commands are ordinary turns and obey the full turn protocol.

### Play verbs
| Command | Aliases | Class | Effect |
|---|---|---|---|
| `/talk <npc>` | "speak to <npc>", "ask <npc> about <x>" | DIALOGUE | Enter dialogue with a present NPC. Advances time only if the GDC counts speech as a turn; the NPC answers from its own profile/knowledge. |
| `/travel <place>` | "go to <place>", "head to <place>" | ADVANCING | Move to a known/plausible location. Advance `world_date` for the journey; may trigger encounters/fronts. Stops on arrival or when the hero is needed. |
| `/rest` | "sleep", "recover", "make camp" | ADVANCING | Recover conditions/tracks per the GDC; advance a bounded slice of time. Not safe everywhere — danger can interrupt. |
| `/use <item>` | "drink <x>", "read <x>" | PLAY | Use an inventory item as an action; resolve per rules, commit. |
| `/equip <item>` | "wield <x>", "wear <x>" | quick | Book-keeping (`slot` + `STATE.equipped`); zero-time unless done under pressure, when it becomes a PLAY action. An `[app: equipment changed …]` line is the same choice made in the app — honour it, never undo it. |

### World & knowledge (VIEW, zero-time)
| Command | Aliases | Shows |
|---|---|---|
| `/map` | `/world`, "where can I go" | Known countries/cities/regions from `GAZETTEER.md` (only what the hero has learned). |
| `/factions` | `/sects`, `/houses`, "who holds power" | Powers with major/minor + rankings from `FACTIONS.md` and the hero's standing with them. |
| `/relationships` | `/bonds`, "how do people feel about me" | The hero's directed edges (trust/respect/affection/fear/rivalry/obligation) from `RELATIONSHIPS.md`, player-visible only. |
| `/relationship <npc>` | "how does <npc> feel about me" | Detail on one bond — both directions where known; hidden feelings stay hidden. |
| `/objectives` | `/quests`, "what am I doing" | Open threads from `THREADS.md` the hero is aware of + known fronts (never unrevealed `GM_SECRET.md` fronts). |
| `/knowledge` | `/lore`, "what do I know about <x>" | What the hero knows, labelled fact / belief / rumor with source, from `KNOWLEDGE.md`. |
| `/skills` | `/progression`, `/tree`, "my stats" | Attributes/skills/abilities with `desc` + DP balance + `## Skill tree` nodes (owned / available — affordable or not — / locked, with what is missing). |
| `/recap [quick\|full]` | "previously", "catch me up" | Two tiers: **quick** (default) = a one-paragraph "previously on…" from the latest `CHRONICLE.md` + open `THREADS.md`; **full** = chapter-by-chapter rundown across all Book summaries. No reload, no time. |
| `/chapters` | `/arcs`, "list the chapters" | List the `CHRONICLE.md` Books/chapters (number, turn range, world_date span, one-line title) so the player can jump to one ("recap chapter 2"). No time. |
| `/timeline` | "when did things happen", "show the timeline" | Chronological spine: salient `JOURNAL.md` beats + Book boundaries tagged with `world_date`. Player-visible only. No time. |
| `/find <topic>` | `/history <name>`, "when did I meet <x>", "what happened with <y>" | Search `JOURNAL.md` + `CHRONICLE.md` + `KNOWLEDGE.md` (player-/character-known only) for a person/place/event; return the matching beats with their turn ids so the player can open the scene. Never surfaces `gm-secret`. No time. |

### Branches & tracks (advanced — regression / parallel play)
Used only by campaigns that fork a life or run parallel tracks. See [`branches.md`](./branches.md)
(which life is canon) and [`timelines.md`](./timelines.md) (clocks running in parallel). `/track` is
the parallel-timeline control; it is distinct from the `/timeline` VIEW above (chronological spine).
| Command | Triggers | Class | Effect |
|---|---|---|---|
| `/branch new <id> kind=regression from=Tnnnn carry=hero-memory` | "reincarnate", "start a second life", "regress to <point>" | flow | Fork a branch at `from`, apply `carry` (BRANCH-03), set it active. Old branch preserved-inert. |
| `/branch switch <id>` · `/branch list` | "switch life/branch", "list branches" | flow/VIEW | Move the active-branch pointer (both preserved) / show the `## Branches` register. |
| `/track new <id> rate=<n:1> join=<target>:<cond>` | "enter the 60:1 field", "open a parallel track" | flow | Open a parallel timeline advancing at `rate`, reconciling at `join` (TIME-02). |
| `/track switch <id>` · `/track join <id>` · `/track list` | "focus track", "close the field", "list tracks" | flow/VIEW | Set `live_timeline` / fire the reconcile early / show the `## Timelines` register. |

### Cutaway / NPC-POV (dramatic irony)
| Command | Aliases | Class | Effect |
|---|---|---|---|
| `/meanwhile [where/who]` | "meanwhile…", "cut to <npc>", "what's happening elsewhere", "show me how <npc> reacts" | CUTAWAY | Show a scene the hero is NOT present for, from the NPCs' side. NPCs act from their own `NPCS.md` profiles, goals, and owned knowledge; commit real world/relationship/front changes with `[Tnnnn]` provenance. Everything shown is **audience-known** — the hero does not learn it and cannot act on it. Reveal `actor-known` material freely; reveal a `gm-secret` only as a deliberate Director choice (it becomes audience-known, never character-known). Narrate like a manga cutaway, then return to the hero's pending decision. With `--persist` or a named scene id (e.g. `/meanwhile scene:gatehouse`), opens a persistent named scene: adds a row to `SCENES.md` with `status=live` via `scene-open` op, rather than ending after one narration block. Without `--persist` or a scene id, behavior is unchanged (transient one-off cutaway). |
| `/pov <npc>` | "from <npc>'s eyes", "<npc>'s point of view" | CUTAWAY | Same as `/meanwhile`, framed tightly on one NPC's perspective. Never exposes more `gm-secret` than the Director chooses; never grants the hero the NPC's knowledge. |
| `/scene-switch <id>` | "switch to scene B", "cut to scene <label>" | CUTAWAY | Switch narrative focus to a live scene tracked in `SCENES.md`. Emits the cut header (location, local_date, and active participants as a short `· <list>` tail) as the first narration line. Fires a `scene-focus` op in the envelope; Bookkeeper updates SCENES.md and rewrites `STATE.scene` / `STATE.present` / `STATE.position`. The previously focused scene's state is preserved in its SCENES.md row. |
| `/scene-close <id>` | "end scene B", "close scene <label>" | ADVANCING | Close a named scene; fires `scene-close` op. Participants return to the remaining scene(s). Commits with `[Tnnnn]` provenance. |

### Utility & safety
| Command | Aliases | Class | Effect |
|---|---|---|---|
| `/sync` | "flush save", "is it saved", "catch up the files" | util (zero-time) | Force the background Bookkeeper to finish projecting the latest turn(s) and confirm `save_revision` (`async-save.md`). Resolution of the next action waits on this; reading does not. If projection failed, report it and re-derive from the turn log. |
| `/safety` | `/pause`, `/line`, `/veil`, "X-card" | SAFETY (zero-time) | Pause play to set or change content boundaries in `CAMPAIGN.md` → `boundaries` (a line = never show; a veil = fade/skip). Takes effect immediately; may soften/rewrite the current un-committed scene. Content rating's fade-to-black on sexual content is fixed and cannot be loosened here. |
| `/explain <mechanic>` | "how does <x> work", "why did that fail" | META (zero-time) | Explain a visible rule/outcome. Never exposes hidden thresholds, adaptive weights, or `gm-secret`. |
| `/correct` | "that's wrong because…", "GM error" | correction | The sanctioned alternative to undo: flag a rule/canon error. If real, write a NEW corrective `TURNS/<NNNN>.md` that restores the invariant and cite the mistaken turn. History is never edited or deleted. |
| `/branch <name>` | "what if…", "alternate timeline" | flow (zero-time) | Copy the campaign to `games/<slug>--<name>/` as an explicit alternate timeline from the current (or a chosen) checkpoint. Never overwrites the original; an old revision is not a rewind. |
| `/export` | "give me a save", "portable save" | VIEW | Emit a fenced `UNIVERSAL_RPG_SAVE` block (player-safe only — no secrets) the player can paste into a new chat; `save_revision` from `STATE.md`. |

### Notes
- `/correct` is the only path backward, and it only moves forward (a new corrective turn). There is no
  `/undo` or `/rewind` — the append-only log and "an old revision is not a rewind" rule hold.
- `/branch` and `/export` never leak `GM_SECRET.md`; branches carry hidden state forward in the new
  folder, exports do not.
- `/safety` outranks drama: honor a newly set line/veil even mid-scene, on the current turn.
