"""07.10: ask-правила моста — по командам, а не по путям (bypass спрашивал про `dir C:\\Users\\…\\scoop\\shims` как про «установку»)"""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policy as P  # noqa: E402


class PolicyPaths(unittest.TestCase):
    def r(self, c):
        return P.classify(c, "win_cmd", "E:\\Documents\\Agents\\proj")[0]

    def test_paths_are_not_commands(self):
        for c in ['dir C:\\Users\\Alexey Legoshin\\scoop\\shims',
                  'dir "C:\\Users\\Alexey Legoshin\\scoop\\shims\\"',
                  '"C:\\Users\\Alexey Legoshin\\scoop\\apps\\uv\\python\\shims\\python.exe" --version',
                  'start "" cmd /c "C:\\Users\\Alexey Legoshin\\scoop\\shims\\python3.exe -m http.server 8000"',
                  'type E:\\Documents\\Agents\\proj\\rm\\notes.txt',
                  'scoop list', 'winget show --id Git.Git']:
            self.assertEqual(self.r(c), "allow", c)

    def test_real_actions_still_ask(self):
        for c in ["scoop install python", "winget install --id Git.Git -e", "msiexec /i x.msi /qn", 'del "E:\\Documents\\Agents\\proj\\a.txt"',
                  "rd /s /q build", "move a.txt b.txt", "copy a.txt b.txt /y", "taskkill /PID 123 /F", "git push origin main",
                  'robocopy src dst /mir', "pip install --user requests"]:
            self.assertEqual(self.r(c), "ask", c)

    def test_deny_unchanged(self):
        for c in ["reg add HKCU\\Software\\X /v a /d 1", 'del "C:\\Windows\\System32\\x.dll"', "shutdown /s /t 0", "netsh advfirewall set allprofiles state off"]:
            self.assertEqual(self.r(c), "deny", c)


if __name__ == "__main__":
    unittest.main()
