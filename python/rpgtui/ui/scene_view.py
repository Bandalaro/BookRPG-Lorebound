"""Animated pixel scene widget (background + reacting sprite) that fits ANY widget size.

The original 96x48 background + 32x32 sprite are composited at native resolution, then
`pixel_scene.fit` resamples the result to the widget's current cells on every frame —
so the same untouched assets fill a big terminal crisply and still fit a small one.
"""
from __future__ import annotations

import random
from pathlib import Path

from rich.text import Text
from textual.widgets import Static

from ..art.pixel_scene import Scene, Player, Background, compose, fit, grid_rich

ASSETS = Path(__file__).resolve().parent.parent
SCENES = ASSETS / "scenes"
BACKGROUNDS = ASSETS / "backgrounds"
FPS = 16
DT_MS = 1000 // FPS
DRAW_EVERY = 2   # render-performance.md: animation logic at 16 fps, the screen redrawn on every 2nd tick (8 fps)


def list_scenes() -> list[str]:
    return sorted(p.stem for p in SCENES.glob("*.json"))


def load_scene(scene_id: str) -> Scene:
    return Scene.load(str(SCENES / f"{scene_id}.json"))


def load_background(scene_id: str) -> Background:
    return Background.load(str(BACKGROUNDS / f"{scene_id}.json"))


def random_scene() -> Scene:
    return load_scene(random.choice(list_scenes()))


def world_name(scene_id: str) -> str:
    return scene_id.replace("_", " ").title()


class SceneView(Static):
    """Plays `anim` of a scene over its background, scaled to fit. `on_say(line)` gets the
    sprite's caption lines; `.player.done` tells callers a non-looping action finished."""

    DEFAULT_CSS = "SceneView { content-align: center middle; width: 1fr; height: 1fr; }"

    def __init__(self, scene: Scene, anim: str = "settings", on_say=None, idle: str | None = None, **kw):
        super().__init__("", **kw)
        self.on_say = on_say
        self.idle = idle          # if set, a finished one-shot action falls back to this loop
        self.cracked = False
        self._seed = 0
        self.set_scene(scene, anim)

    def set_scene(self, scene: Scene, anim: str = "settings") -> None:
        self.scene = scene
        self.bg = load_background(scene.id)
        self.play(anim)

    def play(self, anim: str) -> None:
        self.player = Player(self.scene, anim)

    def on_mount(self) -> None:
        self.set_interval(1 / FPS, self._tick)

    def _tick(self) -> None:
        if self.idle and self.player.done and self.player.name != self.idle:
            self.play(self.idle)
        said = self.player.tick(DT_MS)
        if said and self.on_say:
            self.on_say(said)
        frame = self.player.frame
        if "crack" in frame.screen_fx:
            self.cracked = True
        self._seed += 1
        self.bg.tick(DT_MS)
        w, h = self.size.width, self.size.height
        if w < 4 or h < 2:
            return
        grid = compose(self.bg, frame, seed=self._seed, cracked=self.cracked)
        self.update(grid_rich(fit(grid, w, h)))
