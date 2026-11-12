# Auto Dark Mode post-switch script (scripts.yaml -> run_hidden.vbs -> this).
#  1) ADM forces ColorPrevalence off in light mode: turn it back on (taskbar + title bars).
#  2) System part (taskbar/Start/tray) always dark: light icons on the bordeaux accent.
#  3) Broadcast ImmersiveColorSet.
#  4) Restart explorer.exe ONLY IF needed (SystemUsesLightTheme was flipped 1 -> 0: the tray Wi-Fi icon keeps its
#     old cached colour) AND no File Explorer window is open AND at least one app window is maximized on some
#     screen (so the taskbar blink happens over an app, not over the user's work).
#     If the conditions are not met, a detached background waiter (-Wait) polls until they are (2 checks in a
#     row), then restarts explorer. One waiter at a time (mutex); gives up if explorer was restarted meanwhile
#     or after 12 h. ADM kills scripts after 15 s, hence the detached process (WMI Win32_Process.Create).
# Params: -DryRun = only report the decision, -Force = treat as "needed" (test), -Wait = waiter mode (internal).
# Log: F:\Documents\Agents_Utilities\Claude Code\_outside\logs\adm_keep_accent.log
param([switch]$DryRun, [switch]$Force, [switch]$Wait)
$self = $MyInvocation.MyCommand.Path
$log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\adm_keep_accent.log'
function Log($m) { try { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}{2}" -f (Get-Date), $(if ($Wait) { '[waiter] ' } else { '' }), $m) } catch {} }

Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices; using System.Collections.Generic;
public static class AdmProbe {
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
  [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int a, out int v, int sz);
  [DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern IntPtr SendMessageTimeout(IntPtr h, uint m, UIntPtr w, string l, uint f, uint t, out UIntPtr r);
  // kind: "explorer" = visible File Explorer windows, "maximized" = visible, non-cloaked, non-minimized maximized app windows
  public static List<string> Scan(string kind) {
    var res = new List<string>();
    EnumWindows((h, l) => {
      if (!IsWindowVisible(h)) return true;
      var c = new StringBuilder(256); GetClassName(h, c, 256);
      string cls = c.ToString();
      if (kind == "explorer") { if (cls == "CabinetWClass" || cls == "ExploreWClass") res.Add(cls); return true; }
      if (cls == "Progman" || cls == "WorkerW" || cls == "Shell_TrayWnd" || cls == "Shell_SecondaryTrayWnd" || cls == "CabinetWClass") return true;
      if (IsIconic(h) || !IsZoomed(h)) return true;
      int cloaked; DwmGetWindowAttribute(h, 14, out cloaked, 4); if (cloaked != 0) return true;
      var t = new StringBuilder(256); GetWindowText(h, t, 256); if (t.Length == 0) return true;
      res.Add(cls + " | " + t.ToString());
      return true;
    }, IntPtr.Zero);
    return res;
  }
}
'@

# $null = conditions met; otherwise the reason
function Get-Block {
  $e = [AdmProbe]::Scan('explorer'); $m = [AdmProbe]::Scan('maximized')
  if ($e.Count -gt 0) { return "File Explorer windows open: $($e.Count)" }
  if ($m.Count -eq 0) { return 'no maximized app window on any screen' }
  $script:maxList = $m -join '; '
  return $null
}
function Restart-Explorer {
  Log ("restarting explorer.exe (maximized: {0})" -f $script:maxList)
  Stop-Process -Name explorer -Force -ErrorAction SilentlyContinue
  [Threading.Thread]::Sleep(3000)
  if (-not (Get-Process explorer -ErrorAction SilentlyContinue)) { Start-Process explorer.exe }
  Log 'explorer restarted'
}

if ($Wait) {
  $mx = New-Object Threading.Mutex($false, 'Local\FUJION_ADM_explorer_waiter')
  if (-not $mx.WaitOne(0)) { Log 'another waiter is already running, exiting'; return }
  $t0 = Get-Date; $ok = 0
  Log 'started, waiting for conditions'
  while (((Get-Date) - $t0).TotalHours -lt 12) {
    $ex = Get-Process explorer -ErrorAction SilentlyContinue | Sort-Object StartTime -Descending | Select-Object -First 1
    if ($ex -and $ex.StartTime -gt $t0) { Log 'explorer was restarted meanwhile, nothing to do'; return }
    if ($null -eq (Get-Block)) { $ok++ } else { $ok = 0 }
    if ($ok -ge 2) {
      if ($DryRun) { Log ("DRYRUN: would restart explorer (maximized: {0})" -f $script:maxList); return }
      Restart-Explorer; return
    }
    [Threading.Thread]::Sleep(4000)
  }
  Log 'gave up after 12 h'
  return
}

[Threading.Thread]::Sleep(1500)
$pers = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
$wasLight = (Get-ItemProperty $pers).SystemUsesLightTheme
Set-ItemProperty $pers -Name ColorPrevalence -Value 1 -Type DWord
Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\DWM' -Name ColorPrevalence -Value 1 -Type DWord
Set-ItemProperty $pers -Name SystemUsesLightTheme -Value 0 -Type DWord
$r = [UIntPtr]::Zero; [void][AdmProbe]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'ImmersiveColorSet', 2, 3000, [ref]$r)

if (($wasLight -eq 0) -and -not $Force) { Log 'ok (system theme was already dark, explorer restart not needed)'; return }
$why = Get-Block
if ($null -eq $why) {
  if ($DryRun) { Log ("DRYRUN: would restart explorer now (maximized: {0})" -f $script:maxList); return }
  Restart-Explorer; return
}
if ($DryRun) { Log "DRYRUN: restart needed, blocked ($why): would start a waiter"; return }
Log "restart needed, blocked ($why): starting a detached waiter"
$cl = 'wscript.exe //B //Nologo "C:\ProgramData\FUJION\run_hidden.vbs" "' + $self + '" -Wait'
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cl }
if ($res.ReturnValue -ne 0) { Log "waiter start failed, code $($res.ReturnValue)" }
