@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION - ярлыки на GTX 960
echo.
echo   Chrome, Edge, Zettlr и Dopamine в «Пуске» будут запускаться через обёртку на GTX 960.
echo   Старые ярлыки сохранятся в F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\gpu960_...
echo   Откат: FUJION_gpu960.cmd rollback
echo.
if /i "%~1"=="rollback" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\14_gpu960_shortcuts.ps1" -Rollback
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\14_gpu960_shortcuts.ps1"
)
echo.
echo   Журнал: %~dp0logs\14_gpu960_shortcuts.log
pause