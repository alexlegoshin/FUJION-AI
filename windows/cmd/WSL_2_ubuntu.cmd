@echo off
chcp 65001 >nul
title FUJION: WSL part 2 - Ubuntu 24.04 in C:\WSL
rem Без прав администратора. Запускать ПОСЛЕ FUJION_admin.cmd и перезагрузки.
set "ROOTFS=F:\Documents\Agents_Utilities\Claude Code\_outside\installers\wsl\ubuntu-24.04-wsl.rootfs.tar.gz"
set "DEST=C:\WSL\Ubuntu-24.04"
set "LOG=F:\Documents\Agents_Utilities\Claude Code\_outside\logs\wsl_2_ubuntu.log"
wsl --version
if errorlevel 1 (
  echo WSL ещё не установлен или не было перезагрузки. Сначала FUJION_admin.cmd и перезагрузка.
  pause & exit /b 1
)
wsl -l -q | findstr /i "Ubuntu-24.04" >nul && (
  echo Ubuntu-24.04 уже есть - импорт пропускаю.
  goto user
)
if not exist "C:\WSL" mkdir "C:\WSL"
echo Импортирую Ubuntu 24.04 в %DEST% ...
wsl --import Ubuntu-24.04 "%DEST%" "%ROOTFS%" --version 2
if errorlevel 1 ( echo Импорт не удался. & pause & exit /b 1 )
wsl --set-default Ubuntu-24.04
:user
echo Создаю пользователя phoenix и настраиваю /etc/wsl.conf ...
wsl -d Ubuntu-24.04 -u root -- bash -c "id phoenix >/dev/null 2>&1 || useradd -m -s /bin/bash -G sudo phoenix; printf '[user]\ndefault=phoenix\n\n[boot]\nsystemd=true\n\n[interop]\nappendWindowsPath=false\n' > /etc/wsl.conf; cat /etc/wsl.conf"
echo.
echo Сейчас Ubuntu попросит придумать пароль для phoenix (нужен для sudo). Ввод не отображается - это нормально.
wsl -d Ubuntu-24.04 -u root -- passwd phoenix
wsl --terminate Ubuntu-24.04
echo.
echo Проверка: пользователь, версия, видеокарта ...
> "%LOG%" (
  wsl -d Ubuntu-24.04 -- bash -c "whoami; lsb_release -ds; uname -r; free -g | head -2; nproc; df -h / | tail -1"
  wsl -d Ubuntu-24.04 -- bash -c "nvidia-smi -L || echo NO_NVIDIA_SMI"
)
type "%LOG%"
echo.
echo Готово. Лог: %LOG%. Дальше AI-стек (раздел 7 блокнота) - это уже со мной.
pause
