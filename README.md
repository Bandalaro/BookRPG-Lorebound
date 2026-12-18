<p align="center">
  <img src="assets/icons/logo.png" alt="Lorebound logo" width="256">
</p>

<h1 align="center">BookRPG: Lorebound</h1>

<p align="center">
  <b>An AI Game Master in a classic desktop window.</b><br>
  Pick a world, make a hero, and play a story that remembers everything you do.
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
  <img alt="Source-available" src="https://img.shields.io/badge/licence-source--available-8A2BE2">
  <br>
  <img alt="Text RPG" src="https://img.shields.io/badge/text-RPG-B22222">
  <img alt="AI Game Master" src="https://img.shields.io/badge/AI-Game%20Master-D2691E">
  <img alt="RAG game memory" src="https://img.shields.io/badge/RAG-game%20memory-2E8B57">
  <img alt="SQLite FTS5" src="https://img.shields.io/badge/SQLite-FTS5-003B57?logo=sqlite&logoColor=white">
  <img alt="LPC pixel art" src="https://img.shields.io/badge/pixel%20art-LPC-6B8E23">
  <img alt="Local models" src="https://img.shields.io/badge/local%20models-Ollama%20%7C%20llama.cpp-555555?logo=ollama&logoColor=white">
</p>

<p align="center">
  <img src="assets/readme/play.png" alt="Playing a wuxia campaign: the scene band with the cast, the story as chat bubbles, and the hero pane with vitals" width="900">
</p>

---

## What is it?

BookRPG is a text role-playing game run by an AI Game Master. You type what your character does. The GM narrates
what happens next, rolls the dice, plays every other character, and keeps the world moving even when you're not
looking.

It isn't a chatbot pretending to play. It runs **only** the game: no off-topic answers, no breaking character, no
shortcuts. Every campaign is a real, saved, continuing story.

It plays in a **native desktop window**: menu bar, toolbar, dockable panes, a pixel-art scene band above the story,
the story as a chat (your moves on the right, the GM on the left) and your hero beside it. The same app is built
twice, once in Python and once in Rust, from one shared layout.

## Screenshots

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

## Features

### A fair Game Master
- Dice are rolled openly and the outcome is locked before the story is told. Every roll goes into a tamper-proof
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

## How it remembers: RAG as game memory

Retrieval-augmented generation is usually used to answer questions over documents. BookRPG uses it as the GM's
memory. The campaign's own `.md` save files are the documents, and before each turn the game looks up what matters
for this move, so the GM can keep hundreds of turns straight without the whole history in the prompt.

1. **A keyword index.** Every turn file and state file is indexed into a local SQLite database with an **FTS5**
   full-text table (BM25 ranking, Porter stemming). It sits in the campaign's `.cache` folder, is updated as turns
   are added, and can be deleted any time: it is rebuilt from the `.md` files, which stay the only source of truth.
2. **A knowledge and relationship graph.** The same save is read into a graph of who knows which fact, who stands
   how with whom, and which turns mention which people, places and threads. It is built by plain code from the
   save's own ids and tables: no embeddings, so the same save always gives the same graph.
3. **Fused retrieval.** A move's words, the people present and the place seed both a keyword search and a short
   walk through the graph. The two ranked lists of turns are merged with **Reciprocal Rank Fusion (RRF)**.
4. **Scoped recall: who knows what.** Facts carry a visibility class. Only what the hero could see or what the
   present characters actually know gets through; GM secrets never do. An NPC answers from their own memory, not
   from everything the GM knows.
5. **A small memory block.** The result is a short, capped list of dated facts and a few past-scene lines added to
   the turn. No extra model call is made for any of this.

You can use the same memory yourself: `/recall <question>`, `/search <words>`, `/graph <name>` and `/knows <name>`.

## Editions

One setup file installs any of them.

| | Skill (lite) | Python edition | Rust edition |
|---|---|---|---|
| Runs in | Your AI assistant host (the skill is copied into it) | Its own desktop window | Its own desktop window |
| Install | The setup file | The setup file | The setup file |
| Needs | A supported AI host | Nothing else: it ships its own runtime | Nothing else |
| Pixel art, scene band, mouse | No, it's text in your AI host | Yes | Yes |
| AI | Your host's model | Your API key or a local model | Your API key or a local model |

## Download and install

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

## In-game commands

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

## Licence

BookRPG is source-available under the **BookRPG Personal Source License 1.0**. See [LICENSE](LICENSE).

- You may read the code, play the game, and make changes for your own private, non-commercial use.
- You may not redistribute, sell, host as a service, rebrand, or use it commercially.
- Your own stories, saves, story books and world packs are yours.
- LPC character and place art keeps its own CC-BY-SA / GPL terms (see Art credits below).

## Contributing

- Bug reports and ideas are welcome in [GitHub Issues](https://github.com/Bandalaro/BookRPG-Lorebound/issues).
- Pull requests are not accepted.
- Forks are allowed for personal use under the licence.

## Support

Donations are optional. To support the project, contact the creator (details below).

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
