#!/bin/bash
# Порядок в WSL, этап 1 (безопасно при работающем стенде и загрузках). DRY=1 — только показать.
# Итоговая раскладка:
#   ~/fujion/       репозиторий fujion-ai: agents/ skills/ config/ models/ bench/ wsl/ guard/ tools/ dispatcher/ cup/ docs/
#   ~/engines/      внешние движки (llama.cpp)
#   ~/workspaces/   рабочие папки (стенд, черновики агентов)
#   ~/archive/      отжившее (не удаляется)
#   /mnt/models     модели на D: (llm image video audio);  ~/models-nvme — модели на C: (этап 2)
set -u
DRY=${DRY:-0}; E="/mnt/e/Documents/Claude Code"; R=~/fujion; A=~/archive/2026-09-30
run() { echo "  $*"; [ "$DRY" = 1 ] || eval "$@"; }
mvl() { # переместить и оставить ссылку со старого места (временно, до этапа 2)
  local src=$1 dst=$2 link=${3:-0}
  [ -e "$src" ] && [ ! -L "$src" ] || { echo "  (пропуск: $src нет или уже ссылка)"; return; }
  run "mkdir -p '$(dirname "$dst")' && mv '$src' '$dst'"
  [ "$link" = 1 ] && run "ln -s '$dst' '$src'"
}
echo "== каркас репозитория"
run "mkdir -p $R/{agents,skills/common,config,models,bench,wsl/install,wsl/system,guard,tools,dispatcher,cup,docs} ~/engines ~/workspaces/scratch $A"
for a in opencode hermes kimi prime claude-code; do run "mkdir -p $R/skills/$a"; done

echo "== агенты (исходники) -> ~/fujion/agents"
mvl ~/src/opencode      $R/agents/opencode
run "ln -sf $R/agents/opencode/packages/opencode/dist/opencode-linux-x64-baseline/bin/opencode ~/.local/bin/opencode"
mvl ~/src/hermes-agent  $R/agents/hermes-agent
mvl ~/src/kimi-code     $R/agents/kimi-code
mvl ~/src/prime-agent   $R/agents/prime-agent
mvl ~/src/claude-code   $R/agents/claude-code
echo "== skills (репо Алексея от Anthropic) -> skills/common"
[ -d ~/src/skills ] && run "mv ~/src/skills/* ~/src/skills/.[!.]* $R/skills/common/ 2>/dev/null; rmdir ~/src/skills"

echo "== движок llama.cpp -> ~/engines (старое место — ссылка: библиотеки ищутся по старому пути до пересборки)"
mvl ~/src/llama.cpp ~/engines/llama.cpp 1
[ -d ~/src ] && [ -z "$(ls -A ~/src | grep -v '^llama.cpp$')" ] && echo "  ~/src — только временная ссылка на llama.cpp"

echo "== рабочие папки"
mvl ~/bench_ws ~/workspaces/bench-runs 1
[ -d ~/work ] && run "mv ~/work/* ~/workspaces/scratch/ 2>/dev/null; rmdir ~/work"
echo "== отжившее -> ~/archive"
mvl ~/venvs $A/venvs-hermes-broken

echo "== hermes: окружение знает свой путь — пересоздать"
run "cd $R/agents/hermes-agent && rm -rf .venv && ~/.local/bin/uv sync --frozen -q && echo '  hermes: ' \$(.venv/bin/hermes --version 2>&1 | head -1)"

echo "== исходники стенда, скриптов, сторожа, инструментов -> репозиторий (копия; E: остаётся архивом)"
run "cp -r '$E/_outside/wsl/bench/.' $R/bench/ && rm -f $R/bench/run_*.log $R/bench/t_*.sh $R/bench/trap_dbg*.sh $R/bench/state*.sh $R/bench/kill_all.sh $R/bench/probe_check.sh $R/bench/whyfail.sh"
run "mv $R/bench/prompt_trap.py $R/bench/prompt_weigh.py $R/tools/"
run "cp '$E/_outside/wsl/'[0-9][0-9]*.sh $R/wsl/install/ && cp '$E/_outside/wsl/'{footprint,hf_ls,hf_get,hf_search}.sh $R/tools/"
run "cp -r '$E/_outside/wsl/relief' $R/wsl/system/ && cp '$E/_outside/wsl/llama-swap/llama-swap.service' $R/wsl/system/ && cp /usr/local/bin/models-up $R/wsl/system/"
run "cp -r '$E/_outside/guard/.' $R/guard/ && cp '$E/ТЗ_Диспетчер.md' $R/docs/dispatcher-spec.md"
run "cp '$E/_outside/wsl/llama-swap/config.yaml' $R/models/llama-swap.yaml"
echo "готово (DRY=$DRY)"
