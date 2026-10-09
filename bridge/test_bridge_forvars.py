"""09.10: переменные циклов for в .cmd-скрипте моста (живой прогон prime: `for /R %I in (*.py)` ломался). Запуск: python -m unittest test_bridge_forvars"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import batch_for_vars as B  # noqa: E402


class ForVars(unittest.TestCase):
    def test_simple_and_modifiers(self):
        self.assertEqual(B("for /R %I in (*.py) do @echo %~nxI %I"), "for /R %%I in (*.py) do @echo %%~nxI %%I")

    def test_env_vars_untouched(self):
        self.assertEqual(B("echo %PATH% & for %f in (a b) do echo %f %USERPROFILE%"), "echo %PATH% & for %%f in (a b) do echo %%f %USERPROFILE%")

    def test_for_f_with_options(self):
        self.assertEqual(B('for /F "tokens=1,2" %a in (\'dir /b\') do echo %a %b'), 'for /F "tokens=1,2" %%a in (\'dir /b\') do echo %%a %b')

    def test_already_doubled_and_no_for(self):
        self.assertEqual(B("for %%I in (x) do echo %%I"), "for %%I in (x) do echo %%I")
        self.assertEqual(B('dir "%LOCALAPPDATA%" /b'), 'dir "%LOCALAPPDATA%" /b')

    def test_letter_not_inside_env_var(self):
        # переменная цикла L — %LOCALAPPDATA% не трогаем (после L идёт буква)
        self.assertEqual(B("for %L in (1) do echo %L %LOCALAPPDATA%"), "for %%L in (1) do echo %%L %LOCALAPPDATA%")


if __name__ == "__main__":
    unittest.main()
