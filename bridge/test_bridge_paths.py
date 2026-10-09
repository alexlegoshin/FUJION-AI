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


class WinPaths(unittest.TestCase):
    """07.10: пути WSL в Windows-командах переводятся"""
    def test_win_paths(self):
        self.assertEqual(S.win_paths(r"C:\anaconda3\envs\x\python.exe -m pytest /mnt/e/Documents/Agents/notesapi/tests/test_api.py -q"),
                         r"C:\anaconda3\envs\x\python.exe -m pytest E:\Documents\Agents\notesapi\tests\test_api.py -q")
        self.assertEqual(S.win_paths('Copy-Item "/mnt/e/Documents/Claude Code/a.txt" "E:\\b.txt"'), 'Copy-Item "E:\\Documents\\Claude Code\\a.txt" "E:\\b.txt"')
        self.assertEqual(S.win_paths("dir /mnt/c"), "dir C:\\")
        self.assertEqual(S.win_paths("curl.exe http://127.0.0.1:8100/mnt/e/x"), "curl.exe http://127.0.0.1:8100/mnt/e/x")   # часть URL — не трогаем
        self.assertEqual(S.win_paths("dir /s /b"), "dir /s /b")


class Ports(unittest.TestCase):
    """07.10: порт из команды job_start (uvicorn на 8090 упал на bind — порт держал проброс Диспетчера)"""
    def test_ports_in(self):
        self.assertEqual(S.ports_in("python.exe -m uvicorn main:app --host 127.0.0.1 --port 8090"), [8090])
        self.assertEqual(S.ports_in("python -m http.server 8000"), [8000])
        self.assertEqual(S.ports_in("npm run dev -- --port=5173"), [5173])
        self.assertEqual(S.ports_in("gunicorn app:app --bind 0.0.0.0:8100"), [8100])
        self.assertEqual(S.ports_in("set PORT=3000 && node server.js"), [3000])
        self.assertEqual(S.ports_in("dir /p"), [])

    def test_busy_port_refused(self):
        S.win_listeners, old = (lambda: {8090: (4228, "wslrelay.exe"), 8091: (5555, "python.exe")}), S.win_listeners
        S.job_of_pid, old_j = (lambda pid: "job_abc" if pid == 5555 else None), S.job_of_pid
        try:
            self.assertIn("Диспетчер", S.port_busy("uvicorn main:app --port 8090"))
            self.assertIn("твоей же задачей job_abc", S.port_busy("uvicorn main:app --port 8091"))     # 07.10: своя старая задача
            self.assertIsNone(S.port_busy("uvicorn main:app --port 8100"))
        finally:
            S.win_listeners, S.job_of_pid = old, old_j


class Scripts(unittest.TestCase):
    """02.10: команда агента уходит в Windows ФАЙЛОМ — через аргумент cmd.exe двойные кавычки превращались в \\" и команда ломалась"""
    def setUp(self):
        self._dir = S.SCRIPT_DIR
        S.SCRIPT_DIR = tempfile.mkdtemp()

    def tearDown(self):
        S.SCRIPT_DIR = self._dir

    def test_cmd_script_keeps_quotes_and_unicode(self):
        p, w = S.make_script("t1", 'dir "C:\\anaconda3" | findstr /c:"python.exe"\r\necho привет')
        raw = open(p, "rb").read()
        self.assertTrue(w.endswith("\\t1.cmd") and " " not in w)                  # путь без пробелов — не нужны кавычки в командной строке
        self.assertIn(b'"C:\\anaconda3"', raw); self.assertIn("привет".encode(), raw)
        self.assertTrue(raw.startswith(b"@echo off\r\nchcp 65001"))
        self.assertNotIn(b"PYTHONIOENCODING", raw)      # 09.10: окружение как у Алексея — переменная прятала баги кодировки в тестах
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))                          # только CRLF
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))                          # cmd BOM не любит

    def test_powershell_script_has_bom(self):
        p, w = S.make_script("t2", "Get-ChildItem 'C:\\'", shell="powershell")
        raw = open(p, "rb").read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf") and w.endswith(".ps1"))

    def test_job_script_redirects_to_log(self):
        p, _ = S.make_script("t3", "echo hi", log="E:\\x y\\.jobs\\t3.log")
        self.assertIn(b'call :main > "E:\\x y\\.jobs\\t3.log" 2>&1', open(p, "rb").read())

    def test_decode(self):
        self.assertEqual(S._decode("привет".encode("utf-8")), "привет")
        self.assertEqual(S._decode("привет".encode("cp866")), "привет")
        self.assertEqual(S._decode("hi".encode("utf-16")), "hi")

    def test_decode_cp1251_and_mixed_09_10(self):
        """Python в канал пишет ANSI (cp1251), cmd под chcp 65001 — utf-8, старые программы — cp866; бывает всё в одном журнале"""
        self.assertEqual(S._decode("Ошибка: файл 'nope.txt' не найден".encode("cp1251")), "Ошибка: файл 'nope.txt' не найден")
        self.assertEqual(S._decode("кот: 3\r\nпёс: 2".encode("cp1251")), "кот: 3\r\nпёс: 2")
        self.assertEqual(S._decode("Ёжик в тумане".encode("cp866")), "Ёжик в тумане")
        mixed = "Том в устройстве E имеет метку".encode("utf-8") + b"\n" + "FAILED тест_кириллица — ошибка".encode("cp1251") + \
            b"\n" + "Обмен пакетами с ya.ru".encode("cp866")
        self.assertEqual(S._decode(mixed), "Том в устройстве E имеет метку\nFAILED тест_кириллица — ошибка\nОбмен пакетами с ya.ru")

    def test_powershell_reads_native_output_as_ansi_09_10(self):
        p, _ = S.make_script("t4", "python -m pytest", shell="powershell")
        raw = open(p, "rb").read()
        self.assertIn(b"[Console]::OutputEncoding = [Text.Encoding]::Default", raw)
        self.assertNotIn(b"PYTHONIOENCODING", raw)


if __name__ == "__main__":
    unittest.main()
