@echo off
chcp 65001 >nul
rem Сборка заставки ЦУП: csc из .NET Framework 4.x (есть в Windows 10). Исходник FujionSplash.cs, картинка cup_banner.png рядом с exe.
cd /d "%~dp0"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /win32icon:"..\..\icons\fujion_cup.ico" /r:System.Windows.Forms.dll /r:System.Drawing.dll /out:FujionSplash.exe FujionSplash.cs
