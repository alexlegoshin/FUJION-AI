#!/bin/bash
# Подбор раскладки MoE: fit_probe.sh <gguf> <ctx> "<n-cpu-moe ...>" [доп. флаги llama-server]
# Для каждого N: старт, VRAM, shared (вылезание в RAM), запрос ~1500 ток ввода + 128 вывода. Итог — bench/results/fit_<модель>_<время>.txt
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
G=$1; CTX=$2; LIST=$3; shift 3
OUT=$B/results/fit_$(basename $G .gguf | cut -c1-24)_$(date +%m%d_%H%M).txt; exec > >(tee -a "$OUT") 2>&1
pgrep -f 'llama-(server|swap)' >/dev/null && { echo "llama уже работает — стоп"; exit 1; }
P=$(python3 -c "print(('Проект FUJION: локальный стек моделей на старом ПК. ' * 150)[:6000])")
BODY=$(python3 -c "import json,sys; print(json.dumps({'messages':[{'role':'user','content':sys.argv[1]+'\n\nПерескажи это одним абзацем.'}],'max_tokens':128,'cache_prompt':False}))" "$P")
echo "== $(basename $G), контекст $CTX, флаги: $*"
echo "n-cpu-moe | старт с | VRAM МиБ | shared МиБ | ввод ток/с | вывод ток/с"
for N in $LIST; do
  t0=$(date +%s)
  $S -m $G -c $CTX -ngl 99 -fa on -np 1 --jinja --host 127.0.0.1 --port $PORT --n-cpu-moe $N -b 2048 -ub 2048 "$@" > /tmp/fit.log 2>&1 & SP=$!
  ok=0; for i in $(seq 300); do curl -sf 127.0.0.1:$PORT/health >/dev/null && { ok=1; break; }; kill -0 $SP 2>/dev/null || break; sleep 1; done
  [ $ok = 1 ] || { echo "  $N | НЕ ПОДНЯЛСЯ: $(grep -iE 'error|failed|out of memory' /tmp/fit.log | head -2 | cut -c1-150)"; kill $SP 2>/dev/null; wait $SP 2>/dev/null; continue; }
  st=$(( $(date +%s)-t0 ))
  R=$(curl -s -m 900 127.0.0.1:$PORT/v1/chat/completions -H 'Content-Type: application/json' -d "$BODY")
  v=$(vram_mib); sh=$(shared_mib)
  echo "$R" | python3 -c "import json,sys; t=json.load(sys.stdin)['timings']; print(f\"  $N | $st | $v | $sh | {t['prompt_per_second']:.0f} | {t['predicted_per_second']:.2f}\")" 2>/dev/null || echo "  $N | $st | $v | $sh | ошибка запроса"
  grep -m1 'failed to fit' /tmp/fit.log | sed 's/^/     ВНИМАНИЕ: /' | cut -c1-160
  kill $SP; wait $SP 2>/dev/null; sleep 3
done
echo "(базовый shared в покое ~40–140 МиБ — Windows; рост на сотни МиБ = вылезание)"
