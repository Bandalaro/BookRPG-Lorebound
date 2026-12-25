<p align="center">
  <img src="assets/icons/logo.png" alt="Lorebound logo" width="256">
</p>

<h1 align="center">BookRPG: Lorebound</h1>

<p align="center">
  <b>A text RPG where the AI tells the story and code keeps it honest.</b><br>
  Long-term memory without a vector database, dice you can check, and saves you can read.
</p>

<p align="center">
  <a href="https://bookrpg.rahulaiengineer.dev">Website</a> ·
  <a href="https://github.com/Bandalaro/BookRPG-Lorebound/releases">Download</a> ·
  <a href="https://discord.gg/zGgK3medhq">Discord</a> ·
  <a href="https://rahulaiengineer.dev/">Portfolio</a>
</p>

<p align="center">
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-edition-3776AB?logo=python&logoColor=white">
  <img alt="Rust" src="https://img.shields.io/badge/Rust-edition-DEA584?logo=rust&logoColor=black">
  <img alt="wxWidgets" src="https://img.shields.io/badge/GUI-wxWidgets-5C3EE8">
  <img alt="PolyForm Noncommercial 1.0.0" src="https://img.shields.io/badge/licence-PolyForm%20Noncommercial-8A2BE2">
  <br>
  <img alt="RAG game memory" src="https://img.shields.io/badge/RAG-game%20memory-2E8B57">
  <img alt="SQLite FTS5" src="https://img.shields.io/badge/SQLite-FTS5-003B57?logo=sqlite&logoColor=white">
  <img alt="LPC pixel art" src="https://img.shields.io/badge/pixel%20art-LPC-6B8E23">
  <img alt="Local models" src="https://img.shields.io/badge/local%20models-Ollama%20%7C%20llama.cpp-555555?logo=ollama&logoColor=white">
</p>

<p align="center">
  <img src="assets/readme/play.png" alt="Playing a wuxia campaign: the scene band with the cast, the story as chat bubbles, and the hero pane with vitals" width="900">
</p>

---

BookRPG: Lorebound is a desktop role-playing game run by an AI Game Master. You type what your hero does, and the AI
plays the world.

Language models are good at telling stories and bad at keeping records. Over a long game they forget facts, bend dice
rolls and let characters know things they shouldn't. BookRPG gives those jobs to ordinary code:

| Problem | What BookRPG does |
|---|---|
| The AI forgets | Looks up the facts that matter in the save before each turn, by keyword and by relationship |
| The AI fudges dice | Code rolls the dice before the scene is written, and logs every roll in a ledger you can check |
| The AI breaks the rules | Code checks each change the AI asks for, and refuses the ones that break a rule |
| Characters know too much | Facts are stored per character, so each one is given only what they know |

## How a turn works

```mermaid
flowchart LR
    A[Your move] --> B[Memory search<br/>keywords + graph]
    B --> C[AI plans the turn<br/>structured JSON]
    B --> N[AI plays each<br/>character present]
    C --> D[Code rolls<br/>seeded dice]
    N --> E
    D --> E[AI writes<br/>the scene]
    E --> F[Code checks<br/>every change]
    F --> G[(Save files +<br/>dice ledger)]
    G -. next turn .-> B
```

The AI plans and writes. It never rolls dice, and it can only ask for changes to the save. This is the default mode;
lighter modes for small local models combine some steps.

## Results so far

Every test is a script. The full tables, limits and raw results are in [`benchmarks/`](benchmarks/README.md).

| Test | Result now | What it showed at first |
|---|---|---|
| Dice ledger: edits caught | 13,159 of 13,159 | Deleting the newest rolls went unnoticed |
| 1,216 batches of bad save changes | 0 broken saves, 0 crashes | 86 broken saves, 2 crashes |
| Characters given what only someone else knows about a person | 0 of 100 | 25 of 100 |
| Finding an old fact at 250 turns, first 5 results | 83% (simple keyword search: 84%) | 76% |
| App start, median (Rust / Python) | 1.4 s / 3.3 s for 2.0.1, on a busy laptop | 0.6 s / 2.0 s for 2.0.0. Not yet compared side by side |
| 50 tricky player prompts on a real AI | 1 known problem still open | 35 of 50 with no problem |
| 100-turn game on a real AI, late questions right | 6 of 7 with memory on, 1 of 7 with it off | |
| 32-move story on a real AI | All moves saved, memory 4 of 4 | Leaked a hiding place. Fixed: 0 of 8 replayed moves |
| Comparison with embedding search | Not done yet | |

After the fixes we replayed 30 of the 50 tricky prompts, not all of them, so we don't have a new score out of 50. In the open
problem, a merchant can still name a thief the player hasn't found out about.

### Earlier tests

**Finding old facts.** 40 questions about a made-up 44-turn campaign. A hit means the right turn is in the top five.

| Search method | All questions | Reworded questions |
|---|---|---|
| Keyword search, every word must match | 28% | 0% |
| Keyword search, any word can match | 92% | 100% |
| **BookRPG memory** | **95%** | **100%** |

Most of the gain comes from flexible keyword search. The extra steps add the last few points. This test is offline and gives the same answer every time. Run it from `python/` with `python -m rpgtui.bench_recall`.

**Longer games are a known weak spot.** The test above uses a 44-turn story. When we grew it to 250 turns, BookRPG memory found the right old turn in its first five results 83% of the time, against 84% for simple keyword search. See [`benchmarks/`](benchmarks/README.md).

**Playing real games.** 16 scripted games in one test world with DeepSeek V3.2: 9 with memory on, 7 with it off.

| Measure | Memory on | Memory off |
|---|---|---|
| Remembered a fact that had changed during play | **8 of 9** | 1 of 7 |
| Remembered a fact from early in the game | 9 of 9 | 7 of 7 |
| Games where the story leaked a secret | 2 of 9 | 5 of 7 |
| Input tokens per turn | 71,063 | 68,331 |

**What these results don't show**

- The tests are small, and we wrote the questions ourselves.
- With memory off, the AI still sees recent turns, which is why it also remembers early facts in short games.
- Secrets can still slip out. The search filters them, but the AI can still write something it shouldn't. The
  difference in leaks above could be chance (p = 0.13).
- The 100-turn test is one game with memory on and one with it off, on one AI model.
- The real-AI games used the Python edition. The Rust edition has the same fixes, tested without an AI.
- We have not yet compared against embedding search.

## What's new in 2.0.1

**Fairer play**
- Money, items and power that a player only claims to have no longer reach the save.
- Killing a character always needs a dice roll.
- `/verify` now notices when the newest dice rolls are deleted.
- Changes that would break a save are refused, including edits to dice, past turns or negative money.

**Better secrets and memory**
- Characters no longer receive facts that only someone else knows.
- Hidden facts are kept out of off-screen notes and the plans of people who aren't in the scene.
- Memory finds old facts more often in long games.
- The "still a stranger" correction no longer repeats because of its own text.

**Licence**
- The code is now under the PolyForm Noncommercial licence. The sealed Game Master rules keep their own licence.
- The third-party notices now list everything the apps ship with, including wxWidgets and Python.

## Play it

1. Download the setup file from the [Releases page](https://github.com/Bandalaro/BookRPG-Lorebound/releases).
2. Pick an edition. **Rust** and **Python** are the same desktop game, and neither needs anything else installed.
3. Open **Settings**, add your AI provider's API key or choose a local model, then start a **New Game**.

You need Windows 10 or 11. Your key and saves stay on your PC, and your moves go straight to the AI provider you choose.

## Under the hood

### Memory

The campaign's own `.md` save files are the documents. No embeddings, no vector database and no extra AI call.

1. **Keyword index:** SQLite FTS5 with BM25 ranking and Porter stemming. It can be rebuilt from the save at any time.
2. **Knowledge graph:** who knows which fact, who stands how with whom, and which turns mention what. Plain code builds
   it, so the same save always gives the same graph.
3. **Combined search:** turns that match your words come first, then turns that involve the same people and places.
4. **Who knows what:** GM secrets are left out of the results, and each character gets only their own knowledge.
5. **A small result:** a short, capped list of dated facts and past-scene lines goes to the AI.

In the game, `/why` shows what was remembered and who knew what for any turn.

### Dice

Each campaign has a seed, and every roll is chained to the one before it with a hash. `/verify` replays the rolls and
finds edits to the ledger. It is **tamper-evident, not tamper-proof**: the seed is in your own save, so someone
determined could rebuild the whole chain.

### State

The AI's plan must fit a fixed JSON structure, and code repairs small mistakes in it. Requested changes are then
checked one at a time. Refused changes are logged with a reason instead of being saved.

### Two editions, one behaviour

The Python and Rust versions share the same data files and test vectors, so both must give the same answers.

| Folder | What's inside |
|---|---|
| `python/rpgtui/` | Python engine, plus the data and test vectors both editions share |
| `rust/src/` | Rust engine |
| `gui/` | The two desktop apps and their shared layout |
| `spritegen/` | Draws characters and effects from descriptive tags |
| `skills/` | The Game-Master rules, also playable inside an AI assistant |

[ARCHITECTURE.md](ARCHITECTURE.md) lists every module.

## The game

<details>
<summary><b>Screenshots</b></summary>

<table>
  <tr>
    <td width="50%"><img src="assets/readme/title.png" alt="Title screen"></td>
    <td width="50%"><img src="assets/readme/new-game-hero.png" alt="New Game, hero step"></td>
  </tr>
  <tr>
    <td align="center"><b>Title screen.</b> A pixel scene per world, with its own hero.</td>
    <td align="center"><b>New Game.</b> The character forge: world, campaign, hero, begin. Every field has a dice.</td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/readme/inventory.png" alt="Inventory"></td>
    <td width="50%"><img src="assets/readme/skill-tree.png" alt="Skill tree"></td>
  </tr>
  <tr>
    <td align="center"><b>Inventory.</b> Equip, unequip and try on gear; the GM learns what you changed.</td>
    <td align="center"><b>Skill tree.</b> Attributes, skills and abilities, with your hero acting out each skill.</td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/readme/grimoire.png" alt="Grimoire evolution map"></td>
    <td width="50%"><img src="assets/readme/wardrobe.png" alt="Wardrobe try-on"></td>
  </tr>
  <tr>
    <td align="center"><b>Grimoire.</b> The evolution map: where each skill can grow next.</td>
    <td align="center"><b>Wardrobe.</b> Try a look or a weapon on your hero before you buy.</td>
  </tr>
</table>

<sub>Shots from the Python edition with the built-in offline test GM and the bundled wuxia test world, "The Ninefold
Reach". The Rust edition draws the same window.</sub>

</details>

<details>
<summary><b>All features</b></summary>

### A fair Game Master
- Dice are rolled openly and the outcome is locked before the story is told. Every roll goes into a tamper-evident
  ledger: `/verify` checks it any time, and the story book shows the seed so anyone can re-check it.
- Pick your challenge in New Game: Gentle, Fair or Brutal. It changes the risk, never the rewards.
- Difficulty comes from your choices: rushing in hurt or unprepared is harder, preparing pays off.
- Rewards match the deed. Clearing a hundred-floor tower earns something worthy of it, not a trinket.
- Your hero is yours: the GM never decides what you say, feel or choose.
- `/why` shows what the GM remembered and what each character knew for a turn.

### Any genre
- **78 genre lenses**: wuxia, xuanhuan and cultivation, LitRPG and system apocalypse, regression and isekai, tower and
  gate hunters, cyberpunk, space opera, noir, detective, crime and heists, horror, romance, palace drama, academy,
  cozy shopkeeper, superhero, westerns, pirates, an educational mode, and many more.
- Twelve **mythology packs** (Greek, Norse, Egyptian, Indian epic, Japanese, Celtic, Chinese Heavenly Court and
  others) bring their gods and myths in with respect, and gods can still be villains.
- Or type your own world.

### The power system
- **Skills are built from atoms:** every skill has a kind and a size, so the AI invents freely while the game keeps
  power fair and predictable.
- **Synergy and fusion:** skills that fit together combine, and some fuse into something new.
- **Realms, breakthroughs and trials:** climb a cultivation ladder (or your genre's version of it).
- **Power pools** named for your world (health, qi, mana, stamina, nerve), and skills that rank up with practice.
- Classes, a bestiary with weaknesses to learn, and learning items that fit the era: jade slips, grimoires, runes,
  cyberware chips.

### A living world
- Factions scheme, rivals advance, and time passes between your moves (`/ripples`).
- A real clock and calendar, hunger and sleep, festivals and events that come due on time.
- Every NPC is a distinct person with a personality type, goals, secrets and memories, and they act on them.
- Karma and fame (`/standing`, `/fame`), dress codes that change how a court or a slum treats you, and merchants
  who haggle and remember you.
- Quests and bounties, travel and dungeons, foraging, companions, homes, mounts and pets, and loot with rarities and
  cursed gear.
- Downtime: fishing and cooking contests, the arena, tavern games, chess and checkers.
- Ironman mode, a Hall of Fame, and New Game+ where your old hero lives on as a legend.

### Pixel art
- LPC (Liberated Pixel Cup) heroes and characters: your hero is drawn from their description, and the scene band
  shows the place and the cast of the moment.
- `/look` and the wardrobe: change your hero's look, and try on a shop's wares before you buy.
- Bring your own art: any picture becomes pixel art for your hero, a weapon or a place.
- Effects like fire, lightning and spells that the story triggers.
- Pixel art is always drawn at whole-number zoom with nearest-neighbour scaling: never blurred.

### Share your world
- `/pack` turns your campaign's world into one file. A friend picks **New Game → From a world pack** and plays their
  own hero in your world.
- `/export` turns your story into a book with page turns, with each main character's diary written from only what
  they knew, and the dice ledger at the back.

### Your saves, your files
- Campaigns live on your own machine as plain `.md` files you can read, back up or move.
- `/validate` and `/doctor` check a save and help repair it. Older saves upgrade on load, with a backup first.

### Use the AI you like
- Anthropic, AWS Bedrock, OpenAI, Google Gemini, Mistral, DeepSeek, Groq, OpenRouter, Qwen and Kimi.
- Local models through Ollama, LM Studio or any OpenAI-compatible server such as llama.cpp.
- Bring your own API key. Nothing is routed through anyone else. `/status` shows the tokens your turns used.

</details>

<details>
<summary><b>In-game commands</b></summary>

A few of the most used (`/help` lists them all):

| Command | What it does |
|---|---|
| `/recall <question>` | Ask what happened before |
| `/search <words>` | Find a moment in your campaign |
| `/graph <name>` | See a character's relationships and ties |
| `/knows <name>` | What a character knows, suspects and never saw |
| `/why [turn]` | What the GM remembered and who knew what |
| `/standing` | Your karma, fame and how people see you |
| `/quests` | Your quests and bounties |
| `/look` | Change your hero's look |
| `/verify` | Check every dice roll against the ledger |
| `/status` | Where you stand, plus the tokens your turns used |
| `/validate` · `/doctor` | Check a save and fix problems |
| `/export` | Turn your story into a readable book |
| `/pack` | Package your world for someone else to play |

</details>

<details>
<summary><b>Editions and installation</b></summary>

### Editions

One setup file installs any of them.

| | Skill (lite) | Python edition | Rust edition |
|---|---|---|---|
| Runs in | Your AI assistant host (the skill is copied into it) | Its own desktop window | Its own desktop window |
| Install | The setup file | The setup file | The setup file |
| Needs | A supported AI host | Nothing else: it ships its own runtime | Nothing else |
| Pixel art, scene band, mouse | No, it's text in your AI host | Yes | Yes |
| AI | Your host's model | Your API key or a local model | Your API key or a local model |

### Download and install

1. Download the BookRPG setup file from the
   [GitHub Releases page](https://github.com/Bandalaro/BookRPG-Lorebound/releases).
2. Run it and tick the editions you want: Skill (lite), Python, Rust, or any mix. It can also install Ollama for
   free local play.
3. Start playing:
   - **Skill (lite):** the setup copies the skill into the supported AI hosts it finds. Open one and ask it to start
     a campaign.
   - **Python or Rust edition:** launch BookRPG, open **Settings** to enter your AI provider's API key (or pick a
     local model), then choose **New Game**.

**Requirements:** Windows 10 or 11, and an API key for one of the supported providers or a local model.

</details>

## Build from source

Run these from the repository root.

**Character art first.** The repository holds the LPC engine data (`assets/lpc/index.json`, palettes, places,
credits and licences) but not the ~88,000 LPC sprite sheets. Download `lpc-art.zip` from the
[latest release](https://github.com/Bandalaro/BookRPG-Lorebound/releases/latest) and unzip it into `assets/lpc/`, so
you get `assets/lpc/spritesheets/`. (The installer already includes it.)

**Python edition (desktop window, wxPython).** Make a venv with Python 3.12, install `python/requirements.txt` and
wxPython, then:

```
cd gui\python
python -m lorebound_gui
```

`gui/python/make_standalone.py` builds the standalone app (Nuitka) that needs no Python installed.

**Rust edition (desktop window, wxDragon).** Install Rust with [rustup](https://rustup.rs) and add the GNU toolchain
(`rustup toolchain install stable-x86_64-pc-windows-gnu`). You also need a MinGW-w64 GNU compiler (for example the
WinLibs build) with `gcc` and `windres` on your PATH; it is not bundled in this repo. Then:

```
gui\rust\build.ps1
```

The built program is `gui\rust\target-gnu\release\lorebound-gui.exe`. See [`gui/README.md`](gui/README.md) for
details.

## Contributing

Bug reports, ideas and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

BookRPG is source-available, in two parts:

- **Code and data:** the [PolyForm Noncommercial License 1.0.0](LICENSE).
- **Game-Master rules and prompts:** the stricter [BookRPG Personal Source License 1.0](LICENSE-RULES.txt). You may read
  them and change them for your own private play, but not share them.

In short:

- **You may** use, change and share the code for any noncommercial purpose, including study and research.
- **You may not** use any of it commercially. For commercial permission, contact the creator below.
- **Please don't re-upload the installer or the built apps**, because they contain the rules. Share the
  [download link](https://github.com/Bandalaro/BookRPG-Lorebound/releases) instead.
- Your stories, saves, story books and world packs are yours.
- The LPC art and other third-party parts keep their own licences.
- The BookRPG and Lorebound names and logos are not part of the licence.

Version 2.0 and earlier keep the licence they were released with.

## Support

Donations are optional. To support the project, contact the creator below.

## Community and contact

- Website: **BookRPG** at https://bookrpg.rahulaiengineer.dev (also hosted at https://bookrpg.rahulsreedharan54.workers.dev)
- Discord: https://discord.gg/zGgK3medhq
- Creator: Rahul S. Portfolio: https://rahulaiengineer.dev/ · [LinkedIn](https://www.linkedin.com/in/rahul-s-338b032a7/) · rahulsreedharan54@gmail.com

## Art credits

The character and place sprites come from the **Liberated Pixel Cup (LPC)** project, under CC-BY-SA / GPL
licences, with ShareAlike on edits. This art keeps those terms and is not covered by BookRPG's own licence.
- [Universal LPC Spritesheet Character Generator](https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator)
- [OpenGameArt.org](https://opengameart.org/content/lpc-collection)

The full artist list and per-file licences are in [`THIRD_PARTY_NOTICES.txt`](THIRD_PARTY_NOTICES.txt) and
[`installer/CREDITS-ART.txt`](installer/CREDITS-ART.txt).
