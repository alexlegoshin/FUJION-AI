# Шаг 5. WSL, часть 1 (от админа): компоненты Windows + официальный WSL 2.7.14 (MSI, подпись Microsoft проверена 26.09).
# После этого нужна ПЕРЕЗАГРУЗКА. Часть 2 (Ubuntu в C:\WSL) — без админа: _outside\WSL_2_ubuntu.cmd
$L = New-Object System.Collections.Generic.List[string]
foreach ($f in 'Microsoft-Windows-Subsystem-Linux','VirtualMachinePlatform') {
  $o = & dism.exe /online /enable-feature /featurename:$f /all /norestart 2>&1 | Out-String
  $L.Add("$f : код $LASTEXITCODE " + (($o -split "`n" | Where-Object { $_ -match 'успешно|successfully|ошибка|error|перезагруз|restart' }) -join ' / ').Trim())
}
$msi = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\wsl\wsl.2.7.14.0.x64.msi'
$s = Get-AuthenticodeSignature $msi
if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -like 'CN=Microsoft Corporation*') {
  $p = Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qn /norestart" -Wait -PassThru
  $L.Add("WSL 2.7.14 msi: код $($p.ExitCode) (3010 = нужна перезагрузка, это нормально)")
} else { $L.Add("!! подпись WSL msi не Microsoft — не ставлю") }
$L.Add('ДАЛЕЕ: перезагрузка, потом _outside\WSL_2_ubuntu.cmd (без админа)')
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\5_wsl_features.log', $L, (New-Object Text.UTF8Encoding $true))
