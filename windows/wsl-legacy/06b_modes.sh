#!/bin/bash
. /etc/profile.d/cuda.sh
B=~/src/llama.cpp/build/bin; M=~/models/omnicoder-9b-q6_k.gguf
$B/llama-server -m $M -ngl 99 -fa on -c 32768 --host 127.0.0.1 --port 8080 --alias omnicoder-9b --jinja > /tmp/srv.log 2>&1 & S=$!
for i in $(seq 1 60); do curl -s 127.0.0.1:8080/health | grep -q ok && break; sleep 1; done
Q='Write a bash one-liner that prints the 5 largest files in the current directory, then explain it in one sentence.'
run() { curl -s 127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' -d "$1" > /tmp/a.json
python3 - "$2" <<'P'
import json,sys; d=json.load(open('/tmp/a.json')); m=d['choices'][0]['message']; t=d.get('timings',{})
print(f"=== {sys.argv[1]}: токенов {d['usage']['completion_tokens']}, {t.get('predicted_per_second',0):.1f} ток/с, рассуждение {len(m.get('reasoning_content') or '')} симв., finish={d['choices'][0]['finish_reason']}")
print((m.get('content') or '(пусто)').strip()[:700])
P
}
run "{\"model\":\"omnicoder-9b\",\"temperature\":0.6,\"top_p\":0.95,\"top_k\":20,\"max_tokens\":4000,\"messages\":[{\"role\":\"user\",\"content\":\"$Q\"}]}" "с рассуждением"
run "{\"model\":\"omnicoder-9b\",\"temperature\":0.7,\"top_p\":0.8,\"top_k\":20,\"max_tokens\":600,\"chat_template_kwargs\":{\"enable_thinking\":false},\"messages\":[{\"role\":\"user\",\"content\":\"$Q\"}]}" "без рассуждения"
kill $S; wait $S 2>/dev/null
