#!/bin/sh
# Build recipe for this machine: GNU toolchain + winlibs MinGW, absolute target dir, -j 2 (shared laptop).
export PATH="/d/TUI_Based/winlibs/mingw64/bin:$PATH"
cd "$(dirname "$0")" && cargo +stable-x86_64-pc-windows-gnu "${@:-build}" --release -j 2 --target-dir 'D:\TUI_Based\spritegen\rust\target-gnu'
