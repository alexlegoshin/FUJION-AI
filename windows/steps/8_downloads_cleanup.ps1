# Шаг 8. Автоочистка Downloads (от админа — только чтобы положить скрипт в ProgramData и завести задачу).
# Сама задача работает от имени Алексея без повышения: при входе +5 мин всё старше 14 дней из G:\Downloads → Корзина.
$L = New-Object System.Collections.Generic.List[string]
$dst = 'C:\ProgramData\FUJION\downloads_cleanup.ps1'
Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\downloads_cleanup.ps1' $dst -Force
$L.Add("скрипт: $dst " + (Test-Path $dst))
$user = "$env:COMPUTERNAME\Alexey Legoshin"
$tr = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dst`" -Days 14"
& schtasks.exe /create /f /tn '\FUJION\Downloads cleanup' /tr $tr /sc onlogon /ru $user /rl limited /it /delay 0005:00 | Out-Null
$L.Add("задача \FUJION\Downloads cleanup: код $LASTEXITCODE (при входе +5 мин, 14 дней, в Корзину)")
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\8_downloads_cleanup.log', $L, (New-Object Text.UTF8Encoding $true))
