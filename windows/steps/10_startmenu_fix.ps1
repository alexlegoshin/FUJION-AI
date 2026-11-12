# Шаг 10 (от админа). Дочистка «Пуска»: дубли из пользовательского меню (Anaconda (anaconda3), Scoop Apps),
# DB Browser (SQLCipher), f3d → F3D. Всё — в архив, не удаляется.
param([switch]$DryRun)
$A  = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U  = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$RM = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '_fix\removed'
$L  = New-Object System.Collections.Generic.List[string]
function Invoke-Archive([string]$src, [string]$tag) {
  if (-not (Test-Path -LiteralPath $src)) { $L.Add("нет: $src"); return }
  $dst = Join-Path $RM ($tag + '\' + (Split-Path $src -Leaf))
  $L.Add("в архив: $src")
  if (-not $DryRun) { New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null; Move-Item -LiteralPath $src -Destination $dst -Force }
}
Invoke-Archive "$U\Anaconda (anaconda3)" 'USER'
Invoke-Archive "$U\Scoop Apps" 'USER'
Invoke-Archive "$A\Data\DB Browser (SQLCipher).lnk" 'ALL\Data'
if (Test-Path -LiteralPath "$A\Graphics & 3D\f3d.lnk") { $L.Add('f3d.lnk -> F3D.lnk'); if (-not $DryRun) { Rename-Item -LiteralPath "$A\Graphics & 3D\f3d.lnk" -NewName 'F3D.lnk' } }
if (-not $DryRun) { & "$env:SystemRoot\System32\ie4uinit.exe" -show }
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\10_startmenu_fix$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
