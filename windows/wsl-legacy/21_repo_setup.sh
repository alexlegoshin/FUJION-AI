#!/bin/bash
# Порядок в WSL, этап 1б: пути в копиях скриптов -> новые места; конфиги агентов живут в ~/fujion/config, у агентов — ссылки;
# llama-swap читает конфиг из репозитория; README, .gitignore. Запуск от phoenix; шаги с sudo — через sudo -n.
set -u
R=~/fujion; A=~/archive/2026-09-30; H=/home/phoenix
echo "== пути в скриптах репозитория (agents/ не трогаем)"
files=$(grep -rlE '/mnt/e/Documents/Claude Code/_outside|src/llama.cpp|src/(opencode|hermes-agent|kimi-code|prime-agent)|bench_ws|\$B/prompt_(trap|weigh)' $R/bench $R/tools $R/wsl $R/models 2>/dev/null)
for f in $files; do
  sed -i -e "s#/mnt/e/Documents/Claude Code/_outside/wsl/bench#$H/fujion/bench#g" \
         -e "s#/mnt/e/Documents/Claude Code/_outside/wsl/llama-swap/config.yaml#$H/fujion/models/llama-swap.yaml#g" \
         -e "s#/mnt/e/Documents/Claude Code/_outside/wsl/relief#$H/fujion/wsl/system/relief#g" \
         -e "s#/mnt/e/Documents/Claude Code/_outside/wsl/\(hf_ls\|hf_get\|hf_search\|footprint\)\.sh#$H/fujion/tools/\1.sh#g" \
         -e "s#/mnt/e/Documents/Claude Code/_outside/wsl#$H/fujion/wsl/install#g" \
         -e "s#\(~\|$H\)/src/llama\.cpp#$H/engines/llama.cpp#g" \
         -e "s#\(~\|$H\)/src/\(opencode\|hermes-agent\|kimi-code\|prime-agent\)#$H/fujion/agents/\2#g" \
         -e "s#bench_ws#workspaces/bench-runs#g" \
         -e "s#\$B/prompt_\(trap\|weigh\)\.py#$H/fujion/tools/prompt_\1.py#g" "$f"
  echo "  $(realpath --relative-to=$R "$f")"
done
# инструменты взвешивания: результаты — в bench/results
sed -i "s#^OUT = .*#OUT = \"$H/fujion/bench/results/prompts\"#" $R/tools/prompt_trap.py
sed -i "s#^B = os.path.dirname(os.path.abspath(__file__))#B = \"$H/fujion/bench\"#" $R/tools/prompt_weigh.py
sed -i "s#^B = \"/mnt/e/Documents/Claude Code/_outside/wsl/bench\"#B = \"$H/fujion/bench\"#" $R/bench/rescore.py 2>/dev/null
echo "  осталось ссылок на E:: $(grep -rl '/mnt/e/Documents/Claude Code' $R/bench $R/tools $R/wsl $R/models | wc -l)"
for f in $(find $R/bench $R/tools $R/wsl -name '*.sh'); do bash -n "$f" || echo "  ОШИБКА синтаксиса: $f"; done

echo "== llama-swap: конфиг из репозитория"
[ -f ~/.config/llama-swap/config.yaml ] && [ ! -L ~/.config/llama-swap/config.yaml ] && mkdir -p $A/config && mv ~/.config/llama-swap/config.yaml $A/config/llama-swap.config.yaml
ln -sf $R/models/llama-swap.yaml ~/.config/llama-swap/config.yaml
sed -i "s#--config /home/phoenix/.config/llama-swap/config.yaml#--config $H/fujion/models/llama-swap.yaml#" $R/wsl/system/llama-swap.service
sudo -n install -m 644 $R/wsl/system/llama-swap.service /etc/systemd/system/llama-swap.service && sudo -n systemctl daemon-reload && echo "  служба: $(grep -o 'config [^ ]*' /etc/systemd/system/llama-swap.service)"

echo "== конфиги агентов -> ~/fujion/config/<агент>, у агентов — ссылки (старые — в архив)"
mkdir -p $R/config/{opencode,hermes,kimi,prime,claude-code}
cat > $R/config/opencode/opencode.json <<'J'
{
  "$schema": "https://opencode.ai/config.json",
  "autoupdate": false,
  "share": "disabled",
  "model": "fujion/omni-q6",
  "small_model": "fujion/omni-q6",
  "provider": {
    "fujion": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "FUJION local (llama-swap :8080)",
      "options": { "baseURL": "http://127.0.0.1:8080/v1" },
      "models": {
        "omni-q6":   { "name": "OmniCoder 9B Q6 (64K)",       "limit": { "context": 65536,  "output": 8192 } },
        "omni-q4":   { "name": "OmniCoder 9B Q4 (160K)",      "limit": { "context": 163840, "output": 8192 } },
        "omni-q4x2": { "name": "OmniCoder 9B Q4 (2 x 80K)",   "limit": { "context": 81920,  "output": 8192 } },
        "gen":       { "name": "Генералист Qwen3.6-35B-A3B (64K)", "limit": { "context": 65536, "output": 8192 } }
      }
    }
  }
}
J
cat > $R/config/hermes/config.yaml <<'Y'
# hermes-agent -> llama-swap (FUJION). Модели: omni-q6 | omni-q4 | omni-q4x2 | gen
model:
  provider: "custom"
  base_url: "http://127.0.0.1:8080/v1"
  default: "omni-q6"
  api_key: "local"
Y
cat > $R/config/kimi/config.toml <<'T'
# kimi-code -> llama-swap (FUJION)
default_model = "omni-q6"
[providers.fujion]
type = "openai"
base_url = "http://127.0.0.1:8080/v1"
api_key = "local"
[models."omni-q6"]
provider = "fujion"
model = "omni-q6"
max_context_size = 65536
[models."omni-q4"]
provider = "fujion"
model = "omni-q4"
max_context_size = 163840
[models."gen"]
provider = "fujion"
model = "gen"
max_context_size = 65536
T
cat > $R/config/prime/models.json <<'J'
{ "providers": { "fujion": { "baseUrl": "http://127.0.0.1:8080/v1", "api": "openai-completions", "apiKey": "local",
  "models": [
    { "id": "omni-q6", "name": "OmniCoder 9B Q6 (64K)", "contextWindow": 65536, "maxTokens": 8192 },
    { "id": "omni-q4", "name": "OmniCoder 9B Q4 (160K)", "contextWindow": 163840, "maxTokens": 8192 },
    { "id": "gen", "name": "Генералист Qwen3.6-35B-A3B (64K)", "contextWindow": 65536, "maxTokens": 8192 } ] } } }
J
cat > $R/config/claude-code/README.md <<'M'
# claude-code -> локальные модели
Claude Code говорит на Anthropic Messages API (`/v1/messages`). Подключение к llama-swap — после проверки, что связка
llama-swap + llama-server отдаёт `/v1/messages` (этап N4/B). До тех пор — не настраивать.
M
link() { local src=$1 dst=$2; mkdir -p "$(dirname "$dst")"; if [ -e "$dst" ] && [ ! -L "$dst" ]; then mkdir -p $A/config; mv "$dst" "$A/config/$(basename "$(dirname "$dst")")_$(basename "$dst")"; fi; ln -sf "$src" "$dst"; echo "  $dst -> $src"; }
link $R/config/opencode/opencode.json ~/.config/opencode/opencode.json
link $R/config/hermes/config.yaml     ~/.hermes/config.yaml
link $R/config/kimi/config.toml       ~/.kimi-code/config.toml
link $R/config/prime/models.json      ~/.prime/agent/models.json

echo "== README и .gitignore"
cat > $R/.gitignore <<'G'
# сборки и окружения агентов
agents/*/node_modules/
agents/**/node_modules/
agents/*/.venv/
agents/*/target/
agents/*/dist/
agents/**/dist/
**/__pycache__/
*.log
# сырые промпты агентов из ловушки (могут содержать личное)
bench/results/prompts/
G
cat > $R/.gitattributes <<'G'
*.sh   text eol=lf
*.py   text eol=lf
*.yaml text eol=lf
*.json text eol=lf
*.ps1  text eol=crlf
*.cmd  text eol=crlf
G
cat > $R/README.md <<'M'
# fujion-ai

Локальный ИИ-стек машины DESKTOP-FUJION (TITAN X Pascal 12 ГБ, FX-8320 без AVX2, 32 ГБ, WSL2 Ubuntu 24.04).
Черновик — подробно и некрасиво, причесать в конце.

| Папка | Что |
|---|---|
| `agents/` | исходники агентов (поглощены из зеркал): opencode, hermes-agent, kimi-code, prime-agent, claude-code (плагины) |
| `skills/` | `common/` — общие skills (репо Anthropic), `<агент>/` — свои для агента |
| `config/` | конфиги агентов; у агентов в домашних папках — ссылки сюда |
| `models/` | `llama-swap.yaml` — профили моделей (служба `llama-swap` читает отсюда) |
| `bench/` | стенд: задачи со скрытыми тестами, эталоны, прогоны, результаты (паспорта) |
| `tools/` | ловушка и взвешивание промптов, загрузчик HF со сверкой SHA256 |
| `wsl/` | `install/` — шаги установки по порядку, `system/` — службы и системные скрипты (relief, models-up, llama-swap) |
| `guard/` | аварийный сторож Windows (исходник и тесты) |
| `dispatcher/`, `cup/` | Диспетчер и ЦУП — фаза II |
| `docs/` | ТЗ Диспетчера и прочее |

Вне репозитория: `~/engines/llama.cpp` (движок), `/mnt/models` (модели на D:), `~/models-nvme` (модели на C:),
`~/workspaces` (рабочие папки), `~/archive` (отжившее).
M
echo "готово"
