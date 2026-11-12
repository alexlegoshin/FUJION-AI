# Проверка WPAD (09.11): запускает XapDeploy 8.0 / AppDeploy 8.1 (GUI), ждёт, читает окно через UI Automation
# (заголовок, список «Целевое устройство», ошибки), закрывает. AppDeployCmd 8.1 /EnumerateDevices — консольно.
param([int]$WaitSec = 12)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$AE = [Windows.Automation.AutomationElement]
function Test-Gui([string]$name, [string]$exe) {
  "== $name ($exe)"
  $pn = [IO.Path]::GetFileNameWithoutExtension($exe)
  $p = Start-Process -FilePath $exe -PassThru; [Threading.Thread]::Sleep($WaitSec * 1000)
  $procs = @(Get-Process -Name $pn -EA SilentlyContinue)   # процесс может перезапуститься под другим PID
  if (-not $procs) { "  ПРОЦЕСС ЗАВЕРШИЛСЯ, код $($p.ExitCode)"; return }
  $wins = foreach ($pp in $procs) { $AE::RootElement.FindAll([Windows.Automation.TreeScope]::Children, (New-Object Windows.Automation.PropertyCondition($AE::ProcessIdProperty, $pp.Id))) }
  foreach ($w in $wins) {
    "  окно: $($w.Current.Name)"
    $all = $w.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)
    foreach ($e in $all) { $t = $e.Current.ControlType.ProgrammaticName -replace 'ControlType\.', ''; $nm = $e.Current.Name
      $val = ''; try { $vp = $e.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern); $val = $vp.Current.Value } catch {}
      if ($t -eq 'ComboBox') { try { $ec = $e.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern); $ec.Expand(); [Threading.Thread]::Sleep(800)
          $items = $e.FindAll([Windows.Automation.TreeScope]::Descendants, (New-Object Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [Windows.Automation.ControlType]::ListItem)))
          $val = 'варианты: ' + ((@($items) | ForEach-Object { $_.Current.Name }) -join ' | '); $ec.Collapse() } catch { $val = "не раскрыть: $($_.Exception.Message)" } }
      if ($t -in 'ComboBox', 'Text', 'ListItem', 'Edit' -and ($nm -or $val)) { "    [$t] $nm $(if ($val) { "= $val" })" } }
  }
  Get-Process -Name $pn -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
}
$V80 = 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone\v8.0\Tools\XAP Deployment\XapDeploy.exe'
$V81 = 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone\v8.1\Tools\AppDeploy'
Test-Gui 'WPAD 8.0' $V80
Test-Gui 'WPAD 8.1' "$V81\AppDeploy.exe"
"== WPAD 8.1 консоль: AppDeployCmd /EnumerateDevices"
$o = & "$V81\AppDeployCmd.exe" /EnumerateDevices 2>&1; "  код $LASTEXITCODE"; $o | ForEach-Object { "  $_" }
