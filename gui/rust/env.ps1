# Build env for gui/rust (GNU toolchain + WinLibs + libclang for bindgen). Reuses the gui-spike RELEASE wxWidgets
# build (same wxdragon-sys 0.9.25, same features), so a clean target dir does not rebuild wxWidgets (26-37 min).
# Build with --release only: the reused wx build is the Release (mswu) one.
$env:PATH = "D:\TUI_Based\winlibs\mingw64\bin;$env:USERPROFILE\.cargo\bin;" + $env:PATH
$env:LIBCLANG_PATH = "D:\TUI_Based\gui-spike\libclang"
$env:CARGO_TARGET_DIR = "D:\TUI_Based\gui\rust\target-gnu"
$env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER = "D:\TUI_Based\winlibs\mingw64\bin\gcc.exe"
$wx = "D:\TUI_Based\gui-spike\rust\target\release"
$env:WXWIDGETS_DIR = "$wx\wxWidgets"
$env:WXWIDGETS_BUILD_DIR = "$wx\wxwidgets_cmake_build"
$env:WXDRAGON_SYS_BUILD_DIR = "$wx\wxdragon_sys_cmake_build"
