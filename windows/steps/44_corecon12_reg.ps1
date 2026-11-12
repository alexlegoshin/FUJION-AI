# Шаг 44 (09.11): дозавершение CoreCon 12 для WPAD 8.1 (после шага 43).
#  1) Microsoft.VisualStudio.DeviceConnectivity.Interop.11.0 версии 12.0.0.0 → GAC (просил AppDeployCmd).
#  2) COM-регистрация нативных DLL CoreCon\12.0 (BootStrapper, ConMan2, ConManPS, TargetDevices, TcpConnectionC):
#     79 ключей (7 CLSID + 72 Interface) из выгрузки второго ПК. Все ключи НОВЫЕ — с CoreCon 11.0 (WPAD 8.0) не пересекаются (проверено).
#  Откат: удалить ключи из списка logs\44_corecon12_reg_keys.txt (reg delete) — кроме них ничего не меняется.
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$K = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\WindowsPhone\corecon12_v2_from_tiny11'
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\44_corecon12_reg.log'
$KeyList = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\44_corecon12_reg_keys.txt'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
Log "=== шаг 44, DryRun=$DryRun"
$dll = "$K\GAC\GAC_MSIL\Microsoft.VisualStudio.DeviceConnectivity.Interop.11.0\v4.0_12.0.0.0__b03f5f7f11d50a3a\Microsoft.VisualStudio.DeviceConnectivity.Interop.11.0.dll"
$n = [Reflection.AssemblyName]::GetAssemblyName($dll); $s = Get-AuthenticodeSignature -LiteralPath $dll
if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation' -or $n.Version.ToString() -ne '12.0.0.0') { Log "  СТОП: подпись/версия $($s.Status) $($n.Version)"; exit 1 }
$gacT = "C:\Windows\Microsoft.NET\assembly\GAC_MSIL\$($n.Name)\v4.0_12.0.0.0__b03f5f7f11d50a3a"
Log "  GAC: $($n.FullName) — сейчас $(if (Test-Path $gacT) { 'есть' } else { 'нет' })"
$hk = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', 'Registry64')
$regs = @(Get-ChildItem -LiteralPath "$K\reg" -Filter *.reg); $keys = @(); $exist = 0
foreach ($r in $regs) {
  $txt = [IO.File]::ReadAllText($r.FullName)
  foreach ($m in [regex]::Matches($txt, '\[HKEY_LOCAL_MACHINE\\([^\]]+)\]')) { $kk = $m.Groups[1].Value; if ($kk -notmatch '^SOFTWARE\\(WOW6432Node\\)?Classes\\(CLSID|Interface)\\\{') { Log "  СТОП: неожиданный ключ $kk в $($r.Name)"; exit 1 } }
  $top = ([regex]::Match($txt, '\[HKEY_LOCAL_MACHINE\\([^\]]+)\]')).Groups[1].Value; $keys += "HKLM\$top"
  if ($hk.OpenSubKey($top)) { $exist++ }
}
Log ("  реестр: {0} .reg-файлов, уже есть {1}" -f $regs.Count, $exist)
if ($exist -and -not (Test-Path -LiteralPath $KeyList)) { Log "  СТОП: часть ключей уже существует — не перезаписываю"; exit 1 }
if ($exist) { Log "  уже есть $exist — это ключи из прошлого запуска этого шага (список $KeyList), доимпортирую остальные" }
if ($DryRun) { Log "=== холостой прогон, ничего не менял"; exit 0 }

Add-Type -AssemblyName System.EnterpriseServices
if (-not (Test-Path $gacT)) { (New-Object System.EnterpriseServices.Internal.Publish).GacInstall($dll) }
Log "  GAC: $(if (Test-Path $gacT) { 'встало' } else { 'НЕ встало' })"
$keys | Set-Content -LiteralPath $KeyList -Encoding UTF8
$ErrorActionPreference = 'Continue'   # reg.exe пишет «успешно» в stderr — при Stop это обрыв (наступил 09.11)
$bad = 0; foreach ($r in $regs) { $null = & cmd.exe /c "reg.exe import `"$($r.FullName)`" 2>&1"; if ($LASTEXITCODE -ne 0) { $bad++; Log "  ОШИБКА импорта: $($r.Name)" } }
$now = 0; foreach ($k in $keys) { if ($hk.OpenSubKey($k.Substring(5))) { $now++ } }
Log ("=== итог: импорт ошибок {0}, ключей на месте {1}/{2}; список для отката — {3}" -f $bad, $now, $keys.Count, $KeyList)
