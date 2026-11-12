# 08.10: русификатор My Summer Car — импорт sharedassets1 через UnityEX вручную, с наблюдением (висит или медленно?).
# Делает копию sharedassets0/1 в _backup_rus_<время>, запускает ту же команду, что Resource_Importer.exe, каждые 10 с пишет:
# CPU процесса, память, размер файлов, окна процесса (скрытый диалог ошибки = «зависание»). Журнал — рядом с этим скриптом (.log).
param([int]$Minutes = 30, [int]$N = 1)
$g = 'G:\SteamLibrary\steamapps\common\My Summer Car'
$data = "$g\mysummercar_Data"
$log = "$PSScriptRoot\msc_import_probe.log"
function Write-Log([string]$m) { $l = '{0:HH:mm:ss} {1}' -f (Get-Date), $m; Add-Content -Path $log -Value $l -Encoding UTF8; $l }
Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class Wn {
  public delegate bool P(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  public static string Of(uint pid) { var r = new List<string>(); EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p);
    if (p == pid && IsWindowVisible(h)) { var s = new StringBuilder(300); GetWindowText(h, s, 300); r.Add("«" + s + "»"); } return true; }, IntPtr.Zero); return string.Join(" ", r); }
}
'@
$bk = "$g\_backup_rus_{0:yyyy-MM-dd_HHmm}" -f (Get-Date)
New-Item -ItemType Directory -Force $bk | Out-Null
foreach ($f in "sharedassets$N.assets", "sharedassets$N.resource") { if (Test-Path "$data\$f") { Copy-Item "$data\$f" $bk } }
Write-Log "копия sharedassets$N -> $bk"
$args2 = "import `"$data\sharedassets$N.assets`" -t dds,tex,wav,snd -comp_lz4 -skip_error"
Write-Log "запуск: Utils\UnityEX.exe $args2"
$p = Start-Process -FilePath "$g\Utils\UnityEX.exe" -ArgumentList $args2 -WorkingDirectory $g -PassThru
$t0 = Get-Date
while (-not $p.HasExited -and ((Get-Date) - $t0).TotalMinutes -lt $Minutes) {
  [Threading.Thread]::Sleep(10000)
  $p.Refresh()
  $sz = (Get-ChildItem $data -File | ? { $_.Name -like "sharedassets$N.*" -or $_.LastWriteTime -gt $t0 } | % { '{0} {1:N1}МБ' -f $_.Name, ($_.Length/1MB) }) -join ', '
  Write-Log ("CPU {0:N0} с, память {1:N0} МБ | окна: {2} | файлы: {3}" -f $p.TotalProcessorTime.TotalSeconds, ($p.WorkingSet64/1MB), [Wn]::Of([uint32]$p.Id), $sz)
}
if ($p.HasExited) { Write-Log ("UnityEX завершился, код {0}, за {1:N0} с" -f $p.ExitCode, ((Get-Date) - $t0).TotalSeconds) }
else { Write-Log "UnityEX всё ещё работает через $Minutes мин — оставил" }
