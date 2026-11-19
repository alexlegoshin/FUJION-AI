param([Parameter(Mandatory=$true)][string]$Payload)
$ErrorActionPreference = 'Stop'
$j = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Payload)) | ConvertFrom-Json
$path = [IO.Path]::GetFullPath([string]$j.path)
$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(10)
if ($j.op -eq 'delete') {
    if (-not [IO.File]::Exists($path)) { throw 'File does not exist' }
    Add-Type -AssemblyName Microsoft.VisualBasic
    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($path, 'OnlyErrorDialogs', 'SendToRecycleBin', 'ThrowException')
    $item = @($bin.Items() | Where-Object {
        $_.ExtendedProperty('System.Recycle.DeletedFrom') -eq [IO.Path]::GetDirectoryName($path) -and $_.Name -eq [IO.Path]::GetFileName($path)
    } | Sort-Object { $_.ExtendedProperty('System.Recycle.DateDeleted') } -Descending) | Select-Object -First 1
    if (-not $item) { throw 'Recycle Bin item not found; check Windows Recycle Bin manually' }
    @{ok=$true; recycled=$item.Path} | ConvertTo-Json -Compress
} elseif ($j.op -eq 'restore') {
    if ([IO.File]::Exists($path)) { throw 'Destination exists; refusing overwrite' }
    $item = @($bin.Items() | Where-Object { $_.Path -eq [string]$j.recycled }) | Select-Object -First 1
    if (-not $item) { throw 'Item no longer in Windows Recycle Bin' }
    $item.InvokeVerb('undelete')
    for ($i=0; $i -lt 30 -and -not [IO.File]::Exists($path); $i++) { Start-Sleep -Milliseconds 100 }
    if (-not [IO.File]::Exists($path)) { throw 'Restore not completed; use Windows Recycle Bin' }
    @{ok=$true} | ConvertTo-Json -Compress
} else { throw 'Unknown operation' }
