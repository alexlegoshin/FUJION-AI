#!/usr/bin/env python3
"""«Вес» пойманных промптов: системный промпт, описания инструментов, сообщения — в токенах (токенизатор OmniCoder/Qwen,
llama-tokenize, только словарь — без GPU). Использование: prompt_weigh.py [агент ...]. Итог — results/prompt_weights.txt"""
import glob, json, os, subprocess, sys, tempfile

B = "/home/phoenix/fujion/bench"
TOK = os.path.expanduser("/home/phoenix/engines/llama.cpp/build/bin/llama-tokenize")
VOCAB = "/mnt/models/llm/omnicoder-9b-q4_k_m.gguf"


def ntok(text):
    if not text:
        return 0
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([TOK, "-m", VOCAB, "-f", f.name, "--ids", "--show-count", "--log-disable"], capture_output=True)
    os.unlink(f.name)
    for line in reversed(r.stdout.decode("utf-8", "ignore").splitlines()):
        if "Total number of tokens" in line:
            return int(line.split(":")[-1])
    return -1


def text_of(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in c)
    return ""


agents = sys.argv[1:] or sorted({os.path.basename(p).rsplit("_", 1)[0] for p in glob.glob(f"{B}/results/prompts/*.json")})
lines = []
for a in agents:
    files = sorted(glob.glob(f"{B}/results/prompts/{a}_*.json"))
    if not files:
        continue
    # берём самый тяжёлый запрос агента (основной, а не служебный)
    best = max(files, key=os.path.getsize)
    req = json.load(open(best, encoding="utf-8"))["request"]
    msgs = req.get("messages", [])
    system = text_of(req.get("system")) + "\n".join(text_of(m.get("content")) for m in msgs if m.get("role") in ("system", "developer"))
    user = "\n".join(text_of(m.get("content")) for m in msgs if m.get("role") == "user")
    tools = req.get("tools") or []
    s, t, u = ntok(system), ntok(json.dumps(tools, ensure_ascii=False)), ntok(user)
    lines.append(f"{a:14} системный {s:6} ток · инструменты {len(tools):3} шт {t:6} ток · сообщение {u:5} ток · ИТОГО до ответа ≈ {s + t + u:6} ток  ({len(files)} запросов, взят {os.path.basename(best)})")
out = "\n".join(lines)
print(out)
open(f"{B}/results/prompt_weights.txt", "a", encoding="utf-8").write(out + "\n")
