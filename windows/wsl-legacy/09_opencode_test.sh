#!/bin/bash
# A1: прямой тест opencode + OmniCoder-9B Q6_K (рассуждение вкл., бюджет 4096, офиц. параметры Qwen3.5 для кода)
set -u
mkdir -p ~/.config/opencode
[ -f ~/.config/opencode/opencode.json ] || cat > ~/.config/opencode/opencode.json <<'J'
{
  "$schema": "https://opencode.ai/config.json",
  "autoupdate": false,
  "share": "disabled",
  "model": "fujion/omnicoder-9b",
  "provider": {
    "fujion": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "FUJION local",
      "options": { "baseURL": "http://127.0.0.1:8080/v1" },
      "models": { "omnicoder-9b": { "name": "OmniCoder 9B Q6_K", "limit": { "context": 32768, "output": 8192 } } }
    }
  }
}
J
S=~/src/llama.cpp/build/bin/llama-server
$S -m ~/models/omnicoder-9b-q6_k.gguf -c 32768 -ngl 99 -fa on --jinja -np 1 --host 127.0.0.1 --port 8080 \
   --temp 0.6 --top-p 0.95 --top-k 20 --min-p 0 --reasoning-budget 4096 > /tmp/ls_test.log 2>&1 &
SP=$!
for i in $(seq 60); do curl -sf http://127.0.0.1:8080/health >/dev/null && break; sleep 1; done
echo "llama-server готов за ${i} с"
W=~/work/oc-test; rm -rf "$W"; mkdir -p "$W"; cd "$W"
t0=$(date +%s)
timeout 600 opencode run "Create a Python file stats_tool.py with a class RunningStats (methods add(x), mean(), variance(), count property) and a small CLI: read numbers from command-line args and print count, mean and variance. Then create test_stats_tool.py with unittest tests. Run the tests with python3 -m unittest and report the result." > /tmp/oc_run.log 2>&1
echo "opencode run: код $?, $(( $(date +%s)-t0 )) с"
tail -25 /tmp/oc_run.log
echo "--- файлы:"; ls -la "$W"
echo "--- независимая проверка:"; cd "$W" && python3 -m unittest 2>&1 | tail -3; python3 stats_tool.py 1 2 3 4 2>&1 | head -5
echo "--- скорость (llama-server):"; grep -E 'eval time|prompt eval' /tmp/ls_test.log | tail -4
nvidia-smi --query-gpu=memory.used,temperature.gpu,power.draw --format=csv,noheader -i 0
kill $SP; wait $SP 2>/dev/null; echo "llama-server остановлен"
