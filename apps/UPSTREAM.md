# Откуда программы в `apps/`

Ниже указаны импортированные версии и установленные сборки FUJION.

| Папка | Источник | Тег / коммит | Как подключена |
|---|---|---|---|
| `apps/digup` | [ARahim3/DigUp](https://github.com/ARahim3/DigUp) (MIT) — поиск по содержимому файлов на EmbeddingGemma 2 | `v0.7.0-beta.3` / `0943225c2690` (установлена 08.11.2026, Windows-сборка `DigUp_0.7.0-beta.3_x64-setup.exe`, SHA256 `013ee9bd…6059fe1`) | git subtree, полная история, без правок кода |
| `apps/roomy` | [krezio/roomy](https://github.com/krezio/roomy) (MIT) — Windows disk space inspection and cleanup | Upstream `main` / `a4ec06a6859f`, including all 34 commits. Installed release: `v0.1.5` / `25dd7c1c7e98` | Full git subtree with original authorship and source files |

Лицензия — `apps/digup/LICENSE`, сохранена как есть.
Наша настройка (видеокарта, индекс на D:, исключения, обновления) — **не в коде**, а в [`windows/digup/`](../windows/digup/).

Обновить: `git subtree pull --prefix=apps/digup https://github.com/ARahim3/DigUp.git <тег>`.
Update Roomy: `git subtree pull --prefix=apps/roomy https://github.com/krezio/roomy.git main`.
Отдельного форка нет: `alexlegoshin/DigUp` удалён 09.11.2026 (своих коммитов в нём не было, вся история — здесь, в `apps/digup`).
