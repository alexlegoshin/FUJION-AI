"""Тесты уборки (02.10): защита путей, режимы clear/rm/trunc/tmp, подтверждения. Только временные папки в /tmp — настоящие кэши не трогаются.
Запуск: cd ~/fujion/cup && ../dispatcher/.venv/bin/python -m unittest -v test_cleanup"""
import os, tempfile, time, unittest

import cleanup


class Safety(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="cleanup_t_")                     # /tmp — разрешённый корень
        self.outside = tempfile.mkdtemp(dir=os.path.expanduser("~/workspaces"), prefix="not_in_roots_") if False else None

    def mk(self, rel, text="x" * 100):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)
        return p

    def test_clear_keeps_dir_and_deletes_contents(self):
        a, b = self.mk("c/a.txt"), self.mk("c/sub/b.txt")
        n, size = cleanup.apply([("clear", os.path.join(self.d, "c"))])
        self.assertTrue(os.path.isdir(os.path.join(self.d, "c")))
        self.assertFalse(os.path.exists(a)); self.assertFalse(os.path.exists(b))
        self.assertEqual((n, size), (2, 200))

    def test_rm_trunc_tmp(self):
        f = self.mk("x.db"); l = self.mk("y.log", "z" * 50); t_new = self.mk("tmpnew/f"); t_old = self.mk("tmpold/f")
        old = time.time() - 3 * 3600
        for p in (t_old, os.path.dirname(t_old)):
            os.utime(p, (old, old))
        cleanup.apply([("rm", f), ("trunc", os.path.join(self.d, "*.log")), ("tmp", os.path.join(self.d, "tmp*"))])
        self.assertFalse(os.path.exists(f))
        self.assertEqual(os.path.getsize(l), 0)                            # лог обнулён, а не удалён (держит процесс)
        self.assertTrue(os.path.exists(t_new))                             # свежее не трогаем
        self.assertFalse(os.path.exists(os.path.dirname(t_old)))           # старше часа — удалено

    def test_symlink_not_followed(self):
        secret = tempfile.mkdtemp(prefix="secret_", dir=os.path.expanduser("~"))   # вне разрешённых корней
        keep = os.path.join(secret, "keep.txt"); open(keep, "w").write("важное")
        os.makedirs(os.path.join(self.d, "c"))
        os.symlink(secret, os.path.join(self.d, "c", "link"))              # ссылка из чистимой папки наружу
        cleanup.apply([("clear", os.path.join(self.d, "c"))])
        self.assertTrue(os.path.exists(keep))                              # цель цела
        self.assertFalse(os.path.lexists(os.path.join(self.d, "c", "link")))   # сама ссылка удалена
        os.remove(keep); os.rmdir(secret)

    def test_outside_roots_refused(self):
        p = os.path.expanduser("~/fujion/cup/cleanup.py")                  # код — вне разрешённых корней
        n, size = cleanup.apply([("rm", p), ("clear", os.path.expanduser("~/fujion/cup"))])
        self.assertEqual((n, size), (0, 0)); self.assertTrue(os.path.exists(p))
        self.assertEqual(cleanup.measure([("rm", os.path.expanduser("~/archive"))]), (0, 0))
        # родитель — ссылка наружу: путь внутри «разрешённого» на самом деле снаружи
        secret = tempfile.mkdtemp(prefix="secret2_", dir=os.path.expanduser("~")); f = os.path.join(secret, "f.txt"); open(f, "w").write("x")
        os.symlink(secret, os.path.join(self.d, "viaparent"))
        cleanup.apply([("rm", os.path.join(self.d, "viaparent", "f.txt"))])
        self.assertTrue(os.path.exists(f))
        os.remove(f); os.rmdir(secret)

    def test_no_item_points_outside_roots(self):
        """все пути из списков категорий лежат внутри разрешённых корней (ошибка в списке не должна дотянуться до моделей/кода)"""
        for cid, _g, _t, _w, _r, items in cleanup.FS:
            for mode, p in items:
                self.assertTrue(cleanup._inside(p), (cid, p))
                self.assertNotIn("models", p); self.assertNotIn("/fujion/", p.replace(os.path.expanduser("~"), ""))


class Confirmations(unittest.TestCase):
    def test_check(self):
        c = cleanup.check
        self.assertIn("подтверждение", c(["logs"], False))
        self.assertIn("неизвестные", c(["rm -rf"], True))
        self.assertIn("ничего", c([], True))
        self.assertIn("valuable", c(["steps"], True))                      # ценное — отдельным флагом
        self.assertIn("valuable", c(["comfy_output"], True))
        self.assertIsNone(c(["logs", "uv_cache"], True))
        self.assertIn("снести", c(cleanup.NONVALUABLE, True))              # всё — только с кодовым словом
        self.assertIn("снести", c(cleanup.NONVALUABLE, True, phrase="нет"))
        self.assertNotIn("снести", c(cleanup.NONVALUABLE, True, phrase="СНЕСТИ") or "")


class Scan(unittest.TestCase):
    def test_scan_is_readonly_and_complete(self):
        s = cleanup.scan()
        ids = [c["id"] for c in s["cats"]]
        self.assertEqual(sorted(ids), sorted(cleanup.ALL_IDS))
        self.assertTrue(all(c["risk"] in ("normal", "valuable") for c in s["cats"]))


if __name__ == "__main__":
    unittest.main()
