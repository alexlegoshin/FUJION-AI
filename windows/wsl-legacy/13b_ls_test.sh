#!/bin/bash
models-up || { echo "диск моделей не подключился"; exit 1; }
sudo -n systemctl start llama-swap; sleep 2; systemctl is-active llama-swap
ask() { # модель, думать(true/false), вопрос
python3 - "$@" <<'PY'
import sys, json, time, urllib.request
m, think, q = sys.argv[1], sys.argv[2] == "true", sys.argv[3]
body = {"model": m, "messages": [{"role": "user", "content": q}], "max_tokens": 1500,
        "chat_template_kwargs": {"enable_thinking": think}}
if think: body.update(temperature=0.6, top_p=0.95, presence_penalty=0)
t0 = time.time()
r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
      data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=600))
msg = r["choices"][0]["message"]; rc = msg.get("reasoning_content") or ""
print(f"{m:8} думать={think!s:5} {time.time()-t0:5.1f} с | рассуждение {len(rc):5d} симв. | ответ: {msg['content'].strip()[:60]!r}")
PY
}
ask omni-q6 false "Reply with exactly: OK"
ask omni-q6 false "What is 17*23? Answer with the number only."
ask omni-q6 true  "What is 17*23? Answer with the number only."
ask omni-q4 false "Reply with exactly: OK"
echo "в памяти сейчас: $(curl -s http://127.0.0.1:8080/running)"
nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 0
sudo -n systemctl stop llama-swap; echo "остановлен"
