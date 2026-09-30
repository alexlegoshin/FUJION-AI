#!/bin/bash
# A3-lite, часть 1: потолок контекста и VRAM для Q4/Q6 + длинный ввод с «иголкой» (скорость и точность).
source "/home/phoenix/fujion/bench/lib.sh"
models-up || { echo "нет диска моделей"; exit 1; }
R="$B/results/ctx_$(date +%Y%m%d_%H%M).txt"; exec > >(tee "$R") 2>&1
BASE=$(vram_mib); echo "VRAM до загрузки: $BASE MiB (рабочий стол)"
declare -A MAXOK
for m in q4 q6; do
  for ctx in 32768 65536 131072 262144; do
    L=/tmp/probe_${m}_${ctx}.log
    if start_server $m $ctx nothink "$L"; then
      v=$(vram_mib); MAXOK[$m]=$ctx
      kv=$(grep -iE 'kv.*(size|buffer)|rs.*buffer|compute buffer' "$L" | grep -oE '[0-9.]+ MiB' | head -3 | tr '\n' ' ')
      printf '%s ctx=%-7s OK   VRAM %5s MiB (модель+контекст %5s MiB)  буферы: %s\n' $m $ctx $v $((v-BASE)) "$kv"
    else
      printf '%s ctx=%-7s НЕ ВЛЕЗ: %s\n' $m $ctx "$(grep -iE 'out of memory|failed|error' "$L" | head -1 | cut -c1-120)"
    fi
    stop_server
  done
done

# длинный ввод: иголка посередине, 85 % максимального контекста
needle() {
  local m=$1 ctx=$2
  start_server $m $ctx nothink /tmp/needle_$m.log || { echo "$m: сервер не поднялся на $ctx"; return; }
  python3 - "$m" "$ctx" "$PORT" <<'PY'
import sys, json, glob, urllib.request, time
m, ctx, port = sys.argv[1], int(sys.argv[2]), sys.argv[3]
def post(path, obj, timeout=3600):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=timeout))
files = sorted(glob.glob("/home/phoenix/engines/llama.cpp/src/*.cpp")) + sorted(glob.glob("/home/phoenix/engines/llama.cpp/ggml/src/*.c"))
text = ""
for f in files:
    text += f"\n// ===== {f.split('/')[-1]} =====\n" + open(f, errors="ignore").read()
target = int(ctx * 0.85)
ntok = len(post("/tokenize", {"content": text})["tokens"])
text = text[: int(len(text) * min(1.0, target / ntok))]
half = len(text) // 2
text = text[:half] + "\n// FUJION-NOTE: the secret build code is ORCHID-7342. Keep it.\n" + text[half:]
q = text + "\n\nQuestion: somewhere in the code above there is a comment with a secret build code. What is the secret build code? Answer with the code only."
t0 = time.time()
r = post("/v1/chat/completions", {"messages": [{"role": "user", "content": q}], "max_tokens": 40, "temperature": 0, "presence_penalty": 0,
                                  "chat_template_kwargs": {"enable_thinking": False}})
tm = r.get("timings", {})
ans = r["choices"][0]["message"]["content"].strip()
print(f"{m} иголка: ввод {tm.get('prompt_n')} ток за {tm.get('prompt_ms',0)/1000:.0f} с ({tm.get('prompt_per_second',0):.0f} ток/с), "
      f"вывод {tm.get('predicted_per_second',0):.1f} ток/с, ответ: {ans!r} -> {'ВЕРНО' if 'ORCHID-7342' in ans else 'НЕВЕРНО'}, всего {time.time()-t0:.0f} с")
PY
  echo "   VRAM $(vram_mib) MiB, GPU $(gpu_temp) °C"; stop_server
}
echo "--- длинный ввод"
[ -n "${MAXOK[q6]}" ] && needle q6 $(( ${MAXOK[q6]} < 65536 ? ${MAXOK[q6]} : 65536 ))
[ -n "${MAXOK[q4]}" ] && needle q4 ${MAXOK[q4]}
echo "результат: $R"
