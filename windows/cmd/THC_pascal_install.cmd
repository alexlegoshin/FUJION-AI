@echo off
chcp 65001 >nul
title Установка Lazarus 4.8 и PascalABC.NET 4.0.1 Beta в E:\Programs
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\28_pascal_install.ps1"
echo.
echo Журнал: F:\Documents\Agents_Utilities\Claude Code\_outside\logs\28_pascal_install.log
echo PATH допишет Claude после установки.
pause
