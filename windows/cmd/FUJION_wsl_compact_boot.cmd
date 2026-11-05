@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION - сжатие диска WSL при каждом старте
echo.
echo   Задача \FUJION\WSL compact: при каждом старте Windows, пока WSL не запущена, сжимает C:\WSL\Ubuntu-24.04\ext4.vhdx
echo   (возвращает на C: место, освобождённое внутри WSL). Вход в систему и ЦУП ждут конца сжатия.
echo   Сейчас WSL работает — пробный запуск только запишет «пропущено». Настоящее сжатие — со следующего включения ПК.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\23_wsl_compact_boot.ps1"
echo.
echo   Журнал задачи: C:\ProgramData\FUJION\wsl_compact.log
echo   Убрать задачу: Планировщик заданий - FUJION - WSL compact - Удалить
pause
