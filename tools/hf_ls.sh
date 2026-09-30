#!/bin/bash
# Список файлов модели на HF (рекурсивно): размер + sha256. Аргументы: owner/repo [фильтр-regex]
curl -s -m 60 "https://huggingface.co/api/models/$1/tree/main?recursive=1" | python3 -c "
import json,sys,re
flt = sys.argv[1] if len(sys.argv) > 1 else '.'
for f in json.load(sys.stdin):
    if f.get('type') == 'file' and re.search(flt, f['path'], re.I) and f['path'].endswith(('.gguf','.safetensors','.bin','.onnx','.pt','.pth')):
        print(f\"{f['path']:70} {f.get('size',0)/1e9:7.2f} GB  sha256={(f.get('lfs') or {}).get('oid','')}\")" "${2:-.}"
