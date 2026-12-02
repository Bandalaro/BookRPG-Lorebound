# Death Game Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: death-game` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The death-game lens covers campaigns where strangers are trapped inside **a game with rules, rounds and a host**: wake in a locked arena, read the rules on a screen, play or die. Each round is a puzzle with lethal stakes; the real game is the other players. Alliances form in minutes and break in seconds, the rules hide loopholes and lies, someone is watching (and betting), and every survivor carries the dead into the next round. The lens leans on a **hidden rulebook** (`GM_SECRET.md ## Hidden facts` for the true rules, `CODEX.md` sections that unlock as players learn them), **lethal stakes set at genesis** (`## Death profile`, `mortality_mode`), **`trust` and `fear` axes** (who will betray whom), the **desperation override** (`living-world.md` C2d: cornered players do what they swore they never would), and **story fronts as round clocks**. No new mechanics: a round is a scene with a clock, a rule is a fact, a death is a committed event.

All names here are original. Do not borrow the names, games, symbols or hosts of existing death-game works; invent the arena, the games and the host for each campaign.

---

## Pacing

The death game runs on **rules → read → play → toll**, round after round, with the outside world as the long arc:

1. **Rules** — the round is announced: a board, a time limit, a win condition, a penalty. Show the rules exactly as written. Ambiguity is deliberate; every clause is a weapon for someone.
2. **Read** — the players size each other up: who is smart, who is armed, who is lying, who is already broken. Short scenes, fast deals, a promise made in a whisper.
3. **Play** — the game itself, under a visible clock. The hero's choices, checks and bluffs decide the result; the rules are enforced without mercy and without cheating the player.
4. **Toll** — the dead are counted. Survivors grieve, accuse, trade, or celebrate in a way they will hate later. Then a fragment of the bigger truth: who runs the game, why these people, what the prize really is, whether there is a way out.

**Key discipline: the rules are fair and fixed.** Write each round's true rules in `GM_SECRET.md` before the round starts. Clever play that exploits a real loophole must win; a rule may hide information, never change after the fact to kill the hero. The horror is that the rules were always there. Between rounds, give the players a breath (food, sleep, a confession in the dark) so the next round hits harder. If the arc stalls, PACE-01 (`living-world.md` C6) demands a real escalation: a harsher round, a betrayal, a rule revealed.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The true rules | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Every round's full rules, loopholes and hidden win conditions are fixed here before play. The shown rules are a subset; the hero finds the rest. |
| Rules learned | `systems-world.md` CODEX-01..03 | The game's rulebook is a codex: each section stays gm-secret until a hero `KNOWLEDGE.md` row matches its key phrase. Players unlock how the game really works by surviving and observing. |
| Who knows what | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | "Player 9 is a plant" starts `suspected`. A rule another player swears is true may be `false`. Per-owner rows decide who can exploit what (`living-world.md` C5 knowledge firewall). |
| The host's design | `GM_SECRET.md ## Arc objective` and `living-world.md` C5 | The arc's dramatic question is the game's purpose (who runs it, who watches, what winning means). Revealed only through play. |
| Round clocks | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`), `matures at >= max` | Each round is a front with a visible time limit; at max the penalty fires. Off-screen fronts track the hosts, the betting audience, an escape attempt or a rescue from outside. |
| Lethality | `CAMPAIGN.md ## Death profile` `mortality_mode` (`STANDARD_RISK` or `HIGH_LETHALITY`), `revival`, `anti_loop_rules`; `resolution.md` | Set at genesis and honoured: deaths come from rolled outcomes and broken rules, not GM whim. The game telegraphs; it does not cheat. `revival` stays `none` unless the game itself sells second lives at a price. |
| Ironman runs | `systems-pastimes.md` LEG-01..04 | A death game pairs naturally with Ironman: LEG-03, no reload, and LEG-04 writes the hero's legend when the game ends them. |
| Alliances and betrayal | `RELATIONSHIPS.md` `trust`, `fear`, `obligation`, `rivalry` axes; `living-world.md` C2, C2c | `trust` and `fear` decide every pairing. A saved life raises `obligation`; a betrayal is foreshadowed by falling `trust`, never random. |
| Cornered players | `living-world.md` C2d desperation override (`need:` at `high` and no normal move) | When a player's `need:` (safety) hits `high` with no way out, the override fires: they lie, steal the key, push someone off the bridge. Rule-based, never a dice roll. |
| Debts of survival | `### Dependencies` in `state-files/world-and-belief.md` (`protection`, `obligation`, `informational` types) | A strong player shields a weak one (`protection`); a player who knows the hero cheated holds `informational` leverage. |
| Survivor team | `systems-trade-party.md` PARTY-01..05 | Up to three allies as companions with loyalty; PARTY-03 warns before one wavers. A companion's personal quest is why they must get out. |
| Feuds between players | `GM_SECRET.md ## Story fronts` `tag: rivalry` (`competition` → `feud` → `vendetta`) | Two players' grudge ticks across rounds; at `vendetta`, one will use the next game to kill the other. |
| Trauma and vice | `living-world.md` C2d §6; `tag: addiction` / `tag: vice` | Between rounds an adult survivor may lean on pills, drink or a compulsion the arena supplies. Depiction follows C2d §8. |

---

## NPC Emphasis

- **Every player has a reason to be here.** Debt, guilt, a crime, a dying child, pure bad luck. Decide it in `GM_SECRET.md` and reveal it in the quiet scenes. The reason predicts what they will do when the clock runs low.
- **The archetypes, then the turn.** The strategist, the brute, the kind one, the coward, the one who enjoys it. Introduce each as the archetype, then break it once (C5b): the coward saves someone; the kind one is the most dangerous player in the room.
- **Betrayal is arithmetic.** A player defects when survival tips the ledger (`trust` drops, `need:` hits `high`, the rules reward it), not on a whim. Per C2c, independent players plan alone; reliant ones attach to the strongest and follow them anywhere.
- **The host is calm.** The voice on the speakers, the masked staff, the game master in a white room: polite, precise, never cartoonish. The host follows the rules too, and that is what makes them terrifying.
- **The watchers are people.** The audience who bets on the players has names, appetites and politics. They are a faction the hero may one day reach.
- **Ages.** Minor players may exist as victims or survivors with full weight; they are never in any romantic or sensual context at any rating, and their deaths are never framed for spectacle. Record ages per `living-world.md` C3.

---

## Optional Presets

```
death_game_frame: arena       # or: city | broadcast | school-term | island
death_game_cast: strangers    # or: classmates | debtors | volunteers
death_game_rules: logic       # or: physical | social | mixed
```

- **`arena`** — one sealed complex, room after room. **`city`** — an emptied city where games appear in buildings and entering is the only way to earn time. **`broadcast`** — the game is a show, the votes are real, sponsors drop items. **`school-term`** — the game runs inside an ordinary institution on a schedule. **`island`** — a remote estate with a host and a guest list.
- **`strangers`** — no prior ties; trust starts at zero. **`classmates`** — old bonds and old grudges walk in together. **`debtors`** — everyone owes; the prize is freedom. **`volunteers`** — they signed up, and the reason why is the twist.
- **`logic`** — puzzles, voting, bluffing, hidden roles. **`physical`** — endurance, mazes, falls. **`social`** — the deadliest game is a vote. **`mixed`** — rotating round types.

**Ceiling by rating.** `all-ages`: elimination without blood (players vanish, are "sent away"), real fear, a friend lost, a host who chills. `standard`: deaths on screen with blood and injury (a fall, a gunshot, a collar that tightens), grief and shock, survivors who did something unforgivable to live, a charged bond between adult survivors with one kiss before the final round. **`mature-18` goes to the limit:** graphic, anatomical deaths (crushed, burned, bled out on the floor while the clock runs), executions for broken rules shown in full, games designed for cruelty (choose who dies, harm a friend or both die), torture rounds and their aftermath, a player who lets a teenager die in her place at the door and is still standing at the end (shown through its weight, never as spectacle), an audience that cheers, the hero becoming a killer and carrying it, strong profanity and breakdowns, and adult desire between adult survivors in the dark the night before a round (the closeness, the fade, the morning count of who is left; the scene fades per `integrity.md §7`). Sexual violence never appears on screen. Rules may name a poison or a trap; never a real-world recipe.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first rules screen, the loophole found with ten seconds left, the vote that turns on one word, the alliance that holds, the "kind" player's real face, the host's invitation to talk, the survivor who sacrifices the prize, the game that was a test of something else, the last round where the rules finally make sense.

**Avoid:** rules changed after the fact to kill the hero, deaths with no committed cause, players who are only meat, gore with no grief, names or games copied from existing death-game works, and an ending where the host is simply a madman with no design.

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** Round three's rules: "Five keys. Six players. The door opens at zero." The hero counts the keys on the table: six. Player 4, the quiet accountant, counts them too, and slides one into his sleeve while everyone else watches the clock. Nobody else seems to notice.

**Hard move (consequence).** The hero stayed silent. At 0:40 the screen updates: "Keys held at zero: one too many. The holder of the sixth key stays." Player 4's `need:` safety is at `high` and his only move is to make the hero hold it; the desperation override fires and he presses the sixth key into the hero's pocket in the scramble. `KNOWLEDGE.md` marks "Player 4 planted it" `suspected`; the round front `front:round-three` is at `9/10`. The move is committed with a `[Tnnnn]` and shown; the hero chooses: expose him, pass the key on, or find the rule that says what "held" means.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `manga` | Clocks, close-ups and the rules screen; manga for psychological battle beats. |
| `scene_length` | `standard` | Fast rounds, auto-escalating to `cinematic` at the final seconds. |
| `content_rating` | `standard` | Deaths on screen with blood. Raise to `mature-18` for graphic deaths, cruelty games and adult survivors (fades per `integrity.md §7`). |
| `## Death profile` `mortality_mode` | `STANDARD_RISK` or `HIGH_LETHALITY` | The genre's promise is that anyone can die, the hero included. Pair with Ironman (LEG-01) for a true single life. |
| `tracks` | `{ health: 5, nerve: 4 }` | Nerve drains with each death witnessed and each lie told. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md` axes, `### Dependencies`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Arc objective`, `## Story fronts` (`rivalry`, `addiction` / `vice` tags).
- `state-files/checkpoint-and-character.md` — `## Death profile`. `resolution.md` — lethality and checks.
- `systems-world.md` — CODEX-01..03. `systems-pastimes.md` — LEG-01..04. `systems-trade-party.md` — PARTY-01..05.
- `living-world.md` — C2/C2c, C2d desperation override and §6/§8, C3, C5/C5b, C6 PACE-01. `integrity.md` — §7.
- Related lenses: [`survival.md`](./survival.md), [`psychological.md`](./psychological.md), [`horror.md`](./horror.md), [`system-apocalypse.md`](./system-apocalypse.md), [`tower.md`](./tower.md).
