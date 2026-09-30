#!/bin/bash
B="/home/phoenix/fujion/bench"
export PATH=~/.local/bin:~/.kimi-code/bin:$PATH
command -v kimi >/dev/null || { curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash > /tmp/kimi_install.log 2>&1; export PATH=~/.local/bin:~/.kimi-code/bin:$PATH; }
command -v kimi || { tail -5 /tmp/kimi_install.log; ls ~/.kimi-code ~/.local/bin 2>/dev/null; exit 1; }
kimi --version 2>&1 | head -1
export KIMI_CODE_HOME=/tmp/kimi_trap; mkdir -p $KIMI_CODE_HOME
cat > $KIMI_CODE_HOME/config.toml <<T
default_model = "trap"
default_permission_mode = "auto"
[providers.trap]
type = "openai"
base_url = "http://127.0.0.1:8095/v1"
api_key = "trap"
[models."trap"]
provider = "trap"
model = "trap"
max_context_size = 65536
T
python3 "/home/phoenix/fujion/tools/prompt_trap.py" kimi-code 8095 >/dev/null & TP=$!; sleep 1
mkdir -p /tmp/trapws_k && cd /tmp/trapws_k
timeout 120 kimi -p "Write hello.py that prints hello" < /dev/null > /tmp/trap_kimi.log 2>&1; echo "код $?"
kill $TP; tail -4 /tmp/trap_kimi.log | cut -c1-200
python3 "/home/phoenix/fujion/tools/prompt_weigh.py" kimi-code
