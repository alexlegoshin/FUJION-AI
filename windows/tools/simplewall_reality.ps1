# Сверка профиля simplewall с реальностью (только чтение): версия Claude, статус интернета, соединения, нужные сети программы.
$rows = Import-Clixml "$env:TEMP\sw_audit.clixml"
$allowed = @{}; foreach ($r in $rows) { if ($r.Разрешён) { $allowed[$r.Путь.ToLower()] = 1 } }
"=== Claude (пакет) сейчас"
Get-AppxPackage -Name 'Claude*' -ErrorAction SilentlyContinue | % { "{0}  {1}  {2}" -f $_.Name, $_.Version, $_.InstallLocation; "  в списке разрешённых: " + [bool]$allowed[("$($_.InstallLocation)\app\claude.exe").ToLower()] }
"`n=== Windows считает, что интернет есть?"
Get-NetConnectionProfile | Select Name, NetworkCategory, IPv4Connectivity, IPv6Connectivity | Format-Table -AutoSize | Out-String
"`n=== Установленные программы с сетью: есть ли в разрешённых"
$cands = [ordered]@{
  'git (clone/push по https)'     = 'C:\Program Files\Git\mingw64\libexec\git-core\git-remote-https.exe'
  'git.exe'                       = 'C:\Program Files\Git\cmd\git.exe'
  'ssh.exe (Git)'                 = 'C:\Program Files\Git\usr\bin\ssh.exe'
  'ssh.exe (Windows)'             = 'C:\Windows\System32\OpenSSH\ssh.exe'
  'MiKTeX mpm'                    = 'E:\Programs\MiKTeX\miktex\bin\x64\mpm.exe'
  'MiKTeX miktex.exe'             = 'E:\Programs\MiKTeX\miktex\bin\x64\miktex.exe'
  'conda.exe'                     = 'C:\anaconda3\Scripts\conda.exe'
  'python.exe (anaconda)'         = 'C:\anaconda3\python.exe'
  'pip.exe (anaconda)'            = 'C:\anaconda3\Scripts\pip.exe'
  'yt-dlp (scoop)'                = "$env:USERPROFILE\scoop\apps\yt-dlp\current\yt-dlp.exe"
  'OBS Studio'                    = 'E:\Programs\obs-studio\bin\64bit\obs64.exe'
  'AnyDesk'                       = 'E:\Programs\AnyDesk\AnyDesk.exe'
  'mpv'                           = "$env:USERPROFILE\scoop\apps\mpv\current\mpv.exe"
  'Zettlr'                        = 'C:\Program Files\Zettlr\Zettlr.exe'
  'wallpaper64 (движок WE)'       = 'G:\SteamLibrary\steamapps\common\wallpaper_engine\wallpaper64.exe'
  'Telegram'                      = 'E:\Programs\Telegram Desktop\Telegram.exe'
  'scoop (shim) aria2c'           = "$env:USERPROFILE\scoop\apps\aria2\1.37.0-1\aria2c.exe"
  'Ableton Live'                  = 'E:\Programs\Ableton\Live 11 Suite\Program\Ableton Live 11 Suite.exe'
}
foreach ($k in $cands.Keys) { $p = $cands[$k]; $ex = Test-Path -LiteralPath $p; "{0,-30} {1,-9} {2}" -f $k, $(if (-not $ex) { 'нет файла' } elseif ($allowed[$p.ToLower()]) { 'РАЗРЕШЁН' } else { 'блок' }), $p }
"`n=== Установленные версии (чтобы увидеть, не ушёл ли путь)"
foreach ($pat in 'C:\Program Files (x86)\Google\GoogleUpdater\*\updater.exe', 'C:\Program Files\WindowsApps\Claude_*\app\claude.exe') { Get-ChildItem $pat -ErrorAction SilentlyContinue | % { "{0}  в списке: {1}" -f $_.FullName, [bool]$allowed[$_.FullName.ToLower()] } }
"`n=== Живые соединения (ESTABLISHED), процессы вне списка разрешённых"
$conn = Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | ? { $_.RemoteAddress -notmatch '^(127\.|::1|0\.0\.0\.0|fe80)' }
$byPid = $conn | Group-Object OwningProcess
foreach ($g in $byPid) { $pr = Get-Process -Id $g.Name -ErrorAction SilentlyContinue; $path = try { $pr.Path } catch { $null }
  $inList = if ($path) { [bool]$allowed[$path.ToLower()] } else { $null }
  "{0,-22} pid {1,-6} соединений {2,-3} в списке: {3}  {4}" -f $pr.Name, $g.Name, $g.Count, $inList, $path }
"`n=== Сеть из PowerShell и aria2c (разрешены ли на деле)"
try { $r = Invoke-WebRequest 'https://api.github.com/zen' -UseBasicParsing -TimeoutSec 15; "PowerShell IWR: ДА (HTTP $($r.StatusCode))" } catch { "PowerShell IWR: НЕТ ($($_.Exception.Message.Substring(0,[Math]::Min(70,$_.Exception.Message.Length))))" }
