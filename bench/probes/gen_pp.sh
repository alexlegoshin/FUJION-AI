#!/bin/bash
# N1: скорость ЧТЕНИЯ длинного промпта у генералиста (как у агента: ~6K токенов) при разном размере пакета.
source "/home/phoenix/fujion/bench/lib.sh"; models-up || exit 1
R="$B/results/gen_pp_$(date +%Y%m%d_%H%M).txt"; exec > >(tee "$R") 2>&1
for cfg in "27 512" "27 2048" "30 2048"; do
  set -- $cfg; export GEN_NCPUMOE=$1; source "$B/lib.sh"
  start_server gen 65536 nothink /tmp/genpp.log -b $2 -ub $2 || { echo "n=$1 ub=$2 не поднялся"; continue; }
  r=$(python3 - $PORT <<'PY'
import sys, json, glob, urllib.request
port = sys.argv[1]
text = "".join(open(f, errors="ignore").read() for f in sorted(glob.glob("/home/phoenix/engines/llama.cpp/src/llama-*.cpp"))[:6])[:21000]
b = {"messages":[{"role":"user","content":text + "\n\nSummarize this code in one sentence."}],"max_tokens":40,"temperature":0,"chat_template_kwargs":{"enable_thinking":False}}
t = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(b).encode(), headers={"Content-Type":"application/json"}), timeout=1800))["timings"]
print(f"ввод {t['prompt_n']} ток за {t['prompt_ms']/1000:.0f} с = {t['prompt_per_second']:.0f} ток/с, вывод {t['predicted_per_second']:.1f} ток/с")
PY
)
  echo "n-cpu-moe=$1 ubatch=$2 | VRAM $(vram_mib) MiB | в RAM $(shared_mib) МБ | $r"; stop_server
done
