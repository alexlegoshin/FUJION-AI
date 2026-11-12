@echo off
chcp 65001 >nul
title FUJION: сторож v2.1
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo  [1/1] Сторож v2.1: nvidia-smi с таймаутом, ложное "LHM не отвечает" после простоя цикла убрано ...
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\21_guard_v21.ps1"
echo.
echo Откат: копия предыдущей версии C:\ProgramData\FUJION\guard.ps1.v2.0 - вернуть поверх guard.ps1 и перезапустить задачу FUJION\Guard.
pause
