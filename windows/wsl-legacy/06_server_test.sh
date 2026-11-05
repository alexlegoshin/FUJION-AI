#!/bin/bash
# Шаг 6: llama-server с OmniCoder (контекст 32K) + запрос через OpenAI API, потом остановка
. /etc/profile.d/cuda.sh
D="$(dirname "$0")"; B=~/src/llama.cpp/build/bin; M=~/models/omnicoder-9b-q6_k.gguf
$B/llama-server -m $M -ngl 99 -fa on -c 32768 --host 127.0.0.1 --port 8080 --alias omnicoder-9b --jinja > /tmp/srv.log 2>&1 & S=$!
for i in $(seq 1 60); do curl -s 127.0.0.1:8080/health | grep -q ok && break; sleep 1; done
echo "сервер поднялся за ${i} с"; grep -m1 -o 'AVX = [01][^\n]*' /tmp/srv.log | cut -c1-140; grep -m1 'system_info' /tmp/srv.log | grep -o 'CPU : [^|]*|[^|]*|[^|]*|[^|]*|[^|]*|[^|]*' 
nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 0 | sed 's/^/VRAM с контекстом 32K: /'
t0=$(date +%s.%N)
curl -s 127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"omnicoder-9b","temperature":0.2,"max_tokens":1500,"messages":[{"role":"user","content":"Write a bash one-liner that prints the 5 largest files in the current directory, then explain it in one sentence."}]}' > /tmp/ans.json
python3 - <<'P'
import json; d=json.load(open('/tmp/ans.json')); m=d['choices'][0]['message']
print("--- ответ:"); print((m.get('content') or '').strip()[:1200])
if m.get('reasoning_content'): print("--- (рассуждение скрыто, символов:", len(m['reasoning_content']),")")
t=d.get('timings',{}); print(f"--- токенов {d['usage']['completion_tokens']}, скорость {t.get('predicted_per_second',0):.1f} ток/с")
P
kill $S; wait $S 2>/dev/null
bash "$D/footprint.sh" "после шага 6 (сервер остановлен)"
