# Запуск программы на GTX 960 (02.10, идея Алексея: освободить TITAN X под модели).
# Для Chromium/Electron: флаг --use-adapter-luid=<старшая>,<младшая> — GPU-процесс программы
# идёт на нужную карту (проверено на Edge: 66 МБ на GTX 960). LUID карты МЕНЯЕТСЯ после каждой перезагрузки — ищется при запуске:
# имя карты в HKLM\SOFTWARE\Microsoft\DirectX (AdapterLuid) + сверка с живыми счётчиками «GPU Adapter Memory». Карта не найдена —
# программа запускается как есть: она не должна перестать открываться из-за обёртки. Журнал — _outside\logs\gpu960.log.
# gpu960.ps1 <exe> [аргументы программы...]       (из ярлыков — через run_hidden.vbs, без мелькания консоли)
param([Parameter(Mandatory)][string]$Exe, [Parameter(ValueFromRemainingArguments)][string[]]$Rest)
$Gpu = 'GTX 960'
$log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\gpu960.log'
function Log($m) { try { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m) } catch {} }

function Get-GpuLuid([string]$name) {
    $live = @{}
    try {
        (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples | % {
            if ($_.InstanceName -match 'luid_0x([0-9a-f]+)_0x([0-9a-f]+)') { $live[([Convert]::ToUInt64($Matches[1], 16) -shl 32) + [Convert]::ToUInt64($Matches[2], 16)] = 1 }
        }
    } catch {}
    foreach ($k in Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\DirectX' -ErrorAction SilentlyContinue) {
        $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
        if ($p.Description -like "*$name*" -and $p.AdapterLuid) {
            $l = [uint64]$p.AdapterLuid
            if ($l -ne 0 -and ($live.Count -eq 0 -or $live.ContainsKey($l))) { return $l }
        }
    }
    return $null
}

function Quote-Argument([string]$value) {
    if ($value -and $value -notmatch '[\s"]') { return $value }
    $escaped = [regex]::Replace($value, '(\\*)"', '$1$1\"')
    return '"' + [regex]::Replace($escaped, '(\\+)$', '$1$1') + '"'
}

function Join-Arguments([string[]]$values) {
    return ($values | ForEach-Object { Quote-Argument $_ }) -join ' '
}

function Initialize-GraphicsLaunch {
    if ('FujionGraphicsLaunch' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class FujionGraphicsLaunch {
    [ComImport, Guid("2E941141-7F97-4756-BA1D-9DECDE894A3D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IActivationManager {
        [PreserveSig]
        int ActivateApplication([MarshalAs(UnmanagedType.LPWStr)] string appId,
            [MarshalAs(UnmanagedType.LPWStr)] string arguments, uint options, out uint pid);
    }

    public static void Activate(string appId, string arguments) {
        var type = Type.GetTypeFromCLSID(new Guid("45BA127D-10A8-46EA-8AB7-56EA9078943C"));
        var manager = (IActivationManager)Activator.CreateInstance(type);
        try {
            uint pid;
            Marshal.ThrowExceptionForHR(manager.ActivateApplication(appId, arguments, 2, out pid));
        }
        finally { Marshal.ReleaseComObject(manager); }
    }

    [DllImport("dxgi.dll")]
    static extern int CreateDXGIFactory1(ref Guid iid, out IntPtr factory);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    delegate int EnumAdapters(IntPtr factory, uint index, out IntPtr adapter);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    delegate int GetDescription(IntPtr adapter, out AdapterDescription description);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct AdapterDescription {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Name;
        public uint Vendor, Device, Subsystem, Revision;
        public UIntPtr DedicatedVideo, DedicatedSystem, SharedSystem;
        public ulong Luid;
    }

    static Delegate Method(IntPtr target, int index, Type type) {
        IntPtr vtable = Marshal.ReadIntPtr(target);
        return Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vtable, index * IntPtr.Size), type);
    }

    public static int AdapterIndex(ulong luid) {
        Guid iid = new Guid("770aae78-f26f-4dba-a829-253c83d1b387");
        IntPtr factory;
        Marshal.ThrowExceptionForHR(CreateDXGIFactory1(ref iid, out factory));
        try {
            var enumerate = (EnumAdapters)Method(factory, 12, typeof(EnumAdapters));
            for (uint index = 0; ; ++index) {
                IntPtr adapter;
                if (enumerate(factory, index, out adapter) != 0) return -1;
                try {
                    var describe = (GetDescription)Method(adapter, 8, typeof(GetDescription));
                    AdapterDescription info;
                    if (describe(adapter, out info) == 0 && info.Luid == luid) return (int)index;
                } finally { Marshal.Release(adapter); }
            }
        } finally { Marshal.Release(factory); }
    }
}
'@ -ErrorAction Stop
}

$appArgs = @($Rest | Where-Object { $null -ne $_ })
$luid = Get-GpuLuid $Gpu
$flag = $null
if ($luid) {
    $flag = '--use-adapter-luid={0},{1}' -f ([int64]($luid -shr 32)), ([int64]($luid -band 0xFFFFFFFF))
} else {
    Log "$([IO.Path]::GetFileName($Exe)): карта '$Gpu' не найдена — запуск без флага"
}

if ($Exe.StartsWith('app:', [StringComparison]::OrdinalIgnoreCase)) {
    $appId = $Exe.Substring(4)
    if ($flag) { $appArgs = @($flag) + $appArgs }
    Initialize-GraphicsLaunch
    try {
        [FujionGraphicsLaunch]::Activate($appId, (Join-Arguments $appArgs))
    } catch {
        Log "$appId : $($_.Exception.Message)"
        throw
    }
    Log "$appId : $flag"
    return
}

$name = [IO.Path]::GetFileName($Exe)
$launch = [Diagnostics.ProcessStartInfo]::new($Exe)
$launch.WorkingDirectory = Split-Path -LiteralPath $Exe
if ($flag) {
    switch ($name) {
        { $_ -in 'DigUp.exe', 'PDFLauncher.exe', 'pdfeditor.exe', 'ImageGlass.exe' } {
            $launch.UseShellExecute = $false
            $key = 'WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'
            $existing = $launch.EnvironmentVariables[$key] -replace '(?:^|\s)--use-adapter-luid=[^\s]+', ''
            $launch.EnvironmentVariables[$key] = "$existing $flag".Trim()
        }
        'Happ.exe' {
            Initialize-GraphicsLaunch
            $index = [FujionGraphicsLaunch]::AdapterIndex($luid)
            if ($index -ge 0) {
                $launch.UseShellExecute = $false
                $launch.EnvironmentVariables['QSG_RHI_BACKEND'] = 'd3d11'
                $launch.EnvironmentVariables['QT_D3D_ADAPTER_INDEX'] = [string]$index
                Log "$name : Qt D3D adapter $index"
            }
        }
        'Discord.exe' {
            $updater = Join-Path $launch.WorkingDirectory 'Update.exe'
            if (Test-Path -LiteralPath $updater -PathType Leaf) {
                $launch.FileName = $updater
                $appArgs = @('--processStart', $name, '--process-start-args', (Join-Arguments (@($flag) + $appArgs)))
            } else {
                $appArgs = @($flag) + $appArgs
            }
        }
        default { $appArgs = @($flag) + $appArgs }
    }
    Log "$name : $flag"
}
$launch.Arguments = Join-Arguments $appArgs
$process = [Diagnostics.Process]::Start($launch)
if ($process) { $process.Dispose() }
