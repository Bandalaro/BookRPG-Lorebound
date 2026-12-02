# assets/pixel — pixel-art authoring sources

The generator and data behind the in-app pixel art. The apps load the built JSON. They do not run anything here.

```
sprites/<genre>.json      <- title-screen sprite animations (pixel-scene/1), 10 genres x 4 menu animations
backgrounds/<genre>.json  <- 96x48 looping world backgrounds (pixel-bg/1)
backgrounds/stage/        <- 24 theatre-band place backdrops (see the end of this file)
npc/, rooms/, words/      <- procedural NPC parts kit + room composer inputs (docs/features/npc-generator.md, room-composer.md)
lpc/                      <- LPC sprite sources (the art standard since 2026-11-23, docs/features/lpc-art.md)
src/                      <- the generators (build.py, bg.py, stage.py, npcgen.py, rooms.py, port_*.py, quits_*.py)
SCENES.md                 <- scene descriptions, actions, all dialogue
```

Runtime renderers: `python/rpgtui/art/pixel_scene.py` and `rust/src/art/pixel_scene.rs` (in the apps, not here).
Genres: action_fantasy, romance, wuxia, regression, horror, cyber_world, crime, detective, mafia, mystery.

## Backgrounds (`pixel-bg/1`)

```jsonc
{ "id": "horror", "width": 96, "height": 48,
  "sprite_anchor": { "x": 32, "y": 14 },          // sprite top-left, in bg pixels
  "palette": ["#rrggbb", ...],
  "frames": [ { "ms": 900, "rows": [ 48 rows x 96 px x 2 hex ] }, ... ],   // loops forever (4 frames)
  "crack_overlay": { "palette": [...], "rows": [ ".." = see-through ] } }
```
| Genre | Background | Ambient loop |
|---|---|---|
| action_fantasy | Castle ramparts at dusk, burning valley, cracked moon, torn banner | embers rise, banner flaps, stars twinkle |
| romance | Garden with white gazebo, cherry trees, fountain, stone path | petals drift, fountain sprays, clouds |
| wuxia | Moonlit bamboo grove, ink mountains, sect gate with red lanterns | bamboo sways, mist drifts, leaves fall |
| regression | Grey frozen city, clock tower, golden dial across the sky | dial hands run backwards, glitch line |
| horror | Rotting hotel corridor, door 13 open, blood stain | fluorescent tube flickers off and on |
| cyber_world | Neon megacity rooftop, holo billboard, neon sign | rain, billboard/sign flicker, drone flyby |
| crime | Rainy brick alley, PAWN neon sign, dumpster, police lights | red/blue police lights, sign flicker, rain |
| detective | 1940s office, rainy window with blinds, desk lamp, red-string cork board | rain on glass, neon blink, lamp smoke |
| mafia | Back room, damask wall, hanging lamp, portrait of the old Don, poker table | lamp sways, smoke drifts |
| mystery | Endless library, spiral stair, floating lanterns, fog | lanterns bob, fog rolls, pages float |

Compositing rules (both renderers do this): draw the bg frame -> if the sprite frame has `"focus": true`
(a close-up) dim the bg to ~45% -> draw the sprite at the anchor -> if a `crack` frame has played, draw
`crack_overlay` -> apply the frame's `screen_fx` to the whole scene. `blackout` replaces the bg with black.

Python:
```python
from pixel_scene import Scene, Background, Player, compose, grid_ansi   # grid_rich for Rich/Textual
sc, bg = Scene.load("sprites/crime.json"), Background.load("backgrounds/crime.json")
p = Player(sc, "quit"); cracked = False
# every tick:
line = p.tick(dt); bg.tick(dt); cracked |= "crack" in p.frame.screen_fx
print("\n".join(grid_ansi(compose(bg, p.frame, cracked=cracked))))
```
Rust (ratatui): `SceneWidget::new(&bg, Some(frame)).seed(n).cracked(cracked)` into a 96x24 `Rect`; call `bg.tick(dt)`.
Without a background, `SpriteWidget` / `Scene.ansi_lines` still work as before (`--no-bg` in the CLI demo).

## JSON format (`pixel-scene/1`)

```jsonc
{
  "id": "mafia", "title": "MAFIA", "character": "Don Salvatore",
  "scene": "...", "sprite_desc": "...",
  "actions":  { "new_game": "...", "load_game": "...", "settings": "...", "quit": "..." },
  "dialogue": { "new_game": [..], "load_game": [..], "quit": [..],
                "settings": { "enter": [..], "volume_up": [..], "volume_down": [..], "difficulty": [..],
                              "controls": [..], "text_speed": [..], "idle": [..], "back": [..] } },
  "palette": ["#rrggbb", ...],                  // <= 256 colours
  "animations": {
    "quit": { "loop": false, "frames": [
      { "ms": 600, "screen_fx": ["shake"], "say": "Nobody. Capisce?", "focus": true,
        "rows": [ "....0a0b0b..", ... ] }        // 32 rows; 2 hex chars per pixel, ".." = transparent
    ]}
  }
}
```
`settings` loops; the others play once. `say` marks the frame where a line should appear.

### screen_fx tags
| tag | meaning | suggested TUI behaviour |
|---|---|---|
| `shake` | impact | offset the sprite (or whole UI) by 1-2 cols for that frame |
| `flash` | hit / time-snap | brighten toward white |
| `crack` | screen breaks | latch a "cracked glass" state (overlay, border change, keep last frame) |
| `glitch` | digital corruption | shift random rows; optionally scramble menu text |
| `static` | TV noise | random grey pixels |
| `red_tint`, `dim`, `flicker`, `invert` | mood | colour transforms |
| `blackout` | lights out | fill transparent pixels black (and ideally the whole panel) |
| `blackout_after` | horror end | go black after the frame, then exit |

Both renderers implement all of these on the sprite itself; the `crack` latch and full-screen versions are up to your app.

## Hooking into menus
- **New Game / Load Game**: play the anim, show `say` lines as they arrive, start/load when `done`.
- **Settings**: loop `settings`; on each settings event pick a random line from `dialogue.settings.<event>`;
  after ~8s of no input show an `idle` line.
- **Quit**: play `quit` to the end (let the player skip with any key if you're feeling merciful), then exit.

## Rebuilding / editing
`src/specs.py` = colours & outfits, `src/genres_a.py` / `genres_b.py` = poses, FX, timing and dialogue.
`src/bg.py` = the 10 backgrounds (one function per genre, `t` = loop frame 0-3).
`cd src && python3 build.py` regenerates sprites/, backgrounds/ (needs Pillow).

## Stage location backdrops (`backgrounds/stage/<id>.json`)
24 generic places for the Stage 4 theatre band (docs/features/game-ui-v2.md §4.x), drawn in `src/stage.py`
(one function per id, 4-frame ambient loop): watchtower, castle_hall, tavern, forest, mountain_pass, village,
city_street, alley, docks, ship_deck, rooftop, desert, snowfield, cave, temple, throne_room, library, office,
apartment, hospital, police_station, nightclub, train_station, sect_courtyard.
Same `pixel-bg/1` format, minus `crack_overlay`, plus `"floor_y": 45` (every cast sprite's feet; `sprite_anchor`
stays (32, 14) like the world backgrounds). x 18..78 / y 30..47 is kept free of tall props for the cast.
`cd src && python build.py stage` rebuilds only these (+ `previews/_stage.png`); a full `python build.py` also does.
The bake ends with `pack_art.ship(...)`, which copies them into `python/rpgtui/backgrounds/stage/` packed as pxb/1
(Rust embeds those files directly).
