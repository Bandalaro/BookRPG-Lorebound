# Timed release build of the GUI (see env.ps1). -j 2: the laptop is shared.
param([string]$Tag = "build")
. D:\TUI_Based\gui\rust\env.ps1
Set-Location D:\TUI_Based\gui\rust
$sw = [Diagnostics.Stopwatch]::StartNew()
& cargo +stable-x86_64-pc-windows-gnu build --release -j 2 --target-dir D:\TUI_Based\gui\rust\target-gnu 2>&1 | ForEach-Object { "$_" } | Out-File -Encoding utf8 "$Tag.log"
$code = $LASTEXITCODE
# the sealed fx pack beside the exe (rust ui/fx.rs looks there; the repo copy is not on its dev paths from gui/)
Copy-Item D:\TUI_Based\python\rpgtui\assets.blob D:\TUI_Based\gui\rust\target-gnu\release\assets.blob -Force -ErrorAction SilentlyContinue
"exit=$code secs=$([math]::Round($sw.Elapsed.TotalSeconds,1))" | Out-File -Encoding utf8 "$Tag.time"
Get-Content "$Tag.time"

exit $code
