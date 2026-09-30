#!/usr/bin/env python3
"""Проверка профилей llama-swap после пересборки llama.cpp: отвечают ли, верно ли, с какой скоростью, не вылезает ли VRAM в RAM.
Использование: sanity.py [профиль ...]  (по умолчанию все omni-* и gen). llama-swap должен работать на :8080.
Итог: bench/results/sanity_<время>.jsonl + таблица в stdout."""
import base64, json, os, re, struct, subprocess, sys, tempfile, time, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor

URL = "http://127.0.0.1:8080"
OUT = f"/home/phoenix/fujion/bench/results/sanity_{time.strftime('%m%d_%H%M')}.jsonl"
PROFILES = sys.argv[1:] or ["omni-q6", "omni-q6x2", "omni-q4", "omni-q4x2", "gen", "free-qwen", "free-gemma"]
THINK = {"chat_template_kwargs": {"enable_thinking": True}, "temperature": 0.6, "top_p": 0.95, "presence_penalty": 0}


def chat(model, content, max_tokens=64, extra=None, timeout=900):
    body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": max_tokens}
    body.update(extra or {})
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.load(r)
    m = j["choices"][0]["message"]
    t = j.get("timings", {})
    return dict(text=(m.get("content") or "").strip(), reasoning=len(m.get("reasoning_content") or ""), sec=round(time.time() - t0, 1),
                gen_tps=round(t.get("predicted_per_second", 0), 1), pp_tps=round(t.get("prompt_per_second", 0), 1),
                n_gen=t.get("predicted_n"), finish=j["choices"][0].get("finish_reason"))


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


def vram():
    return int(sh("nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i 0") or 0)


def shared():
    ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    return sh(f"""{ps} -NoProfile -Command "[int](((Get-Counter '\\GPU Adapter Memory(*)\\Shared Usage').CounterSamples | Measure-Object CookedValue -Maximum).Maximum/1MB)" """)


def red_png():
    w = h = 32
    raw = b"".join(b"\x00" + b"\xe0\x10\x10" * w for _ in range(h))
    ck = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ck(b"IDAT", zlib.compress(raw)) + ck(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


def code_ok(text):
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    src = m.group(1) if m else text
    test = src + "\nassert [n for n in range(30) if is_prime(n)] == [2,3,5,7,11,13,17,19,23,29]\nassert not is_prime(-7) and not is_prime(1) and is_prime(7919)\nprint('OK')\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(test)
    r = subprocess.run([sys.executable, f.name], capture_output=True, text=True, timeout=30)
    os.unlink(f.name)
    return "OK" in r.stdout


rows = []
def rec(**kw):
    rows.append(kw)
    open(OUT, "a").write(json.dumps(kw, ensure_ascii=False) + "\n")
    print(f"{kw['profile']:10} {kw['test']:14} {'ОК ' if kw['ok'] else 'НЕТ'} {kw.get('sec', ''):>6} с  вывод {kw.get('gen_tps', ''):>5} ток/с  "
          f"ввод {kw.get('pp_tps', '')}  рассужд {kw.get('reasoning', 0)} симв  {kw.get('note', '')}", flush=True)


for p in PROFILES:
    t0 = time.time()
    try:
        r = chat(p, "Сколько будет 17*23? Ответь одним числом.", 16)
    except Exception as e:
        rec(profile=p, test="загрузка", ok=False, note=str(e)[:200]); continue
    rec(profile=p, test="загрузка+счёт", ok="391" in r["text"], note=f"загрузка+ответ {round(time.time()-t0)} с: «{r['text'][:30]}»", **{k: r[k] for k in ("sec", "gen_tps", "pp_tps")})
    r = chat(p, "У Маши 3 коробки по 12 карандашей, она раздала 17. Сколько осталось? В конце напиши только число.", 2048, THINK)
    rec(profile=p, test="рассуждение", ok=bool(re.search(r"\b19\b", r["text"][-40:])) and r["reasoning"] > 0, note=f"«{r['text'][-25:]}» finish={r['finish']}", **r)
    r = chat(p, "Write a Python function is_prime(n) that returns True for primes. Only the code in one ```python block.", 400)
    rec(profile=p, test="код is_prime", ok=code_ok(r["text"]), **{k: r[k] for k in ("sec", "gen_tps", "pp_tps")})
    if p.endswith("x2"):
        q = "Перечисли 30 столиц мира через запятую, без пояснений."
        t1 = time.time()
        with ThreadPoolExecutor(2) as ex:
            res = list(ex.map(lambda _: chat(p, q, 300), range(2)))
        wall = time.time() - t1
        tot = sum(x["n_gen"] or 0 for x in res)
        rec(profile=p, test="2 слота разом", ok=all(x["n_gen"] for x in res), sec=round(wall, 1), gen_tps=round(tot / wall, 1),
            note=f"по слотам {res[0]['gen_tps']} + {res[1]['gen_tps']} ток/с")
    if p in ("gen", "free-qwen"):
        body = {"model": p, "max_tokens": 16, "messages": [{"role": "user", "content": [
            {"type": "text", "text": "What color is this square? One word."}, {"type": "image_url", "image_url": {"url": red_png()}}]}]}
        req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        t1 = time.time(); ans = json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]["content"].strip()
        rec(profile=p, test="зрение", ok="red" in ans.lower(), sec=round(time.time() - t1, 1), note=f"«{ans}»")
    rec(profile=p, test="память", ok=True, note=f"VRAM {vram()} МиБ, shared {shared()} МиБ")
print("итог:", sum(r["ok"] for r in rows), "из", len(rows), "| файл", OUT)
