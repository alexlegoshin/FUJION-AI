#!/bin/bash
cd ~/src/prime-agent
grep -rnoE '(OPENAI_BASE_URL|base_url|api_base|PRIME_[A-Z_]*URL|--base-url|--model)[^,;)]{0,70}' README.md docs crates/*/src/config* crates/*/src/cli* 2>/dev/null | head -12 | cut -c1-170
grep -rnoE 'prime-agent (-p|--prompt|run|exec|--print) [^`]{0,50}' README.md docs 2>/dev/null | head -4 | cut -c1-150
ls docs 2>/dev/null | head
