#!/bin/bash
. /etc/profile.d/cuda.sh
B=~/src/llama.cpp/build/bin; M=~/models/omnicoder-9b-q6_k.gguf
$B/llama-server -m $M -ngl 99 -fa on -c 32768 --host 127.0.0.1 --port 8080 --alias omnicoder-9b --jinja > /tmp/srv.log 2>&1 & S=$!
for i in $(seq 1 60); do curl -s 127.0.0.1:8080/health | grep -q ok && break; sleep 1; done
grep -iE 'chat template|thinking|reasoning' /tmp/srv.log | head -5
curl -s 127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"omnicoder-9b","temperature":0.6,"top_p":0.95,"top_k":20,"max_tokens":1500,"messages":[{"role":"user","content":"What is 17*23? Answer briefly."}]}' > /tmp/p.json
python3 - <<'P'
import json; d=json.load(open('/tmp/p.json')); m=d['choices'][0]['message']; r=m.get('reasoning_content') or ''
print("finish:", d['choices'][0]['finish_reason'], "| токенов:", d['usage']['completion_tokens'], "| рассуждение:", len(r), "| ответ:", (m.get('content') or '(пусто)')[:200])
print("--- начало рассуждения:\n", r[:500]); print("--- конец рассуждения:\n", r[-700:])
P
kill $S; wait $S 2>/dev/null
