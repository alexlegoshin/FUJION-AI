#!/bin/bash
# A2: OmniCoder Q6 C: -> D: (копия + SHA256, потом убрать с C:), Q4_K_M -> D: (SHA256), ~/models -> /mnt/models/llm, fstrim.
set -e
D="/mnt/e/Documents/Claude Code/_outside/wsl"
bash "$D/footprint.sh" "до A2-переноса"
models-up && echo "диск моделей: $(df -h /mnt/models | tail -1)"
L=/mnt/models/llm; Q6=omnicoder-9b-q6_k.gguf; S6=f0798688edbb25de4fe0dc7e682b2b257bf8580511eff620de71d12db1284d05
Q4=omnicoder-9b-q4_k_m.gguf; S4=550e8f7253c8e07997fbce2570d37259b69b0d21faf77e5ed518d4ee4c73d8b3
if [ -f ~/models/$Q6 ] && [ ! -L ~/models ]; then
  t0=$(date +%s); cp ~/models/$Q6 $L/$Q6; echo "копия Q6: $(( $(date +%s)-t0 )) с"
  (cd $L && echo "$S6  $Q6" | sha256sum -c -) && rm ~/models/$Q6 && echo "Q6 с C: убрана"
  rmdir ~/models && ln -s $L ~/models && echo "~/models -> $L"
fi
cd $L
t0=$(date +%s)
curl -fL -C - --retry 5 --retry-delay 3 -s -S -o "$Q4" "https://huggingface.co/Tesslate/OmniCoder-9B-GGUF/resolve/main/$Q4"
echo "Q4 скачана за $(( $(date +%s)-t0 )) с"; echo "$S4  $Q4" | sha256sum -c -
ls -la $L
sudo -n fstrim -v / 2>&1 || echo "fstrim: нужен root (сделаю отдельно)"
# скорость чтения с D: (холодный кэш не сбросить без root — оценка)
dd if=$L/$Q4 of=/dev/null bs=16M 2>&1 | tail -1
bash "$D/footprint.sh" "после A2-переноса"
