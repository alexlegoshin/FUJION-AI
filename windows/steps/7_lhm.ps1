# Шаг 7. LibreHardwareMonitor (от админа): драйвер PawnIO 2.2.0 (подпись namazso.eu проверена 26.09),
# настройки LHM (веб-сервер только на 127.0.0.1:8085 — источник данных для сторожа; старт свёрнутым в трей),
# автозапуск при входе с повышенными правами (задача \FUJION\LibreHardwareMonitor).
$L = New-Object System.Collections.Generic.List[string]
$setup = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\PawnIO_setup.exe'
$s = Get-AuthenticodeSignature $setup
if (Get-Service PawnIO -ErrorAction SilentlyContinue) { $L.Add('PawnIO уже стоит') }
elseif ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -like '*CN=namazso.eu*') {
  $p = Start-Process $setup -ArgumentList '-install','-silent' -Wait -PassThru
  $L.Add("PawnIO: код $($p.ExitCode), служба: " + [bool](Get-Service PawnIO -ErrorAction SilentlyContinue))
} else { $L.Add('!! подпись PawnIO не та — не ставлю') }

$app = 'C:\Users\Alexey Legoshin\scoop\apps\librehardwaremonitor\current'
$exe = Join-Path $app 'LibreHardwareMonitor.exe'
$cfg = @'
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <appSettings>
    <add key="startMinMenuItem" value="true" />
    <add key="minTrayMenuItem" value="true" />
    <add key="minCloseMenuItem" value="true" />
    <add key="runWebServerMenuItem" value="true" />
    <add key="listenerIp" value="127.0.0.1" />
    <add key="listenerPort" value="8085" />
    <add key="authenticationEnabled" value="false" />
    <add key="celsiusMenuItem" value="true" />
    <add key="startupMenuItem" value="false" />
  </appSettings>
</configuration>
'@
if (-not (Test-Path (Join-Path $app 'LibreHardwareMonitor.config'))) { [IO.File]::WriteAllText((Join-Path $app 'LibreHardwareMonitor.config'), $cfg, (New-Object Text.UTF8Encoding $false)); $L.Add('конфиг LHM записан (веб 127.0.0.1:8085, трей)') } else { $L.Add('конфиг LHM уже есть — не трогаю') }

$user = "$env:COMPUTERNAME\Alexey Legoshin"
& schtasks.exe /create /f /tn '\FUJION\LibreHardwareMonitor' /tr "`"$exe`"" /sc onlogon /ru $user /rl highest /it /delay 0000:30 | Out-Null
$L.Add("задача автозапуска: код $LASTEXITCODE")
& schtasks.exe /run /tn '\FUJION\LibreHardwareMonitor' | Out-Null
[Threading.Thread]::Sleep(8000)
try { $j = Invoke-RestMethod -Uri 'http://127.0.0.1:8085/data.json' -TimeoutSec 10; $L.Add("веб-сервер LHM отвечает: " + ($j.Children.Children.Text -join ' | ')) } catch { $L.Add("!! веб-сервер LHM не ответил: $($_.Exception.Message)") }
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\7_lhm.log', $L, (New-Object Text.UTF8Encoding $true))
