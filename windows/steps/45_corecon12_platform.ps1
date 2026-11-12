# Шаг 45 (09.11): описание платформы для CoreCon 12 (WPAD 8.1 → PlatformNotFoundException).
# У нас в ProgramData\...\CoreCon\12.0\addons было только ImageConfig.XDE.GDR1.xsl (эмуляторы, _InstallChildrenOnly) — без базовой
# платформы «Windows Phone 8» (ID 7E6B29E6…). Со второго ПК (флешка → installers\WindowsPhone\corecon12_v3_from_tiny11) берём ТОЛЬКО
# недостающие файлы (robocopy /XC /XN /XO — ничего не перезаписывает; совпавшие 2 файла идентичны). DLL — подпись Microsoft (проверено).
# Затем датастор пользователя CoreCon 12.0 (%LOCALAPPDATA%, был пустой) → в бэкап, чтобы CoreCon пересобрал его с новой платформой.
# Откат: удалить файлы из logs\45_corecon12_platform_added.txt, вернуть датастор из бэкапа.
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$Src = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\WindowsPhone\corecon12_v3_from_tiny11\ProgramData_CoreCon_12.0'
$Dst = 'C:\ProgramData\Microsoft\Phone Tools\CoreCon\12.0'
$UserDs = 'C:\Users\Alexey Legoshin\AppData\Local\Microsoft\Phone Tools\CoreCon\12.0'
$Bak = 'F:\Documents\Agents_Utilities\Claude Code\_outside\backups\corecon12_userds_' + (Get-Date -Format yyyy-MM-dd_HHmm)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\45_corecon12_platform.log'
$AddedList = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\45_corecon12_platform_added.txt'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
Log "=== шаг 45, DryRun=$DryRun"
if (-not (Test-Path -LiteralPath "$Src\addons\ImageConfig.xsl")) { Log "  СТОП: нет ImageConfig.xsl в комплекте"; exit 1 }
foreach ($dl in Get-ChildItem -LiteralPath $Src -Recurse -File -Filter *.dll) { $sig = Get-AuthenticodeSignature -LiteralPath $dl.FullName; if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { Log "  СТОП: подпись $($dl.Name) — $($sig.Status)"; exit 1 } }
$new = @(); $same = 0; $differ = @()
foreach ($fi in Get-ChildItem -LiteralPath $Src -Recurse -File) { $rel = $fi.FullName.Substring($Src.Length); $tg = $Dst + $rel
  if (-not (Test-Path -LiteralPath $tg)) { $new += $tg } elseif ((Get-FileHash -LiteralPath $fi.FullName).Hash -eq (Get-FileHash -LiteralPath $tg).Hash) { $same++ } else { $differ += $rel } }
Log ("  добавить {0} файлов, одинаковых {1}, отличающихся (НЕ трогаю) {2}" -f $new.Count, $same, $differ.Count); $differ | ForEach-Object { Log "    отличается: $_" }
Log "  датастор пользователя 12.0: $(if (Test-Path -LiteralPath $UserDs) { "есть → $Bak" } else { 'нет' })"
if ($DryRun) { Log "=== холостой прогон, ничего не менял"; exit 0 }

$new | Set-Content -LiteralPath $AddedList -Encoding UTF8
$ErrorActionPreference = 'Continue'
& robocopy.exe $Src $Dst /E /XC /XN /XO /COPY:DAT /R:1 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
$rc = $LASTEXITCODE
$ok = @($new | Where-Object { Test-Path -LiteralPath $_ }).Count
Log "  robocopy $rc; добавлено $ok/$($new.Count)"
if (Test-Path -LiteralPath $UserDs) { New-Item -ItemType Directory -Force (Split-Path $Bak) | Out-Null; Move-Item -LiteralPath $UserDs -Destination $Bak; Log "  датастор 12.0 → $Bak (пересоберётся при запуске AppDeploy)" }
Log "=== итог: ImageConfig.xsl в addons — $(Test-Path -LiteralPath "$Dst\addons\ImageConfig.xsl")"
