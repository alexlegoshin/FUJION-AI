@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: битые ярлыки FUJION (шаг 39)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\39_startmenu_fixlinks.ps1"
pause
