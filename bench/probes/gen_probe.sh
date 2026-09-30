#!/bin/bash
# N1: подбор --n-cpu-moe для генералиста (VRAM без вылезания в RAM, скорость вывода и ввода). Лог — results/gen_probe_*.txt
source "/home/phoenix/fujion/bench/lib.sh"
models-up || exit 1
systemctl is-active -q llama-swap && { echo "llama-swap работает — останавливаю, чтобы не делить VRAM"; sudo -n systemctl stop llama-swap; }
R="$B/results/gen_probe_$(date +%Y%m%d_%H%M).txt"; exec > >(tee "$R") 2>&1
echo "VRAM в покое: $(vram_mib) MiB; RAM Linux: $(free -g | awk '/Mem/{print $3"/"$2" ГБ"}')"
for n in ${@:-40 34 30 27 24}; do
  export GEN_NCPUMOE=$n; source "$B/lib.sh"
  if start_server gen 65536 nothink /tmp/gen_$n.log; then
    v=$(vram_mib); sh=$(shared_mib)
    r=$(python3 - $PORT <<'PY'
import sys, json, urllib.request
port = sys.argv[1]
def ask(q, n):
    b = {"messages":[{"role":"user","content":q}],"max_tokens":n,"temperature":0,"chat_template_kwargs":{"enable_thinking":False}}
    r = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(b).encode(), headers={"Content-Type":"application/json"}), timeout=900))
    return r["timings"]
ask("hi", 8)
t = ask("Write a detailed explanation of how a hash map works, with a Python example. " * 8, 64)
print(f"ввод {t['prompt_per_second']:.0f} ток/с ({t['prompt_n']} ток), вывод {t['predicted_per_second']:.1f} ток/с")
PY
)
    printf 'n-cpu-moe=%-3s VRAM %5s MiB | в RAM(shared) %s МБ | RAM Linux %s | %s\n' $n $v "$sh" "$(free -g | awk '/Mem/{print $3" ГБ"}')" "$r"
  else
    printf 'n-cpu-moe=%-3s НЕ поднялся: %s\n' $n "$(grep -iE 'out of memory|failed|error' /tmp/gen_$n.log | head -1 | cut -c1-100)"
  fi
  stop_server
done
echo "готово: $R"