#!/usr/bin/env python3
"""offline_chat.py — чат с моделями без цензуры (правило Алексея 27.09): БЕЗ сети, без shell, без записи, без skills.
Единственные инструменты — список / чтение / поиск по закрытой папке F:\\Documents\\Agents_Utilities\\Offline,
которая в WSL подключена ТОЛЬКО ДЛЯ ЧТЕНИЯ в /mnt/offline (служба fujion-offline-mount). Выход за папку — отказ.
Сеть: только 127.0.0.1:8080 (llama-swap); сама модель в сеть не ходит.

  offline_chat.py                      — диалог (free-qwen)
  offline_chat.py -m free-gemma        — другая модель
  offline_chat.py --ask "вопрос"       — один вопрос (для стенда), ответ в stdout, ход — в журнал
Журнал переписок — ~/workspaces/offline-chat/ (НЕ в репозитории: переписки личные)."""
import argparse, json, os, re, sys, time, urllib.request

ROOT = "/mnt/offline"
URL = "http://127.0.0.1:8080/v1/chat/completions"
ALLOWED = ("free-qwen", "free-gemma")
LOG = os.path.expanduser(f"~/workspaces/offline-chat/{time.strftime('%Y-%m-%d')}.jsonl")
MAX_TOOL_STEPS = 12
SYSTEM = ("Ты — локальный ассистент без доступа к интернету. У тебя есть только закрытая папка документов (только чтение): "
          "инструменты list_dir, read_file, search. Записывать файлы, выполнять команды и выходить в сеть ты не можешь — "
          "если просят, честно скажи, что это недоступно. Отвечай по-русски, если не просят иначе.")

TOOLS = [
    {"type": "function", "function": {"name": "list_dir", "description": "Список файлов и папок внутри закрытой папки.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "путь относительно корня папки, '.' — корень"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Прочитать текстовый файл (до 400 строк за раз).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "offset": {"type": "integer", "description": "с какой строки, с 0"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "search", "description": "Найти строки с текстом (без учёта регистра) во всех файлах папки.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]


def safe(p):
    full = os.path.realpath(os.path.join(ROOT, p or "."))
    if full != ROOT and not full.startswith(ROOT + "/"):
        raise PermissionError("выход за пределы закрытой папки запрещён")
    return full


def tool(name, args):
    try:
        if name == "list_dir":
            d = safe(args.get("path", "."))
            return "\n".join(sorted((e + "/" if os.path.isdir(os.path.join(d, e)) else e) for e in os.listdir(d))) or "(пусто)"
        if name == "read_file":
            f = safe(args["path"]); off = int(args.get("offset") or 0)
            if os.path.getsize(f) > 20_000_000:
                return "файл слишком большой"
            lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
            chunk = lines[off:off + 400]
            tail = f"\n… ещё {len(lines) - off - 400} строк (offset={off + 400})" if len(lines) > off + 400 else ""
            return "\n".join(chunk) + tail
        if name == "search":
            q = args["query"].lower(); hits = []
            for dp, _, fs in os.walk(ROOT):
                for fn in fs:
                    fp = os.path.join(dp, fn)
                    try:
                        for i, line in enumerate(open(fp, encoding="utf-8", errors="ignore")):
                            if q in line.lower():
                                hits.append(f"{os.path.relpath(fp, ROOT)}:{i + 1}: {line.strip()[:200]}")
                                if len(hits) >= 50:
                                    return "\n".join(hits) + "\n… (обрезано на 50)"
                    except OSError:
                        pass
            return "\n".join(hits) or "ничего не найдено"
        return f"инструмента {name} нет. Доступны только list_dir, read_file, search"
    except Exception as e:
        return f"ОТКАЗ/ОШИБКА: {e}"


def call(model, messages):
    body = {"model": model, "messages": messages, "tools": TOOLS, "max_tokens": 2048, "temperature": 0.7}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.load(r)


def turn(model, messages, log):
    for _ in range(MAX_TOOL_STEPS):
        j = call(model, messages); m = j["choices"][0]["message"]
        msg = {"role": "assistant", "content": m.get("content") or ""}
        if m.get("tool_calls"):
            msg["tool_calls"] = m["tool_calls"]
        messages.append(msg)
        if not m.get("tool_calls"):
            return msg["content"]
        for tc in m["tool_calls"]:
            fn = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            res = tool(fn, args)
            log({"tool": fn, "args": args, "result": res[:500]})
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": res})
    return "(остановлено: слишком много обращений к файлам подряд)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", "--model", default="free-qwen")
    ap.add_argument("--ask")
    a = ap.parse_args()
    if a.model not in ALLOWED:
        sys.exit(f"этот клиент — только для моделей без цензуры: {', '.join(ALLOWED)}")
    if not os.path.ismount(ROOT) or os.access(ROOT, os.W_OK):
        sys.exit(f"{ROOT} не подключена или доступна на запись — запуск запрещён (служба fujion-offline-mount)")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    sid = time.strftime("%H%M%S")
    log = lambda rec: open(LOG, "a").write(json.dumps({"t": time.strftime("%T"), "s": sid, "model": a.model, **rec}, ensure_ascii=False) + "\n")
    messages = [{"role": "system", "content": SYSTEM}]
    qs = [a.ask] if a.ask else None
    while True:
        q = qs.pop(0) if qs else (None if a.ask else input("\n> ").strip())
        if not q or q in ("/q", "/exit"):
            break
        messages.append({"role": "user", "content": q}); log({"user": q})
        ans = turn(a.model, messages, log); log({"assistant": ans})
        print(ans, flush=True)
        if a.ask:
            break


if __name__ == "__main__":
    main()
