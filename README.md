# fujion-ai

Локальный ИИ-стек машины DESKTOP-FUJION (TITAN X Pascal 12 ГБ, FX-8320 без AVX2, 32 ГБ, WSL2 Ubuntu 24.04).
Черновик — подробно и некрасиво, причесать в конце.

| Папка | Что |
|---|---|
| `agents/` | исходники агентов (поглощены из зеркал, upstream — `agents/UPSTREAM.md`): opencode, hermes-agent, kimi-code, prime-agent, claude-code |
| `skills/` | `common/` — общие skills (репо Anthropic), `<агент>/` — свои для агента |
| `config/` | конфиги агентов; у агентов в домашних папках — ссылки сюда |
| `models/` | `llama-swap.yaml` — профили моделей (omni-q6/q6x2/q4/q4x2, gen, monster, free-qwen, free-gemma) |
| `dispatcher/` | **Диспетчер** (:8090) между агентами и llama-swap: B1 прокси + keep-alive + изоляция free-*, B2 сессии/ходы, B4 страховка (авария, приоритет Windows, очередь), B5 эскалация, B3 оценка-совет. 43 теста на фальшивом upstream. См. `dispatcher/README.md` |
| `cup/` | **ЦУП**: CLI `cup` (status, models, bench, log, chat, agent) и пульт `http://localhost:7000` (`web.py`, `static/`), `start.sh` |
| `sandbox/` | песочница агентов (`agent.py`, bwrap): система ro, запись в разрешённые папки, `--unshare-pid` |
| `bridge/` | мост к Windows (:7010): `win_cmd`, `job_*` с подтверждением человеком в пульте; MCP-сервер для агентов |
| `bench/` | стенд: задачи t1–t7, g1–g2 со скрытыми тестами и эталонами, счётчик `meter.py`, `run_agents.py`, батарея, отчёты |
| `comfy/` | ComfyUI: тесты картинок/видео, заплатки под Pascal (`patches/`, нода `custom_nodes/fujion_pascal`), голос |
| `tools/` | загрузчик HF со сверкой SHA256, чат без сети `offline_chat.py`, чтение GGUF, ловушка промптов агентов |
| `wsl/` | `install/` — шаги установки 01–16 по порядку, `system/` — службы и системные скрипты |
| `guard/` | аварийный сторож Windows (исходник и тесты) |
| `docs/` | ТЗ Диспетчера, методика стенда `bench-baseline-v1.md` |

Вне репозитория: `~/engines/{llama.cpp,ComfyUI,whisper.cpp,piper}` (движки), `/mnt/models` (модели на D:),
`~/models-nvme` (монстр на C:), `~/workspaces` (рабочие папки, прогоны стенда), `~/archive` (отжившее).

Состояние на 30.09.2026: фаза I (модели и агенты) — всё стоит и проверено, идёт стенд baseline-v1; фаза II — Диспетчер,
ЦУП, песочница и мост написаны и проверены тестами, **в работу ещё не включены** (Диспетчер — после стенда, мост и
песочница — после решения Алексея).
