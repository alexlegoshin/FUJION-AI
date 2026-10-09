"""09.10: «перезапись» в своей папке проекта — без вопроса; вне проекта / путь переменной / «..» — спросить. python -m unittest test_policy_overwrite"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policy  # noqa: E402

CWD = r"E:\Documents\Agents\primetest"


class Overwrite(unittest.TestCase):
    def c(self, cmd):
        return policy.classify(cmd, "win_cmd", CWD)[0]

    def test_own_project_allowed(self):
        self.assertEqual(self.c(r"Set-Content -Path 'E:\Documents\Agents\primetest\count_lines.py' -Value $content"), "allow")
        self.assertEqual(self.c("Get-ChildItem | Out-File -FilePath stats.md"), "allow")
        # содержимое упоминает чужой путь (код скрипта), но пишем к себе
        self.assertEqual(self.c("$c = @\"\ntarget = r'E:\\Documents\\Agents\\TutorScope\\x'\n\"@; Set-Content -Path 'E:\\Documents\\Agents\\primetest\\a.py' -Value $c"), "allow")

    def test_foreign_or_unclear_asks(self):
        self.assertEqual(self.c(r"Set-Content -Path 'E:\Documents\Agents\TutorScope\scripts\count_lines.py' -Value $c"), "ask")
        self.assertEqual(self.c(r"Set-Content -Path $p -Value 1"), "ask")
        self.assertEqual(self.c(r"Set-Content -Path ..\other\x.txt -Value 1"), "ask")
        self.assertEqual(self.c(r"Set-Content x.txt 'positional'"), "ask")           # без -Path — не видно куда
        self.assertEqual(self.c(r"Set-Content -Path 'E:\Documents\Agents\primetest2\x' -Value 1"), "ask")   # соседняя папка с тем же началом

    def test_delete_still_asks(self):
        self.assertEqual(self.c(r"Remove-Item -Path 'E:\Documents\Agents\primetest\x.py'"), "ask")


if __name__ == "__main__":
    unittest.main()
