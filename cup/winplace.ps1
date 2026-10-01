# FUJION CUP: place windows after "Run in terminal" (01.10 evening, Alexey).
# Same monitor: CUP (Chrome app window, title ends with "FUJION") -> left half, agent console -> right half.
# Different monitors: both maximized. Agent window is found via its process: wsl.exe with "--rid <id>" ->
# conhost.exe child of it -> its ConsoleWindowClass window (titles change, processes do not).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File winplace.ps1 -Rid r1234abcd [-Mode tile|max]
param([string]$Rid = "", [string]$Mode = "tile", [int]$WaitSec = 20, [string]$Icon = "")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public static class W {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hh, bool r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int a, out RECT r, int s);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr LoadImage(IntPtr hi, string name, uint type, int cx, int cy, uint fl);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  public static List<IntPtr> Top() { var a = new List<IntPtr>(); EnumWindows((h, l) => { if (IsWindowVisible(h)) a.Add(h); return true; }, IntPtr.Zero); return a; }
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static string Txt(IntPtr h) { var s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
  public static uint Pid(IntPtr h) { uint p; GetWindowThreadProcessId(h, out p); return p; }
}
"@
[void][W]::SetProcessDPIAware()

function Find-Cup {
  $chrome = @(Get-Process chrome -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
  foreach ($h in [W]::Top()) { if (([W]::Txt($h)) -match 'FUJION$' -and $chrome -contains [int][W]::Pid($h)) { return $h } }
  return [IntPtr]::Zero
}
function Find-Agent([string]$rid) {
  $wsl = @(Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like "*--rid $rid*" } | ForEach-Object { [int]$_.ProcessId })
  if (-not $wsl) { return [IntPtr]::Zero }
  $hosts = @(Get-CimInstance Win32_Process -Filter "Name='conhost.exe'" | Where-Object { $wsl -contains [int]$_.ParentProcessId } | ForEach-Object { [int]$_.ProcessId })
  $owners = $wsl + $hosts
  foreach ($h in [W]::Top()) { if ([W]::Cls($h) -eq 'ConsoleWindowClass' -and $owners -contains [int][W]::Pid($h)) { return $h } }
  return [IntPtr]::Zero
}
# invisible resize borders on Win10: place by the visible frame (DWM extended frame bounds), not by the window rect
function Place([IntPtr]$h, [int]$x, [int]$y, [int]$w, [int]$hh) {
  [void][W]::ShowWindow($h, 9)                       # SW_RESTORE (maximized windows ignore MoveWindow)
  $r = New-Object W+RECT; $f = New-Object W+RECT
  [void][W]::GetWindowRect($h, [ref]$r)
  $dl = 0; $dt = 0; $dr = 0; $db = 0
  if ([W]::DwmGetWindowAttribute($h, 9, [ref]$f, 16) -eq 0) { $dl = $f.L - $r.L; $dt = $f.T - $r.T; $dr = $r.R - $f.R; $db = $r.B - $f.B }
  [void][W]::MoveWindow($h, $x - $dl, $y - $dt, $w + $dl + $dr, $hh + $dt + $db, $true)
}

$cup = Find-Cup
$agent = [IntPtr]::Zero
if ($Rid) {
  for ($i = 0; $i -lt ($WaitSec * 4) -and $agent -eq [IntPtr]::Zero; $i++) { $agent = Find-Agent $Rid; if ($agent -eq [IntPtr]::Zero) { [Threading.Thread]::Sleep(250) } }
}
# agent window icon (instead of the WSL penguin): WM_SETICON small + big from the .ico file
if ($Icon -and $agent -ne [IntPtr]::Zero -and (Test-Path $Icon)) {
  $big = [W]::LoadImage([IntPtr]::Zero, $Icon, 1, 32, 32, 0x10); $small = [W]::LoadImage([IntPtr]::Zero, $Icon, 1, 16, 16, 0x10)
  [void][W]::SendMessage($agent, 0x80, [IntPtr]1, $big); [void][W]::SendMessage($agent, 0x80, [IntPtr]0, $small)
}
if ($Mode -eq 'max' -or $agent -eq [IntPtr]::Zero) {      # only CUP (start) or agent not found: maximize what we have
  if ($cup -ne [IntPtr]::Zero) { [void][W]::ShowWindow($cup, 3) }
  if ($agent -ne [IntPtr]::Zero) { [void][W]::ShowWindow($agent, 3) }
  "max cup=$cup agent=$agent"; exit 0
}
$sa = [System.Windows.Forms.Screen]::FromHandle($agent)
$sc = if ($cup -ne [IntPtr]::Zero) { [System.Windows.Forms.Screen]::FromHandle($cup) } else { $null }
if ($sc -ne $null -and $sc.DeviceName -eq $sa.DeviceName) {
  $wa = $sa.WorkingArea; $half = [int]($wa.Width / 2)
  Place $cup $wa.Left $wa.Top $half $wa.Height
  Place $agent ($wa.Left + $half) $wa.Top ($wa.Width - $half) $wa.Height
  [void][W]::SetForegroundWindow($agent)
  "tile $($sa.DeviceName) $($wa.Width)x$($wa.Height)"
} else {
  if ($cup -ne [IntPtr]::Zero) { [void][W]::ShowWindow($cup, 3) }
  [void][W]::ShowWindow($agent, 3); [void][W]::SetForegroundWindow($agent)
  "max: different monitors"
}
