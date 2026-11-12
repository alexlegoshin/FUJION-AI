# Шаг 30 (09.11): инструменты Windows 10 Mobile / Windows Phone — одной пачкой. Запуск: _outside\FUJION_w10m_tools.cmd (админ).
# Порядок: сначала то, что качает из сети (simplewall временно выключен), потом офлайн-образы.
#  1 .NET 3.5 (для WP SDK 7.1)          — DISM через Windows Update
#  2 Windows 10 SDK 19041 → E:\Programs\Windows Kits\10 (в нём WinAppDeployCmd = «WPAD 10»)
#  3 Build Tools 2019 + UWP → E:\Programs\BuildTools2019, общие компоненты E:\Programs\VSShared, без кэша
#  4 WP 8.1 SDK (msi из образа Update 1): Application Deployment 8.1 + IP over USB
#  5 WP SDK 8.0 (VS 2012 Express for WP) → E:\Programs\WP8SDK
#  6 WP SDK 7.1 (VS 2010 Express for WP) — окно установщика, жмёт Алексей
# Эмуляторы (Hyper-V) не ставятся. -DryRun — только проверка файлов и план.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$O = 'F:\Documents\Agents_Utilities\Claude Code\_outside'; $I = "$O\installers"; $W = "$I\WindowsPhone"; $L = "$O\logs\30_w10m"
New-Item -ItemType Directory -Force $L | Out-Null
$log = "$L\30_w10m_tools.log"
function Log($m) { $l = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $l; Add-Content -LiteralPath $log -Value $l -Encoding UTF8 }
function Run($title, $exe, $argList) {
  Log "  > $exe $argList"
  if ($DryRun) { return 0 }
  $p = Start-Process -FilePath $exe -ArgumentList $argList -Wait -PassThru
  Log ("  код {0} ({1})" -f $p.ExitCode, $title); return $p.ExitCode
}
function Mount-Iso($iso) {
  if ($DryRun) { return 'X:' }
  $img = Mount-DiskImage -ImagePath $iso -PassThru; [Threading.Thread]::Sleep(2000)
  return (($img | Get-Volume).DriveLetter + ':')
}
$res = [ordered]@{}
Log "=== шаг 30, DryRun=$DryRun"
foreach ($f in "$I\winsdksetup_19041.exe", "$I\vs_buildtools_2019.exe", "$W\wp81_msi\WindowsPhoneSdk-Desktop.msi", "$W\wpsdkv80_enu1.iso", "$W\WPSDKv71_en1.iso") {
  if (-not (Test-Path $f)) { Log "НЕТ ФАЙЛА: $f — стоп"; exit 1 }
}

Log "[1/6] .NET 3.5"
$r = Run '.NET 3.5' 'dism.exe' '/Online /Enable-Feature /FeatureName:NetFx3 /All /NoRestart /English'
$res['.NET 3.5'] = $r

Log "[2/6] Windows 10 SDK 19041 → E:\Programs\Windows Kits\10 (качает ~2 ГБ)"
$r = Run 'SDK 19041' "$I\winsdksetup_19041.exe" "/features + /installpath `"E:\Programs\Windows Kits\10`" /quiet /norestart /ceip off /log `"$L\sdk19041.log`""
$res['Windows 10 SDK'] = $r

Log "[3/6] Build Tools 2019 + UWP → E:\Programs\BuildTools2019 (окно прогресса VS, качает ~3 ГБ)"
$r = Run 'Build Tools 2019' "$I\vs_buildtools_2019.exe" ('--installPath "E:\Programs\BuildTools2019" --path shared="E:\Programs\VSShared" --path cache="E:\Programs\VSCache" --nocache ' +
  '--add Microsoft.VisualStudio.Workload.UniversalBuildTools --add Microsoft.VisualStudio.Component.Windows10SDK.19041 --includeRecommended --passive --norestart --wait')
$res['Build Tools 2019'] = $r   # 0 или 3010 (нужна перезагрузка) — ок

Log "[4/6] WP 8.1 SDK: Application Deployment 8.1 + IP over USB"
foreach ($m in 'WindowsPhoneSdk-Desktop.msi', 'WindowsPhoneSdk-Desktop-x64.msi', 'WindowsPhoneSdk-x86.msi', 'WindowsPhoneSdk-ARM.msi') {
  $r = Run $m 'msiexec.exe' "/i `"$W\wp81_msi\$m`" /qb /norestart /l*v `"$L\$m.log`""
  $res["WP 8.1 $m"] = $r
}

Log "[5/6] WP SDK 8.0 (VS 2012 Express for WP) → E:\Programs\WP8SDK"
$d = Mount-Iso "$W\wpsdkv80_enu1.iso"; Log "  образ: $d"
$r = Run 'WP SDK 8.0' "$d\WPexpress_full.exe" "/Passive /NoRestart /CustomInstallPath `"E:\Programs\WP8SDK`" /Log `"$L\wpsdk80.log`""
$res['WP SDK 8.0'] = $r
if (-not $DryRun) { Dismount-DiskImage -ImagePath "$W\wpsdkv80_enu1.iso" | Out-Null }

Log "[6/6] WP SDK 7.1 (VS 2010 Express for WP) — откроется окно установщика: «Install Now» / выбрать папку на E:"
$d = Mount-Iso "$W\WPSDKv71_en1.iso"; Log "  образ: $d"
$r = Run 'WP SDK 7.1' "$d\setup.exe" ''
$res['WP SDK 7.1'] = $r
if (-not $DryRun) { Dismount-DiskImage -ImagePath "$W\WPSDKv71_en1.iso" | Out-Null }

Log "=== итоги (0 = ок, 3010 = ок, нужна перезагрузка):"
$res.GetEnumerator() | ForEach-Object { Log ("  {0,-34} {1}" -f $_.Key, $_.Value) }
Log "--- проверка по факту:"
foreach ($p in 'E:\Programs\Windows Kits\10\bin', 'E:\Programs\BuildTools2019\MSBuild\Current\Bin\MSBuild.exe', 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone\v8.1\Tools', 'E:\Programs\WP8SDK') { Log ("  {0}: {1}" -f $p, (Test-Path $p)) }
$wad = Get-ChildItem 'E:\Programs\Windows Kits\10\bin' -Recurse -Filter WinAppDeployCmd.exe -EA SilentlyContinue | Select-Object -First 1
Log "  WinAppDeployCmd: $(if ($wad) { $wad.FullName } else { 'не найден' })"
$xd = Get-ChildItem 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone' -Recurse -Include XapDeploy.exe, XapDeployCmd.exe -EA SilentlyContinue | ForEach-Object FullName
Log "  XapDeploy: $(if ($xd) { $xd -join ' | ' } else { 'не найден' })"
Log "  служба IpOverUsbSvc: $((Get-Service IpOverUsbSvc -EA SilentlyContinue).Status)"
