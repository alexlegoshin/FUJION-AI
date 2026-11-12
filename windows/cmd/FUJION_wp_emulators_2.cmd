@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: эмуляторы Windows Phone 8.1 (шаг 31, часть 2)
echo Ставлю эмуляторы WP 8.1 и проверяю Hyper-V и сеть.
echo Когда эмулятор спросит про подключение к сети или интернету - отвечай НЕТ.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\31_wp_emulators.ps1" -Part 2
echo.
echo Журнал: %~dp0logs\30_w10m\31_wp_emulators.log
pause
