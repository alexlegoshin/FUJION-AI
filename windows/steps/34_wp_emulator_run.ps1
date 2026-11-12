# Шаг 34 (09.11): запуск эмулятора Windows Phone 8.1 Update 1 — профиль 1080p 6" 2 ГБ (ближе всего к HP Elite x3; 1440p эмулятор 8.1 не умеет).
# От админа: Алексей не в группе «Администраторы Hyper-V», права учётки не меняем — XDE запускаем повышенным.
# Изоляция (решение Алексея): эмулятору только ВНУТРЕННИЙ коммутатор. XDE под админом может сам создать внешний (мост на Wi-Fi) —
# 90 с следим и удаляем External-коммутатор, проверяем сеть и Happ. Diff-диск — на E:. -DryRun — только команда.
param([switch]$DryRun)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\30_w10m\34_wp_emulator_run.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
$xde = 'C:\Program Files (x86)\Microsoft XDE\8.1\XDE.exe'
$vhd = 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone\v8.1\Emulation\Images\flash.update1.vhd'
$dd = 'E:\Programs\WP Emulator\8.1\dd.1080x1920.2048.vhd'
$name = 'Emulator 8.1 1080P 6 inch 2GB.' + $env:USERNAME
$argList = "/name `"$name`" /vhd `"$vhd`" /video `"1080x1920`" /memsize 2048 /language 419 /creatediffdisk `"$dd`" /fastShutdown"
Log "=== шаг 34, DryRun=$DryRun"
foreach ($p in $xde, $vhd) { Log ("  {0,-5} {1}" -f (Test-Path -LiteralPath $p), $p) }
Log "  > XDE.exe $argList"
Log ("  коммутаторы до: " + ((Get-VMSwitch -EA SilentlyContinue | ForEach-Object { "$($_.Name) [$($_.SwitchType)]" }) -join ', '))
if ($DryRun) { exit 0 }
New-Item -ItemType Directory -Force (Split-Path $dd) | Out-Null
Start-Process -FilePath $xde -ArgumentList $argList
for ($i = 0; $i -lt 18; $i++) {
  [Threading.Thread]::Sleep(5000)
  foreach ($s in (Get-VMSwitch -SwitchType External -EA SilentlyContinue)) {
    Log "  ВНЕШНИЙ коммутатор появился: $($s.Name) — удаляю (изоляция от Happ/WSL)"
    Remove-VMSwitch -Name $s.Name -Force -EA Continue
  }
}
Log ("  коммутаторы после: " + ((Get-VMSwitch -EA SilentlyContinue | ForEach-Object { "$($_.Name) [$($_.SwitchType)]" }) -join ', '))
Log ("  ВМ: " + ((Get-VM -EA SilentlyContinue | ForEach-Object { "$($_.Name) [$($_.State)]" }) -join ', '))
Log ("  сеть наружу: " + $(try { (Invoke-WebRequest https://github.com -UseBasicParsing -TimeoutSec 15).StatusCode } catch { 'НЕТ — ' + $_.Exception.Message }) + "; happ-xray: " + (Get-NetAdapter happ-xray -EA SilentlyContinue).Status)
Log "=== готово (эмулятор работает в своём окне; закрыть — крестик XDE, ВМ выключится)"
