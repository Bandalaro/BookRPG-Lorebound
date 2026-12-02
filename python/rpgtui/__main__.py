"""Entry point: python -m rpgtui

Title screen first. New Game (character creator) or Load Game (save cards) hands its
result to the game; leaving the game returns to the title. Quit ends the program.
"""
from .art import pixelup, sixel
from .core import store
from .core.config import Config
from .ui.title import TitleApp
from .ui.app import RPGApp


def main() -> None:
    sixel.PROBE = sixel.probe()          # before Textual takes over stdin
    sixel.setup(Config.load().pixels)
    pixelup.setup(Config.load().pixel_detail)
    while True:
        mouse = Config.load().mouse != "off"     # re-read: Settings may have changed it
        choice = TitleApp().run(mouse=mouse)      # ("new", brief) | ("load", slug) | "quit" | None
        if isinstance(choice, tuple):
            try:
                RPGApp(start=choice).run(mouse=Config.load().mouse != "off")  # back to the title when the game exits
            finally:
                # game.db is the save; the .md folder (skill / sharing) is refreshed whenever a game ends
                for e in store.export_all():
                    print(f"BookRPG: could not refresh the .md folder of {e} (game.db still holds everything)")
                store.close_all()
            continue
        break


if __name__ == "__main__":
    main()
