# Откуда агенты

Берутся ровно те версии, что работают на станции FUJION (поглощены 30.09.2026).

| Папка | Источник | Коммит | Версия | Как подключён |
|---|---|---|---|---|
| `agents/opencode` | [anomalyco/opencode](https://github.com/anomalyco/opencode) | `696f41bc8e75` | 1.18.32 | git subtree, полная история |
| `agents/hermes-agent` | [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) | `bddd22be7c2e` | — | git subtree, полная история + коммит с заплаткой FUJION (`agent/system_prompt.py`, `FUJION_CORE_PROMPT=1`) |
| `agents/kimi-code` | [MoonshotAI/kimi-code](https://github.com/MoonshotAI/kimi-code) | `f409caa21e71` | 2.1.1 | git subtree, полная история |
| `agents/prime-agent` | [PrimeIntellect-ai/prime-agent](https://github.com/PrimeIntellect-ai/prime-agent) | `e75f59efc6f7` | 0.9.8 | git subtree, полная история |
| `agents/claude-code` | [alexlegoshin/claude-code-fork](https://github.com/alexlegoshin/claude-code-fork) (форк anthropics/claude-code) | `2282079d6ac8` | 2.1.285 | **submodule** (лицензия All rights reserved — код не копируется) |
| `skills/common` | [alexlegoshin/skills-fork](https://github.com/alexlegoshin/skills-fork) (форк anthropics/skills) | `8a1541c4a3ff` | — | **submodule** (docx/pdf/pptx/xlsx — All rights reserved) |

Источники MIT-агентов — сами апстримы (раньше ссылки вели на приватные зеркала автора, они удалены 07.11.2026); закреплённые коммиты в апстримах проверены.

Лицензии — в папке каждого агента, сохранены как есть. Обновить MIT-агента: `git subtree pull --prefix=agents/<имя> <url> <коммит>`.
Сабмодули: `git submodule update --init`; другая версия — `cd agents/claude-code && git checkout <коммит>`, затем коммит в FUJION-AI.
