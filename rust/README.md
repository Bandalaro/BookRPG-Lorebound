# RPG-TUI (Rust)

The fast, tiny, **zero-install** version. A single `rpg-tui.exe` (~1.7 MB) that
depends only on Windows system DLLs — no Python, no runtime, no compiler on the
player's machine. Same job as the Python app: runs ONLY the `rpg-engine` skill,
nothing else. **BYOK (Anthropic) only** — for AWS Bedrock use the Python version
(pulling the AWS SDK into Rust would bloat this binary and defeat its purpose).

## For players (what you ship them)

Hand them the `dist/` folder — the **skill** is baked into the exe (obfuscated),
and the **pixel effects** ship as the sealed `assets.blob` next to it (`build.cmd` copies it from
`python/rpgtui/`; its source is the repo's `assets/fx/`):

```
dist/
  rpg-tui.exe     <- skill embedded + XOR-obfuscated, decrypted only in RAM
  assets.blob     <- sealed pixelfx sprite sheets (the same blob as the Python app)
```

No `skill/` folder ships. `strings rpg-tui.exe` won't reveal the rules. To add an
effect, put `<affinity>/<name>/{sheet.png,meta.json}` under the repo's `assets/fx/` and re-run
`python python/make_assetpack.py` (or point `RPGTUI_FX_DIR` at a loose fx folder) —
the GM is told about it automatically on next launch.

> **Honest limit:** this is obfuscation, not unbreakable encryption — the key
> lives in the binary, so a determined reverse-engineer can still extract it. The
> only true protection is server-side (keep the skill on your server). This stops
> casual users who install it, which is what it's for.

Providers (via `.env` next to the exe or the first-run prompt):

```
# Anthropic (default)
ANTHROPIC_API_KEY=sk-ant-...
RPGTUI_MODEL=claude-opus-5-5

# or any OpenAI-compatible provider (OpenAI, Gemini, Mistral, Qwen, Kimi, …)
RPGTUI_PROVIDER=openai
OPENAI_BASE_URL=https://api.mistral.ai/v1
OPENAI_API_KEY=...
RPGTUI_MODEL=mistral-large-latest
```

Keys: Enter = act | PgUp/PgDn = scroll | Ctrl+C = quit.

## Building it yourself

This machine has no MSVC, so builds use the **GNU toolchain + WinLibs mingw**
(already set up under `../winlibs/`). From `rust/`:

```bash
export PATH="/d/TUI_Based/winlibs/mingw64/bin:$PATH"   # provides as/dlltool/ld
python make_skillpack.py                               # re-pack skill -> src/skillpack.blob
cargo +stable-x86_64-pc-windows-gnu build --release
./target/release/rpg-tui.exe --selftest                # sandbox + skill-isolation tests
```

Re-run `make_skillpack.py` whenever the skill under `../rpgtui/skill/` changes.
Output: `target/release/rpg-tui.exe` — ship that single file, nothing else.

## Why it isn't "faster to play"

The UI is instant and the binary is tiny, but the GM replies at the same speed as
the Python version — that latency is the model API, not the language. Rust buys
startup + size + zero-install, not faster storytelling.

> Note: this port uses non-streaming requests (the whole scene arrives at once).
> The Python version streams token-by-token. Add SSE streaming here later if the
> wait bothers you — it's a UX nicety, not correctness.
