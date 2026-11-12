# Шаг 31 (09.11, Алексей: «и SDK 7.0, и эмуляторы»). Запуск: _outside\FUJION_wp_emulators.cmd (админ).
#  Часть 1 (-Part 1): Hyper-V (DISM, нужна перезагрузка) → WPDT 7.0 → WP SDK 7.1 (7.1 ставится ПОВЕРХ 7.0 — порядок важен)
#  Часть 2 (-Part 2, после перезагрузки): эмуляторы WP 8.1 Update 1 (бандл из образа), проверка Hyper-V и XDE
param([ValidateSet('1', '2')][string]$Part = '1', [switch]$DryRun)
$ErrorActionPreference = 'Continue'
$O = 'F:\Documents\Agents_Utilities\Claude Code\_outside'; $W = "$O\installers\WindowsPhone"; $L = "$O\logs\30_w10m"
New-Item -ItemType Directory -Force $L | Out-Null
$log = "$L\31_wp_emulators.log"
function Log($m) { $l = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $l; Add-Content -LiteralPath $log -Value $l -Encoding UTF8 }
function Run($title, $exe, $argList) {
  Log "  > $exe $argList"; if ($DryRun) { return 0 }
  $p = if ($argList) { Start-Process -FilePath $exe -ArgumentList $argList -Wait -PassThru } else { Start-Process -FilePath $exe -Wait -PassThru }
  Log ("  код {0} ({1})" -f $p.ExitCode, $title); return $p.ExitCode
}
function Mount-Iso($iso) { if ($DryRun) { return 'X:' }; $img = Mount-DiskImage -ImagePath $iso -PassThru; [Threading.Thread]::Sleep(2000); return (($img | Get-Volume).DriveLetter + ':') }
# Установщики VS 2010 (setup.exe) сразу передают работу дочернему процессу и выходят — ждать, пока с образа не работает никто
# (09.11 шаг 30: образ 7.1 отключился из-под установщика). Плюс процессы-установщики VS 2010 из Temp.
function Wait-Drive($d) {
  if ($DryRun) { return }
  do {
    [Threading.Thread]::Sleep(5000)
    $busy = @(Get-CimInstance Win32_Process | Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($d, 'OrdinalIgnoreCase')) -or $_.Name -match '^(Ixpvm|vs_setup|SetupUtility|vs_.*sdk.*)\.exe$' })
  } while ($busy.Count)
  Log "  установщик с $d закрылся"
}
function Dismount-Iso($iso) { if (-not $DryRun) { Dismount-DiskImage -ImagePath $iso | Out-Null } }
Log "=== шаг 31, часть $Part, DryRun=$DryRun"

if ($Part -eq '1') {
  Log "[0/3] Build Tools 2019 — доустановка (в шаге 30 прервана на 134/223; та же команда продолжает). Нужна сеть. НЕ нажимать «Приостановить» — это отмена."
  $null = Run 'Build Tools 2019' "$O\installers\vs_buildtools_2019.exe" ('--installPath "E:\Programs\BuildTools2019" --path shared="E:\Programs\VSShared" --path cache="E:\Programs\VSCache" --nocache ' +
    '--add Microsoft.VisualStudio.Workload.UniversalBuildTools --add Microsoft.VisualStudio.Component.Windows10SDK.19041 --includeRecommended --passive --norestart --wait')
  Log "[1/3] Hyper-V (вступит в силу после перезагрузки)"
  $st = (& dism.exe /English /Online /Get-FeatureInfo /FeatureName:Microsoft-Hyper-V-All) -match '^State' -join ''
  Log "  сейчас: $st"
  if ($st -notmatch 'Enabled') { $null = Run 'Hyper-V' 'dism.exe' '/Online /Enable-Feature /FeatureName:Microsoft-Hyper-V-All /All /NoRestart /English' }
  # «Песочница Windows» — НЕ ставим (Алексей 09.11: «для подозрительного не нужна»; под песочницей он имел в виду изоляцию от Happ/WSL → только внутренний коммутатор, см. часть 2)
  Log "[2/3] WPDT 7.0 (Windows Phone Developer Tools RTM) — окно установщика"
  $d = Mount-Iso "$W\WPDT_RTM_en1.iso"; Log "  образ: $d"
  $null = Run 'WPDT 7.0' "$d\setup.exe" ''; Wait-Drive $d
  Dismount-Iso "$W\WPDT_RTM_en1.iso"
  Log "[3/3] WP SDK 7.1 поверх 7.0 — окно установщика"
  $d = Mount-Iso "$W\WPSDKv71_en1.iso"; Log "  образ: $d"
  $null = Run 'WP SDK 7.1' "$d\setup.exe" ''; Wait-Drive $d
  Dismount-Iso "$W\WPSDKv71_en1.iso"
  Log "=== часть 1 готова. ПЕРЕЗАГРУЗИ ПК, потом FUJION_wp_emulators.cmd 2"
}
else {
  Log "[1/2] Hyper-V: " + ((& dism.exe /English /Online /Get-FeatureInfo /FeatureName:Microsoft-Hyper-V-All) -match '^State' -join '')
  Log "  vmms: $((Get-Service vmms -EA SilentlyContinue).Status)"
  Log "[2/2] эмуляторы WP 8.1 Update 1 (бандл из образа)"
  $d = Mount-Iso "$W\windowsphone81sdkupdate1.iso"; Log "  образ: $d"
  $null = Run 'эмуляторы 8.1' "$d\MobileTools_EmulatorWP81GDR1.exe" "/passive /norestart /log `"$L\wp81_emulators.log`""; Wait-Drive $d
  Dismount-Iso "$W\windowsphone81sdkupdate1.iso"
  $xde = Get-ChildItem 'C:\Program Files (x86)\Microsoft XDE' -Recurse -Filter xde.exe -EA SilentlyContinue | ForEach-Object FullName
  Log "  XDE: $(if ($xde) { $xde -join ' | ' } else { 'не найден' })"
  $img = Get-ChildItem 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone' -Recurse -Filter *.vhd -EA SilentlyContinue
  Log ("  образы эмуляторов: {0} шт., {1:N1} ГБ" -f $img.Count, (($img | Measure-Object Length -Sum).Sum / 1GB))
  Log "  сетевые адаптеры vEthernet: " + ((Get-NetAdapter -EA SilentlyContinue | Where-Object Name -like 'vEthernet*' | ForEach-Object Name) -join ', ')
  # Изоляция (Алексей 09.11: «чтобы не было конфликтов с Happ и WSL»): эмуляторам — только ВНУТРЕННИЙ коммутатор.
  # Внешний (External, мост на Wi-Fi) пересобирает сетевой адаптер — вот он может сломать TUN Happ и NAT WSL.
  foreach ($s in (Get-VMSwitch -EA SilentlyContinue)) { Log ("  коммутатор: {0} [{1}]{2}" -f $s.Name, $s.SwitchType, $(if ($s.SwitchType -eq 'External') { '  ← ВНЕШНИЙ: не нужен, убрать' } else { '' })) }
  Log "  Wi-Fi: " + ((Get-NetAdapter -Physical -EA SilentlyContinue | ForEach-Object { "$($_.Name) $($_.Status)" }) -join ', ')
  Log ("  сеть наружу: " + $(try { (Invoke-WebRequest https://github.com -UseBasicParsing -TimeoutSec 15).StatusCode } catch { 'НЕТ — ' + $_.Exception.Message }))
  Log "=== часть 2 готова"
}
