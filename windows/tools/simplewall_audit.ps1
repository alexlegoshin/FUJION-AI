# Аудит профиля simplewall (только чтение): раскрывает переменные, проверяет файлы и хеши, группирует записи. Ничего не меняет.
$p = "$env:USERPROFILE\AppData\Roaming\Henry++\simplewall\profile.xml"
$x = [xml](Get-Content $p -Encoding UTF8 -Raw)
function Expand-SwPath([string]$s) {
    $s = $s -replace '%ProgramFiles% \(x86\)', ${env:ProgramFiles(x86)}
    foreach ($v in 'ProgramFiles', 'SystemRoot', 'SystemDrive', 'ALLUSERSPROFILE', 'APPDATA', 'USERPROFILE', 'LOCALAPPDATA') { $s = $s -replace "%$v%", [Environment]::GetEnvironmentVariable($v) }
    $s
}
$rows = foreach ($i in $x.SelectNodes('//apps/item')) {
    $full = Expand-SwPath $i.path
    $isFile = $full -match '^[A-Za-z]:\\'
    $exists = if ($isFile) { Test-Path -LiteralPath $full } else { $null }
    $hashState = ''
    if ($isFile -and $exists -and $i.hash) {
        try { $h = (Get-FileHash -LiteralPath $full -Algorithm SHA256 -ErrorAction Stop).Hash; $hashState = if ($h -eq $i.hash) { 'совпал' } else { 'ИЗМЕНИЛСЯ' } } catch { $hashState = 'не прочитан' }
    }
    [pscustomobject]@{ Разрешён = ($i.is_enabled -eq 'true'); Файл = $isFile; Есть = $exists; Хеш = $hashState; Путь = $full; Исходный = $i.path; Служебный = ($i.is_undeletable -eq 'true') }
}
$rows | Export-Clixml "$env:TEMP\sw_audit.clixml"
"=== СВОДКА: всего $($rows.Count) | разрешено $(@($rows | ? Разрешён).Count) | блокируется $(@($rows | ? { -not $_.Разрешён }).Count)"
"`n=== РАЗРЕШЕНЫ, но файла уже НЕТ (устаревшие записи)"
$rows | ? { $_.Разрешён -and $_.Файл -and -not $_.Есть } | Sort Путь | % { "  $($_.Путь)" }
"`n=== РАЗРЕШЕНЫ, файл ЕСТЬ, но хеш ИЗМЕНИЛСЯ (после обновления; такое правило может не действовать)"
$rows | ? { $_.Разрешён -and $_.Хеш -eq 'ИЗМЕНИЛСЯ' } | Sort Путь | % { "  $($_.Путь)" }
"`n=== БЛОКИРУЮТСЯ (is_enabled не выставлен): существующие файлы"
$rows | ? { -not $_.Разрешён -and $_.Файл -and $_.Есть } | Sort Путь | % { "  $($_.Путь)" }
"`n=== БЛОКИРУЮТСЯ: служебные/пакеты и прочие"
$rows | ? { -not $_.Разрешён -and -not $_.Файл } | Sort Исходный | % { "  $($_.Исходный)" }
"`n=== БЛОКИРУЮТСЯ, файла нет (мусор в списке)"
$rows | ? { -not $_.Разрешён -and $_.Файл -and -not $_.Есть } | Sort Путь | % { "  $($_.Путь)" }
