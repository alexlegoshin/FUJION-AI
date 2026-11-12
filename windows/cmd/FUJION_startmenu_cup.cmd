chcp 65001 >nul
@echo off
rem Шаг 20: ярлыки «FUJION Control Center» и «FUJION Offline Chat» в «Пуск» → FUJION. Нужны права администратора.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\20_startmenu_fujion_cup.ps1"
echo.
echo Готово. Пуск → FUJION → FUJION Control Center.
pause
