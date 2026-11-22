# FUJION guard — аварийный сторож: перегрев и провалы +12V → предупреждение, затем выключение.
# Источники: LibreHardwareMonitor web 127.0.0.1:8085 (по умолчанию; сокет + 12V×4.288 + GPU) или журнал HWiNFO (-Source hwinfo) + nvidia-smi (запасной канал видеокарт).
# Режимы: обычный (цикл), -DryRun (ничего не гасит/не выключает, только пишет в лог), -Replay <csv> (прогон записанных строк, тесты),
# -Replay <csv> -Live (синтетический боевой тест: действия НАСТОЯЩИЕ — закрытие стресс-тестов, флаг для WSL, msg, shutdown с -ShutdownDelaySec).
# Ступень 1 кладёт флаг $FlagPath — служба fujion-relief в WSL видит его и гасит llama/ComfyUI.
param(
  [ValidateSet('lhm','hwinfo')][string]$Source = 'lhm',   # lhm — LibreHardwareMonitor web (127.0.0.1:8085), по умолчанию
  [string]$LhmUrl = 'http://127.0.0.1:8085/data.json',
  [double]$K12 = 4.288,                                     # +12V = сырой IT8721F voltage/0 × K12 (калибровка по HWiNFO 26.09, σ 0.3 %)
  [string]$CsvDir = 'C:\ProgramData\FUJION\hwinfo',
  [string]$LogPath = 'C:\ProgramData\FUJION\guard.log',
  [string]$Replay = '',
  [switch]$DryRun,
  [int]$IntervalMs = 2000,
  [int]$HeartbeatSec = 60,                                 # «пульс» в журнал раз в N секунд (датчики опрашиваются каждые IntervalMs)
  [string]$FlagPath = 'C:\ProgramData\FUJION\guard_relief.flag',  # сигнал для WSL (служба fujion-relief)
  [int]$ShutdownDelaySec = 15,
  [switch]$Live,                                            # вместе с -Replay: действия настоящие (синтетический тест)
  [int]$ReplayDelayMs = 0,                                  # пауза между строками Replay (реалистичное время)
  [string]$ArchiveDir  = 'C:\ProgramData\FUJION\guard_logs',       # старые журналы; сумма > 1 ГБ — самые старые удаляются
  [string]$IncidentDir = 'C:\ProgramData\FUJION\guard_incidents'   # сбои: копия журнала + снимок датчиков; НЕ удаляется никогда
)
$ErrorActionPreference = 'Continue'
$Sim = [bool]($DryRun -or ($Replay -and -not $Live))       # true — действия только в журнал
$inv = [Globalization.CultureInfo]::InvariantCulture

# --- пороги (раздел 12 блокнота; ступень 2 = пороги Алексея) ---
$T = @{
  SocketWarn = 85;  SocketReliefOff = 90; SocketOff = 95
  SocketCheckSec = 5
  TctlWarn   = 85;  TctlOff   = 96
  GpuWarn    = 90;  GpuOff    = 96
  V12Warn    = 11.0; V12Off   = 10.65
  NeedTemp   = 3;    NeedVolt = 2      # замеров подряд
  EscalateSec = 20                     # затяжная тревога Tctl/GPU/+12V; сокет выключает только SocketOff
  StaleSec    = 45                     # LHM молчит дольше — тревога (короткие провалы под нагрузкой — норма, 30.09)
}
$StressProcs = 'occt','occtbenchmark','furmark','furmark_gui','prime95','p95','aida64','y-cruncher','linpack','heavyload'

function Write-Log([string]$m) {
  $line = '{0}  {1}' -f (Get-Date -Format 's'), $m
  if ($Replay) { Write-Output $line }
  try { Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8 } catch {}
}
# журнал > 5 МБ → guard_logs\guard_<дата>.log; сумма архива > 1 ГБ → удалить самые старые (решение Алексея 27.09)
function Step-LogRotate() {
  try {
    $fi = Get-Item -LiteralPath $LogPath -ErrorAction Stop
    if ($fi.Length -gt 5MB) {
      New-Item -ItemType Directory -Force $ArchiveDir | Out-Null
      Move-Item -LiteralPath $LogPath -Destination (Join-Path $ArchiveDir ('guard_' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '.log'))
      $old = @(Get-ChildItem -LiteralPath $ArchiveDir -Filter 'guard_*.log' | Sort-Object LastWriteTime)
      $sum = ($old | Measure-Object Length -Sum).Sum
      foreach ($o in $old) { if ($sum -le 1GB) { break }; $sum -= $o.Length; [IO.File]::Delete($o.FullName); Write-Log "архив журналов > 1 ГБ: удалён $($o.Name)" }
    }
  } catch {}
}
# сбой → отдельная папка, которую ничто не трогает: журнал, последние архивы, снимок LHM и nvidia-smi, причина
function Save-Incident([string]$kind, [string]$why, [bool]$Quick = $false) {
  if ($Sim) { Write-Log "  (dry-run: архив сбоя $kind не создан)"; return }
  try {
    $d = Join-Path $IncidentDir ((Get-Date -Format 'yyyy-MM-dd_HHmmss') + '_' + $kind)
    New-Item -ItemType Directory -Force $d | Out-Null
    Set-Content -LiteralPath "$d\reason.txt" -Value ("{0}`r`n{1}" -f (Get-Date -Format s), $why) -Encoding UTF8
    if (Test-Path -LiteralPath $LogPath) { Copy-Item -LiteralPath $LogPath "$d\guard.log" }
    Get-ChildItem -LiteralPath $ArchiveDir -Filter 'guard_*.log' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 | Copy-Item -Destination $d
    if (-not $Quick) {
      try { (Invoke-WebRequest -Uri $LhmUrl -UseBasicParsing -TimeoutSec 3).Content | Set-Content -LiteralPath "$d\lhm_data.json" -Encoding UTF8 } catch {}
      try { $q = Invoke-Timed 'nvidia-smi.exe' '-q -d TEMPERATURE,POWER,CLOCK,PERFORMANCE' 8000; Set-Content -LiteralPath "$d\nvidia-smi.txt" -Value $(if ($null -ne $q) { $q } else { 'nvidia-smi не ответил за 8 с' }) -Encoding UTF8 } catch {}
    }
    Write-Log "  архив сбоя: $d"
  } catch { Write-Log "  архив сбоя не записан: $($_.Exception.Message)" }
}
function Send-Msg([string]$m) { if ($Sim) { Write-Log "  (msg) $m"; return }; try { & msg.exe * /time:120 $m } catch {} }
# запуск программы с таймаутом: вернуть stdout или $null (зависла — убита). Сторож не должен слепнуть из-за зависшего nvidia-smi.
function Invoke-Timed([string]$exe, [string]$cmdArgs, [int]$ms = 4000) {
  try {
    $psi = New-Object Diagnostics.ProcessStartInfo $exe, $cmdArgs
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true; $psi.CreateNoWindow = $true
    $p = [Diagnostics.Process]::Start($psi)
    $o = $p.StandardOutput.ReadToEndAsync()
    if (-not $p.WaitForExit($ms)) { try { $p.Kill() } catch {}; return $null }
    return $o.Result
  } catch { return $null }
}
function Parse-Num([string]$s) { $v = 0.0; if ([double]::TryParse(($s -replace '"',''), [Globalization.NumberStyles]::Float, $inv, [ref]$v)) { return $v } ; return $null }
# правдоподобность: всё вне диапазона — сбой датчика, не повод выключать
function Is-Temp($v) { return ($v -ne $null -and $v -gt 5 -and $v -lt 130) }
function Is-Volt($v) { return ($v -ne $null -and $v -gt 9.0 -and $v -lt 13.5) }

$script:hdrFile = ''; $script:cols = @{}
function Read-Header([string]$file) {
  $h = [IO.File]::ReadLines($file) | Select-Object -First 1
  $n = ($h -replace '^\uFEFF','') -split ','
  $c = @{ Socket = @(); Tctl = @(); Gpu = @(); V12 = @() }
  for ($i = 0; $i -lt $n.Count; $i++) {
    $x = $n[$i].Trim('"')
    if ($x -eq 'ЦП [°C]') { $c.Socket += $i }
    elseif ($x -eq 'ЦП (Tctl) [°C]') { $c.Tctl += $i }
    elseif ($x -eq 'Температура ГП [°C]') { $c.Gpu += $i }
    elseif ($x -eq '+12V [В]' -or $x -like 'GPU 8-pin * Входное напряжение `[В`]') { $c.V12 += $i }
  }
  $script:cols = $c; $script:hdrFile = $file
  Write-Log ("датчики: сокет[{0}] Tctl[{1}] GPU[{2}] 12V[{3}] <- {4}" -f ($c.Socket -join ','), ($c.Tctl -join ','), ($c.Gpu -join ','), ($c.V12 -join ','), (Split-Path $file -Leaf))
}
function Read-LastLine([string]$file) {
  $fs = [IO.File]::Open($file, 'Open', 'Read', 'ReadWrite, Delete')
  try {
    $len = $fs.Length; $take = [Math]::Min(32768, $len); $fs.Seek(-$take, 'End') | Out-Null
    $buf = New-Object byte[] $take; [void]$fs.Read($buf, 0, $take)
    $txt = [Text.Encoding]::UTF8.GetString($buf).TrimEnd("`r","`n")
    return ($txt -split "`r?`n")[-1]
  } finally { $fs.Close() }
}
function Get-Sample([string]$line) {
  $f = $line -split ','
  $pick = { param($idx) $idx | ForEach-Object { Parse-Num $f[$_] } }
  return @{
    Socket = @(& $pick $script:cols.Socket | Where-Object { Is-Temp $_ })
    Tctl   = @(& $pick $script:cols.Tctl   | Where-Object { Is-Temp $_ })
    Gpu    = @(& $pick $script:cols.Gpu    | Where-Object { Is-Temp $_ })
    V12    = @(& $pick $script:cols.V12    | Where-Object { Is-Volt $_ })
  }
}
function Get-LhmSample() {
  # LibreHardwareMonitor: сокет = IT8721F Temperature #1, +12V = voltage/0 × K12, видеокарты = GPU Core обеих NVIDIA.
  $j = Invoke-RestMethod -Uri $LhmUrl -TimeoutSec 5
  $v = @{}
  $names = @{}
  $walk = $null; $walk = { param($x) if ($x.SensorId) { $v[$x.SensorId] = $x.Value }; if ($x.HardwareId -match '^/gpu-nvidia/\d+$') { $names[$x.HardwareId] = ($x.Text -replace 'NVIDIA |GeForce |\s*\(.*\)','') }; foreach ($c in $x.Children) { & $walk $c } }
  & $walk $j
  $num = { param($s) Parse-Num (("$s" -replace ',', '.') -replace '[^\d\.\-]', '') }
  $sock = & $num $v['/lpc/it8721f/0/temperature/0']
  $raw12 = & $num $v['/lpc/it8721f/0/voltage/0']
  $gk = @($v.Keys | Where-Object { $_ -match '^/gpu-nvidia/\d+/temperature/0$' } | Sort-Object)
  $gpu = @($gk | ForEach-Object { & $num $v[$_] })
  $gtxt = @($gk | ForEach-Object { $h = $_ -replace '/temperature/0$',''; '{0} {1}' -f $(if ($names[$h]) { $names[$h] } else { $h }), (& $num $v[$_]) }) -join ' / '
  return @{
    Socket = @($sock | Where-Object { Is-Temp $_ })
    Tctl   = @()
    Gpu    = @($gpu | Where-Object { Is-Temp $_ })
    V12    = @(@($(if ($raw12 -ne $null) { [Math]::Round($raw12 * $K12, 3) })) | Where-Object { Is-Volt $_ })
    GpuTxt = $gtxt
  }
}
function Get-NvGpu() {
  $o = Invoke-Timed 'nvidia-smi.exe' '--query-gpu=temperature.gpu --format=csv,noheader,nounits' 4000
  if ($null -eq $o) { return @() }
  try { return @($o -split "`r?`n" | Where-Object { $_ } | ForEach-Object { Parse-Num $_ } | Where-Object { Is-Temp $_ }) } catch { return @() }
}

$cnt = @{}; $state = @{ Stage1At = $null; EscalateAt = $null; Off = $false; Stale = $false; SocketRelief = $false; SocketShutdown = $false; SocketCheckAt = $null; SocketChecks = 0 }
function Bump([string]$k, [bool]$cond) { if ($cond) { $cnt[$k] = 1 + [int]$cnt[$k] } else { $cnt[$k] = 0 }; return [int]$cnt[$k] }
function Max0($a) { if ($a.Count) { return ($a | Measure-Object -Maximum).Maximum } else { return $null } }
function Min0($a) { if ($a.Count) { return ($a | Measure-Object -Minimum).Minimum } else { return $null } }

function Invoke-Stage1([string]$why, [bool]$Timed = $true) {
  if ($state.Stage1At) { return }
  $state.Stage1At = Get-Date
  $killed = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $StressProcs -contains $_.ProcessName.ToLower() })
  if (-not $Sim) {
    $killed | Stop-Process -Force -ErrorAction SilentlyContinue
    try { Set-Content -LiteralPath $FlagPath -Value ("{0}  {1}" -f (Get-Date -Format s), $why) -Encoding UTF8 } catch { Write-Log "флаг WSL не записан: $($_.Exception.Message)" }
  }
  Write-Log ("СТУПЕНЬ 1: $why | стресс-тесты {0}: {1} | флаг WSL {2}" -f $(if ($Sim) {'(не трогаю, dry-run)'} else {'закрыты'}), (($killed | ForEach-Object ProcessName) -join ','), $(if ($Sim) {'(dry-run)'} else {'записан'}))
  Save-Incident 'stage1' $why -Quick (-not $Timed)
  $next = if ($Timed) { "Если за $($T.EscalateSec) с не придёт в норму — ПК выключится." } else { "По сокету: выключение при $($T.SocketReliefOff) °C после разгрузки или при $($T.SocketOff) °C безусловно; отмена при остывании ниже $($T.SocketWarn) °C." }
  Send-Msg "FUJION guard: $why. Стресс-тесты и нейросети в WSL закрыты. $next"
}
function Invoke-Stage2([string]$why, [bool]$SocketOnly = $false) {
  if ($state.Off) {
    if ($state.SocketShutdown -and -not $SocketOnly) {
      $state.SocketShutdown = $false; $state.SocketCheckAt = $null
      Write-Log "дополнительная авария: $why; отмена выключения по остыванию сокета запрещена"
    }
    return
  }
  $state.Off = $true
  $state.SocketShutdown = $SocketOnly
  $state.SocketChecks = 1
  $state.SocketCheckAt = if ($SocketOnly) { (Get-Date).AddSeconds($T.SocketCheckSec) } else { $null }
  Write-Log "СТУПЕНЬ 2 — ВЫКЛЮЧЕНИЕ: $why"
  if (-not $Sim) {
    & shutdown.exe /s /f /t $ShutdownDelaySec /c "FUJION guard: $why"
    $shutdownCode = $LASTEXITCODE
    if ($shutdownCode -ne 0) { $state.SocketShutdown = $false; $state.SocketCheckAt = $null }
    Write-Log "  shutdown /s /f /t $ShutdownDelaySec выполнен, код $shutdownCode"
  }
  else { Write-Log "  (dry-run: shutdown /s /f /t $ShutdownDelaySec НЕ выполнен)" }
  Save-Incident 'stage2' $why -Quick $SocketOnly
  $cancel = if ($SocketOnly) { " Отмена только при температуре сокета ниже $($T.SocketWarn) °C." } else { '' }
  Send-Msg "FUJION guard: $why. ВЫКЛЮЧАЮ ПК через $ShutdownDelaySec секунд.$cancel"
}
function Cancel-SocketShutdown {
  if (-not $state.SocketShutdown) { return }
  if (-not $Sim) {
    & shutdown.exe /a
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 1116) { Write-Log "отменить выключение не удалось: код $LASTEXITCODE"; return }
  }
  Write-Log "выключение отменено: сокет остыл ниже $($T.SocketWarn) °C"
  Send-Msg "FUJION guard: сокет остыл ниже $($T.SocketWarn) °C, выключение отменено."
  $state.Off = $false; $state.SocketShutdown = $false; $state.SocketRelief = $false; $state.SocketCheckAt = $null; $state.SocketChecks = 0
}
function Get-GuardSleepMs {
  if ($state.SocketShutdown -and $state.SocketCheckAt) {
    return [int][Math]::Max(1, [Math]::Min($IntervalMs, [Math]::Ceiling(($state.SocketCheckAt - (Get-Date)).TotalMilliseconds)))
  }
  return $IntervalMs
}
function Evaluate($s, $nv) {
  $sock = Max0 $s.Socket; $tctl = Max0 $s.Tctl; $gpu = Max0 (@($s.Gpu) + @($nv)); $v12 = Min0 $s.V12
  $o = @()
  if ($tctl -ne $null -and (Bump 'tOff' ($tctl -ge $T.TctlOff))   -ge $T.NeedTemp) { $o += "CPU Tctl $tctl °C" }
  if ($gpu  -ne $null -and (Bump 'gOff' ($gpu  -ge $T.GpuOff))    -ge $T.NeedTemp) { $o += "видеокарта $gpu °C" }
  if ($v12  -ne $null -and (Bump 'vOff' ($v12  -lt $T.V12Off))    -ge $T.NeedVolt) { $o += "+12V $v12 В" }
  if ($o.Count) { Invoke-Stage2 ($o -join ', '); return }
  if ($sock -ne $null -and $sock -lt $T.SocketWarn) {
    $state.SocketRelief = $false
    Cancel-SocketShutdown
  }
  if ($state.SocketShutdown -and (Get-Date) -ge $state.SocketCheckAt) {
    $state.SocketChecks++
    Write-Log "контроль сокета $($state.SocketChecks): $sock °C; отмена только ниже $($T.SocketWarn) °C"
    $state.SocketCheckAt = $state.SocketCheckAt.AddSeconds($T.SocketCheckSec)
  }
  if (-not $state.Off -and $sock -ne $null -and ($sock -ge $T.SocketOff -or ($state.SocketRelief -and $sock -ge $T.SocketReliefOff))) {
    Invoke-Stage1 "сокет $sock °C" $false
    $state.SocketRelief = $true
    Invoke-Stage2 "сокет $sock °C" $true
    return
  }
  $w = @(); $timed = @()
  if ($sock -ne $null -and $sock -ge $T.SocketWarn) { $w += "сокет $sock °C"; $state.SocketRelief = $true }
  if ($tctl -ne $null -and (Bump 'tW' ($tctl -ge $T.TctlWarn))   -ge $T.NeedTemp) { $timed += "CPU Tctl $tctl °C" }
  if ($gpu  -ne $null -and (Bump 'gW' ($gpu  -ge $T.GpuWarn))    -ge $T.NeedTemp) { $timed += "видеокарта $gpu °C" }
  if ($v12  -ne $null -and (Bump 'vW' ($v12  -lt $T.V12Warn))    -ge $T.NeedVolt) { $timed += "+12V $v12 В" }
  $w += $timed
  if (-not $timed.Count) { $state.EscalateAt = $null; $cnt['esc'] = 0 }
  if ($w.Count) {
    $alreadyWarned = [bool]$state.Stage1At
    Invoke-Stage1 ($w -join ', ') ($timed.Count -gt 0)
    if ($timed.Count) {
      if (-not $state.EscalateAt) {
        $state.EscalateAt = Get-Date
        if ($alreadyWarned) {
          $reason = $timed -join ', '
          Write-Log "дополнительная тревога: $reason; отсчёт $($T.EscalateSec) с"
          Send-Msg "FUJION guard: $reason. Если за $($T.EscalateSec) с не придёт в норму — ПК выключится."
        }
      }
      if (((Get-Date) - $state.EscalateAt).TotalSeconds -ge $T.EscalateSec -and -not $Replay) { Invoke-Stage2 ("не пришло в норму за $($T.EscalateSec) с: " + ($timed -join ', ')) }
      if ($Replay) { $cnt['esc'] = 1 + [int]$cnt['esc']; if ($cnt['esc'] -ge ($T.EscalateSec / 2)) { Invoke-Stage2 ("не пришло в норму за $($T.EscalateSec) с: " + ($timed -join ', ')) } }
    }
  } else {
    if ($state.Stage1At) {
      Write-Log 'норма восстановлена'
      $state.Stage1At = $null; $cnt['esc'] = 0
      # >>> FIX 1: убираем флаг WSL при восстановлении — иначе fujion-relief остаётся «в аварии» навсегда.
      if (-not $Sim) {
        try { Remove-Item -LiteralPath $FlagPath -Force -ErrorAction Stop; Write-Log "  флаг WSL снят: $FlagPath" }
        catch { Write-Log "  флаг WSL не снят: $($_.Exception.Message)" }
      }
    }
  }
}

# ===== Replay (тесты) =====
if ($Replay) {
  Read-Header $Replay
  $i = 0
  foreach ($line in ([IO.File]::ReadLines($Replay) | Select-Object -Skip 1)) { $i++; if ($state.Off) { break }; Evaluate (Get-Sample $line) @(); if ($ReplayDelayMs) { [Threading.Thread]::Sleep($ReplayDelayMs) } }
  Write-Log "replay: обработано строк $i, выключение=$($state.Off)"
  return
}

# ===== Боевой цикл =====
Write-Log ("старт guard{0}, пороги: сокет {1}/{2} после разгрузки/{3} безусловно, Tctl {4}/{5}, GPU {6}/{7}, +12V {8}/{9}" -f $(if ($DryRun) {' (DRY-RUN)'}), $T.SocketWarn, $T.SocketReliefOff, $T.SocketOff, $T.TctlWarn, $T.TctlOff, $T.GpuWarn, $T.GpuOff, $T.V12Warn, $T.V12Off)

# >>> FIX 2: при старте убираем осиротевший флаг от прошлого запуска (падение / перезагрузка / отменённый shutdown).
# Если сторож только что поднялся, а на диске лежит флаг «аварии» — он заведомо устарел, иначе ЦУП снова покажет
# «аварийную разгрузку» ещё до первого опроса датчиков. После снятия guard снова может писать флаг штатно.
if (-not $Sim -and (Test-Path -LiteralPath $FlagPath)) {
  try {
    Remove-Item -LiteralPath $FlagPath -Force -ErrorAction Stop
    Write-Log "очистка: удалён осиротевший флаг WSL от прошлого запуска ($FlagPath)"
  } catch {
    Write-Log "очистка: флаг WSL не удалён: $($_.Exception.Message)"
  }
}

$tick = 0
if ($Source -eq 'lhm') { Write-Log "источник: LibreHardwareMonitor $LhmUrl (K12=$K12)" }
$started = Get-Date; $lastBeat = Get-Date '2000-01-01'; $lastOk = Get-Date; $miss = 0; $firstFail = $null; $lastLoop = Get-Date
while ($true) {
  $tick++
  $gap = ((Get-Date) - $lastLoop).TotalSeconds; $lastLoop = Get-Date
  if ($gap -gt 20) { Write-Log ('простой цикла сторожа {0:N0} с (система под нагрузкой?) — датчики эти секунды не опрашивались' -f $gap) }   # честная запись вместо ложного «LHM молчит»
  if ($Source -eq 'lhm') {
    $nv = if ($tick % 3 -eq 0) { Get-NvGpu } else { @() }
    $s = $null; try { $s = Get-LhmSample } catch {}
    if ($s -and ($s.Socket.Count -or $s.V12.Count)) {
      $lastOk = Get-Date; $firstFail = $null
      if ($state.Stale) { Write-Log 'LHM отвечает'; $state.Stale = $false }
      Evaluate $s $nv
      if (((Get-Date) - $lastBeat).TotalSeconds -ge $HeartbeatSec) { $lastBeat = Get-Date; Step-LogRotate; Write-Log ('пульс: сокет {0} °C, +12V {1} В, GPU {2} °C{3}' -f ($s.Socket -join '/'), ($s.V12 -join '/'), $s.GpuTxt, $(if ($miss) { ", пропусков LHM $miss" })); $miss = 0 }
    } else {
      # первые 5 минут после старта (загрузка ПК, LHM ещё не поднялся при входе) — не пугать сообщением
      $grace = ((Get-Date) - $started).TotalSeconds -lt 300
      $miss++; if (-not $firstFail) { $firstFail = Get-Date }
      if (-not $state.Stale -and -not $grace -and ((Get-Date) - $firstFail).TotalSeconds -ge $T.StaleSec) { $state.Stale = $true; Write-Log 'НЕТ ДАННЫХ LHM — сокет/+12V не под наблюдением, видеокарты — через nvidia-smi'; Save-Incident 'sensors' 'LHM не отвечает'; Send-Msg 'FUJION guard: LibreHardwareMonitor не отвечает — сокет и +12V без контроля.' }
      if ($nv.Count) { Evaluate @{ Socket=@(); Tctl=@(); Gpu=@(); V12=@() } $nv }
    }
    [Threading.Thread]::Sleep((Get-GuardSleepMs)); continue
  }
  $csv = Get-ChildItem -LiteralPath $CsvDir -Filter *.csv -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
  $nv = if ($tick % 3 -eq 0) { Get-NvGpu } else { @() }
  if ($csv -and ((Get-Date) - $csv.LastWriteTime).TotalSeconds -lt $T.StaleSec) {
    if ($state.Stale) { Write-Log 'датчики HWiNFO снова пишутся'; $state.Stale = $false }
    if ($csv.FullName -ne $script:hdrFile) { Read-Header $csv.FullName }
    try { Evaluate (Get-Sample (Read-LastLine $csv.FullName)) $nv } catch { Write-Log "ошибка чтения: $($_.Exception.Message)" }
  } else {
    if (-not $state.Stale) { $state.Stale = $true; Write-Log 'НЕТ СВЕЖИХ ДАННЫХ HWiNFO — CPU/+12V не под наблюдением, видеокарты — через nvidia-smi'; Send-Msg 'FUJION guard: HWiNFO не пишет журнал — сокет и +12V без контроля. Запусти HWiNFO.' }
    if ($nv.Count) { Evaluate @{ Socket=@(); Tctl=@(); Gpu=@(); V12=@() } $nv }
  }
  [Threading.Thread]::Sleep((Get-GuardSleepMs))
}
