@echo off
REM Build the Rust exe using the bundled winlibs toolchain (GCC + windres).
REM Fixes the missing MSVC linker AND lets the .exe icon (..\assets\icons\app-icon.ico) embed.
setlocal
set "PATH=%~dp0..\winlibs\mingw64\bin;%PATH%"
pushd "%~dp0"
REM one target dir for every build (never delete it)
set "CARGO_TARGET_DIR=%~dp0rust\target-gnu"
rustup run stable-x86_64-pc-windows-gnu cargo build --release %*
if errorlevel 1 ( popd & endlocal & exit /b 1 )
if not exist dist mkdir dist
copy /y "%CARGO_TARGET_DIR%\release\rpg-tui.exe" "dist\rpg-tui.exe" >nul
REM fx effects: the exe reads the sealed assets.blob from next to itself (dist\ dev runs too).
if exist "..\python\rpgtui\assets.blob" copy /y "..\python\rpgtui\assets.blob" "dist\assets.blob" >nul
echo.
echo Built dist\rpg-tui.exe  (icon embedded via winlibs windres)
popd
endlocal
