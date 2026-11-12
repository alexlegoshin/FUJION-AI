chcp 65001 >nul
@echo off
title FUJION: хвосты переезда (Claude должен быть закрыт)
echo Перед запуском закрой Claude (и в трее), Ableton, окна проводника и терминалы в папке FSCh.
echo Проводник в конце перезапустится сам.
echo.
pause
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\after_close.ps1"
echo.
echo Журнал: %~dp0logs\after_close.log
echo Можно снова запускать Claude.
pause
