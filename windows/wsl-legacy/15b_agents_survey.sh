#!/bin/bash
cd ~/src
for r in hermes-agent kimi-code prime-agent claude-code; do
  echo "===== $r"
  ls $r | head -20 | tr '\n' ' '; echo
  f=$(ls $r/README* 2>/dev/null | head -1)
  grep -niE 'install|base_url|base-url|OPENAI_BASE|OPENAI_API_BASE|api_base|ANTHROPIC_BASE_URL|openai-compatible|openai compatible|custom provider|local model|ollama|llama\.cpp|vllm' "$f" 2>/dev/null | head -12 | cut -c1-170
done
