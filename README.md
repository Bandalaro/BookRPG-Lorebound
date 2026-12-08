<p align="center">
  <img src="assets/installer/crest.png" alt="BookRPG: Lorebound crest" width="180">
</p>

<h1 align="center">BookRPG: Lorebound</h1>

<p align="center">
  <b>A Game Master that lives in your terminal.</b><br>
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
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="Rust" src="https://img.shields.io/badge/Rust-native-DEA584?logo=rust&logoColor=black">
  <img alt="Source-available" src="https://img.shields.io/badge/licence-source--available-8A2BE2">
</p>

---

## What is it?

BookRPG is a text role-playing game run by an AI Game Master. You type what your
character does. The GM narrates what happens next, rolls the dice, plays every other
character, and keeps the world moving even when you're not looking.

It isn't a chatbot pretending to play. It runs **only** the game: no off-topic answers,
no breaking character, no shortcuts. Every campaign is a real, saved, continuing story.

BookRPG comes in three editions. One setup file installs any of them:

| | 1. Skill (lite) | 2. Python version | 3. Rust version |
|---|---|---|---|
| Runs in | Your AI assistant host (the skill is copied into it) | Your terminal | Your terminal |
| Install | The setup file | The setup file | The setup file |
| Needs | A supported AI host | Python 3.12 (64-bit) | Nothing else |
| Pixel art, HUD, mouse | No, it's text in your AI host | Yes | Yes |
| AI | Your host's model | Your API key or a local model | Your API key or a local model |

## Any genre

**78 genre lenses** tune the GM for the story you want: wuxia, xuanhuan and cultivation, LitRPG and
system apocalypse, regression and isekai, the tower and gate hunters, cyberpunk, space opera, noir, detective,
crime and heists, mafia, horror and gothic, romance, palace drama, academy, cozy shopkeeper, superhero,
post-apocalyptic survival, westerns, pirates, legal and medical drama, an educational mode, and many more.
Twelve **mythology packs** (Greek, Norse, Egyptian, Indian epic, Japanese, Celtic, Chinese Heavenly Court and
others) bring their gods and myths in with respect, and gods can still be villains. Or type your own world.

## Features

### A fair Game Master
- Dice are rolled openly and the outcome is locked before the story is told. Every roll goes into a
  tamper-proof ledger: `/verify` checks it any time, and the story book shows the seed so anyone can re-check it.
- Pick your challenge in New Game: Gentle, Fair or Brutal. It changes the risk, never the rewards.
- Difficulty comes from your choices. Rushing in hurt, hungry or unprepared is harder, preparing pays off,
  a friend helps, and someone you've wronged gets in the way.
- Rewards match the deed. Clearing a hundred-floor tower earns something worthy of it, not a trinket.
- Your hero is yours: the GM never decides what you say, feel or choose.
- Wonder why the GM said that? Press `w` (or `/why`) to see what it remembered and what each character knew.

### The power system
- **Skills are built from atoms.** Every skill, in every genre, has a kind and a size, so the AI invents freely
  while the game keeps power fair and predictable.
- **Synergy and fusion:** skills that fit together combine, and some fuse into something new.
- **The evolution map:** the Grimoire tab (`k`, then `g`) shows your skills as lit nodes and predicts where each
  one can evolve next.
- **Realms, breakthroughs and trials:** climb a cultivation ladder (or your genre's version of it), seclude
  yourself to break through, and face sect exams and institution tests.
- **Power pools:** health, qi, mana, stamina or nerve, named for your world. Skills cost from them, and you can overdraw.
- **Practice makes skills:** use a skill or `/train` it and it ranks up from Novice to Master.
- **Class and bestiary catalogues:** classes and monster families fit your genre, and foes have weaknesses you can learn.
- **Learning items** fit the era: manuals and jade slips, grimoires, skill runes, inheritances, cyberware chips,
  memory chips, and tattoos, brands and sect marks (`/learning`).
- **Body and mutations:** powers can change your body, and some changes come with a price.

### A living world
- Factions scheme, rivals advance, and time passes between your moves. Your deeds ripple outward (`/ripples`).
- A real clock and calendar: every action takes time, `/wait` and `/timeskip` let days pass, and festivals and
  events come due on time.
- Eat and sleep: hunger and fatigue build up, and `/eat`, `/rest` and `/sleep` set you right. A night in the wild can be interrupted.
- Every NPC is a distinct person with a personality type, their own goals, secrets and memories, and they act on them.
- **Karma and fame:** good and bad deeds tilt your luck. Your name spreads region by region, so strangers
  may recognise you and rivals may come looking (`/standing`, `/fame`).
- **Appearance and dress codes:** what you wear, and how torn or bloodied it is, changes how a court, a temple
  or a slum treats you, and what things cost.
- **Merchants with personalities:** `/buy` and `/haggle` with sellers who react to your deals and remember you.
- Quests and bounties (`/quests`), dungeons and travel (`/travel`, `/roads`), and foraging for herbs, salvage or clues (`/forage`).
- Companions and a party (`/party`, `/hire`), homes, mounts and pets (`/home`, `/mount`, `/pet`), and loot with
  rarities, double-edged items and cursed gear.
- Downtime: fishing and cooking contests, the arena and races, tavern games, and chess and checkers.
- Ironman mode: one life. A fallen or retired hero enters the Hall of Fame, and New Game+ starts a new hero in
  the same world, where the old one lives on as a legend.
- Campaigns grow into **books**, chapter-sized arcs with their own summaries.

### It remembers
- Every turn is saved. Pick up a campaign weeks later exactly where you left off.
- `/recall` and `/search` find past events, people and promises, and each turn the GM gets the moments that matter.
- What your hero did stays in view: when you move or change something, the old fact is replaced, so the GM
  answers with the latest one.
- `/graph` shows who knows whom, who owes what, and who's hiding something.
- Secrets stay secret. `/knows <name>` shows what a character knows, suspects and never saw.

### Pixel art in the terminal
- LPC-style pixel heroes and characters: your hero is drawn from their description, with a portrait of whoever
  the GM just named.
- A scene view (`m`) shows the place and everyone in it acting out the moment. Click anyone to look at them.
- `/look` and the wardrobe: change your hero's look, and try on a shop's wares before you buy.
- Your inventory (`i`) and skill tree (`k`): swap gear with a click, and the GM learns what you changed.
- Bring your own art: any picture (file, link or clipboard) becomes pixel art for your hero, a weapon or a place.
- A HUD, animated title scenes and backdrops tinted to your world, and effects like fire, lightning and spells
  that the story triggers.
- Stuck for ideas? Every New Game field has a dice that rolls a world, a hook or a hero that fits your choices.
- Play with the keyboard or the mouse.

### Share your world
- `/pack` turns your campaign's world into one file you can give to a friend. They pick
  **New Game → From a world pack** and play their own hero in your world as it was when your story began.
- Your old hero can live on in their world as a legend (`/ghost`).
- `/export` turns your story into a book with page turns. It includes each main character's diary, written from
  only what they knew, and the dice ledger at the back.

### Your saves, your files
- Campaigns live on your own machine, with plain `.md` copies you can read, back up or move to another computer.
- `/validate` and `/doctor` check a save and help repair it.
- Older saves upgrade automatically when you load them, and a backup is kept first.

### Use the AI you like
- Works with Anthropic, AWS Bedrock, OpenAI, Google Gemini, Mistral, DeepSeek, Groq, OpenRouter,
  Qwen and Kimi, and with local models through Ollama or LM Studio.
- Bring your own API key. Nothing is routed through anyone else.
- `/status` shows the tokens your turns used (and the cost, where the price is known).
- Cloud play: coming soon.

## Download and install

1. Download the BookRPG setup file (`BookRPG-Setup-1.0.exe`) from the
   [GitHub Releases page](https://github.com/Bandalaro/BookRPG-Lorebound/releases).
2. Run it and tick the editions you want: Skill (lite), Python, Rust, or any mix. It can also install Ollama
   for free local play.
3. Start playing:
   - **Skill (lite):** the setup copies the skill into the supported AI hosts it finds. Open one and ask it to start a campaign.
   - **Python or Rust version:** launch BookRPG, enter your AI provider's API key on first run (or pick a local
     model), then choose **New Game**.

## Requirements

- Windows 10 or 11. For the Python and Rust versions, use a modern terminal (Windows Terminal recommended) at
  about 100 × 30 or larger.
- Skill (lite): a supported AI assistant host. Nothing else to install.
- Python version: Python 3.12 (64-bit) on PATH.
- Rust version: nothing else.
- Python and Rust versions: an API key for one of the supported providers, or a local model through Ollama.

## Build from source

Run these from the repository root.

**Character art first.** The repository holds the LPC engine data (`assets/lpc/index.json`, palettes, places,
credits and licences) but not the ~88,000 LPC sprite sheets. Download `lpc-art.zip` from the
[latest release](https://github.com/Bandalaro/BookRPG-Lorebound/releases/latest) and unzip it into `assets/lpc/`, so you get
`assets/lpc/spritesheets/`. (The installer already includes it.)

**Python version**

```
cd python
py -3.12 -m pip install -r requirements.txt
py -3.12 make_assetpack.py
py -3.12 -m rpgtui
```

**Rust version.** Install Rust with [rustup](https://rustup.rs), then add the GNU toolchain. You also need a MinGW-w64 GNU compiler (for example the WinLibs build) with `gcc` and `windres` on your PATH; it is not bundled in this repo.

```
rustup toolchain install stable-x86_64-pc-windows-gnu
cd rust
rustup run stable-x86_64-pc-windows-gnu cargo build --release
```

The built program is `rust/target/release/rpg-tui.exe`. Copy `python/rpgtui/assets.blob` (made by
`make_assetpack.py`) next to it so the effects and art load.

## In-game commands

A few of the most used (`/help` lists them all):

| Command | What it does |
|---|---|
| `/recall <question>` | Ask what happened before |
| `/search <words>` | Find a moment in your campaign |
| `/graph <name>` | See a character's relationships and ties |
| `/knows <name>` | What a character knows, suspects and never saw |
| `/why [turn]` | What the GM remembered and who knew what (or press `w`) |
| `/standing` | Your karma, fame and how people see you |
| `/quests` | Your quests and bounties |
| `/look` | Change your hero's look |
| `/verify` | Check every dice roll against the ledger |
| `/status` | Where you stand, plus the tokens your turns used |
| `/validate` · `/doctor` | Check a save and fix problems |
| `/export` | Turn your story into a readable book |
| `/pack` | Package your world for someone else to play |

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
