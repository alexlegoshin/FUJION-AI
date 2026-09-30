#!/bin/bash
# Генералист: сколько потоков CPU давать (-t 6/7/8) при фоновой нагрузке 0/1/2 ядра (агент ~1.4 ядра, 30.09).
# Запрос: ~1500 ток ввода (без кэша) + 128 вывода. Итог — bench/results/gen_threads_<время>.txt
source ~/fujion/bench/lib.sh
OUT=$B/results/gen_threads_$(date +%m%d_%H%M).txt; exec > >(tee -a "$OUT") 2>&1
sudo -n systemctl stop llama-swap 2>/dev/null; sleep 2
pgrep -f llama-server >/dev/null && { echo "llama-server уже работает — стоп"; exit 1; }
P=$(python3 -c "print(('Проект FUJION: локальный стек моделей на старом ПК. ' * 150)[:6000])")
BODY=$(python3 -c "import json,sys; print(json.dumps({'messages':[{'role':'user','content':sys.argv[1]+'\n\nПерескажи это одним абзацем.'}],'max_tokens':128,'cache_prompt':False,'temperature':0.7}))" "$P")
BP=(); burn() { BP=(); for i in $(seq $1); do ( while :; do :; done ) & BP+=($!); done; }
unburn() { [ ${#BP[@]} -gt 0 ] && kill "${BP[@]}" 2>/dev/null; wait "${BP[@]}" 2>/dev/null; BP=(); }
echo "потоки | фон, ядер | ввод ток/с | вывод ток/с"
for T in 8 7 6; do
  start_server gen 16384 nothink /tmp/gen_t$T.log -t $T || { echo "-t $T: не поднялся"; tail -5 /tmp/gen_t$T.log; continue; }
  curl -s 127.0.0.1:$PORT/v1/chat/completions -H 'Content-Type: application/json' -d "$BODY" >/dev/null   # прогрев
  for L in 0 1 2; do
    burn $L; sleep 1
    R=$(curl -s -m 600 127.0.0.1:$PORT/v1/chat/completions -H 'Content-Type: application/json' -d "$BODY")
    unburn
    echo "$R" | python3 -c "import json,sys; t=json.load(sys.stdin)['timings']; print(f\"  -t $T | $L | {t['prompt_per_second']:.0f} ({t['prompt_n']} ток) | {t['predicted_per_second']:.2f}\")"
  done
  stop_server
done
echo "(8 ядер FX; генералист -ngl 99 --n-cpu-moe 27 -b/-ub 2048, контекст 16K)"
