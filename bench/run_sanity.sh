#!/bin/bash
# Блок 2: перезапуск llama-swap с новым конфигом -> проверка всех профилей -> замер потоков генералиста.
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
sed -i 's/\r$//' $B/sanity.py $B/gen_threads.sh ~/fujion/models/llama-swap.yaml
sudo -n systemctl restart llama-swap && sleep 3 && systemctl is-active llama-swap
curl -s 127.0.0.1:8080/v1/models | python3 -c "import json,sys; print('профили:', ' '.join(m['id'] for m in json.load(sys.stdin)['data']))"
python3 $B/sanity.py "$@"
bash $B/gen_threads.sh
