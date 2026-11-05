#!/bin/bash
install -m 644 -o phoenix -g phoenix "/mnt/e/Documents/Claude Code/_outside/wsl/llama-swap/config.yaml" /home/phoenix/.config/llama-swap/config.yaml
sed -i 's/\r$//' /home/phoenix/.config/llama-swap/config.yaml
sudo -u phoenix bash -lc 'models-up' ; systemctl start llama-swap; sleep 2
python3 - <<'PY'
import json, time, urllib.request, base64, struct, zlib
def png(w=64, h=64):  # красный квадрат — проверка «зрения»
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")
img = "data:image/png;base64," + base64.b64encode(png()).decode()
for name, content in (("текст", "What is 17*23? Answer with the number only."),
                      ("зрение", [{"type": "text", "text": "What color is this image? One word."}, {"type": "image_url", "image_url": {"url": img}}])):
    t0 = time.time()
    b = {"model": "gen", "messages": [{"role": "user", "content": content}], "max_tokens": 20}
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}), timeout=600))
    print(f"gen {name}: {time.time()-t0:.0f} с -> {r['choices'][0]['message']['content'].strip()!r}")
PY
nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 0; systemctl stop llama-swap
