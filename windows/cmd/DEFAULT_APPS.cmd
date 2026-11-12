@echo off
chcp 65001 >nul
title FUJION: программы по умолчанию
rem Без прав администратора. Повторно применяет ассоциации файлов (если Windows их сбросила).
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\default_apps_apply.ps1"
echo.
echo .pdf назначается вручную: Параметры - Приложения - Приложения по умолчанию - Выбор по типу файла - .pdf - SumatraPDF
pause