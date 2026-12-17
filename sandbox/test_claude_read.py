import unittest

from claude_read import project_file


class ClaudeRead(unittest.TestCase):
    project = "/mnt/f/Documents/Agent Tests/Read Fixture"

    def test_drive_path_and_claude_resolved_form(self):
        value = r"f:\documents\Agent Tests\Read Fixture\проверка.txt"
        for path in (value, self.project + "/" + value):
            with self.subTest(path=path):
                self.assertEqual(project_file(path, self.project), self.project + "/проверка.txt")

    def test_only_absolute_drive_paths_inside_the_project(self):
        for path in (
            self.project + "/проверка.txt",
            r"F:relative.txt",
            r"F:\Documents\Agent Tests\Read Fixture\..\elsewhere.txt",
            r"F:\Documents\Agent Tests\Read Fixture 2\elsewhere.txt",
            r"C:\Windows\elsewhere.txt",
            r"\\server\share\elsewhere.txt",
        ):
            with self.subTest(path=path):
                self.assertIsNone(project_file(path, self.project))
