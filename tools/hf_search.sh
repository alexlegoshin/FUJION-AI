#!/bin/bash
curl -s "https://huggingface.co/api/models?search=$1&limit=12&sort=downloads" | python3 -c "
import json,sys
for m in json.load(sys.stdin): print(m['id'], m.get('downloads'), m.get('lastModified','')[:10])"
