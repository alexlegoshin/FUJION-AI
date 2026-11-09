# Откуда программы в `apps/`

Ровно те версии, что стоят на станции FUJION.

| Папка | Источник | Тег / коммит | Как подключена |
|---|---|---|---|
| `apps/digup` | [ARahim3/DigUp](https://github.com/ARahim3/DigUp) (MIT) — поиск по содержимому файлов на EmbeddingGemma 2 | `v0.7.0-beta.3` / `0943225c2690` (установлена 08.11.2026, Windows-сборка `DigUp_0.7.0-beta.3_x64-setup.exe`, SHA256 `013ee9bd…6059fe1`) | git subtree, полная история, без правок кода |

Лицензия — `apps/digup/LICENSE`, сохранена как есть.
Наша настройка (видеокарта, индекс на D:, исключения, обновления) — **не в коде**, а в [`windows/digup/`](../windows/digup/).

Обновить: `git subtree pull --prefix=apps/digup https://github.com/ARahim3/DigUp.git <тег>`.
Отдельного форка нет: `alexlegoshin/DigUp` удалён 09.11.2026 (своих коммитов в нём не было, вся история — здесь, в `apps/digup`).
