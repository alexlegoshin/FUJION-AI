#!/bin/bash
f=/mnt/models/image/qwen-image/qwen3vl_8b_int8_convrot.safetensors
a=$(stat -c %s $f); sleep 20; b=$(stat -c %s $f)
echo "размер $((b/1048576)) МиБ, за 20 с +$(((b-a)/1048576)) МиБ"
