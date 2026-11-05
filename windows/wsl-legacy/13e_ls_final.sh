#!/bin/bash
install -m 644 -o phoenix -g phoenix "/mnt/e/Documents/Claude Code/_outside/wsl/llama-swap/config.yaml" /home/phoenix/.config/llama-swap/config.yaml
sed -i 's/\r$//' /home/phoenix/.config/llama-swap/config.yaml
cat > /home/phoenix/.config/opencode/opencode.json <<'J'
{
  "$schema": "https://opencode.ai/config.json",
  "autoupdate": false,
  "share": "disabled",
  "model": "fujion/omni-q6",
  "provider": {
    "fujion": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "FUJION local (llama-swap)",
      "options": { "baseURL": "http://127.0.0.1:8080/v1" },
      "models": {
        "omni-q6": { "name": "OmniCoder 9B Q6 (64K)", "limit": { "context": 65536, "output": 8192 } },
        "omni-q4": { "name": "OmniCoder 9B Q4 (160K)", "limit": { "context": 163840, "output": 8192 } }
      }
    }
  }
}
J
chown phoenix:phoenix /home/phoenix/.config/opencode/opencode.json; echo "готово"
