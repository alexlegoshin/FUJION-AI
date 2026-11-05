# Какому UWP-пакету принадлежит SID вида S-1-15-2-… (записи simplewall): считаем SID для всех установленных пакетов и сравниваем.
param([string[]]$Sid = @('S-1-15-2-1609473798-1231923017-684268153-4268514328-882773646-2760585773-1760938157', 'S-1-15-2-536077884-713174666-1066051701-3219990555-339840825-1966734348-1611281757'))
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class Ac {
  [DllImport("userenv.dll", CharSet=CharSet.Unicode)] public static extern int DeriveAppContainerSidFromAppContainerName(string name, out IntPtr sid);
  [DllImport("advapi32.dll", CharSet=CharSet.Unicode)] public static extern bool ConvertSidToStringSid(IntPtr sid, out IntPtr str);
  [DllImport("advapi32.dll")] public static extern IntPtr FreeSid(IntPtr sid);
  public static string Of(string family) {
    IntPtr sid; if (DeriveAppContainerSidFromAppContainerName(family, out sid) != 0) return null;
    IntPtr s; string r = null; if (ConvertSidToStringSid(sid, out s)) { r = Marshal.PtrToStringUni(s); }
    FreeSid(sid); return r;
  }
}
'@
$map = @{}
Get-AppxPackage -ErrorAction SilentlyContinue | % { $s = [Ac]::Of($_.PackageFamilyName); if ($s) { $map[$s.ToUpper()] = "$($_.Name)  ($($_.PackageFamilyName))" } }
foreach ($s in $Sid) { "{0}`n   -> {1}" -f $s, $(if ($map[$s.ToUpper()]) { $map[$s.ToUpper()] } else { 'среди установленных пакетов не найден' }) }
