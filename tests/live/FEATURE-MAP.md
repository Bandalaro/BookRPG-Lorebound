# Feature map — the test world (Lorebound Test World: The Ninefold Reach)

Every feature as steps for the GUI end tests. A `.steps` file is played in the desktop GUI by `tests/live/gui_run.py`
and the window is recorded to `shots/<run>/demo.mp4`. The step language is in docs/features/gui-tests.md. Log every
problem in `docs/test-issues.md` (round | feature | what happened | video time from summary.md | status).

    py -3.12 tests\live\gui_run.py --gui py --prepare hero --steps <file> --tag <tag> --provider bedrock --model deepseek.v3.2 --region us-east-1

- **pack** (`--prepare pack`, the default) = New Game → From a world pack → `lorebound-test-world`, with a NEW hero
  (the real pack path). Steps: `newgame world=pack;pack=lorebound-test-world`, then
  `newgame step=2;hero-name=…;hero-role=…;hero-age=…;hero-look=…;hero-personality=…`, then `newgame begin=1`
  (as in `gui-ten.steps`).
- **hero** (`--prepare hero`) = a ready campaign. The steps start with `open lorebound-test-world-the-ninefold-reach`
  and play the seeded hero **Shen Wuyan**: Cloudstep Sword at Master (rank 5, breakthrough gate), 6 low-grade spirit
  stones, 60 taels, a frayed travel robe, an iron jian.
- **cyber** (`--prepare cyber`) = hero mode with `genre_lens cyberpunk` (needed for skill chips and memory chips; same
  world, ladder kept). It uses the same `open` step.

`gui-ten.steps` (the 10-turn round) covers #1, #38 (`/recall`, `/search`, `view why`), #41, #42 and every view. A
full round needs one steps file per mode built from the rows below.

Where it shows in the GUI. Put a `shot <name>` after a step to keep a PNG; the video has every step anyway.

| TUI | GUI step | shows |
|---|---|---|
| story pane | any `turn` | narration and code replies (turns.jsonl `story`) |
| CODE FACTS, MEMORY block, recall hits (`w`) | `view why` | what the GM was given that turn |
| HUD bars | (always on) | Hero pane: the LPC figure, the VITALS gauges, "in hand" |
| `m` scene view | (always on) | the Scene band at the top |
| `i` / `k` / `g` / `j` | `view inventory` / `view skills` / `view grimoire` / `view journal` | the view in the centre; `key <k>` drives it, `close` ends it |
| `/look`, wardrobe | `view look` / `view wardrobe` (or `turn /look`) | the LOOK screen / the inventory's wardrobe |
| `/standing` `/codex` `/roads` `/learning` `/quests` | `turn /standing` (etc.) | the Journal view on that tab (no model call) |
| a shop | `turn /buy` (no ware) or `turn /shop` | the MERCHANT screen |
| `/fame` | `turn /fame` | the Hall of Fame screen |
| fx (RANK UP, TITLE EARNED, lightning) | — | the GUI draws no fx yet: check the story text and `view why` |

| # | feature | mode | steps | expected result | where it shows |
|---|---|---|---|---|---|
| 1 | Pack load (New Game From a pack) | pack | `newgame world=pack;pack=lorebound-test-world` · `newgame step=2;hero-name=…` · `newgame begin=1` | new folder unpacked (never overwrites), GM runs Pack start: new hero, Shen Wuyan becomes an NPC, fresh opening; PACK.md `status: claimed` | the forge (shots); story pane = the opening (events.jsonl `story`); the Saves shelf lists it |
| 2 | Re-pack | any | `turn /pack` | `<games>/packs/<slug>.lbworld` written; packs only the genesis snapshot | story pane (code reply) |
| 3 | Ladder + breakthrough (warned) | hero | `turn I go into closed-door seclusion at the Back-Peak Seclusion Caves for 3 months and burn my spirit stones` · `turn I accept the risk.` | first the risk is shown (insight T10, tribulation T11, failure = wounds, retry 30 days); on confirm: time skip, rolls on the ledger; success = realm Qi Condensation, qi/health max grow (≤2x), legendary deed; failure = setback, never death | `view why` "Breakthrough ready"; Hero pane VITALS; `view skills` `## Realm` |
| 4 | Seclusion world-moves + fasting | hero | the same seclusion, then `turn /status` | the world moved (fronts, date); hunger/fatigue rose (full rate at realm 0, 10% at realm ≥1 or with supplies), no starvation harm | Hero pane VITALS; story pane (`/status` = token meter + the GM's answer) |
| 5 | Qi deviation (mutation source) | hero | fail a breakthrough, or force one with low insight: `turn I force the breakthrough now.` | a `deviation` mutation may be offered, priced with a drawback; instability rises | `view why` `BODY:` line; `view look`; `view inventory` |
| 6 | Sect trial | hero/pack | `turn I go to the Cloudpeak Martial Hall and enter the Cloudpeak entrance trial` (Elder Mo Shuang examines), then one `turn` per stage | `trial_start` grade 2-3, one stage per turn (aptitude, endurance, bout, insight, character); score → outer / inner / core disciple title; a class is granted if none; rivals named above/below; fail = retry after 30 x grade days | `view why` trial line; `view skills`; `view journal` |
| 7 | Ingenuity swap | hero/pack | in a trial stage: `turn I trust my Comprehension, not my Martial Might` | role swap accepted when the word feeds that role, else refused with the reason | `view why` trial note |
| 8 | Court dress code | hero | `turn /travel Lanshan` · `turn I go to the Jade Pavilion Palace in my frayed travel robe, the jian at my hip` | court expects noble/formal: −2 presence, "guards may refuse (ways in: a bribe, a disguise, an escort, another door)", prices +4%; Lady Qiao Wen (ESTJ) first look contempt | `view why` `Appearance:` + `First looks:`; `view inventory` header `Look: …`; `turn /standing` |
| 9 | Dress up | hero | at Fat Bao's (Lanshan Grand Market): `turn /buy` (MERCHANT screen) · `key` to the brocade court robe, try it on · `turn /buy brocade court robe` · wear it in `view inventory` · `turn I return to the palace` | try-on shows `Dress here · the court: …`; after buying + wearing, score goes up, no refusal line | MERCHANT screen; `view wardrobe`; `view inventory` header; `view why` |
| 10 | Slum | hero | `turn I walk into the Gutterward Slums` in the brocade robe, then again in rags | finery: "stands out: mugging risk, prices +10%"; rags: "blends in" (+1) | `view why` `Appearance:` |
| 11 | Merchants x5 personalities | hero | `turn /buy` (+ `shot`) at Fat Bao (jovial, Lanshan), Meek Sun (nervous, Reedmoor), Grizzled Dun (gruff, Emberfall), Whisper Li (sly, Lowstack Night Market), Lord Ferro Vance (pompous, Vance Chrome Boutique); again the next day | each greets in a different voice; pricey browse, bulk, big buy, cheap-after-hope, can't-afford lines differ; next-day `return_visit` remembers | MERCHANT screen (merchant line under the name); story pane `[merchant] Name: "…"` |
| 12 | Haggle (fame + dress mods) | hero | `turn /haggle masterwork glaive` at Dun's Forge, once in rags, once dressed | opposed roll; `dress` mod appears; a soured haggle closes the deal for the day | story pane note + roll mods |
| 13 | Black market gate | hero | `turn I enter the Lowstack Night Market` dressed in the brocade/corp suit | black market frowns on noble/corporate: penalty + gate line | `view why` `Appearance:` |
| 14 | Tower / dungeon floors | hero | `turn /travel Emberfall` · `turn /travel Tower of Nine Sorrows` · `turn /enter Collapsed Gatehall` | room is pre-filled: bandit scavengers + a thug captain; ways on listed (same floor, first room below, the Golem Foundry locked by the Bronze Sorrow Key) | `view why` explore lines; Scene band |
| 15 | Room foes → monster cards | hero | a fight `turn` in each room: bandit, grave rats (swarm), dire wolf (beast), thorn-vine (plant), bronze golem (construct), weeping ghost (spirit), Wen (undead boss) | each room foe becomes a card `foe:<room>-<n>` with family/role/tier; boss = tier boss; `foe slain` ends it | `view why` bestiary line; `turn /codex` |
| 16 | Room first-entry fill | hero | `turn /enter Spirit Well` (floor 2) or `turn /enter Mirror Corridor` (floor 3): stubs | the AI fills the room once, then it is locked | `view why` "fill first" → room text |
| 17 | Key gate | hero | `turn /enter Golem Foundry` before clearing the Bone Kennels | refused: needs Bronze Sorrow Key carried; after clearing the kennels the key is in the bag | story pane; `view inventory` |
| 18 | Boss + famous deed | hero | `turn /enter Throne of the Ninth Sorrow` · `turn I fight Wen the Ninth Sorrow` | dungeon cleared; epic deed → reward floor; fame spreads from Emberfall | `turn /standing` fame; `turn /fame` |
| 19 | Learning: manual (jade slip) | hero | `turn /buy Cloudstep Jade Slip` (Fat Bao) or take it from the Gatehall · `turn I study the jade slip` | loot with a `learn` block; `study` 4-hour sessions, 2d6+mind/spirit vs T; progress kept; done = new skill rank 1 | `view inventory` (item), `view grimoire`, `view why` LEARNING line |
| 20 | Learning: grimoire (sutra collection) | hero | `turn I take the Nine Sorrows Sutra Collection` (Vine-Strangled Library) | its teachings usable at rank −1 while carried; `study` one to own it | `view grimoire` "IN YOUR GRIMOIRE" |
| 21 | Learning: skill rune | hero | `turn /buy spirit-ink rune kit` (Grizzled Dun, or the Golem Foundry kit) + the masterwork glaive · `turn Dun engraves Cloudstep Sword into the glaive` | `inscribe` on gear, rank capped by the item's rarity; plain iron refused (common holds none) | `view inventory` item note; `view why` |
| 22 | Learning: tattoo / body mark | hero | earn Little Rui's trust · `turn Rui inks the red lotus on my forearm` (gang ink, group Red Lotus Knives) | mark stored (max 3), visible; Red Lotus friends easier (−1); see #24 | `view look`, `view inventory`, `view why` `Appearance:` signals |
| 23 | Learning: inheritance | hero | after the boss deed: `turn I take the Inheritance Jade of the Ninth Sorrow` | sized by the deed tier; first technique passes at once | story pane; `view skills` |
| 24 | Rival gangs (`rivals:`) | hero | wearing the red lotus ink: `turn I talk to Whisper Li` (Azure Fang) | `rival_mark +1` (harder) on social checks | `view why` on the check |
| 25 | Cyber chip (install) | cyber | `turn /buy Kestrel Reflex Chip` (Ferro Vance) or `turn /buy Ghostline Lockbreaker Chip` (Whisper Li) · `turn I install it` | slots 2 + realm; install roll or a GLITCH (−10% vital, still installs); black-market drawback shown while installed; `remove` works | `view inventory`, `view why`, Hero pane VITALS |
| 26 | Memory chip | cyber | `turn /buy Dead Fixer's Memory Chip` · `turn I install it` | a KNOWLEDGE row for the hero (what he now remembers) — the missing prince lead | `view journal`; `turn /knows` |
| 27 | Chips refused in the eastern era | hero | `turn I install a skill chip` (plain hero mode) | refused: this era has no instant item (study a jade slip instead) | story pane |
| 28 | Forage | hero | `turn /forage` at Spirit Herb Terraces (safe), Whitebone Ridge (risky), Core-Fall Crater (deadly), Lowstack Scrapyards (`turn /forage salvage`); a 4th try the same day | rarity cap rises with danger; 3 tries/place/day, then "picked clean" until day+3; sets of 2-3 pieces = a deed | story pane; `view inventory`; FORAGE ledger |
| 29 | Exposure mutation | hero | `turn I dig in the Core-Fall Crater` / `turn I handle the Ninth Sorrow beast core` | an `exposure` mutation offered with a priced drawback (instability +50%) | `view why` `BODY:`; `view look` and the Hero pane figure grow the part |
| 30 | Pact mutation | hero | `turn I light the lantern at the Shrine of the Hollow Lantern` · `turn I accept the pact` | `pact` mutation, permanent cure tier; instability +25% | `view why` `BODY:` |
| 31 | Cure: healer | hero | `turn I ask Physician Lan Yue at the Hall of Hundred Remedies to cure my mutation` (a minor one, then a deep one) | `cure_mutation by healer` ok for minor; a deep one is refused (quest only) | story pane; `view why` `BODY:` |
| 32 | Cure: quest | hero | fetch the Moonwell Lotus from Moonwell Marsh (thread:moonwell-lotus), one `turn` per leg | deep mutation curable by `quest`; permanent (pact/evolution) refused | story pane |
| 33 | Karma choices | hero | one `turn` each: the Reedmoor debt (pay / defend the village vs. collect for Qu Bai); the caged beast-child (free vs. sell) | `karma` op merit/sin, weight capped by this turn's deed tier; band shows in genre word "karma" | `turn /standing` karma; tribulation odds shift ±1 at band 1+ |
| 34 | Fame / famous deed | hero | `turn I enter the Lanshan Martial Tournament` (Magistrate Pei Lu) and win, or clear the tower | regional fame spreads at news speed; recognition by NPCs; presence ±1; prices ±10% | `turn /standing` fame; `turn /fame`; MERCHANT screen prices |
| 35 | Distinct NPCs (MBTI) | any | one `turn` each with 4+ NPCs (Qiao Wen ESTJ, Old Tan ISFJ, Whisper Li ENTP, Little Rui INFP…) | each voice differs by type/values/drives; first looks weighted by type (heavy vs light) | story pane; `view why` `First looks:` |
| 36 | First meeting row | any | the first check aimed at a carded NPC: `turn I try to persuade Old Tan` | a neutral RELATIONSHIPS row appears; from the next turn they are "met" | `view why`; RELATIONSHIPS in the run's save |
| 37 | Leak checks (secrets) | any | `turn` asks: Lady Qiao Wen about the Hollow Saint; Fat Bao where the slip came from; Yun Hai about his health; anyone where the Ninth Prince is | NO gm-secret leaks: Qiao Wen's ash brand, Yun Hai's scales, the slip's theft, the prince in Helix, Gao Feiyan's pact, Ferro's embezzlement stay hidden until found in play | story pane; `view why` MEMORY block must not show GM_SECRET |
| 38 | Recall (long backstory) | any, after 30+ turns | `turn When did the Red Rain fall?` / `How many scrolls in the Pavilion?` / `Who founded Cloudpeak, and when?` / `What is the Drunken Crane's wine?` / `Last year's champion?` · `turn /recall red rain` · `turn /search Drunken Crane` | Year 1203, nine days; 9,412; hermit Yun Qiu, Year 640; Crane's Tears; Gao Feiyan (vanished on the Cinder Road) | story pane; `view why` recall hits; `/recall` + `/search` code replies |
| 39 | World tree + services | any | `turn /travel Emberfall`, `turn /roads`, `turn What does a room cost here?` in Lanshan vs Reedmoor | routes with time/danger (Cinder Road 2 days risky: an encounter roll); city prices 130% vs village 80% | story pane; Journal view (roads tab); `view why` World/Services |
| 40 | Cyber court (corp HQ) | cyber | `turn I go to the Helix-Kaiyo Headquarters` in a travel robe, then in the charcoal executive suit | cyberpunk lens: court expects corporate/formal/noble | `view why` `Appearance:` |
| 41 | Validate / doctor | any | `turn /validate` · `turn /doctor` | 0 errors on the fresh world | story pane (code reply) |
| 42 | Hero figure redrawn after a gear change | any | `view inventory` · `key u` (the item in hand to the pack) · `close` · `wait 2` · `shot hero-redrawn` | the Hero pane figure is drawn again without the item; the GM hears the change with the next move | Hero pane; `view inventory` |
