# Добавить каталоги в ПОЛЬЗОВАТЕЛЬСКИЙ PATH (HKCU\Environment, REG_EXPAND_SZ — %VARS% сохраняются). Без админа.
# -Front — в начало (чтобы побеждали существующие), -Back — в конец. Существующие записи не трогаются, дубликаты (без учёта регистра) не добавляются.
# -DryRun — только показать. Бэкап прежнего значения — _outside\backups\path_user_<время>.txt (откат: Set-ItemProperty из бэкапа).
param([string[]]$Front = @(), [string[]]$Back = @(), [switch]$DryRun)
$ErrorActionPreference = 'Stop'
$Front = @($Front | ForEach-Object { $_ -split ';' } | Where-Object { $_ }); $Back = @($Back | ForEach-Object { $_ -split ';' } | Where-Object { $_ })   # из -File список приходит одной строкой через ';'
$key = 'HKCU:\Environment'
$rk = Get-Item $key
$raw = [string]$rk.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
$cur = @($raw -split ';' | Where-Object { $_ -ne '' })
$norm = { param($s) ([Environment]::ExpandEnvironmentVariables($s)).TrimEnd('\').ToLowerInvariant() }
$have = @{}; foreach ($e in $cur) { $have[(& $norm $e)] = $true }
function Test-NewDir([string]$d) {
  if (-not (Test-Path -LiteralPath $d)) { Write-Host "  пропуск (нет такой папки): $d"; return $false }
  if ($have.ContainsKey((& $norm $d))) { Write-Host "  уже есть: $d"; return $false }
  if ($d -match '^[A-Za-z]:\\Windows\\System32\\' ) { return $false }
  return $true
}
$addF = @($Front | Where-Object { Test-NewDir $_ }); foreach ($d in $addF) { $have[(& $norm $d)] = $true }
$addB = @($Back  | Where-Object { Test-NewDir $_ })
$new = @($addF) + @($cur) + @($addB)
Write-Host ("  было записей: {0}, добавляю в начало: {1}, в конец: {2}" -f $cur.Count, $addF.Count, $addB.Count)
foreach ($d in $addF) { Write-Host "  + (начало) $d" }
foreach ($d in $addB) { Write-Host "  + (конец)  $d" }
if ($DryRun -or ($addF.Count + $addB.Count) -eq 0) { Write-Host '  (ничего не записано)'; return }
$bk = 'F:\Documents\Agents_Utilities\Claude Code\_outside\backups'
New-Item -ItemType Directory -Force $bk | Out-Null
$bf = Join-Path $bk ('path_user_' + (Get-Date -Format 'yyyy-MM-dd_HHmmss') + '.txt')
[IO.File]::WriteAllText($bf, $raw, (New-Object Text.UTF8Encoding $false))
Write-Host "  бэкап прежнего PATH: $bf"
New-ItemProperty -Path $key -Name Path -Value ($new -join ';') -PropertyType ExpandString -Force | Out-Null
# рассылка «среда изменилась» — Проводник и новые программы подхватят без выхода из системы (если песочница даст)
try {
  Add-Type -Namespace W -Name N -MemberDefinition '[System.Runtime.InteropServices.DllImport("user32.dll", SetLastError=true, CharSet=System.Runtime.InteropServices.CharSet.Auto)] public static extern System.IntPtr SendMessageTimeout(System.IntPtr h, uint m, System.UIntPtr w, string l, uint f, uint t, out System.UIntPtr r);'
  $r = [UIntPtr]::Zero
  $ok = [W.N]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]$r)
  Write-Host ("  рассылка WM_SETTINGCHANGE: " + $(if ($ok -ne [IntPtr]::Zero) { 'отправлена' } else { 'не прошла' }))
} catch { Write-Host "  рассылка не удалась: $($_.Exception.Message)" }
Write-Host '  готово'
