"""Поиск в транскрипте сессии (jsonl): реплики ПОЛЬЗОВАТЕЛЯ по ключевым словам. Только чтение.
transcript_grep.py <слово1,слово2,...> [макс. длина реплики]"""
import json, sys, io

path = r"C:\Users\Alexey Legoshin\.claude\projects\E--Documents-Claude-Code\2dd19e74-0926-4663-a0dd-03a63a36d663.jsonl"
words = [w.lower() for w in sys.argv[1].split(",")]
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 700
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
n = 0
with io.open(path, encoding="utf-8") as f:
    for ln, line in enumerate(f, 1):
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get("type") != "user":
            continue
        m = o.get("message") or {}
        c = m.get("content")
        if isinstance(c, list):
            texts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
            text = "\n".join(texts)
        else:
            text = c or ""
        if not text or "<system-reminder>" in text[:40] or text.startswith("This session is being continued"):
            continue
        low = text.lower()
        if any(w in low for w in words):
            n += 1
            print(f"--- строка {ln} | {o.get('timestamp', '')}")
            print(text[:limit].replace("\r", ""))
print("\nнайдено реплик:", n)
