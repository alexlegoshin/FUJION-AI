# DigUp: исключить чужой код из поиска по коду (09.11, Алексей). Запускать ВНЕ песочницы Claude (через explorer → .cmd), DigUp закрыт.
# Правка текстом: "codeSkipped": [] → две папки. Бэкап — _outside\backups\digup_settings_<время>.json. Итог — logs\digup_code_skip.log
$s = "$env:APPDATA\com.abdurrahim.DigUp\settings.json"
$log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\digup_code_skip.log'
function Log($m) { Add-Content -LiteralPath $log -Value ("{0:HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
Log "=== старт, APPDATA=$env:APPDATA"
if (Get-Process DigUp -EA SilentlyContinue) { Log "DigUp запущен — не трогаю (он перезапишет настройки при выходе)"; exit 1 }
$t = [IO.File]::ReadAllText($s)
Copy-Item -LiteralPath $s -Destination ("F:\Documents\Agents_Utilities\Claude Code\_outside\backups\digup_settings_{0:yyyy-MM-dd_HHmm}.json" -f (Get-Date))
$new = '"codeSkipped": [' + "`n" + '    "F:\\Documents\\Programming\\FUJION-AI\\agents",' + "`n" + '    "F:\\Documents\\Programming\\fujion-ai-staging"' + "`n" + '  ]'
$r = [regex]::Replace($t, '"codeSkipped":\s*\[[^\]]*\]', $new.Replace('$', '$$'))
if ($r -eq $t) { Log "codeSkipped не найден/не изменился"; exit 2 }
[IO.File]::WriteAllText($s, $r, (New-Object Text.UTF8Encoding $false))   # без BOM — serde_json его не любит
$chk = Get-Content $s -Raw | ConvertFrom-Json
Log ("готово, codeSkipped = " + ($chk.codeSkipped -join ' | '))
