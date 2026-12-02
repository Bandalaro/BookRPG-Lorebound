//! Embeds the Windows .exe icon (../assets/icons/app-icon.ico) into the binary, and stops early with a clear message when the
//! sealed prompts blob (src/prompts.blob, include_bytes! in prompts.rs) has not been packed yet.
fn main() {
    if !std::path::Path::new("src/prompts.blob").is_file() {
        panic!("rust/src/prompts.blob is missing: run `python python/make_promptpack.py` from the repo root");
    }
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        let mut res = winresource::WindowsResource::new();
        res.set_icon("../assets/icons/app-icon.ico");
        if let Err(e) = res.compile() {
            println!("cargo:warning=icon embed skipped: {e}");
        }
    }
}
