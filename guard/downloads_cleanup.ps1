# FUJION: автоочистка Downloads при входе — всё, к чему не прикасались дольше N дней, уходит В КОРЗИНУ (не навсегда).
# Корзину очищает Алексей сам. Установка: C:\ProgramData\FUJION\downloads_cleanup.ps1, задача \FUJION\Downloads cleanup.
param([int]$Days = 14, [switch]$DryRun, [string]$Dir = 'G:\Downloads')
$log = Join-Path $env:LOCALAPPDATA 'FUJION\downloads_cleanup.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
function Write-CleanLog([string]$m) { $l = '{0}  {1}' -f (Get-Date -Format s), $m; Add-Content -LiteralPath $log -Value $l -Encoding UTF8; if ($DryRun) { Write-Output $l } }
if (-not (Test-Path -LiteralPath $Dir)) { Write-CleanLog "нет папки $Dir"; return }
Add-Type -AssemblyName Microsoft.VisualBasic
$edge = (Get-Date).AddDays(-$Days)
$n = 0; $bytes = 0
foreach ($it in Get-ChildItem -LiteralPath $Dir -Force | Where-Object { $_.Name -notin 'desktop.ini' }) {
  # «свежесть» = самая поздняя дата создания/изменения среди самого элемента и его содержимого
  $last = @($it.LastWriteTime, $it.CreationTime)
  if ($it.PSIsContainer) { $last += Get-ChildItem -LiteralPath $it.FullName -Recurse -Force -File -ErrorAction SilentlyContinue | ForEach-Object { $_.LastWriteTime; $_.CreationTime } }
  $fresh = ($last | Measure-Object -Maximum).Maximum
  if ($fresh -gt $edge) { continue }
  $size = if ($it.PSIsContainer) { (Get-ChildItem -LiteralPath $it.FullName -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum } else { $it.Length }
  $n++; $bytes += $size
  if ($DryRun) { Write-CleanLog ("[dry-run] в Корзину: {0} ({1:N1} МБ, последнее изменение {2:dd.MM.yyyy})" -f $it.Name, ($size/1MB), $fresh); continue }
  try {
    if ($it.PSIsContainer) { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($it.FullName, 'OnlyErrorDialogs', 'SendToRecycleBin') }
    else { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($it.FullName, 'OnlyErrorDialogs', 'SendToRecycleBin') }
    Write-CleanLog ("в Корзину: {0} ({1:N1} МБ)" -f $it.Name, ($size/1MB))
  } catch { Write-CleanLog "!! не вышло: $($it.Name): $($_.Exception.Message)" }
}
Write-CleanLog ("итого{0}: {1} шт., {2:N2} ГБ (старше {3} дн.)" -f $(if ($DryRun) {' (dry-run)'}), $n, ($bytes/1GB), $Days)
