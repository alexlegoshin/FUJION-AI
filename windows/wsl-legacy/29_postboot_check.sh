#!/bin/bash
# Проверка WSL после перезагрузки: память/swap, диск моделей, службы, GPU. Только чтение + models-up.
echo "== память (лимит 23.5 ГБ) и swap (8 ГБ на G:)"; free -m | head -3
swapon --show
echo "== диск моделей"; models-up && df -h /mnt/models | tail -1; ls /mnt/models
echo "== службы"; for s in fujion-relief llama-swap fujion-cache-guard; do printf '  %-20s %s\n' $s "$(systemctl is-active $s)"; done
tail -2 /var/log/fujion-relief.log 2>/dev/null
echo "== GPU"; nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
echo "== llama.cpp"; ~/src/llama.cpp/build/bin/llama-server --version 2>&1 | tail -2
echo "== агенты"; export PATH=~/.local/bin:$PATH
for c in "opencode --version" "claude --version" "$HOME/.kimi-code/bin/kimi --version" "prime-agent --version" "$HOME/fujion/agents/hermes-agent/.venv/bin/hermes --version"; do printf '  %-40s %s\n' "${c%% *}" "$(timeout 30 $c 2>&1 | head -1)"; done
echo "== ссылки конфигов"; ls -l ~/.config/opencode/opencode.json ~/.hermes/config.yaml ~/.kimi-code/config.toml ~/.prime/agent/models.json ~/.config/llama-swap/config.yaml | awk '{print "  "$9" -> "$11}'
