#!/bin/bash
# N5 голос: Piper (4 русских голоса) озвучивает фразу -> whisper.cpp (large-v3-turbo q8, CUDA) распознаёт -> доля ошибок в словах (WER).
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0
O=/mnt/e/Documents/Agents/_tests/voice; mkdir -p $O
P=~/engines/piper/.venv/bin/python; W=~/engines/whisper.cpp/build/bin/whisper-cli; M=/mnt/models/audio
TEXT="Проверка связи. Локальный стек ФУДЖИОН работает на старом компьютере, и это очень радует."
echo "фраза: $TEXT"
for v in irina denis dmitri ruslan; do
  t0=$(date +%s.%N)
  echo "$TEXT" | $P -m piper -m $M/piper/ru_RU-$v-medium.onnx -f $O/piper_$v.wav 2>/dev/null
  t1=$(date +%s.%N)
  dur=$(python3 -c "import wave; w=wave.open('$O/piper_$v.wav'); print(round(w.getnframes()/w.getframerate(),1))")
  txt=$($W -m $M/whisper/ggml-large-v3-turbo-q8_0.bin -l ru -nt -np -f $O/piper_$v.wav 2>/dev/null | tr -d '\n' | sed 's/^ *//')
  t2=$(date +%s.%N)
  wer=$(python3 - "$TEXT" "$txt" <<'PY'
import re, sys
n = lambda s: re.findall(r"\w+", s.lower().replace("ё", "е"))
a, b = n(sys.argv[1]), n(sys.argv[2])
d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
for i in range(1, len(a) + 1):
    for j in range(1, len(b) + 1):
        d[i][j] = min(d[i-1][j] + 1, d[i][j-1] + 1, d[i-1][j-1] + (a[i-1] != b[j-1]))
print(f"{d[-1][-1] / len(a) * 100:.0f}")
PY
)
  printf '%-7s озвучка %.1f с (звук %s с) · распознавание %.1f с · WER %s%% · «%s»\n' $v $(echo "$t1-$t0" | bc) $dur $(echo "$t2-$t1" | bc) $wer "$txt"
done
echo "файлы: $O"
