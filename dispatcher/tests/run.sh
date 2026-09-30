#!/bin/bash
# Прогон тестов Диспетчера: run.sh [модули…]. Сначала гасит хвосты прошлых прогонов (порты 18080/18090).
cd ~/fujion/dispatcher
for port in 18080 18090; do p=$(ss -ltnp 2>/dev/null | awk -v P=":$port" '$4 ~ P {print $6}' | grep -o 'pid=[0-9]*' | cut -d= -f2); [ -n "$p" ] && kill $p; done
sleep 1
sed -i 's/\r$//' *.py tests/*.py dispatcher.yaml
timeout ${T:-240} .venv/bin/python -m unittest -v ${@:-tests.test_b1 tests.test_b2 tests.test_b4 tests.test_b5 tests.test_b5_modes tests.test_b3} > /tmp/dispatcher_tests.log 2>&1
for port in 18080 18090; do p=$(ss -ltnp 2>/dev/null | awk -v P=":$port" '$4 ~ P {print $6}' | grep -o 'pid=[0-9]*' | cut -d= -f2); [ -n "$p" ] && kill $p; done   # хвосты не держат вывод
tail -${N:-40} /tmp/dispatcher_tests.log
