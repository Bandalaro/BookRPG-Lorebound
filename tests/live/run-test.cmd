@echo off
REM Lorebound end-test launcher (docs/features/test-world-pack.md, HANDOFF "5b. END-TEST FORMAT").
REM   run-test.cmd [py|rust] [pack|hero|cyber] [norec] [dry]
REM     py    (default) Python app, run-dev.cmd's way      rust  rust\dist\rpg-tui.exe (falls back to py if missing)
REM     pack  (default) New Game -> From a world pack -> pick lorebound-test-world (the real pack path)
REM     hero  Load Game -> the pre-unpacked test campaign, playing the seeded hero Shen Wuyan (fast path)
REM     cyber like hero, genre_lens cyberpunk (skill chips + memory chips; ladder kept)
REM     norec no screen recording
REM     dry   prepare the run folder + launch.cmd only (no recorder, no terminal): a check of the script itself
REM Every run uses a FRESH copy under tests\live\runs\<stamp>\ - never your saves in %%USERPROFILE%%\.rpgtui\games.
setlocal EnableExtensions
set "LIVE=%~dp0"
for %%I in ("%LIVE%..\..") do set "ROOT=%%~fI"
set "APP=py" & set "MODE=pack" & set "REC=1"
for %%A in (%*) do (
  if /i "%%A"=="py" set "APP=py"
  if /i "%%A"=="rust" set "APP=rust"
  if /i "%%A"=="pack" set "MODE=pack"
  if /i "%%A"=="hero" set "MODE=hero"
  if /i "%%A"=="cyber" set "MODE=cyber"
  if /i "%%A"=="norec" set "REC=0"
  if /i "%%A"=="dry" set "DRY=1"
)
set "PY=C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" for %%I in (python.exe) do set "PY=%%~$PATH:I"
if not defined PY (echo Python 3.12 not found. & pause & exit /b 1)
REM end tests run the CURRENT code: prefer the debug test build over the older release exe in rust\dist
set "EXE=%ROOT%\rust\dist\rpg-tui.exe"
if exist "%ROOT%\rust\target-gnu\debug\rpg-tui.exe" set "EXE=%ROOT%\rust\target-gnu\debug\rpg-tui.exe"
if /i "%APP%"=="rust" if not exist "%EXE%" (echo No Rust exe found: using the Python app. & set "APP=py")
if not exist "%LIVE%lorebound-test-world.lbworld" (echo Test pack missing: run  python ..\tests\live\build_test_world.py  from python\ first. & pause & exit /b 1)

for /f %%T in ('%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "STAMP=%%T"
if not defined STAMP set "STAMP=run%RANDOM%"
set "RUN=%LIVE%runs\%STAMP%-%APP%-%MODE%"
pushd "%ROOT%\python"
"%PY%" "%LIVE%build_test_world.py" prepare "%RUN%" %MODE% || (popd & echo Could not prepare the run folder. & pause & exit /b 1)
popd

REM the issue list the owner keeps (one file for all rounds)
if not exist "%ROOT%\docs\test-issues.md" (
  > "%ROOT%\docs\test-issues.md" (
    echo # Test issues ^(end tests^)
    echo Added by the owner while watching; the lead fixes from this list between rounds. status: open ^| fixed ^| wontfix
    echo.
    echo ^| round ^| feature ^| what happened ^| video timestamp ^| status ^|
    echo ^|---^|---^|---^|---^|---^|
  )
  echo Created docs\test-issues.md
)

REM the inner launcher: env set INSIDE the new terminal (Windows Terminal tabs don't inherit this shell's env)
> "%RUN%\launch.cmd" (
  echo @echo off
  echo title Lorebound test %STAMP%
  echo set "COLORTERM=truecolor"
  echo set "RPGTUI_GAMES_DIR=%RUN%\games"
  REM both apps read ~/.rpgtui from USERPROFILE: the run's own home, never the real config
  echo set "USERPROFILE=%RUN%\home"
  if /i "%APP%"=="rust" (
    echo cd /d "%ROOT%\rust\dist"
    echo "%EXE%"
  ) else (
    echo cd /d "%ROOT%\python"
    echo "%PY%" -m rpgtui
  )
  echo echo. ^& echo Game closed. Run folder: %RUN%
)

if defined DRY (echo Dry run: %RUN% & type "%RUN%\launch.cmd" & endlocal & exit /b 0)
set "VID="
if "%REC%"=="1" (
  where ffmpeg >nul 2>nul && (
    if not exist "%LIVE%videos" mkdir "%LIVE%videos"
    set "VID=%LIVE%videos\round-%STAMP%-%APP%-%MODE%.mkv"
  ) || echo ffmpeg not found: no recording this round.
)
if defined VID start "Lorebound recorder - press q here to stop" /min ffmpeg -hide_banner -loglevel error -f gdigrab -framerate 15 -draw_mouse 1 -i desktop -c:v libx264 -preset ultrafast -crf 28 -pix_fmt yuv420p "%VID%"

where wt >nul 2>nul && (
  wt -w new --size 100,30 --title "Lorebound test %STAMP%" cmd /k "%RUN%\launch.cmd"
) || (
  start "Lorebound test %STAMP%" cmd /k mode con: cols=100 lines=30 ^& call "%RUN%\launch.cmd"
)

echo.
echo Lorebound test round started: app=%APP% mode=%MODE%
echo   run folder : %RUN%
if defined VID (echo   video      : %VID%   ^(stop: focus the minimised "Lorebound recorder" window and press q^)) else echo   video      : none
echo   issues     : %ROOT%\docs\test-issues.md
echo   what to try: %LIVE%FEATURE-MAP.md
if /i "%MODE%"=="pack" (echo   start      : New Game -^> From a world pack -^> lorebound-test-world) else echo   start      : Load Game -^> lorebound-test-world-the-ninefold-reach
endlocal
