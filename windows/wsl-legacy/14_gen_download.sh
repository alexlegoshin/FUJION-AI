#!/bin/bash
# N1: генералист Qwen3.6-35B-A3B UD-Q4_K_M + mmproj-F16 (зрение) -> /mnt/models/llm, SHA256.
set -e
models-up; cd /mnt/models/llm
R=https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/main
get() { local f=$1 s=$2 o=${3:-$1}; t0=$(date +%s)
  curl -fL -C - --retry 5 --retry-delay 5 -s -S -o "$o" "$R/$f"
  echo "$f: $(( $(date +%s)-t0 )) с, $(du -h "$o" | cut -f1)"; echo "$s  $o" | sha256sum -c -; }
get Qwen3.6-35B-A3B-UD-Q4_K_M.gguf ac0e2c1189e055faa36eff361580e79c5bd6f8e76bffb4ce547f167d53e31a61 qwen3.6-35b-a3b-ud-q4_k_m.gguf
get mmproj-F16.gguf 8971ee4f331ff0a4c609374f32984b3d4e6dc086c0aa35f1d637fad1829e887f qwen3.6-35b-a3b-mmproj-f16.gguf
df -h /mnt/models | tail -1
