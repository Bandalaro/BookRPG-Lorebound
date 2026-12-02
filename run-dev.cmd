@echo off
REM Dev launcher — double-click to run the Python RPG-TUI from the repo tree.
REM Uses the local Python 3.12 (not on PATH); falls back to any python on PATH.
cd /d "%~dp0python"
set "PY=C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" for %%I in (python.exe) do set "PY=%%~$PATH:I"
if not exist "%PY%" for %%I in (py.exe) do set "PY=%%~$PATH:I"
if not defined PY (
  echo Python 3.10+ not found. Install from https://www.python.org and tick "Add to PATH".
  pause & exit /b 1
)
"%PY%" -m rpgtui
if errorlevel 1 pause
