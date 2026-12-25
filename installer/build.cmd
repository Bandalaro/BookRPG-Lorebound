@echo off
REM Builds BookRPG-Setup-2.0.1.exe: packs the skill + prompt blobs, builds both desktop GUI editions (Python:
REM Nuitka standalone; Rust: gui\rust\build.ps1), renders the wizard images, then compiles RPGDungeon.iss with ISCC.
REM set BOOKRPG_SKIP_APPS=1 to package already-built apps (steps 1-3 skipped: one clean build, no rebuild loops).
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE%.."

REM --- temp + Nuitka's cache: set BOOKRPG_BUILD_TMP to a drive with room (Nuitka's build is large) ---
if not defined BOOKRPG_BUILD_TMP set "BOOKRPG_BUILD_TMP=%TEMP%\bookrpg-build"
if not exist "%BOOKRPG_BUILD_TMP%\nuitka-cache" mkdir "%BOOKRPG_BUILD_TMP%\nuitka-cache"

REM --- pick a Python 3.12 (the python.org install make_standalone.py builds its venv from; else PATH) ---
set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not exist "%PY%" for %%I in (python.exe) do set "PY=%%~$PATH:I"

if defined BOOKRPG_SKIP_APPS goto :package
echo [1/5] packing skill + prompt blobs...
pushd "%ROOT%\python" & "%PY%" make_skillpack.py || (popd & exit /b 1)
"%PY%" make_promptpack.py || (popd & exit /b 1)
popd
echo [2/5] Python edition: Nuitka standalone (gui\python\.buildenv, 25-75 min)...
"%PY%" "%ROOT%\gui\python\make_standalone.py" || exit /b 1
echo [3/5] Rust edition: gui\rust release exe (GNU toolchain, winlibs)...
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\gui\rust\build.ps1" -Tag build-release || exit /b 1
if not exist "%ROOT%\gui\rust\target-gnu\release\lorebound-gui.exe" (echo ERROR: Rust GUI exe missing & exit /b 1)

:package
echo [4/5] rendering the wizard images (the app icon is assets\icons\app-icon.ico, never regenerated)...
"%PY%" "%HERE%gen_logo.py" || exit /b 1

echo [5/5] rebuilding the skill binary, then compiling installer with Inno Setup...
REM Always rebuild: a stale lorebound.exe ignores --opencode/--antigravity and would wire Claude Code + Codex instead.
pushd "%ROOT%\npm" & call npm run build || (popd & echo ERROR: skill binary build failed ^(cd npm ^&^& npm run build^) & exit /b 1)
popd
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC for %%I in (iscc.exe) do set "ISCC=%%~$PATH:I"
if not defined ISCC (
  echo ERROR: Inno Setup 6 ^(ISCC.exe^) not found. Install from https://jrsoftware.org/isdl.php
  exit /b 1
)

REM LPC art credits -> CREDITS-ART.txt + the wizard's licence page (LICENSE-WIZARD.txt)
"%PY%" "%HERE%make_art_credits.py" || exit /b 1
REM THIRD_PARTY_NOTICES.txt from what this build links
"%PY%" "%ROOT%\docs\legal\make_notices.py" || exit /b 1
"%ISCC%" "%HERE%RPGDungeon.iss" || exit /b 1
echo.
echo Done. Installer at: %HERE%output\BookRPG-Setup-2.0.1.exe
endlocal
