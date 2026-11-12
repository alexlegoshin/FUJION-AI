# Шаг 15 (от админа). A2: диск моделей D:\WSL\models.vhdx (растущий, до 190 ГБ, ext4) + задача \FUJION\Mount models.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$v = 'D:\WSL\models.vhdx'; $maxMB = 194560; $bytes = [int64]$maxMB * 1MB; $F = 'C:\ProgramData\FUJION'
$logf = "F:\Documents\Agents_Utilities\Claude Code\_outside\logs\15_models_disk$(if ($DryRun) {'_dryrun'}).log"
function Save-Log { [IO.File]::WriteAllLines($logf, $L, (New-Object Text.UTF8Encoding $true)) }

# 1. vhdx
if (Test-Path -LiteralPath $v) { Add-Log "vhdx уже есть: $v — создание и форматирование пропускаю" ; $fresh = $false }
else {
  $fresh = $true
  Add-Log "создать $v (expandable, максимум $maxMB МБ)"
  if (-not $DryRun) {
    New-Item -ItemType Directory -Force 'D:\WSL' | Out-Null
    $dp = "$env:TEMP\fujion_vdisk.txt"; Set-Content $dp "create vdisk file=`"$v`" maximum=$maxMB type=expandable" -Encoding ASCII
    $r = & diskpart.exe /s $dp 2>&1; Add-Log ("diskpart: " + (($r | Select-String 'успешно|successfully') -join ' '))
    if (-not (Test-Path -LiteralPath $v)) { Add-Log 'ОШИБКА: vhdx не создан'; Save-Log; exit 1 }
  }
}

# 2. форматирование (только новый диск): --bare, найти ровно одно пустое устройство нужного размера
if ($fresh) {
  if ($DryRun) { Add-Log "(dry-run) wsl --mount --bare, mkfs.ext4 -L fujion-models на устройстве размером $bytes байт без ФС" }
  else {
    & wsl.exe --mount --vhd $v --bare 2>&1 | Out-Null
    [Threading.Thread]::Sleep(2000)
    $cand = @(& wsl.exe -d Ubuntu-24.04 -u root -- lsblk -dbno NAME,SIZE,FSTYPE | ForEach-Object { $p = ($_ -split '\s+') | Where-Object { $_ }; if ($p.Count -eq 2 -and [int64]$p[1] -eq $bytes) { $p[0] } })
    Add-Log ("пустые устройства на $bytes байт: " + ($cand -join ', '))
    if ($cand.Count -ne 1) { Add-Log 'ОШИБКА: нужно ровно одно устройство — форматирование отменено'; & wsl.exe --unmount $v | Out-Null; Save-Log; exit 1 }
    $o = & wsl.exe -d Ubuntu-24.04 -u root -- mkfs.ext4 -q -L fujion-models -m 0 "/dev/$($cand[0])" 2>&1
    Add-Log "mkfs.ext4 /dev/$($cand[0]): код $LASTEXITCODE $o"
    & wsl.exe --unmount $v 2>&1 | Out-Null
  }
}

# 3. скрипт подключения и задача (повышенные права, без UAC; при входе + по запросу)
Add-Log "mount_models.ps1 -> $F; задача \FUJION\Mount models (Alexey, highest, при входе +30 с)"
if (-not $DryRun) {
  Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\tools\mount_models.ps1' "$F\mount_models.ps1" -Force
  if (-not (Test-Path "$F\run_hidden.vbs")) { Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\tools\run_hidden.vbs' "$F\run_hidden.vbs" }
  $user = "$env:COMPUTERNAME\Alexey Legoshin"
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //Nologo `"$F\run_hidden.vbs`" `"$F\mount_models.ps1`""
  $t = New-ScheduledTaskTrigger -AtLogOn -User $user; $t.Delay = 'PT30S'
  $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
  $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
  Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Mount models' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Mount models'
  for ($i = 0; $i -lt 60 -and (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Mount models').State -eq 'Running'; $i++) { [Threading.Thread]::Sleep(1000) }
  $inf = Get-ScheduledTaskInfo -TaskPath '\FUJION\' -TaskName 'Mount models'
  Add-Log ("задача: код {0}" -f $inf.LastTaskResult)
  Get-Content "$F\mount_models.log" -Tail 2 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Log "  $_" }
  $df = & wsl.exe -d Ubuntu-24.04 -u root -- bash -c 'df -h /mnt/wsl/models | tail -1; chown phoenix:phoenix /mnt/wsl/models; mkdir -p /mnt/wsl/models/llm /mnt/wsl/models/image /mnt/wsl/models/audio; chown -R phoenix:phoenix /mnt/wsl/models; ls /mnt/wsl/models'
  $df | ForEach-Object { Add-Log "  WSL: $_" }
  Add-Log ("vhdx на D: сейчас: {0:N2} ГБ" -f ((Get-Item $v).Length / 1GB))
}
Save-Log