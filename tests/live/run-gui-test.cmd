@echo off
rem Scripted GUI test: plays tests\live\gui-ten.steps (10 turns + every view) in the desktop app and records a video.
rem   run-gui-test.cmd fake      [py^|rs] [visible]   free: the offline fake Game Master
rem   run-gui-test.cmd deepseek  [py^|rs] [visible]   paid: DeepSeek V3.2 on AWS Bedrock, about $0.20-0.30 a game
rem "visible" keeps the window on screen so you can watch it live; otherwise it plays off-screen.
rem Results: the newest folder in tests\live\shots\ (demo.mp4 = the video, summary.md, turns.jsonl).
setlocal
cd /d "%~dp0..\.."
set PYTHONIOENCODING=utf-8
set GUI=%~2
if "%GUI%"=="" set GUI=py
set VIS=
if /i "%~3"=="visible" set VIS=--visible
if /i "%~1"=="fake" (
  py -3.12 tests\live\gui_run.py --gui %GUI% --fake --tag fake-%GUI% %VIS%
) else if /i "%~1"=="deepseek" (
  py -3.12 tests\live\gui_run.py --gui %GUI% --tag ds-%GUI% --provider bedrock --model deepseek.v3.2 --region us-east-1 %VIS%
) else (
  echo usage: run-gui-test.cmd fake^|deepseek [py^|rs] [visible]
  exit /b 1
)
echo.
echo Video and results: the newest folder in tests\live\shots\ (demo.mp4, summary.md)
