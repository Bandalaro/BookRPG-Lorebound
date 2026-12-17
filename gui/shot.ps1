# Launch one GUI (Rust exe or Python), wait, capture the main window with PrintWindow, close it. Same method for both,
# so the two shots compare 1:1. Tests run with a throwaway USERPROFILE (-UserHome): ~/.rpgtui is never touched.
#   .\shot.ps1 -Exe <rust exe | python.exe> -ArgList "...args..." -Out gui\shots\x.png [-WaitMs 15000] [-UserHome dir] [-Win "Settings"]
# -Win: capture the process's visible top-level window with this exact title (a dialog) instead of the main window.
param([string]$Exe, [string]$ArgList = "", [string]$Out, [int]$WaitMs = 15000, [string]$UserHome = "", [string]$Cwd = "D:\TUI_Based\gui\python", [string]$Win = "", [string]$Err = "")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class W {
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder s, int n);
  public static IntPtr Find(uint pid, string title) {
    IntPtr hit = IntPtr.Zero;
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); var sb = new System.Text.StringBuilder(256); GetWindowText(h, sb, 256);
      if (p == pid && IsWindowVisible(h) && sb.ToString() == title) { hit = h; return false; } return true; }, IntPtr.Zero);
    return hit;
  }
  public struct RECT { public int L, T, R, B; }
}
"@
[W]::SetProcessDPIAware() | Out-Null
if ($UserHome) { New-Item -ItemType Directory -Force $UserHome | Out-Null; $env:USERPROFILE = $UserHome }
$sw = [Diagnostics.Stopwatch]::StartNew()
$p0 = if ($Err) { Start-Process $Exe -ArgumentList $ArgList -WorkingDirectory $Cwd -PassThru -RedirectStandardError $Err } else { Start-Process $Exe -ArgumentList $ArgList -WorkingDirectory $Cwd -PassThru }
# a venv python.exe is a launcher: the window belongs to its child, so look at the process and its children
function Find-Win { @($p0) + @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p0.Id)" | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }) |
  Where-Object { $_ -and $_.MainWindowHandle -ne 0 -and [W]::IsWindowVisible($_.MainWindowHandle) } | Select-Object -First 1 }
while (-not ($p = Find-Win)) {
  if ($p0.HasExited) { "exited early: $($p0.ExitCode)"; exit 1 }
  if ($sw.ElapsedMilliseconds -gt 60000) { "no window after 60 s"; Stop-Process $p0; exit 1 }
  Start-Sleep -Milliseconds 20
}
"window_visible_ms=$($sw.ElapsedMilliseconds)"
Start-Sleep -Milliseconds $WaitMs
$h = $p.MainWindowHandle
if ($Win) { $d = [W]::Find([uint32]$p.Id, $Win); if ($d -ne [IntPtr]::Zero) { $h = $d } else { "no window titled $Win" } }
$r = New-Object W+RECT; [W]::GetWindowRect($h, [ref]$r) | Out-Null
$bmp = New-Object Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
$g = [Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
[W]::PrintWindow($h, $dc, 2) | Out-Null
$g.ReleaseHdc($dc); $g.Dispose(); $bmp.Save($Out, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
$p.Refresh(); "ws_mb=$([math]::Round($p.WorkingSet64/1MB,1))"
Stop-Process $p; if (-not $p0.HasExited) { Stop-Process $p0 -ErrorAction SilentlyContinue }
