#!/bin/bash
# N2: монстр Qwen3.5-122B-A10B Q4_K_M (76.5 ГБ, ~/models-nvme) — только «запускается ли» и нагрузка на железо. Без тестов качества.
# Использование: monster_probe.sh <n-cpu-moe> [ctx]   Лог: bench/results/monster_<время>.txt
source ~/fujion/bench/lib.sh; [ "$CUDA_VISIBLE_DEVICES" = 0 ] || { echo "CUDA_VISIBLE_DEVICES не 0 — стоп"; exit 1; }
NCM=${1:-99}; CTX=${2:-16384}; P=8091
M=~/models-nvme/llm/qwen3.5-122b-a10b-q4_k_m/Qwen3.5-122B-A10B-Q4_K_M-00001-of-00003.gguf
OUT=~/fujion/bench/results/monster_$(date +%m%d_%H%M)_ncm$NCM.txt; SL=/tmp/monster_srv.log
exec > >(tee -a "$OUT") 2>&1
pgrep -f 'llama-(server|swap)' >/dev/null && { echo "занято: llama уже работает"; exit 1; }
rd() { awk '$3=="sdd"{print $6*512}' /proc/diskstats; }          # байт прочитано с диска C: (ext4.vhdx WSL)
shared() { /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -Command "[math]::Round(((Get-Counter '\GPU Adapter Memory(*)\Shared Usage').CounterSamples | Measure-Object CookedValue -Maximum).Maximum/1MB)" 2>/dev/null | tr -d '\r'; }
temps() { tail -1 /mnt/c/ProgramData/FUJION/guard.log | sed 's/.*пульс: //'; }
echo "== монстр: n-cpu-moe $NCM, контекст $CTX, $(date '+%F %T')"
echo "   до старта: $(free -g | awk '/Mem:/{print "RAM WSL занято "$3" из "$2" ГБ, кэш "$6}'), VRAM $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 0), shared $(shared) МБ, $(temps)"
sync; echo 3 | sudo -n tee /proc/sys/vm/drop_caches >/dev/null 2>&1   # холодный старт честно (если sudo без пароля разрешён — нет, так нет)
r0=$(rd); t0=$(date +%s)
~/engines/llama.cpp/build/bin/llama-server -m "$M" --host 127.0.0.1 --port $P -ngl 99 -fa on --jinja -c $CTX -np 1 --n-cpu-moe $NCM \
  --chat-template-kwargs '{"enable_thinking":false}' --temp 0.7 --top-p 0.8 --top-k 20 > $SL 2>&1 &
SP=$!
# пик нагрузки во время старта
( pk=0; while kill -0 $SP 2>/dev/null; do c=$(top -bn1 -p $SP | awk 'NR==8{print int($9)}'); [ "${c:-0}" -gt $pk ] && pk=$c; echo $pk > /tmp/monster_cpu; sleep 2; done ) &
until curl -s 127.0.0.1:$P/health | grep -q '"ok"'; do kill -0 $SP 2>/dev/null || { echo "СЕРВЕР УПАЛ"; tail -25 $SL; exit 1; }; sleep 2; [ $(( $(date +%s)-t0 )) -gt 1200 ] && { echo "старт > 20 мин — стоп"; kill $SP; exit 1; }; done
t1=$(date +%s); r1=$(rd)
echo "   старт: $((t1-t0)) с, прочитано с NVMe $(( (r1-r0)/1073741824 )) ГБ ($(( (r1-r0)/1048576/(t1-t0+1) )) МБ/с)"
grep -E 'n_layer|n_expert |n_expert_used|n_embd |model size|CUDA0 model buffer|CPU_Mapped model buffer|CUDA0 KV buffer|CUDA0 compute buffer|failed to fit|offloaded' $SL | sed 's/^.*\(print_info\|load_tensors\|llama_kv_cache\|sched_reserve\|common_fit\)[a-z_]*: */   /' | head -14
echo "   после старта: VRAM $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 0), shared $(shared) МБ, RSS $(( $(awk '/VmRSS/{print $2}' /proc/$SP/status)/1048576 )) ГБ, $(free -g | awk '/Mem:/{print "RAM WSL занято "$3", кэш "$6", доступно "$7}') ГБ"
for i in 1 2; do
  r0=$(rd); q0=$(date +%s.%N)
  R=$(curl -s -m 1800 127.0.0.1:$P/v1/chat/completions -H 'Content-Type: application/json' \
    -d '{"messages":[{"role":"user","content":"Сколько будет 17*23? Ответь одним числом."}],"max_tokens":24}')
  q1=$(date +%s.%N); r1=$(rd)
  echo "$R" | python3 -c "
import json,sys; r=json.load(sys.stdin); t=r.get('timings',{})
print(f'   запрос $i: ответ «{r[\"choices\"][0][\"message\"][\"content\"].strip()[:60]}» | ввод {t.get(\"prompt_n\")} ток {t.get(\"prompt_per_second\",0):.2f} ток/с | вывод {t.get(\"predicted_n\")} ток {t.get(\"predicted_per_second\",0):.3f} ток/с')" 2>/dev/null || echo "   запрос $i: ошибка: ${R:0:200}"
  echo "            всего $(python3 -c "print(round($q1-$q0))") с, прочитано с NVMe $(( (r1-r0)/1073741824 )) ГБ; $(temps); GPU $(nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader -i 0)"
done
echo "   пик CPU сервера при старте: $(cat /tmp/monster_cpu 2>/dev/null)%, Windows RAM: $(/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -Command "\$o=Get-CimInstance Win32_OperatingSystem; '{0:N1} из {1:N1} ГБ занято' -f ((\$o.TotalVisibleMemorySize-\$o.FreePhysicalMemory)/1MB),(\$o.TotalVisibleMemorySize/1MB)" | tr -d '\r')"
kill $SP; wait $SP 2>/dev/null; echo "== конец $(date +%T)"
