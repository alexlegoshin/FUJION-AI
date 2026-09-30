#!/bin/bash
# Первая живая проверка Диспетчера (ТЗ B1: «opencode через :8090 решает A1») + claude через Anthropic-путь.
# Условия: на 8090 никого (стенд закончился), llama-swap работает. Диспетчер стартует как служба и после проверки останавливается.
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
export PATH=~/.local/bin:$PATH
ss -ltn | grep -q ':8090 ' && { echo "8090 занят — стенд ещё идёт?"; exit 1; }
systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap
sudo -n systemctl start dispatcher && sleep 3
curl -sf 127.0.0.1:8090/admin/state >/dev/null && echo "Диспетчер отвечает" || { echo "Диспетчер не поднялся"; journalctl -u dispatcher -n 20 --no-pager; exit 1; }
OUT=$B/results/dispatcher_live_$(date +%m%d_%H%M).txt; exec > >(tee -a "$OUT") 2>&1
for agent in opencode claude; do
  W=~/workspaces/bench-runs/dispatcher-live/$(date +%H%M%S)_$agent; mkdir -p $W; cp -r $B/tasks/t1_script/seed/. $W/
  P=$(cat $B/tasks/t1_script/prompt.txt); t0=$(date +%s)
  if [ $agent = opencode ]; then
    cat > $W/.oc.json <<J
{"\$schema":"https://opencode.ai/config.json","autoupdate":false,"share":"disabled","model":"fujion/auto","small_model":"fujion/auto",
 "provider":{"fujion":{"npm":"@ai-sdk/openai-compatible","name":"FUJION","options":{"baseURL":"http://127.0.0.1:8090/a/opencode/live$$/v1"},
 "models":{"auto":{"name":"auto (Диспетчер)","limit":{"context":131072,"output":8192}}}}}}
J
    (cd $W && OPENCODE_CONFIG=$W/.oc.json timeout 900 opencode run -m fujion/auto "$P" > $W/.agent.log 2>&1)
  else
    (cd $W && ANTHROPIC_BASE_URL=http://127.0.0.1:8090/a/claude/live$$ ANTHROPIC_AUTH_TOKEN=local ANTHROPIC_MODEL=auto ANTHROPIC_SMALL_FAST_MODEL=auto \
      CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_TELEMETRY=1 CLAUDE_CODE_MAX_CONTEXT_TOKENS=131072 \
      timeout 900 claude -p "$P" --dangerously-skip-permissions --model auto > $W/.agent.log 2>&1)
  fi
  cp $B/tasks/t1_script/hidden_test.py $W/
  echo "$agent через Диспетчер: $(( $(date +%s)-t0 )) с, скрытые тесты: $(cd $W && timeout 120 python3 -m unittest hidden_test 2>&1 | tail -1)"
done
echo "--- журнал Диспетчера:"; ~/.local/bin/cup log 30
python3 - <<'PY'
import sqlite3
db = sqlite3.connect("/home/phoenix/fujion/dispatcher/journal.db")
for r in db.execute("SELECT agent, count(*), sum(turn_new), sum(service IS NOT NULL), max(rung), sum(esc_early), group_concat(DISTINCT model), group_concat(DISTINCT rule) FROM requests GROUP BY agent"):
    print("  итог:", r)
PY
sudo -n systemctl stop dispatcher; echo "Диспетчер остановлен (не включён в автозапуск — решение Алексея)"
