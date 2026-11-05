#!/bin/bash
cd ~/src/prime-agent
grep -rlE 'OPENAI_BASE_URL|"base_url"|base_url:|openai_compatible|OpenAICompat' crates --include=*.rs | head -8
grep -rhoE 'env::var\("[A-Z_]+"\)' crates --include=*.rs | sort -u | head -30 | tr '\n' ' '; echo
grep -nE 'prime-agent|--' README.md | grep -iE 'prompt|run |exec|headless|-p ' | head -8 | cut -c1-160
