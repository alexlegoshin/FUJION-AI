# Установка стека в WSL — по порядку

| Шаг | Что | Кем |
|---|---|---|
| 01 | базовые пакеты (сборка, cmake, git, python, nvtop) | root |
| 02 | CUDA 12.9 минимум (sm_61 есть; 13 без Pascal) | root |
| 03 | llama.cpp под TITAN (sm_61, без AVX2) -> `~/engines/llama.cpp` | phoenix |
| 04 | диск моделей D: по метке `fujion-models` -> `/mnt/models` (fstab, sudo на mount) | root |
| 05 | `models-up` — подключить диск (задача Windows `\FUJION\Mount models`, без UAC) | root |
| 06 | служба `fujion-relief` — сторож Windows гасит модели при аварии | root |
| 07 | llama-swap v260, служба на 127.0.0.1:8080, конфиг `~/fujion/models/llama-swap.yaml` | root |
| 08 | opencode из `agents/opencode` (Bun, baseline, `OPENCODE_VERSION`) | phoenix |
| 09 | hermes-agent из `agents/hermes-agent` (`uv sync --frozen --extra mcp` — без mcp нет моста к Windows) | phoenix |
| 10 | claude-code, kimi-code, prime-agent — официальные сборки | phoenix |
| 11–14 | загрузка моделей через `tools/hf_get.sh` (докачка до размера + SHA256): OmniCoder, генералист, монстр (`~/models-nvme`, C:) и без цензуры, картинки/видео/голос | phoenix |
| 15–16 | ComfyUI, голос | phoenix |
| 17 | корзина песочницы агентов: LD_PRELOAD-ловушка удаления (`sandbox/trashshim.c` → `sandbox/lib/libfujiontrash.so`), проверка `sandbox/test_trashshim.sh` | phoenix |

Windows-часть (задачи, сторож, диск D:) — `F:\Documents\Agents_Utilities\Claude Code\_outside\*.cmd`.
