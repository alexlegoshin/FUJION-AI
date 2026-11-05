#!/bin/bash
cd ~/src/prime-agent
grep -rnoE '"?models\.json"?|providers\.json|\.prime-agent/[a-z_./-]+|~/\.[a-z-]+/[a-z_./-]+' crates --include=*.rs | grep -v test | sort -u -t: -k3 | head -12 | cut -c1-150
grep -rn 'baseUrl\|base_url' crates/pa-core/src/models/*.rs 2>/dev/null | grep -iE 'custom|openai|config' | head -6 | cut -c1-170
ls crates; grep -rlE '"--print"|short = .p.|print mode' crates/pa-cli/src | head -3
