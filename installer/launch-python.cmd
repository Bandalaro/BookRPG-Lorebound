@echo off
REM Installed as {app}\python\launch.cmd. The game is a compiled module built for
REM Python 3.12 (64-bit): use the py launcher's 3.12, else python on PATH if it is 3.12.
cd /d "%~dp0"
py -3.12 -c "import sys;sys.exit(sys.maxsize<2**33)" >nul 2>&1 && (
  py -3.12 -m rpgtui
  if errorlevel 1 pause
  exit /b
)
python -c "import sys;sys.exit(sys.version_info[:2]!=(3,12) or sys.maxsize<2**33)" >nul 2>&1 && (
  python -m rpgtui
  if errorlevel 1 pause
  exit /b
)
echo This game needs Python 3.12 (64-bit).
echo Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
pause
exit /b 1
