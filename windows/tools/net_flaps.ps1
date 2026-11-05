# Сводка «дёрганья сети» за день по минутам (журнал NetworkProfile + Hyper-V VmSwitch + WLAN) — для сопоставления с пропажами сторожа.
param([datetime]$From = (Get-Date).Date.AddHours(9))
$ev = @()
$ev += Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-NetworkProfile/Operational'; StartTime=$From} -ErrorAction SilentlyContinue | % { [pscustomobject]@{ T = $_.TimeCreated; Src = 'NetProfile'; Id = $_.Id } }
$ev += Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$From; ProviderName='Microsoft-Windows-Hyper-V-VmSwitch'} -ErrorAction SilentlyContinue | % { [pscustomobject]@{ T = $_.TimeCreated; Src = 'VmSwitch'; Id = $_.Id } }
$ev += Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$From; ProviderName='Microsoft-Windows-WLAN-AutoConfig'} -ErrorAction SilentlyContinue | % { [pscustomobject]@{ T = $_.TimeCreated; Src = 'WLAN'; Id = $_.Id } }
$ev += Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$From; ProviderName='NetBT'} -ErrorAction SilentlyContinue | % { [pscustomobject]@{ T = $_.TimeCreated; Src = 'NetBT'; Id = $_.Id } }
"всего событий: $($ev.Count)"
"`n=== пачки (минуты, где событий >= 6), по источникам"
$ev | Group-Object { $_.T.ToString('HH:mm') } | ? { $_.Count -ge 6 } | Sort Name | % {
    $src = ($_.Group | Group-Object Src | % { "$($_.Name)=$($_.Count)" }) -join ' '
    "  {0}  {1,3} событий  ({2})" -f $_.Name, $_.Count, $src
}
"`n=== Сеть отключена (NetProfile 10001): время"
$ev | ? { $_.Src -eq 'NetProfile' -and $_.Id -eq 10001 } | Sort T | % { "  {0:HH:mm:ss}" -f $_.T } | Select -First 40
