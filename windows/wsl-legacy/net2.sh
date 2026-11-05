#!/bin/bash
for u in https://pkg.pr.new https://pkg.pr.new/@solidjs/start@dfb2020 https://registry.npmjs.org/; do printf "%-50s " "$u"; curl -s -o /dev/null -m 15 -w "%{http_code} %{remote_ip}\n" "$u" || echo "FAIL $?"; done; getent hosts pkg.pr.new
