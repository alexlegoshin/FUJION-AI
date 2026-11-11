#!/usr/bin/python3
"""rm / unlink в песочнице агента в режиме bypass (01.10, правило Алексея «навсегда ничего не удалять»): вместо удаления —
перенос в корзину FUJION рядом (<проект>/.fujion-trash/<время>/… или <диск-папка>/.fujion-trash/…), человек разберёт.
/tmp песочницы (tmpfs, умирает с ней) и папки состояния агента — удаляются по-настоящему.
Подключается поверх /usr/bin/rm и /usr/bin/unlink (bwrap --ro-bind). Не граница безопасности: python os.remove и т. п.
её обходят — защищает от обычного `rm -rf` в командах агента."""
import os, shutil, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config"))
import paths  # noqa: E402  folder layout — config/paths.env

PROJECT = os.environ.get("FUJION_PROJECT", "")
ROOTS = [r for r in [PROJECT] + paths.RW_ROOTS if r]
REAL = ["/tmp/", os.path.expanduser("~/.local/share/"), os.path.expanduser("~/.cache/"), os.path.expanduser("~/.local/state/"),
        os.path.expanduser("~/.kimi-code/"), os.path.expanduser("~/.hermes/"), os.path.expanduser("~/.claude/"), os.path.expanduser("~/.prime/"),
        os.path.expanduser("~/workspaces/agent-cfg/")]
STAMP = time.strftime("%Y-%m-%d_%H%M%S")


def trash_for(p):
    for r in ROOTS:
        if p == r or p.startswith(r.rstrip("/") + "/"):
            return os.path.join(r, ".fujion-trash", STAMP, os.path.relpath(p, r)) if p != r else None
    return None


def main():
    me = os.path.basename(sys.argv[0])
    args, opts, end = [], set(), False
    for a in sys.argv[1:]:
        if not end and a == "--":
            end = True
        elif not end and a.startswith("--"):
            opts.add(a[2:])
        elif not end and a.startswith("-") and len(a) > 1:
            opts.update(a[1:])
        else:
            args.append(a)
    rec = me == "rm" and bool({"r", "R", "recursive"} & opts)
    force = bool({"f", "force"} & opts)
    code = 0
    for a in args:
        p = os.path.abspath(a)
        if not os.path.lexists(p):
            if not force:
                print(f"{me}: невозможно удалить '{a}': нет такого файла или каталога", file=sys.stderr); code = 1
            continue
        if os.path.isdir(p) and not os.path.islink(p) and not rec and not ({"d", "dir"} & opts and not os.listdir(p)):
            print(f"{me}: невозможно удалить '{a}': это каталог", file=sys.stderr); code = 1
            continue
        if ".fujion-trash" in p.split("/"):
            print(f"{me}: '{a}': корзину FUJION очищает только человек", file=sys.stderr); code = 1
            continue
        if any(p.startswith(x) for x in REAL):
            try:
                shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
            except OSError as e:
                print(f"{me}: {a}: {e}", file=sys.stderr); code = 1
            continue
        dst = trash_for(p)
        if not dst:
            print(f"{me}: '{a}': удаление запрещено (FUJION bypass) — вне разрешённых папок или корень папки", file=sys.stderr); code = 1
            continue
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(p, dst)
            print(f"FUJION: '{a}' перенесён в корзину {os.path.dirname(dst)} (удаление без человека запрещено; он разберёт)", file=sys.stderr)
        except OSError as e:
            print(f"{me}: {a}: {e}", file=sys.stderr); code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
