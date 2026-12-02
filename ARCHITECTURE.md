# Architecture

Lorebound has two apps with the same features: **Python** (`python/rpgtui/`, Textual) and **Rust** (`rust/src/`, ratatui).
Both group their modules into the same 11 folders (regroup 2026-11-30, docs/features/code-regroup.md).
Python groups are subpackages (`rpgtui/<group>/__init__.py`); Rust groups are nested modules (`src/<group>/mod.rs`).
Shared data stays in one place: `python/rpgtui/data/` (both apps read it; Rust embeds it with `include_str!`), plus
`prompts/`, `skill/`, `scenes/`, `backgrounds/` and the sealed `*.blob` files at the package root.

Entry points: `python -m rpgtui` (`rpgtui/__main__.py` -> `rpgtui/ui/app.py`); Rust `src/main.rs`.
Module self-check: `python -m rpgtui.<group>.<module>` (run from `python/`). Rust: `cargo test`.

## The 11 groups

| group | what lives there |
|---|---|
| `core/` | engine, turn loop, save store, clock, config, providers, tools, hardware, migration, validation |
| `memory/` | recall: memory block, compaction, FTS index, graph, who-knows-what, summaries, referee, guards |
| `power/` | the power system: skills, atoms, fusion, ladder, ascension, trials, rewards, learning, mutations, practice |
| `world/` | the living world: eras, exploring, foraging, needs, almanac, ripple, catalogues, codex, quests, housing, lineage, difficulty |
| `social/` | people: crew/NPCs, party, situations, karma, fame, appearance, merchants, trade, ghost heroes, the save hall |
| `items/` | loot, character sheet, bag art, cooking + fishing |
| `games/` | arena, board games, tavern games, fair dice ledger |
| `ui/` | screens, views, HUD, title, theme, scene views, loaders, pointer, fonts, GM text renderer, fx, forge |
| `art/` | LPC sprites + looks, NPC/room kits, pixel scenes, pixelate/pixelup, sixel, asset library + packs, word reader |
| `ai/` | local models (Ollama), low-end mode, sealed prompts, suggestions |
| `pack/` | sealed skill pack, cipher, world packs, story export, legacy |

`fakes.py` and `bench_*.py` stay at the Python package root (dev helpers).

Twins with different names: `core/engine_native.py` <-> `core/validate.rs`, `ui/gmtext.py` <-> `ui/richtext.rs`,
`social/hall.py` + `ui/forge.py` <-> `ui/hallart.rs` (painters), `ui/views.py` <-> `ui/charview.rs`, `core/bedrock.rs` = engine.py's Bedrock path
Rust `art/looks.rs` is declared from `memory/ftsindex.rs` (`#[path]`), so its Rust path is `memory::ftsindex::looks`.

## Feature map

Feature doc = the doc in docs/features/ that names the module most (best guess; some modules serve several features).

### core

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| engine | `python/rpgtui/core/engine.py` | `rust/src/core/engine.rs` | - | [phase2-app-mode](docs/features/phase2-app-mode.md) |
| engine_native | `python/rpgtui/core/engine_native.py` | - | - | [misfiled-turns](docs/features/misfiled-turns.md) |
| store | `python/rpgtui/core/store.py` | `rust/src/core/store.rs` | `python/rpgtui/data/store_vectors.json` | [practice-skills](docs/features/practice-skills.md) |
| records | `python/rpgtui/core/records.py` | `rust/src/core/records.rs` | `python/rpgtui/data/records_vectors.json` | [distinct-npcs](docs/features/distinct-npcs.md) |
| saves | `python/rpgtui/core/saves.py` | `rust/src/core/saves.rs` | - | [tui-16bit-redesign](docs/features/tui-16bit-redesign.md) |
| clock | `python/rpgtui/core/clock.py` | `rust/src/core/clock.rs` | `python/rpgtui/data/clock_vectors.json` | [code-clock-2a](docs/features/code-clock-2a.md) |
| config | `python/rpgtui/core/config.py` | `rust/src/core/config.rs` | - | [client-hardening-2](docs/features/client-hardening-2.md) |
| client | `python/rpgtui/core/client.py` | - | - | - |
| pipeline | `python/rpgtui/core/pipeline.py` | `rust/src/core/pipeline.rs` | `python/rpgtui/data/pipeline_vectors.json` | [app-driven-turns](docs/features/app-driven-turns.md) |
| tools | `python/rpgtui/core/tools.py` | `rust/src/core/tools.rs` | - | [client-hardening-2](docs/features/client-hardening-2.md) |
| tokens | `python/rpgtui/core/tokens.py` | `rust/src/core/tokens.rs` | `python/rpgtui/data/tokens_vectors.json` | [consequence-dial](docs/features/consequence-dial.md) |
| metrics | `python/rpgtui/core/metrics.py` | `rust/src/core/metrics.rs` | - | [consequence-dial](docs/features/consequence-dial.md) |
| hw | `python/rpgtui/core/hw.py` | `rust/src/core/hw.rs` | - | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| migrate | `python/rpgtui/core/migrate.py` | `rust/src/core/migrate.rs` | `python/rpgtui/data/migrate_vectors.json` | [migration-0-11](docs/features/migration-0-11.md) |
| bedrock | - | `rust/src/core/bedrock.rs` | - | - |
| validate | - | `rust/src/core/validate.rs` | - | [misfiled-turns](docs/features/misfiled-turns.md) |

### memory

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| memory | `python/rpgtui/memory/memory.py` | `rust/src/memory/memory.rs` | `python/rpgtui/data/memory_vectors.json` | - |
| compaction | `python/rpgtui/memory/compaction.py` | `rust/src/memory/compaction.rs` | `python/rpgtui/data/compaction_vectors.json` | - |
| ftsindex | `python/rpgtui/memory/ftsindex.py` | `rust/src/memory/ftsindex.rs` | - | [world-looks](docs/features/world-looks.md) |
| graph | `python/rpgtui/memory/graph.py` | `rust/src/memory/graph.rs` | - | [world-looks](docs/features/world-looks.md) |
| knows | `python/rpgtui/memory/knows.py` | `rust/src/memory/knows.rs` | `python/rpgtui/data/knows_vectors.json` | [knows-and-diaries](docs/features/knows-and-diaries.md) |
| summaries | `python/rpgtui/memory/summaries.py` | `rust/src/memory/summaries.rs` | `python/rpgtui/data/summaries_vectors.json` | [world-lineage](docs/features/world-lineage.md) |
| referee | `python/rpgtui/memory/referee.py` | `rust/src/memory/referee.rs` | `python/rpgtui/data/referee_vectors.json` | [referee](docs/features/referee.md) |
| leakguard | `python/rpgtui/memory/leakguard.py` | `rust/src/memory/leakguard.rs` | - | [skill-hardening](docs/features/skill-hardening.md) |
| guard | `python/rpgtui/memory/guard.py` | `rust/src/memory/guard.rs` | `python/rpgtui/data/guard_vectors.json` | [content-guard](docs/features/content-guard.md) |

### power

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| power | `python/rpgtui/power/power.py` | `rust/src/power/power.rs` | `python/rpgtui/data/power_vectors.json` | [power-profiles](docs/features/power-profiles.md) |
| skillatoms | `python/rpgtui/power/skillatoms.py` | `rust/src/power/skillatoms.rs` | `python/rpgtui/data/skillatoms_vectors.json` | [combinatorial-skills](docs/features/combinatorial-skills.md) |
| skillfx | `python/rpgtui/power/skillfx.py` | `rust/src/power/skillfx.rs` | `python/rpgtui/data/skillfx_vectors.json` | [skillfx](docs/features/skillfx.md) |
| fusion | `python/rpgtui/power/fusion.py` | `rust/src/power/fusion.rs` | `python/rpgtui/data/fusion_vectors.json` | [combinatorial-skills](docs/features/combinatorial-skills.md) |
| evomap | `python/rpgtui/power/evomap.py` | `rust/src/power/evomap.rs` | `python/rpgtui/data/evomap_vectors.json` | [evolution-map](docs/features/evolution-map.md) |
| ladder | `python/rpgtui/power/ladder.py` | `rust/src/power/ladder.rs` | `python/rpgtui/data/ladder_vectors.json` | [skill-ladder](docs/features/skill-ladder.md) |
| ascend | `python/rpgtui/power/ascend.py` | `rust/src/power/ascend.rs` | `python/rpgtui/data/ascend_vectors.json` | [ladder-breakthroughs-trials](docs/features/ladder-breakthroughs-trials.md) |
| trials | `python/rpgtui/power/trials.py` | `rust/src/power/trials.rs` | `python/rpgtui/data/trials_vectors.json` | [ladder-breakthroughs-trials](docs/features/ladder-breakthroughs-trials.md) |
| rewards | `python/rpgtui/power/rewards.py` | `rust/src/power/rewards.rs` | `python/rpgtui/data/rewards_vectors.json` | [open-items-skills-rewards](docs/features/open-items-skills-rewards.md) |
| learning | `python/rpgtui/power/learning.py` | `rust/src/power/learning.rs` | `python/rpgtui/data/learning_vectors.json` | [learning-items](docs/features/learning-items.md) |
| mutations | `python/rpgtui/power/mutations.py` | `rust/src/power/mutations.rs` | `python/rpgtui/data/mutations_vectors.json` | [body-mutations](docs/features/body-mutations.md) |
| smith | `python/rpgtui/power/smith.py` | `rust/src/power/smith.rs` | `python/rpgtui/data/smith_vectors.json` | [skill-smith](docs/features/skill-smith.md) |
| institution | `python/rpgtui/power/institution.py` | `rust/src/power/institution.rs` | - | [skill-smith](docs/features/skill-smith.md) |
| practice | `python/rpgtui/power/practice.py` | `rust/src/power/practice.rs` | `python/rpgtui/data/practice_vectors.json` | [practice-skills](docs/features/practice-skills.md) |

### world

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| world | `python/rpgtui/world/world.py` | `rust/src/world/world.rs` | `python/rpgtui/data/world_vectors.json` | [era-world](docs/features/era-world.md) |
| explore | `python/rpgtui/world/explore.py` | `rust/src/world/explore.rs` | `python/rpgtui/data/explore_vectors.json` | [dungeons-travel](docs/features/dungeons-travel.md) |
| forage | `python/rpgtui/world/forage.py` | `rust/src/world/forage.rs` | `python/rpgtui/data/forage_vectors.json` | [forage-finds](docs/features/forage-finds.md) |
| needs | `python/rpgtui/world/needs.py` | `rust/src/world/needs.rs` | `python/rpgtui/data/needs_vectors.json` | [needs-rest](docs/features/needs-rest.md) |
| almanac | `python/rpgtui/world/almanac.py` | `rust/src/world/almanac.rs` | `python/rpgtui/data/almanac_vectors.json` | [calendar-codex](docs/features/calendar-codex.md) |
| ripple | `python/rpgtui/world/ripple.py` | `rust/src/world/ripple.rs` | `python/rpgtui/data/ripple_vectors.json` | [phase5-ripple-skillfx-integration](docs/features/phase5-ripple-skillfx-integration.md) |
| catalog | `python/rpgtui/world/catalog.py` | `rust/src/world/catalog.rs` | `python/rpgtui/data/catalog_vectors.json` | [class-bestiary-catalogues](docs/features/class-bestiary-catalogues.md) |
| codex | `python/rpgtui/world/codex.py` | `rust/src/world/codex.rs` | `python/rpgtui/data/codex_vectors.json` | [calendar-codex](docs/features/calendar-codex.md) |
| quests | `python/rpgtui/world/quests.py` | `rust/src/world/quests.rs` | `python/rpgtui/data/quests_vectors.json` | [quests-bounties](docs/features/quests-bounties.md) |
| housing | `python/rpgtui/world/housing.py` | `rust/src/world/housing.rs` | `python/rpgtui/data/housing_vectors.json` | [housing-mounts](docs/features/housing-mounts.md) |
| lineage | `python/rpgtui/world/lineage.py` | `rust/src/world/lineage.rs` | `python/rpgtui/data/lineage_vectors.json` | [lineage-integration](docs/features/lineage-integration.md) |
| difficulty | `python/rpgtui/world/difficulty.py` | `rust/src/world/difficulty.rs` | `python/rpgtui/data/difficulty_vectors.json` | - |

### social

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| crew | `python/rpgtui/social/crew.py` | `rust/src/social/crew.rs` | `python/rpgtui/data/crew_vectors.json` | - |
| party | `python/rpgtui/social/party.py` | `rust/src/social/party.rs` | `python/rpgtui/data/party_vectors.json` | [party-companions](docs/features/party-companions.md) |
| situation | `python/rpgtui/social/situation.py` | `rust/src/social/situation.rs` | `python/rpgtui/data/situation_vectors.json` | [situational-difficulty](docs/features/situational-difficulty.md) |
| karma | `python/rpgtui/social/karma.py` | `rust/src/social/karma.rs` | `python/rpgtui/data/karma_vectors.json` | [karma](docs/features/karma.md) |
| fame | `python/rpgtui/social/fame.py` | `rust/src/social/fame.rs` | `python/rpgtui/data/fame_vectors.json` | [reputation-fame](docs/features/reputation-fame.md) |
| appearance | `python/rpgtui/social/appearance.py` | `rust/src/social/appearance.rs` | `python/rpgtui/data/appearance_vectors.json` | [appearance-dress](docs/features/appearance-dress.md) |
| merchant | `python/rpgtui/social/merchant.py` | `rust/src/social/merchant.rs` | - | [merchant-reactions](docs/features/merchant-reactions.md) |
| trade | `python/rpgtui/social/trade.py` | `rust/src/social/trade.rs` | `python/rpgtui/data/trade_vectors.json` | [reputation-merchants-haggling](docs/features/reputation-merchants-haggling.md) |
| ghost | `python/rpgtui/social/ghost.py` | `rust/src/social/ghost.rs` | `python/rpgtui/data/ghost_vectors.json` | [ghost-hero](docs/features/ghost-hero.md) |
| hall | `python/rpgtui/social/hall.py` | - | - | - |

### items

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| loot | `python/rpgtui/items/loot.py` | `rust/src/items/loot.rs` | `python/rpgtui/data/loot_vectors.json` | [loot-classes-titles](docs/features/loot-classes-titles.md) |
| charsheet | `python/rpgtui/items/charsheet.py` | `rust/src/items/charsheet.rs` | `python/rpgtui/data/charsheet_vectors.json` | [inventory-and-skill-tree](docs/features/inventory-and-skill-tree.md) |
| bagart | `python/rpgtui/items/bagart.py` | `rust/src/items/bagart.rs` | `python/rpgtui/data/bagart_vectors.json` | - |
| cookfish | `python/rpgtui/items/cookfish.py` | `rust/src/items/cookfish.rs` | `python/rpgtui/data/cookfish_vectors.json` | [fishing-cooking](docs/features/fishing-cooking.md) |

### games

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| arena | `python/rpgtui/games/arena.py` | `rust/src/games/arena.rs` | `python/rpgtui/data/arena_vectors.json` | [arena-races](docs/features/arena-races.md) |
| boardgames | `python/rpgtui/games/boardgames.py` | `rust/src/games/boardgames.rs` | `python/rpgtui/data/boardgames_vectors.json` | [board-games](docs/features/board-games.md) |
| tavern_games | `python/rpgtui/games/tavern_games.py` | `rust/src/games/tavern_games.rs` | `python/rpgtui/data/tavern_games_vectors.json` | [tavern-games](docs/features/tavern-games.md) |
| diceledger | `python/rpgtui/games/diceledger.py` | `rust/src/games/diceledger.rs` | `python/rpgtui/data/diceledger_vectors.json` | [fair-dice-ledger](docs/features/fair-dice-ledger.md) |

### ui

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| app | `python/rpgtui/ui/app.py` | - | - | [phase6-ui-audit](docs/features/phase6-ui-audit.md) |
| screens | `python/rpgtui/ui/screens.py` | `rust/src/ui/screens.rs` | - | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| views | `python/rpgtui/ui/views.py` | - | - | [body-mutations](docs/features/body-mutations.md) |
| whyview | `python/rpgtui/ui/whyview.py` | `rust/src/ui/whyview.rs` | `python/rpgtui/data/whyview_vectors.json` | [recall-why-view](docs/features/recall-why-view.md) |
| hud | `python/rpgtui/ui/hud.py` | `rust/src/ui/hud.rs` | - | [game-ui-v2](docs/features/game-ui-v2.md) |
| title | `python/rpgtui/ui/title.py` | `rust/src/ui/title.rs` | - | - |
| theme | `python/rpgtui/ui/theme.py` | `rust/src/ui/theme.rs` | - | [lpc-ui](docs/features/lpc-ui.md) |
| scene_view | `python/rpgtui/ui/scene_view.py` | - | - | - |
| sceneview | `python/rpgtui/ui/sceneview.py` | `rust/src/ui/sceneview.rs` | `python/rpgtui/data/sceneview_vectors.json` | [lpc-ui](docs/features/lpc-ui.md) |
| stage | `python/rpgtui/ui/stage.py` | `rust/src/ui/stage.rs` | - | [game-ui-v2](docs/features/game-ui-v2.md) |
| loader | `python/rpgtui/ui/loader.py` | `rust/src/ui/loader.rs` | - | [corner-loader](docs/features/corner-loader.md) |
| loader_book | `python/rpgtui/ui/loader_book.py` | `rust/src/ui/loader_book.rs` | `python/rpgtui/data/loader_book_vectors.json` | - |
| loader_dice | `python/rpgtui/ui/loader_dice.py` | `rust/src/ui/loader_dice.rs` | `python/rpgtui/data/loader_dice_vectors.json` | [corner-loader](docs/features/corner-loader.md) |
| loader_tree | `python/rpgtui/ui/loader_tree.py` | `rust/src/ui/loader_tree.rs` | `python/rpgtui/data/loader_tree_vectors.json` | - |
| pointer | `python/rpgtui/ui/pointer.py` | `rust/src/ui/pointer.rs` | - | [mouse-support](docs/features/mouse-support.md) |
| pixfont | `python/rpgtui/ui/pixfont.py` | `rust/src/ui/pixfont.rs` | - | - |
| gmtext | `python/rpgtui/ui/gmtext.py` | - | - | [streaming-and-rich-text](docs/features/streaming-and-rich-text.md) |
| richtext | - | `rust/src/ui/richtext.rs` | - | [streaming-and-rich-text](docs/features/streaming-and-rich-text.md) |
| expressive | `python/rpgtui/ui/expressive.py` | `rust/src/ui/expressive.rs` | `python/rpgtui/data/expressive_vectors.json` | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| feedbackfx | `python/rpgtui/ui/feedbackfx.py` | `rust/src/ui/feedbackfx.rs` | `python/rpgtui/data/feedbackfx_vectors.json` | [feedback-fx](docs/features/feedback-fx.md) |
| fx | `python/rpgtui/ui/fx.py` | `rust/src/ui/fx.rs` | - | - |
| forge | `python/rpgtui/ui/forge.py` | - | - | - |
| modelpicker | `python/rpgtui/ui/modelpicker.py` | - | - | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| charview | - | `rust/src/ui/charview.rs` | - | - |
| hallart | - | `rust/src/ui/hallart.rs` | - | - |

### art

Art rules: docs/ART-STANDARD.md (LOCKED; check: `python -m rpgtui.art.conformance`, `cargo test art_conformance`).

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| lpc | `python/rpgtui/art/lpc.py` | `rust/src/art/lpc.rs` | `python/rpgtui/data/lpc_vectors.json` | [lpc-art](docs/features/lpc-art.md) |
| lpc_look | `python/rpgtui/art/lpc_look.py` | `rust/src/art/lpc_look.rs` | `python/rpgtui/data/lpc_look_vectors.json` | [lpc-look](docs/features/lpc-look.md) |
| lpc_words | `python/rpgtui/art/lpc_words.py` | `rust/src/art/lpc_words.rs` | `python/rpgtui/data/lpc_words_vectors.json` | [lpc-art](docs/features/lpc-art.md) |
| npckit | `python/rpgtui/art/npckit.py` | `rust/src/art/npckit.rs` | - | [npc-generator](docs/features/npc-generator.md) |
| roomkit | `python/rpgtui/art/roomkit.py` | `rust/src/art/roomkit.rs` | - | [room-composer](docs/features/room-composer.md) |
| pixel_scene | `python/rpgtui/art/pixel_scene.py` | `rust/src/art/pixel_scene.rs` | - | [quit-variants](docs/features/quit-variants.md) |
| pixelate | `python/rpgtui/art/pixelate.py` | `rust/src/art/pixelate.rs` | `python/rpgtui/data/pixelate_vectors.json` | - |
| pixelup | `python/rpgtui/art/pixelup.py` | `rust/src/art/pixelup.rs` | `python/rpgtui/data/pixelup_vectors.json` | - |
| sixel | `python/rpgtui/art/sixel.py` | `rust/src/art/sixel.rs` | - | - |
| looks | `python/rpgtui/art/looks.py` | `rust/src/art/looks.rs` | - | [world-looks](docs/features/world-looks.md) |
| lookui | `python/rpgtui/art/lookui.py` | `rust/src/art/lookui.rs` | - | - |
| assetlib | `python/rpgtui/art/assetlib.py` | `rust/src/art/assetlib.rs` | - | - |
| assetui | `python/rpgtui/art/assetui.py` | `rust/src/art/assetui.rs` | - | - |
| assetpack | `python/rpgtui/art/assetpack.py` | - | - | - |
| artbin | `python/rpgtui/art/artbin.py` | `rust/src/art/artbin.rs` | - | [hd-art-384](docs/features/hd-art-384.md) |
| loaderart | `python/rpgtui/art/loaderart.py` | `rust/src/art/loaderart.rs` | - | [corner-loader](docs/features/corner-loader.md) |
| wordread | `python/rpgtui/art/wordread.py` | `rust/src/art/wordread.rs` | - | [game-ui-v2](docs/features/game-ui-v2.md) |

### ai

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| ollama | `python/rpgtui/ai/ollama.py` | `rust/src/ai/ollama.rs` | - | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| ollamactl | `python/rpgtui/ai/ollamactl.py` | `rust/src/ai/ollamactl.rs` | - | [low-end-phase-CDE](docs/features/low-end-phase-CDE.md) |
| lowend | `python/rpgtui/ai/lowend.py` | `rust/src/ai/lowend.rs` | `python/rpgtui/data/lowend_vectors.json` | [low-end-phase-AB](docs/features/low-end-phase-AB.md) |
| prompts | `python/rpgtui/ai/prompts.py` | `rust/src/ai/prompts.rs` | - | [sealed-prompts](docs/features/sealed-prompts.md) |
| suggest | `python/rpgtui/ai/suggest.py` | `rust/src/ai/suggest.rs` | - | [new-game-dice](docs/features/new-game-dice.md) |

### pack

| module | python | rust | vectors | feature doc |
|---|---|---|---|---|
| skillpack | `python/rpgtui/pack/skillpack.py` | `rust/src/pack/skillpack.rs` | - | - |
| securepack | `python/rpgtui/pack/securepack.py` | `rust/src/pack/securepack.rs` | - | - |
| worldpack | `python/rpgtui/pack/worldpack.py` | `rust/src/pack/worldpack.rs` | - | [world-packs](docs/features/world-packs.md) |
| export | `python/rpgtui/pack/export.py` | `rust/src/pack/export.rs` | - | [story-export](docs/features/story-export.md) |
| legacy | `python/rpgtui/pack/legacy.py` | `rust/src/pack/legacy.rs` | `python/rpgtui/data/legacy_vectors.json` | [legacy-ironman](docs/features/legacy-ironman.md) |
