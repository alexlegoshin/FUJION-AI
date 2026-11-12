chcp 65001 >nul
@echo off
rem Чат с моделью без цензуры: без интернета, без команд, только закрытая папка F:\Documents\Agents_Utilities\Offline (чтение).
rem Модель: free-qwen (по умолчанию) или free-gemma — FUJION_offline_chat.cmd gemma
rem Первая загрузка модели ~4 мин. Выход — /q
set M=free-qwen
if /i "%1"=="gemma" set M=free-gemma
title FUJION — чат без сети (%M%)
wsl -d Ubuntu-24.04 -u phoenix -- bash -lc "models-up >/dev/null; mountpoint -q /mnt/offline || { echo 'закрытая папка не подключена'; exit 1; }; systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap; echo 'Модель %M% — загрузка при первом вопросе до 4 мин. Выход: /q'; python3 ~/fujion/tools/offline_chat.py -m %M%"
pause
