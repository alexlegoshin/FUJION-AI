@echo off
chcp 65001 >nul
title FUJION: admin steps
rem ===== Самоповышение прав (единственное место, где без PowerShell никак) =====
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "O=F:\Documents\Agents_Utilities\Claude Code\_outside"
set "S=%O%\steps"
set "RUN=powershell -NoProfile -ExecutionPolicy Bypass -File"
if not exist "%O%\logs" mkdir "%O%\logs"
echo.
echo  [1/8] Установка программ: Dopamine, Pinta, Zettlr, Tad, DB Browser, TablePlus, F3D ...
%RUN% "%S%\1_install_apps.ps1"
echo  [2/8] Программы по умолчанию ...
%RUN% "%S%\2_default_apps.ps1"
echo  [3/8] Меню Пуск (English) ...
%RUN% "%S%\3_startmenu_en.ps1"
echo  [4/8] Аудит системы после установок ...
if exist "%O%\audit_report.txt" copy /y "%O%\audit_report.txt" "%O%\logs\audit_report_before.txt" >nul
%RUN% "%O%\audit.ps1"
copy /y "%O%\audit_report.txt" "%O%\logs\4_audit_report.txt" >nul
echo  [5/8] WSL: компоненты Windows + WSL 2.7.14 ...
%RUN% "%S%\5_wsl_features.ps1"
echo  [6/8] ImageGlass: тема Karton ...
%RUN% "%S%\6_imageglass_theme.ps1"
echo  [7/8] LibreHardwareMonitor: драйвер PawnIO + автозапуск ...
%RUN% "%S%\7_lhm.ps1"
echo  [8/8] Автоочистка Downloads (в Корзину, старше 14 дней) ...
%RUN% "%S%\8_downloads_cleanup.ps1"
echo.
echo ================= ИТОГИ =================
for %%f in (1_install_apps 2_default_apps 5_wsl_features 6_imageglass_theme 7_lhm 8_downloads_cleanup) do (
  echo --- %%f
  type "%O%\logs\%%f.log"
)
echo.
echo Готово. Логи: %O%\logs
echo Дальше: ПЕРЕЗАГРУЗИ ПК. После входа заработают программы по умолчанию,
echo потом запусти WSL_2_ubuntu.cmd (без админа).
pause