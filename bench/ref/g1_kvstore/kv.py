"""Эталон g1: персистентное KV-хранилище с TTL и атомарной записью."""
import argparse, json, os, sys, tempfile, time


class KVStore:
    def __init__(self, path, now=time.time):
        self.path, self.now, self.data = path, now, {}
        if os.path.exists(path):
            try:
                raw = json.load(open(path, encoding="utf-8"))
            except json.JSONDecodeError as e:
                raise ValueError(f"invalid store file: {e}") from e
            t = self.now()
            self.data = {k: v for k, v in raw.items() if v[1] is None or v[1] > t}
            if len(self.data) != len(raw):
                self._save()

    def _live(self, k):
        e = self.data.get(k)
        return e is not None and (e[1] is None or e[1] > self.now())

    def _save(self):
        d = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".kv-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def set(self, key, value, ttl=None):
        old = self.data.get(key)
        self.data[key] = [value, None if ttl is None else self.now() + float(ttl)]
        try:
            self._save()
        except BaseException:
            if old is None:
                self.data.pop(key, None)
            else:
                self.data[key] = old
            raise

    def get(self, key, default=None):
        return self.data[key][0] if self._live(key) else default

    def delete(self, key):
        live = self._live(key)
        if key in self.data:
            del self.data[key]; self._save()
        return live

    def keys(self):
        return sorted(k for k in self.data if self._live(k))

    def purge(self):
        dead = [k for k in self.data if not self._live(k)]
        for k in dead:
            del self.data[k]
        if dead:
            self._save()
        return len(dead)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kv")
    ap.add_argument("--db", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set"); s.add_argument("key"); s.add_argument("value"); s.add_argument("--ttl", type=float)
    g = sub.add_parser("get"); g.add_argument("key")
    sub.add_parser("keys")
    d = sub.add_parser("del"); d.add_argument("key")
    a = ap.parse_args(argv)
    st = KVStore(a.db)
    if a.cmd == "set":
        st.set(a.key, a.value, a.ttl); return 0
    if a.cmd == "get":
        miss = object(); v = st.get(a.key, miss)
        if v is miss:
            return 1
        print(v); return 0
    if a.cmd == "keys":
        print("\n".join(st.keys())); return 0
    return 0 if st.delete(a.key) else 1


if __name__ == "__main__":
    sys.exit(main())
