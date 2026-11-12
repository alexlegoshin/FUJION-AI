@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: эмулятор Windows Phone 8.1 (шаг 34)
echo Запускаю эмулятор WP 8.1 1080p 6 inch. Окно этой консоли 90 с следит, чтобы не появился внешний сетевой коммутатор.
echo Если эмулятор спросит про подключение к интернету - отвечай НЕТ.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\34_wp_emulator_run.ps1"
echo.
pause
