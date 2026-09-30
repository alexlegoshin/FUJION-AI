#!/bin/bash
# A3-lite, часть 3: честный потолок контекста (без вылезания VRAM в RAM) + иголка на Q4 у потолка.
# Ждёт окончания run_modes.sh. Лог — results/ceiling_*.txt
source "/home/phoenix/fujion/bench/lib.sh"
while pgrep -f run_modes.sh >/dev/null; do sleep 30; done
models-up || exit 1
R="$B/results/ceiling_$(date +%Y%m%d_%H%M).txt"; exec > >(tee "$R") 2>&1
shared() { powershell.exe -NoProfile -Command "[int](((Get-Counter '\GPU Adapter Memory(*)\Shared Usage').CounterSamples | Measure-Object CookedValue -Sum).Sum/1MB)" 2>/dev/null | tr -d '\r'; }
echo "общая память GPU в покое: $(shared) МБ"
declare -A BEST
for spec in "q6 81920 98304 114688 131072" "q4 147456 163840 196608 229376 262144"; do
  set -- $spec; m=$1; shift
  for ctx in "$@"; do
    if start_server $m $ctx nothink /tmp/ceil_${m}_$ctx.log; then
      sh=$(shared); v=$(vram_mib)
      printf '%s ctx=%-7s поднялся  VRAM %5s MiB  в RAM (shared) %s МБ\n' $m $ctx $v "$sh"
      [ "${sh:-0}" -lt 300 ] && BEST[$m]=$ctx
    else
      printf '%s ctx=%-7s НЕ поднялся: %s\n' $m $ctx "$(grep -iE 'out of memory|failed|error' /tmp/ceil_${m}_$ctx.log | head -1 | cut -c1-110)"
    fi
    stop_server
  done
done
echo "ЧИСТЫЙ ПОТОЛОК: q6=${BEST[q6]:-?} q4=${BEST[q4]:-?}"
if [ -n "${BEST[q4]}" ]; then
  start_server q4 ${BEST[q4]} nothink /tmp/needle_q4c.log && python3 - q4 ${BEST[q4]} $PORT <<'PY'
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
print(f"q4 иголка @{ctx}: ввод {tm.get('prompt_n')} ток за {tm.get('prompt_ms',0)/1000:.0f} с ({tm.get('prompt_per_second',0):.0f} ток/с), вывод {tm.get('predicted_per_second',0):.1f} ток/с, ответ {a!r} -> {'ВЕРНО' if 'ORCHID-7342' in a else 'НЕВЕРНО'}")
PY
  echo "   VRAM $(vram_mib) MiB, в RAM $(shared) МБ, GPU $(gpu_temp) °C"; stop_server
fi
echo "готово: $R"
