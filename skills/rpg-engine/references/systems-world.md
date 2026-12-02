# Lite systems III — dungeons, travel, calendar, codex

> BookRPG Lite; shared rules LITE-00..05 in [`systems-quests-loot.md`](./systems-quests-loot.md).

## Dungeons (DUN-01..05)

File `EXPLORE.md` (one `## <table>` section each; `floors` / `contents` = JSON with sorted keys):

    # Explore — dungeons, rooms and known routes, kept by the app (code-owned; floors / contents = JSON; minutes on the code clock; do not edit)

    ## dungeon

    | id | place | name | theme | boss | floors | state | since |
    |---|---|---|---|---|---|---|---|

    ## room

    | id | dungeon | floor | num | name | key | final | state | cleared | contents | since |
    |---|---|---|---|---|---|---|---|---|---|---|

    ## route

    | a | b | name | minutes | danger | walked | since |
    |---|---|---|---|---|---|---|

| id | rule |
|---|---|
| DUN-01 | At discovery outline it ONCE: name, theme, boss, 1–5 floors of 1–8 named rooms. Ids `dungeon:<slug>`, rooms `room:<slug>-<floor>-<num>`. The last room is `final` (the boss). The entrance (1-1) is never locked. |
| DUN-02 | A room may need a `key` (an item the hero must carry to enter). |
| DUN-03 | Rooms start `stub`. On FIRST entry fill it (`{"desc","foes"≤4,"items"≤3,"keys"≤2,"traps"≤3}`) → `filled`, then it is **locked**: never change it. The final room's foes include the boss. |
| DUN-04 | Cleared = `cleared 1`; its items + keys go to the bag (kind `loot`). Boss room cleared → dungeon `state cleared`. |
| DUN-05 | Dungeon skills: traps = engineer, locks = lockpick, search = perceive, sneak = stealth. |

## Travel (TRAVEL-01..06)

| id | rule |
|---|---|
| TRAVEL-01 | Routes are declared once: `a`/`b` = the two place ids sorted, `minutes`, `danger` 0–3 (safe, low, risky, deadly; default 1), `walked` = times used. |
| TRAVEL-02 | Leg time = minutes × 100 ÷ speed % (on foot 100; mount speed from `HOUSING.md`; 25..400). |
| TRAVEL-03 | Each dangerous leg rolls `2d6 + capability vs target`: danger 1 → 5, 2 → 7, 3 → 9; dial gentle −1, brutal +1 (≥2). failure = **ambush** (threat strikes first), partial = **encounter** (the hero acts first), else quiet. |
| TRAVEL-04 | An ambush/encounter stops the trip halfway along that leg (`position` gets `road=<next place>`); going on later costs half that leg. |
| TRAVEL-05 | More than one leg = fast travel: only to a known place (home, here, or an end of a walked route). |
| TRAVEL-06 | One ration per 480 minutes on the road (survive tag efficiency cuts it); none carried = hungry. The `travel` helper returns minutes, targets, odds, stop point and rations. A harmful random "road stirs" event needs a roll and happens at most once per day. |

## Calendar (CAL-01..03)

File `ALMANAC.md`:

```
# Almanac — kept by the app's calendar (code-owned; recurring events; shifts = NPC routines on those days; do not edit)

| id | kind | title | place | recur | month | day | days | about | shifts | since |
|---|---|---|---|---|---|---|---|---|---|---|
```

| id | rule |
|---|---|
| CAL-01 | kind festival \| market \| holy \| other; recur weekly (day = weekday 1..week; Gregorian 1 = Monday) \| monthly (day of month; past its end = last day) \| yearly (month + day). `days` 1–7 long. |
| CAL-02 | `place` blank = everywhere; else that place and everything under it. `shifts` = JSON list of NPC routine changes on those days (≤ 8). |
| CAL-03 | Each turn: mention what is on today / within 7 days (≤ 6 items), and move NPCs per the shifts. |

## Codex (CODEX-01..03)

File `CODEX.md` (sections = JSON `[[text, [key phrases]]]`, ≤ 8 sections, ≤ 6 keys each):

```
# Codex — kept by the app's codex (code-owned; sections = [text, [key phrases]]; a section stays gm-secret until a hero KNOWLEDGE row matches a key; do not edit)

| id | kind | title | sections | since |
|---|---|---|---|---|
```

| id | rule |
|---|---|
| CODEX-01 | kind beast \| lore. Same id again = the entry grows (sections appended, keys merged). |
| CODEX-02 | **Show only what the hero learned:** a section is visible only when a hero-visible `KNOWLEDGE.md` row (class player-visible, or owner `@protagonist` + character-known; not dropped/false) contains one of its key phrases as whole words. A suspect/rumour row unlocks it as a rumour. |
| CODEX-03 | An entry with no unlocked section does not exist for the hero (`/codex` shows nothing of it). |
