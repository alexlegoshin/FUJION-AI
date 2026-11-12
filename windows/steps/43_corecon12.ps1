# Шаг 43 (09.11): CoreCon 12 для WPAD 8.1 (AppDeploy/AppDeployCmd). Microsoft.Phone.Tools.Deploy.dll просит сборки 12.0.0.0
# (SmartDevice.MultiTargeting.Connectivity, .Connectivity.Interface → .Connectivity, .ConnectivityWrapper.11/.12), у нас были только 10/11.
# Источник — второй ПК Алексея (Tiny11, где WPAD 8.1 работает), флешка → installers\WindowsPhone\corecon12_from_tiny11.
# Все 5 сборок подписаны Microsoft (проверено). AppDeploy НЕ заменяем — у нас новее (GDR1 8.0.15116 против 8.0.14194).
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$K = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\WindowsPhone\corecon12_from_tiny11'
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\43_corecon12.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
$GAC = 'C:\Windows\Microsoft.NET\assembly\GAC_MSIL'
$CCdst = 'C:\Program Files (x86)\Common Files\Microsoft Shared\Phone Tools\CoreCon\12.0'
Log "=== шаг 43, DryRun=$DryRun"
$dlls = @(Get-ChildItem -LiteralPath $K -File -Filter 'Microsoft.Smartdevice.*.dll')
if ($dlls.Count -ne 5) { Log "  СТОП: ожидал 5 сборок, нашёл $($dlls.Count)"; exit 1 }
foreach ($d in $dlls) {
  $n = [Reflection.AssemblyName]::GetAssemblyName($d.FullName); $s = Get-AuthenticodeSignature -LiteralPath $d.FullName
  if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation' -or $n.Version.ToString() -ne '12.0.0.0') { Log "  СТОП: $($d.Name) — подпись $($s.Status), версия $($n.Version)"; exit 1 }
  $tgt = "$GAC\$($n.Name)\v4.0_12.0.0.0__b03f5f7f11d50a3a"
  Log ("  GAC: {0} ({1}) — сейчас {2}" -f $n.Name, $n.Version, $(if (Test-Path $tgt) { 'уже есть' } else { 'нет' }))
}
Log ("  CoreCon 12.0: {0} файлов → {1} (сейчас {2})" -f @(Get-ChildItem -LiteralPath "$K\CoreCon_12.0" -Recurse -File).Count, $CCdst, $(if (Test-Path $CCdst) { 'есть' } else { 'нет' }))
if ($DryRun) { Log "=== холостой прогон, ничего не менял"; exit 0 }

Add-Type -AssemblyName System.EnterpriseServices
$pub = New-Object System.EnterpriseServices.Internal.Publish
foreach ($d in $dlls) { $pub.GacInstall($d.FullName) }
& robocopy.exe "$K\CoreCon_12.0" $CCdst /E /COPY:DAT /R:1 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { Log "  ОШИБКА robocopy $LASTEXITCODE" }
$ok = 0; foreach ($d in $dlls) { $n = [Reflection.AssemblyName]::GetAssemblyName($d.FullName); $tgt = "$GAC\$($n.Name)\v4.0_12.0.0.0__b03f5f7f11d50a3a"; if (Test-Path $tgt) { $ok++; Log "  в GAC: $($n.Name)" } else { Log "  НЕ встало: $($n.Name)" } }
Log ("=== итог: GAC {0}/5, CoreCon 12.0 {1} файлов" -f $ok, @(Get-ChildItem -LiteralPath $CCdst -Recurse -File -EA SilentlyContinue).Count)
