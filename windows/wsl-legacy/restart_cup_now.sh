#!/bin/bash
curl -sL -m 30 https://huggingface.co/api/models/Comfy-Org/Qwen-Image-2.1/tree/main/text_encoders | python3 -c "import json,sys; [print(x['path'], round(x['size']/1048576)) for x in json.load(sys.stdin) if 'convrot' in x['path']]"
echo --- restart
sudo -n true 2>/dev/null; echo ok
