# 22.10 (Алексей: «защита места на C:»): кэши scoop-программ — на F:\cache, на старом месте — junction (scoop пути не меняет,
# обновления scoop ссылку не трогают). Без админа. -DryRun — только показать. Откат: удалить junction (rd <путь>), robocopy обратно.
param([switch]$DryRun)
$S = "$env:USERPROFILE\scoop"
# третий элемент — процессы, которые держат этот кэш (MCP-серверы Claude запускаются из npm-кэша _npx — его переносить, когда Claude закрыт)
$pairs = @(
  @("$S\persist\uv\cache",         'F:\cache\uv',    @('uv', 'uvx')),
  @("$S\persist\nodejs-lts\cache", 'F:\cache\npm',   @('node', 'npm')),
  @("$S\cache",                    'F:\cache\scoop', @('scoop', 'aria2c'))
)
foreach ($p in $pairs) {
  $src, $dst, $procs = $p
  $busy = @(Get-Process $procs -ErrorAction SilentlyContinue)
  if ($busy.Count) { "ПРОПУСК $src — занят: " + (($busy | ForEach-Object Name | Sort-Object -Unique) -join ', ') + " (повторить, когда закрыто)"; continue }
  $it = Get-Item -LiteralPath $src -Force -ErrorAction SilentlyContinue
  if ($it -and $it.LinkType -eq 'Junction') { "$src уже ссылка -> $($it.Target)"; continue }
  if ($DryRun) { "[dry] $src -> $dst (перенос + junction)"; continue }
  New-Item -ItemType Directory -Force $dst | Out-Null
  if ($it) {
    & robocopy $src $dst /E /MOVE /COPY:DAT /DCOPY:DAT /MT:8 /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) { "ОШИБКА robocopy $rc для $src — стоп"; return }
    if (Test-Path -LiteralPath $src) {
      if (@(Get-ChildItem -LiteralPath $src -Force -Recurse -File).Count) { "НЕ ВСЁ ПЕРЕНЕСЛОСЬ из $src — стоп"; return }
      [IO.Directory]::Delete($src, $true)
    }
  }
  & cmd.exe /d /c "mklink /J `"$src`" `"$dst`"" | Out-Null
  $j = Get-Item -LiteralPath $src -Force
  "{0} -> {1}  ({2})" -f $src, $j.Target, $j.LinkType
}
