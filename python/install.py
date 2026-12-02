"""One-shot installer: deps + a desktop launcher that opens a terminal and runs
the RPG-TUI. Run once:  python install.py

Creates:
  <project>/launch.cmd        — opens a console, runs `python -m rpgtui`
  <Desktop>/RPG-TUI.lnk       — if pywin32 is available (custom title/icon)
  <Desktop>/RPG-TUI.cmd       — fallback shortcut if no pywin32
"""
from __future__ import annotations
import os
import sys
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
PY = sys.executable


def install_deps() -> None:
    req = PROJECT / "requirements.txt"
    print("Installing dependencies…")
    subprocess.run([PY, "-m", "pip", "install", "-r", str(req)], check=True)


def write_launcher() -> Path:
    launch = PROJECT / "launch.cmd"
    launch.write_text(
        "@echo off\r\n"
        f'cd /d "{PROJECT}"\r\n'
        f'"{PY}" -m rpgtui\r\n'
        "if errorlevel 1 pause\r\n",
        encoding="utf-8",
    )
    return launch


def desktops() -> list[Path]:
    home = Path(os.environ.get("USERPROFILE", Path.home()))
    cands = [home / "Desktop", home / "OneDrive" / "Desktop"]
    return [d for d in cands if d.is_dir()] or [home / "Desktop"]


def make_shortcut(launch: Path) -> None:
    for desk in desktops():
        desk.mkdir(parents=True, exist_ok=True)
        try:
            import win32com.client  # type: ignore
            lnk = desk / "RPG-TUI.lnk"
            sh = win32com.client.Dispatch("WScript.Shell")
            s = sh.CreateShortcut(str(lnk))
            s.TargetPath = os.environ.get("COMSPEC", "cmd.exe")
            s.Arguments = f'/c "{launch}"'
            s.WorkingDirectory = str(PROJECT)
            s.Description = "Play RPG — Game Master"
            icon = PROJECT.parent / "assets" / "icons" / "app-icon.ico"
            s.IconLocation = str(icon) if icon.is_file() else \
                f"{os.environ.get('SystemRoot', 'C:/Windows')}/System32/cmd.exe,0"
            s.Save()
            print(f"Created {lnk}")
        except Exception:
            cmd = desk / "RPG-TUI.cmd"
            cmd.write_text(f'@echo off\r\nstart "" "{launch}"\r\n', encoding="utf-8")
            print(f"Created {cmd} (install pywin32 for a .lnk with an icon)")


def main() -> None:
    install_deps()
    launch = write_launcher()
    make_shortcut(launch)
    print("\nDone. Double-click the RPG-TUI icon on your Desktop to play.")


if __name__ == "__main__":
    main()
