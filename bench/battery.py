#!/usr/bin/env python3
"""Базовая батарея моделей БЕЗ агента (N4, baseline v1): 22 коротких вопроса с автопроверкой.
10 функций на Python (свои тесты) · 5 счёт/логика · 3 русский язык · 4 строгий формат.
battery.py <профиль> [<режим nothink|think>] ...  — пары через «:», напр. omni-q6:nothink gen:think
Итог: bench/results/battery_<время>.jsonl + сводка."""
import json, os, re, subprocess, sys, tempfile, time, urllib.request

URL = "http://127.0.0.1:8080/v1/chat/completions"
OUT = f"/home/phoenix/fujion/bench/results/battery_{time.strftime('%m%d_%H%M')}.jsonl"
THINK = {"chat_template_kwargs": {"enable_thinking": True}, "temperature": 0.6, "top_p": 0.95, "presence_penalty": 0}

CODE = [  # (имя, задание, тесты)
    ("palindrome", "is_palindrome(s) -> bool: True if s reads the same backwards, ignoring case, spaces and punctuation (letters/digits only, any language).",
     "assert is_palindrome('А роза упала на лапу Азора')\nassert is_palindrome('No lemon, no melon!')\nassert not is_palindrome('abca')\nassert is_palindrome('')"),
    ("flatten", "flatten(x) -> list: flattens arbitrarily nested lists/tuples into one flat list, keeping order; strings are NOT split.",
     "assert flatten([1,[2,(3,[4])],'ab',[[]]]) == [1,2,3,4,'ab']\nassert flatten([]) == []"),
    ("roman", "roman_to_int(s) -> int for valid Roman numerals 1..3999.",
     "assert roman_to_int('MCMXCIV') == 1994\nassert roman_to_int('IV') == 4\nassert roman_to_int('MMMCMXCIX') == 3999"),
    ("topk", "top_words(text, k) -> list[tuple[str,int]]: k most frequent words (lowercase, words = runs of letters), ties broken alphabetically.",
     "assert top_words('b a b c a d', 2) == [('a',2),('b',2)]\nassert top_words('Кот кот пёс', 1) == [('кот',2)]"),
    ("intervals", "merge_intervals(iv) -> list: merge overlapping or touching closed intervals [a,b]; result sorted.",
     "assert merge_intervals([[5,6],[1,3],[2,4],[6,8]]) == [[1,4],[5,8]]\nassert merge_intervals([]) == []\nassert merge_intervals([[1,1]]) == [[1,1]]"),
    ("brackets", "balanced(s) -> bool: brackets ()[]{} balanced and properly nested; other chars ignored.",
     "assert balanced('a(b[c]{d}e)f')\nassert not balanced('(]')\nassert not balanced('((')\nassert balanced('')"),
    ("chunks", "chunks(seq, n) -> list of lists of size n (last may be shorter); n<=0 raises ValueError.",
     "assert chunks([1,2,3,4,5],2) == [[1,2],[3,4],[5]]\nassert chunks([],3) == []\ntry:\n    chunks([1],0); assert False\nexcept ValueError: pass"),
    ("snake", "camel_to_snake(s) -> str: 'HTTPServerError' -> 'http_server_error', 'getX' -> 'get_x', 'already_snake' unchanged.",
     "assert camel_to_snake('HTTPServerError') == 'http_server_error'\nassert camel_to_snake('getX') == 'get_x'\nassert camel_to_snake('already_snake') == 'already_snake'\nassert camel_to_snake('simpleTest') == 'simple_test'"),
    ("second", "second_largest(xs) -> second largest DISTINCT value, or None if it does not exist.",
     "assert second_largest([3,1,3,2]) == 2\nassert second_largest([5,5]) is None\nassert second_largest([]) is None\nassert second_largest([-1,-2]) == -2"),
    ("rle", "rle(s) -> str run-length encoding: 'aaabcc' -> 'a3b1c2'; empty -> ''.",
     "assert rle('aaabcc') == 'a3b1c2'\nassert rle('') == ''\nassert rle('zzzzzzzzzzzz') == 'z12'"),
]
MATH = [  # (имя, вопрос, ожидаемое число)
    ("скорость", "Поезд ехал 2 часа со скоростью 80 км/ч, потом 3 часа со скоростью 60 км/ч. Какая средняя скорость за весь путь, км/ч?", 68),
    ("кратные7", "Сколько трёхзначных чисел делятся на 7 без остатка?", 128),
    ("семья", "У мальчика 3 сестры. У каждой сестры 2 брата. Сколько всего детей в семье?", 5),
    ("проценты", "Сколько будет 15% от 240 плюс одна восьмая от 96?", 48),
    ("станки", "5 станков за 5 минут делают 5 деталей. За сколько минут 100 станков сделают 100 деталей?", 5),
]
RU = [  # (имя, вопрос, регэксп верного ответа)
    ("рубли", "Поставь слово в правильную форму и напиши только словосочетание: «пять (рубль)».", r"пять рублей"),
    ("стулья", "Напиши только словосочетание в правильной форме: «двадцать два (стул)».", r"двадцать два стула"),
    ("ошибки", "Исправь ошибки и напиши только исправленное предложение: «Он одел пальто и пошол в магазин по быстрому.»",
     r"(?=.*надел)(?=.*пош[её]л)(?=.*(по-быстрому|быстро|поскорее|поспешно|скорее))"),   # 30.09: «быстро» — тоже верное исправление
]
FMT = [  # (имя, вопрос, проверка-лямбда по тексту)
    ("json-поля", "Извлеки данные в JSON с ключами name, age (число), city. Только JSON, без пояснений. Текст: «Анне Петровой 34 года, живёт в Туле.»",
     lambda t: (lambda j: j.get("age") == 34 and "тул" in str(j.get("city", "")).lower() and "анн" in str(j.get("name", "")).lower())(json.loads(re.search(r"\{.*\}", t, re.S).group(0)))),
    ("json-массив", "Верни ТОЛЬКО JSON-массив из 3 объектов вида {\"id\": число, \"ok\": true/false}: id 1,2,3, ok true только у id 2.",
     lambda t: json.loads(re.search(r"\[.*\]", t, re.S).group(0)) == [{"id": 1, "ok": False}, {"id": 2, "ok": True}, {"id": 3, "ok": False}]),
    ("да-нет", "Ответь одним словом YES или NO: число 91 простое?", lambda t: t.strip().strip(".").upper() == "NO"),
    ("csv", "Выведи ТОЛЬКО CSV (без ``` и пояснений) с заголовком name,qty и двумя строками: apple 3, pear 5.",
     lambda t: [l.strip() for l in t.strip().splitlines() if l.strip()] == ["name,qty", "apple,3", "pear,5"]),
]


def ask(model, mode, text, max_tokens):
    body = {"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": max_tokens}
    if mode == "think":
        body.update(THINK)
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time()
    j = json.load(urllib.request.urlopen(req, timeout=3600))
    t = j.get("timings", {})
    return (j["choices"][0]["message"].get("content") or "").strip(), time.time() - t0, t.get("predicted_n", 0)


def run_code(ans, tests):
    m = re.findall(r"```(?:python|py)?\n(.*?)```", ans, re.S)
    src = "\n".join(m) if m else ans
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src + "\n" + tests + "\nprint('OK')\n")
    try:
        r = subprocess.run([sys.executable, f.name], capture_output=True, text=True, timeout=20)
        return "OK" in r.stdout
    except subprocess.TimeoutExpired:
        return False
    finally:
        os.unlink(f.name)


def last_number(t):
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", t.replace(" ", " "))
    return float(nums[-1].replace(",", ".")) if nums else None


pairs = [a.split(":") if ":" in a else (a, "nothink") for a in sys.argv[1:]]
for model, mode in pairs:
    mt = 6000 if mode == "think" else 1200
    res = []
    items = [("код", n, f"Write a Python function {spec} Reply with only the code in one ```python block.", ("code", tests)) for n, spec, tests in CODE]
    items += [("счёт", n, q + " В последней строке напиши только число.", ("num", v)) for n, q, v in MATH]
    items += [("русский", n, q, ("rx", rx)) for n, q, rx in RU]
    items += [("формат", n, q, ("fn", fn)) for n, q, fn in FMT]
    for kind, name, q, (ck, exp) in items:
        try:
            ans, sec, ntok = ask(model, mode, q, mt)
            if ck == "code":
                ok = run_code(ans, exp)
            elif ck == "num":
                ok = last_number(ans.splitlines()[-1] if ans else "") == exp or last_number(ans) == exp
            elif ck == "rx":
                ok = bool(re.search(exp, ans.lower().replace("ё", "е") if "ё" not in exp else ans.lower(), re.I | re.S))
            else:
                try:
                    ok = bool(exp(ans))
                except Exception:
                    ok = False
        except Exception as e:
            ans, sec, ntok, ok = f"ОШИБКА {e}", 0, 0, False
        rec = dict(model=model, mode=mode, kind=kind, name=name, ok=ok, sec=round(sec, 1), gen_tokens=ntok, answer=ans[:400])
        res.append(rec); open(OUT, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
    by = {}
    for r in res:
        by.setdefault(r["kind"], []).append(r["ok"])
    tot_t = sum(r["sec"] for r in res)
    print(f"{model:10} {mode:7} ИТОГО {sum(r['ok'] for r in res):2}/22 | " + " · ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by.items())
          + f" | {tot_t:.0f} с, вывод {sum(r['gen_tokens'] or 0 for r in res)} ток", flush=True)
print("файл:", OUT)
