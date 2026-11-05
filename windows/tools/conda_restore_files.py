# 07.10: вернуть файлы пакетов conda (base), пропавшие из-за pip (urllib3-future перезаписал urllib3, его удаление снесло файлы).
# Для каждого пакета из conda-meta\*.json: файлы из списка "files", которых нет на месте, копируются из кэша F:\conda\pkgs\<пакет>\.
# python conda_restore_files.py [--apply]   (без --apply — только показать)
import json, os, shutil, sys

ROOT = r"C:\anaconda3"
PKGS = r"F:\conda\pkgs"            # 22.10: кэш пакетов перенесён с C: (~\.condarc → pkgs_dirs)
apply = "--apply" in sys.argv
miss_total, restored, no_src = 0, 0, []
for fn in sorted(os.listdir(os.path.join(ROOT, "conda-meta"))):
    if not fn.endswith(".json"):
        continue
    m = json.load(open(os.path.join(ROOT, "conda-meta", fn), encoding="utf-8"))
    dist = fn[:-5]
    src_root = os.path.join(PKGS, dist)
    missing = [f for f in m.get("files", []) if not os.path.exists(os.path.join(ROOT, f))]
    if not missing:
        continue
    miss_total += len(missing)
    print(f"{dist}: нет {len(missing)} файлов, напр. {missing[0]}")
    for f in missing:
        src = os.path.join(src_root, f)
        if not os.path.exists(src):
            no_src.append(f"{dist}: {f}")
            continue
        if apply:
            os.makedirs(os.path.dirname(os.path.join(ROOT, f)), exist_ok=True)
            shutil.copy2(src, os.path.join(ROOT, f))
            restored += 1
print(f"\nвсего пропало {miss_total}; {'возвращено ' + str(restored) if apply else 'холостой прогон'}; нет в кэше {len(no_src)}")
for x in no_src[:20]:
    print("  нет в кэше:", x)
