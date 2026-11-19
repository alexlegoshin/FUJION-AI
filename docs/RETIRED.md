# Снятые и снимаемые механики

## Production manual operation (2026-11-19)

The production `manual` policy disables automatic escalation and failure hysteresis. Its settings API rejects switching back to automatic escalation and its rung API is retired. CUP exposes direct model, reasoning, agent-form and skill choices; changes are fixed for a human turn and apply to the next one. Queueing, Windows memory priority, fit checks and emergency relief remain active. The launcher must delegate form selection to the Dispatcher in manual mode too, so switching from core to full does not require restarting an agent with a different native tool set.

Legacy policy code and regression fixtures are retained for historical bench reproduction; CUP's unused ladder rendering and controls are removed. They are not part of production manual selection. Task assessment is retained: the user's 11.11 decision supersedes the older undecided triage section below. The consultant requires an explicit run request in manual mode; a night schedule cannot start it. See [stage-2 acceptance](stage2-acceptance.md) for the real model runs; a live large-consultant run is still reserved for stage 5.

## Compaction history (2026-11-19)

The latest-request transcript snapshot remains for the CUP viewer and consultant, but it is no longer the sole Dispatcher history store. Original inputs are archived before transformation or replacement, with read-only MCP search and paged retrieval. The native agents still own compaction and their own event logs; the Dispatcher bounds only the summarizer's input. A service failure is an error, never a successful stop notice that could replace the conversation. See [stage-3 verification](stage3-acceptance.md).

Чтобы ничего не потерять при упрощении: что было, зачем, почему снимается и где искать код. Состояние до упрощения — метка
`snapshot-2026-11-05` (последний коммит перед ней — «Окружения проектов — в папке проекта…»).

## Снимаются (решение 05.11.2026)

### Лестница эскалации (автоматический выбор модели)
- **Что:** три оси — усилие (без рассуждения → с рассуждением), полнота агента (core / slim / full), модель (Q4 → Q6 → генералист);
  17 ступеней (`dispatcher.yaml → escalation.spans`). Подъём по сигналам застревания: N неудач инструментов из последних M,
  один и тот же вызов 3 раза подряд, бюджет хода в запросах, оценка человека «Плохо» и ниже.
- **Гистерезис / память провала:** новый ход сессии не опускается ниже достигнутой ступени `memory_s` (1800 с), сброс — оценка
  «Нормально» и выше; смена оценки откатывает её эффект (`RATE_FX`, `Escalation.snapshot/restore`).
- **Почему снимается:** по ощущениям автора «себя не оправдала» — подъёмы часто срабатывали на слабости модели, которую следующая
  ступень не лечила, а смена формы агента сбрасывала кэш промпта (лишние 60–120 с на запрос). Заменяется ручным выбором модели,
  рассуждения, формы агента и skills.
- **Код:** `dispatcher/escalation.py`, вызовы `ESC.*` в `dispatcher/app.py`, `policy` в `dispatcher.yaml`.

### Политики P0–P7 и самоотчёт агента
- Режимы `give_up: earned | free | none` (инструмент `escalate` — агент сам просит «сдаюсь»), `done_check` (проверка «готово» по
  переписке), `route_scope`. За ~1000 живых запросов ни одна модель `escalate` не вызвала (09.10 — `give_up: none`), `done_check`
  в рабочей политике выключен с 01.10 (подменял ответ). Варианты задумывались для статьи (ТЗ §19).

### Оценка задачи моделью перед шагом (triage) — решается
- Загруженная модель без рассуждения оценивает сложность/тип задачи до начала шага (~9 с). Статистика шагов остаётся в любом случае.

## Снятые раньше

| Механика | Когда | Почему |
|---|---|---|
| `PYTHONIOENCODING=utf-8` в командах моста | 09.10 | наследовался тестами и прятал баги кодировки у человека |
| Правило «user сразу после tool — не человек» | 07.10 | человек вклинивается посреди вызова (Esc), такие ходы терялись |
| `trash_rm.py` поверх rm | 09.10 | заменён LD_PRELOAD-ловушкой (ловит и Python/Node/Bun) |
| Wallpaper Engine на GTX 960 через DXVK | 02.10 | WE привязывает вывод к карте монитора — замирал |
| Piper (озвучка) на GPU | 07.10 | onnxruntime-gpu без Pascal/Maxwell |
| mitmproxy `--mode local` (WinDivert) | 10.10 | клал сеть и TUN (другой проект, для справки) |

Подробности и даты — `docs/history/notebook-fujion.md`.
