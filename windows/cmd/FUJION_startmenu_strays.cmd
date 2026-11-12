@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: «Пуск», лишнее в корне (шаг 38)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\38_startmenu_strays.ps1"
pause
