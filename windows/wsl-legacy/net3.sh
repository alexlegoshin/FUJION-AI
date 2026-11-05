#!/bin/bash
getent hosts pkg.pr.new | head -1 || echo "pkg.pr.new не резолвится"
for u in https://pkg.pr.new/ https://github.com https://huggingface.co https://registry.npmjs.org/; do
  curl -s -o /dev/null -w "$u %{http_code} %{time_total}s\n" --max-time 10 "$u"
done
