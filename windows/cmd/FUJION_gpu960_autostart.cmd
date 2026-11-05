@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION - ярлыки на GTX 960 при каждом старте
echo.
echo   Задача \FUJION\GPU960 shortcuts: при каждом старте машины (через минуту) проверяет ярлыки «Пуска»
echo   Chrome, Edge, Zettlr, Dopamine и возвращает им запуск через обёртку на GTX 960, если обновление программы его сбросило.
echo   Сейчас же запустится один раз — починит ярлык Chrome.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\22_gpu960_autostart.ps1"
echo.
echo   Журнал задачи: C:\ProgramData\FUJION\gpu960_shortcuts.log
echo   Убрать задачу: Планировщик заданий - FUJION - GPU960 shortcuts - Удалить
pause
