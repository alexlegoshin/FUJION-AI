# Проверка заставки ЦУП без ЦУП: старт, место в стопке окон, снимок окна (PrintWindow — виден и под другими окнами), стадии, закрытие.
# test_splash.ps1 [-Shot <png>] [-FromWsl]  (-FromWsl: стадию пишет WSL, как start.sh)
param([string]$Shot = "$PSScriptRoot\test_shot.png", [switch]$FromWsl)
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices; using System.Text;
public static class W {
  public delegate bool P(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, uint c);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  public static string Name(IntPtr h) { var s = new StringBuilder(256); GetWindowText(h, s, 256); var c = new StringBuilder(256); GetClassName(h, c, 256); return c + " «" + s + "»"; }
  // видимые окна сверху вниз до рабочего стола: сколько над заставкой и сколько между ней и Progman
  public static string Stack(IntPtr me) { int above = 0, between = 0; bool seen = false; string under = "";
    for (IntPtr h = GetWindow(me, 0 /*FIRST*/); h != IntPtr.Zero; h = GetWindow(h, 2 /*NEXT*/)) {
      if (h == me) { seen = true; continue; }
      if (Name(h).StartsWith("Progman")) break;
      RECT r; GetWindowRect(h, out r);
      if (!IsWindowVisible(h) || r.R - r.L < 2) continue;
      if (seen) { between++; under += Name(h) + "; "; } else above++; }
    return "видимых окон над заставкой: " + above + ", между ней и рабочим столом: " + between + (between > 0 ? " (" + under + ")" : ""); }
  public static IntPtr Visible(uint pid) { IntPtr f = IntPtr.Zero; EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) { f = h; return false; } return true; }, IntPtr.Zero); return f; }
}
'@
$dir = 'C:\Users\Public\fujion-cup'; New-Item -ItemType Directory -Force $dir | Out-Null
$stage = "$dir\stage.txt"
function Set-Stage([string]$s) { [IO.File]::WriteAllText($stage, $s, (New-Object Text.UTF8Encoding $false)) }
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process "$PSScriptRoot\FujionSplash.exe" -PassThru
$h = [IntPtr]::Zero
while ($h -eq [IntPtr]::Zero -and $sw.ElapsedMilliseconds -lt 5000) { $h = [W]::Visible([uint32]$p.Id); [Threading.Thread]::Sleep(10) }
"окно появилось через {0} мс" -f $sw.ElapsedMilliseconds
[Threading.Thread]::Sleep(300)
$r = New-Object W+RECT; [void][W]::GetWindowRect($h, [ref]$r); "место: x={0} y={1} {2}x{3}" -f $r.L, $r.T, ($r.R-$r.L), ($r.B-$r.T)
[W]::Stack($h)
if ($FromWsl) { & wsl.exe -d Ubuntu-24.04 -u phoenix -- bash -c "printf '%s' '[2/5] llama-swap — запускаю раздачу моделей (из WSL)' > /mnt/c/Users/Public/fujion-cup/stage.txt" }
else { Set-Stage '[3/5] Диспетчер — запускаю службу' }
[Threading.Thread]::Sleep(1300)
$bmp = New-Object Drawing.Bitmap ($r.R-$r.L), ($r.B-$r.T); $g = [Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
[void][W]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc); $bmp.Save($Shot); $g.Dispose(); $bmp.Dispose()
"снимок: $Shot"
Set-Stage '__close__'
$sw.Restart(); while (-not $p.HasExited -and $sw.ElapsedMilliseconds -lt 5000) { [Threading.Thread]::Sleep(50) }
"закрылась по __close__ за {0} мс: {1}" -f $sw.ElapsedMilliseconds, $p.HasExited
