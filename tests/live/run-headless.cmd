@echo off
REM Headless end-test round (docs/features/headless-tests.md): no window, no keystrokes, no desktop screenshots,
REM so the PC stays free while a round plays. Replaces autoplay.ps1 for routine rounds.
REM   run-headless.cmd [py|rust|both] [steps file] [model=<id>] [provider=<p>] [region=<r>]      defaults: py, round1.steps
REM model= / provider= change only the run's COPIED config (e.g. model=us.anthropic.claude-sonnet-4-6).
REM Every run plays a FRESH copy under tests\live\runs\<stamp>-<app>-headless\ (own home + games + a copy of your
REM config, for the real provider): never your saves or %%USERPROFILE%%\.rpgtui. Real turns cost a few cents.
setlocal EnableExtensions
set "LIVE=%~dp0"
for %%I in ("%LIVE%..\..") do set "ROOT=%%~fI"
set "APP=py"
set "STEPS=%LIVE%round1.steps"
set "OVR="
REM cmd splits model=<id> at the "=" into two arguments: "model" then the id
:args
if "%~1"=="" goto :run
if /i "%~1"=="model" (set OVR=%OVR% --model "%~2"& shift & shift & goto :args)
if /i "%~1"=="provider" (set OVR=%OVR% --provider "%~2"& shift & shift & goto :args)
if /i "%~1"=="region" (set OVR=%OVR% --region "%~2"& shift & shift & goto :args)
if /i "%~1"=="py" (set "APP=py") else if /i "%~1"=="rust" (set "APP=rust") else if /i "%~1"=="both" (set "APP=both") else set "STEPS=%~f1"
shift
goto :args
:run
if not exist "%STEPS%" (echo Steps file not found: %STEPS% & exit /b 1)
set "PY=C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" for %%I in (python.exe) do set "PY=%%~$PATH:I"
if not defined PY (echo Python 3.12 not found. & exit /b 1)
if /i not "%APP%"=="rust" call :py
if /i not "%APP%"=="py" call :rust
echo.
echo Shots (svg/png/txt), headless.log and summary.md are in %LIVE%shots\^<stamp^>-^<app^>-headless\
endlocal & exit /b 0

:py
pushd "%ROOT%\python"
"%PY%" "%LIVE%headless.py" --steps "%STEPS%" %OVR%
popd
exit /b

:rust
for /f %%T in ('%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "STAMP=%%T"
set "RUN=%LIVE%runs\%STAMP%-rust-headless"
pushd "%ROOT%\python"
"%PY%" "%LIVE%build_test_world.py" prepare "%RUN%" pack || (popd & echo Could not prepare %RUN% & exit /b 1)
if defined OVR "%PY%" "%LIVE%headless.py" --patch "%RUN%" %OVR%
popd
REM debug test build only (no release build); USERPROFILE is switched inside the test, cargo keeps the real one
set "PATH=%ROOT%\winlibs\mingw64\bin;%PATH%"
set "CARGO_TARGET_DIR=target-gnu"
set "LB_RUN=%RUN%"
set "LB_STEPS=%STEPS%"
pushd "%ROOT%\rust"
cargo +stable-x86_64-pc-windows-gnu test -j 4 headless_round -- --ignored --nocapture
popd
echo Rust shots + logs: %LIVE%shots\%STAMP%-rust-headless
exit /b
