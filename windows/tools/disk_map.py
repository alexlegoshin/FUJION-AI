"""Опись дисков: размер папок верхнего уровня (и второго — для крупных). Только чтение. Вывод — JSON + текст."""
import os, sys, json, time

import re
STEAM = {}   # путь steamapps -> (байт, игр) по манифестам

def steam_size(steamapps):
    if steamapps not in STEAM:
        tot, games = 0, []
        for f in os.listdir(steamapps):
            if f.startswith("appmanifest_") and f.endswith(".acf"):
                t = open(os.path.join(steamapps, f), encoding="utf-8", errors="ignore").read()
                n = re.search(r'"name"\s+"([^"]*)"', t); s = re.search(r'"SizeOnDisk"\s+"(\d+)"', t)
                if s:
                    tot += int(s.group(1)); games.append((n.group(1) if n else f, int(s.group(1))))
        STEAM[steamapps] = (tot, sorted(games, key=lambda g: -g[1]))
    return STEAM[steamapps][0]

def size_of(path):
    total, files = 0, 0
    stack = [path]
    while stack:
        p = stack.pop()
        if os.path.basename(p).lower() == "steamapps" and os.path.isdir(p):
            total += steam_size(p)   # игры Steam — по манифестам, без обхода файлов
            continue
        try:
            with os.scandir(p) as it:
                for e in it:
                    try:
                        if e.is_symlink() or e.is_junction():   # junction (scoop current, кэши на F:) — не считать дважды
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                            files += 1
                    except OSError:
                        pass
        except OSError:
            pass
    return total, files

out = {}
lines = []
for drive in sys.argv[1:]:
    root = drive + "\\"
    t0 = time.time()
    rows = []
    try:
        entries = list(os.scandir(root))
    except OSError as ex:
        lines.append(f"{drive} недоступен: {ex}")
        continue
    loose = 0
    for e in entries:
        try:
            if e.is_symlink():
                continue
            if e.is_dir(follow_symlinks=False):
                s, n = size_of(e.path)
                sub = []
                if s > 20 * 2**30:  # крупное — раскрыть на уровень ниже
                    try:
                        for c in os.scandir(e.path):
                            if c.is_dir(follow_symlinks=False) and not c.is_symlink():
                                cs, cn = size_of(c.path)
                                if cs > 2 * 2**30:
                                    sub.append((c.name, cs))
                    except OSError:
                        pass
                rows.append((e.name, s, n, sorted(sub, key=lambda x: -x[1])[:10]))
            else:
                loose += e.stat(follow_symlinks=False).st_size
                if e.stat(follow_symlinks=False).st_size > 1 * 2**30:
                    rows.append((e.name + " (файл)", e.stat(follow_symlinks=False).st_size, 1, []))
        except OSError:
            pass
    rows.sort(key=lambda r: -r[1])
    out[drive] = rows
    lines.append(f"=== {drive}  ({time.time() - t0:.0f} с)")
    for name, s, n, sub in rows:
        if s < 0.3 * 2**30:
            continue
        lines.append(f"  {s / 2**30:8.1f} ГБ  {name}  ({n} файлов)")
        for cn, cs in sub:
            lines.append(f"  {'':8}    └ {cs / 2**30:6.1f} ГБ  {cn}")
    lines.append(f"  (мелкие файлы в корне: {loose / 2**20:.0f} МБ)")
for sa, (tot, games) in STEAM.items():
    lines.append(f"\n=== Steam: {sa} — {tot / 2**30:.1f} ГБ, игр {len(games)} (по манифестам)")
    for n, s in games:
        lines.append(f"  {s / 2**30:8.1f} ГБ  {n}")
res = os.path.join(os.path.dirname(os.path.abspath(__file__)), "disk_map.txt")
open(res, "w", encoding="utf-8").write("\n".join(lines))
print("\n".join(lines))
