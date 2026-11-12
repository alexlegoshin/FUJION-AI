@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: инструменты Windows 10 Mobile (шаг 30)
echo Шаг 30: .NET 3.5, Windows 10 SDK, Build Tools 2019, WP SDK 8.1 / 8.0 / 7.1.
echo Нужна сеть (simplewall выключен). Займёт 30-60 минут, окна установщиков появятся по очереди.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\30_w10m_tools.ps1"
echo.
echo Журнал: %~dp0logs\30_w10m\30_w10m_tools.log
echo Если в итогах есть 3010 - перезагрузи ПК. simplewall можно включать обратно.
pause
