' FUJION CUP session without windows: runs FUJION_CUP.ps1 hidden (stack up, CUP window, wsl --shutdown when CUP is closed)
' 08.10: the loading splash goes FIRST (a small exe, ~0.25 s to show) - PowerShell alone takes ~1 s before it can draw anything
Set sh = CreateObject("WScript.Shell")
splash = "F:\Documents\Agents_Utilities\Claude Code\_outside\tools\splash\FujionSplash.exe"
If CreateObject("Scripting.FileSystemObject").FileExists(splash) Then sh.Run """" & splash & """", 1, False
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""F:\Documents\Agents_Utilities\Claude Code\_outside\tools\FUJION_CUP.ps1""", 0, False
