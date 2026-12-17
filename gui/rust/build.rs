// 1) static libstdc++ (gui-spike build.rs: a dynamic -lstdc++ picks up Git's DLL and dies with 0xC0000139).
// 2) Common Controls v6 manifest + the app icon (assets/icons/app-icon.ico) via windres (gui-spike Friction 3).
// 3) src/skin.cpp -> libskin.a: the wx calls wxDragon does not wrap (AUI dock art, PropertyGrid colours, RTC Remove),
//    compiled against the same wxWidgets headers/setup.h as wxdragon-sys (env.ps1 WXWIDGETS_DIR / WXWIDGETS_BUILD_DIR).
use std::path::PathBuf;
use std::process::Command;

fn main() {
    let out = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    let gcc = PathBuf::from(std::env::var("CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER").unwrap_or_else(|_| "gcc".into()));
    let bin = gcc.parent().map(PathBuf::from).unwrap_or_default();
    let tool = |n: &str| { let p = bin.join(n); if p.exists() { p } else { PathBuf::from(n) } };

    let cxx = out.join("static-cxx");
    std::fs::create_dir_all(&cxx).unwrap();
    let a = Command::new(&gcc).arg("-print-file-name=libstdc++.a").output().expect("gcc");
    let a = PathBuf::from(String::from_utf8(a.stdout).unwrap().trim());
    std::fs::copy(&a, cxx.join("libstdc++.a")).expect("copy libstdc++.a");
    println!("cargo:rustc-link-search=native={}", cxx.display());
    println!("cargo:rustc-link-arg-bins=-static");

    let res = out.join("app_res.o");
    let ok = Command::new(tool("windres.exe"))
        .args(["--input", "ui/app.rc", "--output-format=coff", "--output"]).arg(&res)
        .args(["--include-dir", "ui"]).status().expect("windres");
    assert!(ok.success(), "windres failed");
    println!("cargo:rustc-link-arg-bins={}", res.display());

    let wx = std::env::var("WXWIDGETS_DIR").expect("WXWIDGETS_DIR (run env.ps1)");
    let wxb = std::env::var("WXWIDGETS_BUILD_DIR").expect("WXWIDGETS_BUILD_DIR (run env.ps1)");
    let obj = out.join("skin.o");
    let ok = Command::new(tool("g++.exe"))
        .args(["-c", "src/skin.cpp", "-o"]).arg(&obj)
        .args(["-O2", "-std=gnu++17", "-m64", "-w", "-DNDEBUG", "-DUNICODE", "-D_UNICODE", "-D__WXMSW__", "-DwxUSE_GUI=1", "-DwxUSE_UNICODE=1", "-D_FILE_OFFSET_BITS=64"])
        .arg(format!("-I{wxb}/lib/gcc_x64_lib/mswu")).arg(format!("-I{wx}/include"))
        .status().expect("g++");
    assert!(ok.success(), "g++ skin.cpp failed");
    let lib = out.join("libskin.a");
    let _ = std::fs::remove_file(&lib);
    assert!(Command::new(tool("ar.exe")).arg("rcs").arg(&lib).arg(&obj).status().expect("ar").success());
    println!("cargo:rustc-link-search=native={}", out.display());
    println!("cargo:rustc-link-lib=static=skin");
    for f in ["build.rs", "src/skin.cpp", "ui/app.rc", "ui/app.manifest", "../../assets/icons/app-icon.ico"] {
        println!("cargo:rerun-if-changed={f}");
    }
    println!("cargo:rerun-if-env-changed=WXWIDGETS_DIR");
    println!("cargo:rerun-if-env-changed=WXWIDGETS_BUILD_DIR");
}
