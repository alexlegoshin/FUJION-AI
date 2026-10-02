"""02.10: Windows-пути агентов (E:\\..., E:/...) приводятся к /mnt/e/...; относительный и несуществующий cwd — ошибка до запроса человеку,
а не молчаливое создание папки «E:» рядом с мостом (так 02.10 не работал job_start у opencode)."""
import os, sys, tempfile, unittest

os.environ["BRIDGE_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server as S  # noqa: E402


class Paths(unittest.TestCase):
    def test_lin(self):
        self.assertEqual(S.lin(r"E:\Documents\Agents\x"), "/mnt/e/Documents/Agents/x")
        self.assertEqual(S.lin("E:/Documents/Agents/x"), "/mnt/e/Documents/Agents/x")
        self.assertEqual(S.lin('"C:\\Temp"'), "/mnt/c/Temp")
        self.assertEqual(S.lin("/mnt/e/Documents"), "/mnt/e/Documents")
        self.assertIsNone(S.lin(None))

    def test_cwd_error(self):
        self.assertIsNone(S.cwd_error(None))
        self.assertIsNone(S.cwd_error(tempfile.gettempdir()))
        self.assertIn("абсолютным", S.cwd_error("E:x/y"))
        self.assertIn("папки нет", S.cwd_error("/mnt/e/нет_такой_папки_xyz"))


if __name__ == "__main__":
    unittest.main()
