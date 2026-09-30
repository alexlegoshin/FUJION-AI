#!/usr/bin/env python3
"""gguf_info.py <файл.gguf> [фильтр] — метаданные GGUF (архитектура, слои, эксперты, контекст, шаблон) без numpy и без GPU."""
import struct, sys

T = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}


def rd(f, fmt):
    return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]


def rstr(f):
    return f.read(rd(f, "<Q")).decode("utf-8", "replace")


def val(f, t):
    if t in T:
        return rd(f, T[t])
    if t == 8:
        return rstr(f)
    if t == 9:
        at, n = rd(f, "<I"), rd(f, "<Q")
        items = [val(f, at) for _ in range(n)]
        return items if n <= 8 else f"[{n} элементов]"
    raise ValueError(t)


with open(sys.argv[1], "rb") as f:
    assert f.read(4) == b"GGUF", "не GGUF"
    ver, nt, nkv = rd(f, "<I"), rd(f, "<Q"), rd(f, "<Q")
    flt = sys.argv[2] if len(sys.argv) > 2 else ""
    print(f"GGUF v{ver}, тензоров {nt}")
    for _ in range(nkv):
        k = rstr(f); v = val(f, rd(f, "<I"))
        if k == "tokenizer.chat_template":
            v = f"<шаблон {len(v)} симв{', есть thinking' if 'think' in v else ''}>"
        if flt in k:
            print(f"  {k} = {v}")
