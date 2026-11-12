@chcp 65001 >nul
@echo off
rem Сбор CoreCon 12 для AppDeploy 8.1 (FUJION, 09.11). Запускать на ВТОРОМ ПК (где WPAD 8.1 работает), с флешки.
rem Только КОПИРУЕТ на флешку, на том ПК ничего не меняет.
rem AppDeploy 8.1 ищет сборки версии 12.0.0.0: SmartDevice.Connectivity, .Connectivity.Interface,
rem .ConnectivityWrapper.11, .ConnectivityWrapper.12, .MultiTargeting.Connectivity (+ нативные файлы CoreCon\12.0).
set "OUT=%~dp0corecon12"
mkdir "%OUT%" 2>nul
echo [1/3] Phone Tools (CoreCon и др.)
robocopy "%CommonProgramFiles(x86)%\Microsoft Shared\Phone Tools" "%OUT%\Phone Tools" /E /R:1 /W:1 /NP /NFL /NDL
echo [2/3] GAC: Microsoft.SmartDevice.* и Microsoft.Phone.Tools.*
for %%G in (GAC_MSIL GAC_32 GAC_64) do (
  for /d %%D in ("%WINDIR%\Microsoft.NET\assembly\%%G\Microsoft.SmartDevice.*" "%WINDIR%\Microsoft.NET\assembly\%%G\Microsoft.Phone.Tools.*") do (
    robocopy "%%D" "%OUT%\GAC\%%G\%%~nxD" /E /R:1 /W:1 /NP /NFL /NDL >nul
  )
)
echo [3/3] опись
dir /s /b "%OUT%" > "%OUT%\_list.txt"
reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall" /s /f "CoreCon" > "%OUT%\_uninstall_corecon.txt" 2>&1
reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall" /s /f "Phone" > "%OUT%\_uninstall_phone.txt" 2>&1
echo.
echo Готово: %OUT%
pause
