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

    def test_shared_env_install_asks_project_env_does_not(self):
        """07.10: pip/conda в base — спросить; в окружение проекта — без вопроса"""
        for c in ["cd E:\\Documents\\Agents\\proj && C:\\anaconda3\\python.exe -m pip install fastapi uvicorn --quiet",
                  "pip install requests", "C:\\anaconda3\\Scripts\\conda.exe install -y numpy", "conda install -n base flask",
                  "npm install -g typescript", "conda run -n base pip install x"]:
            self.assertEqual(self.r(c), "ask", c)
        for c in ["C:\\anaconda3\\envs\\tutorscope\\python.exe -m pip install -r requirements.txt",
                  "C:\\anaconda3\\Scripts\\conda.exe create -y -n tutorscope --override-channels -c https://repo.anaconda.com/pkgs/main python=3.12",
                  "conda install -n tutorscope -y fastapi", "conda run -n tutorscope pip install fastapi",
                  "E:\\Documents\\Agents\\proj\\.venv\\Scripts\\pip.exe install x", "npm install", "npm install express",
                  # 22.10: окружение в папке проекта
                  "C:\\anaconda3\\Scripts\\conda.exe create -y -p E:\\Documents\\Agents\\proj\\.conda --override-channels -c https://repo.anaconda.com/pkgs/main python=3.12",
                  "C:\\anaconda3\\Scripts\\conda.exe install -y -p E:\\Documents\\Agents\\proj\\.conda numpy",
                  "E:\\Documents\\Agents\\proj\\.conda\\python.exe -m pip install --no-index --find-links .wheels x"]:
            self.assertEqual(self.r(c), "allow", c)

    def test_agreements_ask(self):
        """07.10: соглашения/лицензии — только человек"""
        for c in ["C:\\anaconda3\\Scripts\\conda.exe tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r",
                  "winget install Git.Git --accept-package-agreements --accept-source-agreements", "set CONDA_PLUGINS_AUTO_ACCEPT_TOS=yes && conda create -n x",
                  "procdump.exe /ACCEPTEULA -ma 123"]:
            self.assertEqual(P.classify(c, "win_cmd", "E:\\Documents\\Agents\\proj"), ("ask", "принятие соглашения / лицензии от имени человека"), c)
        self.assertEqual(self.r("C:\\anaconda3\\Scripts\\conda.exe tos view"), "allow")

    def test_deny_unchanged(self):
        for c in ["reg add HKCU\\Software\\X /v a /d 1", 'del "C:\\Windows\\System32\\x.dll"', "shutdown /s /t 0", "netsh advfirewall set allprofiles state off"]:
            self.assertEqual(self.r(c), "deny", c)


if __name__ == "__main__":
    unittest.main()
