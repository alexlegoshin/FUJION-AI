# Шаг 1. Установка программ из проверенных установщиков (SHA256 сверены с манифестами winget 26.09.2026).
# Всё — «для всех пользователей», тихо. Лог: ..\logs\1_install_apps.log
$dir = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers'
$L = New-Object System.Collections.Generic.List[string]
$hash = @{
  'dopamine.exe'  = '560956E1A04597FEDDCB90908A341227D536177866B35A432F15EC30BECCA009'
  'pinta.exe'     = '74017975BBF12480994217D13E8A7BDE05FC26EC3BB3BD39EE7F0DE3C3C4CD46'
  'zettlr.exe'    = '4078C648AFD1141EC0230CB6CACFBB032BBD1D8AFDDCD822049EF9A2E6D1E8D6'
  'tad.exe'       = '0CE2B936CC71EA5E5F662EC6117AD1F15049DD843EF6217B2BF00BB28F499CB2'
  'dbbrowser.msi' = 'D023D54B3A5DB10C7E896089BB3DBE6E7F4BC4EAA9BBECB34CA414BE5970F688'
  'tableplus.exe' = '4710C8D93FF7FF2431B6D990941EDDBE3DD601E3210CF357CF4216C835616B7E'
  'f3d.exe'       = '9C1C569F6140225A3DF9DD6BB00A7B40D881FF9476BBC6B3C3720ED647C77213'
}
$plan = @(
  @{ f = 'dopamine.exe';  exe = $null;       args = '/S /allusers' },
  @{ f = 'pinta.exe';     exe = $null;       args = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS' },
  @{ f = 'zettlr.exe';    exe = $null;       args = '/S /allusers' },
  @{ f = 'tad.exe';       exe = $null;       args = '/S /allusers' },
  @{ f = 'dbbrowser.msi'; exe = 'msiexec';   args = '/qn /norestart ALLUSERS=1' },
  @{ f = 'tableplus.exe'; exe = $null;       args = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS' },
  @{ f = 'f3d.exe';       exe = $null;       args = '/S' }
)
foreach ($p in $plan) {
  $file = Join-Path $dir $p.f
  if (-not (Test-Path $file)) { $L.Add("НЕТ ФАЙЛА: $($p.f)"); continue }
  $h = (Get-FileHash $file -Algorithm SHA256).Hash
  if (-not $h.StartsWith($hash[$p.f])) { $L.Add("ХЭШ НЕ СОВПАЛ, пропуск: $($p.f)"); continue }
  $t = [Diagnostics.Stopwatch]::StartNew()
  if ($p.exe -eq 'msiexec') { $pr = Start-Process msiexec.exe -ArgumentList "/i `"$file`" $($p.args)" -Wait -PassThru }
  else { $pr = Start-Process $file -ArgumentList $p.args -Wait -PassThru }
  $L.Add(("{0,-15} код {1}  ({2:N0} с)" -f $p.f, $pr.ExitCode, $t.Elapsed.TotalSeconds))
}
# где встали
$k = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
Get-ItemProperty $k -ErrorAction SilentlyContinue | Where-Object DisplayName -match 'Dopamine|Pinta|Zettlr|Tad|DB Browser|TablePlus|F3D' | ForEach-Object { $L.Add("  стоит: $($_.DisplayName) $($_.DisplayVersion) | $($_.InstallLocation)") }
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\1_install_apps.log', $L, (New-Object Text.UTF8Encoding $true))
