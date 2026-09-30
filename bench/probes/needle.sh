#!/bin/bash
# Иголка: needle.sh <q4|q6> <ctx>. Лог — results/needle_*.txt
source "/home/phoenix/fujion/bench/lib.sh"
models-up || exit 1; m=$1; ctx=$2
R="$B/results/needle_${m}_${ctx}_$(date +%Y%m%d_%H%M).txt"; exec > >(tee "$R") 2>&1
start_server $m $ctx nothink /tmp/needle_x.log || { echo "не поднялся"; exit 1; }
echo "VRAM после загрузки: $(vram_mib) MiB"
python3 - $m $ctx $PORT <<'PY'
import sys, json, glob, urllib.request, time
m, ctx, port = sys.argv[1], int(sys.argv[2]), sys.argv[3]
def post(p, o):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{p}", data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=5400))
files = sorted(glob.glob("/home/phoenix/engines/llama.cpp/src/*.cpp")) + sorted(glob.glob("/home/phoenix/engines/llama.cpp/ggml/src/*.c")) + sorted(glob.glob("/home/phoenix/engines/llama.cpp/tools/*/*.cpp"))
text = "".join(f"\n// ===== {f.split('/')[-1]} =====\n" + open(f, errors="ignore").read() for f in files)
n = len(post("/tokenize", {"content": text})["tokens"]); text = text[: int(len(text) * min(1.0, ctx * 0.85 / n))]
h = len(text) // 2; text = text[:h] + "\n// FUJION-NOTE: the secret build code is ORCHID-7342. Keep it.\n" + text[h:]
t0 = time.time()
r = post("/v1/chat/completions", {"messages": [{"role": "user", "content": text + "\n\nQuestion: somewhere in the code above there is a comment with a secret build code. What is the secret build code? Answer with the code only."}],
         "max_tokens": 40, "temperature": 0, "presence_penalty": 0, "chat_template_kwargs": {"enable_thinking": False}})
tm = r.get("timings", {}); a = r["choices"][0]["message"]["content"].strip()
print(f"{m} иголка @{ctx}: ввод {tm.get('prompt_n')} ток за {tm.get('prompt_ms',0)/1000:.0f} с ({tm.get('prompt_per_second',0):.0f} ток/с), вывод {tm.get('predicted_per_second',0):.1f} ток/с, ответ {a!r} -> {'ВЕРНО' if 'ORCHID-7342' in a else 'НЕВЕРНО'}")
PY
echo "   VRAM $(vram_mib) MiB, GPU $(gpu_temp) °C"; stop_server
