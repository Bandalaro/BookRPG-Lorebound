@echo off
REM Builds BookRPG-Setup-1.0.2.exe: packs the skill + prompt + asset blobs, renders the wizard
REM images from assets\installer\crest.png, then compiles RPGDungeon.iss with Inno Setup's ISCC.
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE%.."

REM --- temp + Nuitka's cache: set BOOKRPG_BUILD_TMP to a drive with room (Nuitka's build is large) ---
if not defined BOOKRPG_BUILD_TMP set "BOOKRPG_BUILD_TMP=%TEMP%\bookrpg-build"
if not exist "%BOOKRPG_BUILD_TMP%\nuitka-cache" mkdir "%BOOKRPG_BUILD_TMP%\nuitka-cache"
set "TMP=%BOOKRPG_BUILD_TMP%"
set "TEMP=%BOOKRPG_BUILD_TMP%"
set "NUITKA_CACHE_DIR=%BOOKRPG_BUILD_TMP%\nuitka-cache"

REM --- pick a Python (PATH, else the known local install) ---
set "PY="
for %%I in (python.exe) do set "PY=%%~$PATH:I"
if not defined PY set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"

echo [1/5] packing skill + prompt blobs...
pushd "%ROOT%\python" & "%PY%" make_skillpack.py || (popd & exit /b 1)
"%PY%" make_promptpack.py || (popd & exit /b 1)
echo [2/5] packing asset blob...
"%PY%" make_assetpack.py || (popd & exit /b 1)
echo [3/5] compiling the Python app with Nuitka (build venv python\.buildenv, several minutes)...
if not exist ".buildenv\Scripts\python.exe" (
  echo ERROR: build venv missing. Create it once:
  echo   py -3.12 -m venv .buildenv ^&^& .buildenv\Scripts\python -m pip install nuitka ordered-set zstandard
  popd & exit /b 1
)
".buildenv\Scripts\python.exe" make_compiled.py || (popd & exit /b 1)
popd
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
"%ISCC%" "%HERE%RPGDungeon.iss" || exit /b 1
echo.
echo Done. Installer at: %HERE%output\BookRPG-Setup-1.0.2.exe
endlocal
