@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)

set "T=C:\Program Files\Tor Browser\Browser\TorBrowser\Data"
set "LOG=%~dp0logs\torbrowser_fix.log"
if not exist "%~dp0logs" mkdir "%~dp0logs"

echo Tor Browser: даю группе Пользователи запись в папку Data
echo [1/3] Права ДО:
icacls "%T%" > "%LOG%" 2>&1
icacls "%T%"
echo.
echo [2/3] Выдаю Modify (только Data, с наследованием):
icacls "%T%" /grant *S-1-5-32-545:(OI)(CI)M /T /C >> "%LOG%" 2>&1
if errorlevel 1 (echo ОШИБКА, см. %LOG%) else (echo готово)
echo.
echo [3/3] Права ПОСЛЕ:
icacls "%T%"
icacls "%T%" >> "%LOG%" 2>&1
echo.
echo Дальше: запусти Tor Browser. Если всплывёт simplewall — разреши firefox.exe и tor.exe.
echo Лог: %LOG%
pause
