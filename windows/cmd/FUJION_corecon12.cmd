@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: шаг 43 — CoreCon 12 для WPAD 8.1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\43_corecon12.ps1"
echo.
echo Журнал: %~dp0logs\43_corecon12.log — напиши Claude «проверяй».
pause
