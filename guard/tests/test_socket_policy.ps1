# Offline unit checks: load selected functions only; never run the guard, sensors or shutdown.
param([string]$GuardPath)
$ErrorActionPreference = 'Stop'
$file = if ($GuardPath) { $GuardPath } else { Join-Path (Split-Path $PSScriptRoot -Parent) 'guard.ps1' }
$tokens = $null; $parseErrors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($file, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }
$assignment = $ast.Find({param($n) $n -is [Management.Automation.Language.AssignmentStatementAst] -and $n.Left -is [Management.Automation.Language.VariableExpressionAst] -and $n.Left.VariablePath.UserPath -eq 'T'}, $true)
$table = $assignment.Right.Find({param($n) $n -is [Management.Automation.Language.HashtableAst]}, $true)
$T = @{}
foreach ($entry in $table.KeyValuePairs) {
  $value = $entry.Item2.Find({param($n) $n -is [Management.Automation.Language.ConstantExpressionAst]}, $true)
  if ($null -eq $value) { throw 'Expected literal threshold value' }
  $T[$entry.Item1.Value] = $value.Value
}
$wanted = @('Bump','Max0','Min0','Invoke-Stage1','Invoke-Stage2','Cancel-SocketShutdown','Get-GuardSleepMs','Evaluate')
foreach ($node in $ast.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst]}, $true)) {
  if ($wanted -contains $node.Name) { . ([scriptblock]::Create($node.Extent.Text)) }
}
$Sim = $true; $Replay = ''; $StressProcs = @(); $FlagPath = 'NOT_USED'; $ShutdownDelaySec = 15; $IntervalMs = 2000
function Get-Date { $script:Clock }
function Get-Process { [CmdletBinding()]param() @() }
function Write-Log($message) { }
function Save-Incident($kind, $why, [bool]$Quick) { }
function Send-Msg($message) { $script:Messages += $message }
function Reset-Case {
  $script:cnt = @{}
  $script:state = @{Stage1At=$null; EscalateAt=$null; Off=$false; Stale=$false; SocketRelief=$false; SocketShutdown=$false; SocketCheckAt=$null; SocketChecks=0}
  $script:Clock = [datetime]'2026-11-22T00:00:00'
  $script:Messages = @(); $script:OffReasons = @()
}
function Step([double]$Socket=45, [double]$Gpu=50, [double]$V12=12) {
  $script:Clock = $script:Clock.AddSeconds(2)
  Evaluate @{Socket=@($Socket); Tctl=@(40); Gpu=@($Gpu); V12=@($V12)} @()
}
function Assert([bool]$condition, [string]$message) { if (-not $condition) { throw $message } }
function Case([string]$name, [scriptblock]$body) { Reset-Case; & $body; Write-Output "PASS $name" }
Assert ($T.SocketWarn -eq 85 -and $T.SocketReliefOff -eq 90 -and $T.SocketOff -eq 95) 'Socket thresholds must be 85/90/95'
Assert ($T.V12Warn -eq 11.0 -and $T.V12Off -eq 10.65) 'User voltage settings changed'
Case 'Below 85: no socket warning' {
  1..20 | ForEach-Object { Step -Socket 84 }
  Assert (-not $state.Stage1At -and -not $state.Off) 'Unexpected warning below 85'
}
Case '85: warn and no timed shutdown' {
  1..40 | ForEach-Object { Step -Socket 85 }
  Assert ([bool]$state.Stage1At -and -not $state.Off -and -not $state.EscalateAt) '85 must not start shutdown timer'
  Assert ($Messages.Count -eq 1 -and $Messages[0] -match '90' -and $Messages[0] -notmatch '20') 'Socket message must not threaten a 20-second shutdown'
}
Case '89 remains warning-only after two minutes' {
  1..65 | ForEach-Object { Step -Socket 89 }
  Assert (-not $state.Off) '89 caused timed shutdown'
}
Case '85 arms relief immediately; 90 then schedules shutdown immediately' {
  Step -Socket 85
  Assert $state.SocketRelief 'Relief must arm at 85'
  Step -Socket 90
  Assert ($state.Off -and $state.SocketShutdown) '90 after relief must schedule shutdown without three-sample delay'
}
Case '95 schedules a cancellable 15-second shutdown without prior relief' {
  Step -Socket 95
  Assert ($state.Off -and $state.SocketShutdown -and $state.SocketChecks -eq 1) '95 must begin cancellable shutdown'
  Assert ($Messages[-1] -match '15' -and $Messages[-1] -match '85') 'Countdown message must specify 15 seconds and cancel below 85'
}
Case 'A sudden hot spike is cancelled below 85' {
  Step -Socket 99; Step -Socket 84
  Assert (-not $state.Off -and -not $state.SocketShutdown) 'Cooldown did not cancel shutdown'
}
Case '90 after relief is also cancelled below 85' {
  Step -Socket 85; Step -Socket 90; Step -Socket 84
  Assert (-not $state.Off) '90 countdown was not cancelled below 85'
}
Case 'A drop to 89 or exactly 85 does not cancel shutdown' {
  Step -Socket 95; Step -Socket 89; Step -Socket 85
  Assert $state.SocketShutdown 'Only below 85 may cancel'
}
Case '90 without prior relief arms relief first' {
  Step -Socket 90
  Assert ($state.SocketRelief -and -not $state.Off) '90 without a previous relief flag must first arm relief'
  Step -Socket 90
  Assert $state.SocketShutdown 'A subsequent 90 after relief must shut down'
}
Case 'Countdown has checks at zero, five and ten seconds' {
  Step -Socket 95
  $script:Clock=$script:Clock.AddSeconds(5)
  Evaluate @{Socket=@(89);Tctl=@(40);Gpu=@(50);V12=@(12)} @()
  $script:Clock=$script:Clock.AddSeconds(5)
  Evaluate @{Socket=@(89);Tctl=@(40);Gpu=@(50);V12=@(12)} @()
  Assert ($state.SocketChecks -eq 3) 'Expected three countdown samples, five seconds apart'
}
Case 'Sleep wakes in time for the next socket check' {
  Step -Socket 95
  $script:Clock=$script:Clock.AddSeconds(4)
  Assert ((Get-GuardSleepMs) -eq 1000) 'Sleep would miss socket-check deadline'
}
Case 'Independent GPU emergency prevents socket-only cancellation' {
  Step -Socket 95
  1..3 | ForEach-Object { Step -Socket 89 -Gpu 97 }
  Step -Socket 84 -Gpu 50
  Assert ($state.Off -and -not $state.SocketShutdown) 'Socket cooldown cancelled a different confirmed emergency'
}
Case 'Socket recovery resets warning state' {
  1..3 | ForEach-Object { Step -Socket 85 }
  Step -Socket 84
  Assert (-not $state.Stage1At -and -not $state.EscalateAt) 'Recovery left warning state'
}
Case 'Voltage timed protection is preserved' {
  1..13 | ForEach-Object { Step -V12 10.9 }
  Assert $state.Off 'Voltage warning no longer escalates'
}
Case 'GPU timed protection is preserved' {
  1..14 | ForEach-Object { Step -Gpu 91 }
  Assert $state.Off 'GPU warning no longer escalates'
}
Case 'Later GPU warning gets its own full timer' {
  1..40 | ForEach-Object { Step -Socket 85 }
  1..3 | ForEach-Object { Step -Socket 85 -Gpu 91 }
  Assert (-not $state.Off) 'Socket warning time leaked into GPU timer'
  1..9 | ForEach-Object { Step -Socket 85 -Gpu 91 }
  Assert (-not $state.Off) 'GPU timer fired before 20 seconds'
  Step -Socket 85 -Gpu 91
  Assert $state.Off 'GPU timer did not fire after 20 seconds'
}
Write-Output 'All 16 isolated guard checks passed; no guard main loop, sensors or real shutdown commands executed.'
