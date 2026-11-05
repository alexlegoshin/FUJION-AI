#!/bin/bash
curl -s https://api.github.com/repos/mostlygeek/llama-swap/releases/latest | python3 -c "
import json,sys; r=json.load(sys.stdin); print('tag', r['tag_name'], r['published_at'])
for a in r['assets']:
    n=a['name']
    if 'linux_amd64' in n or 'checksum' in n.lower(): print(n, a['size'], a.get('digest',''), a['browser_download_url'])"
