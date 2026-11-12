@echo off
chcp 65001 >nul
title FUJION: A2 - диск моделей на D:
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo  [1/1] Диск моделей D:\WSL\models.vhdx (до 190 ГБ, ext4) + задача подключения без UAC ...
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\15_models_disk.ps1"
echo.
pause