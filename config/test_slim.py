"""Тесты профилей агентов (config/slim.py): python3 -m unittest -v test_slim  (из ~/fujion/config)"""
import json, os, tempfile, unittest

import slim

AGENTS = ["opencode", "hermes", "kimi", "prime", "claude"]


class Profiles(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_every_agent_both_levels(self):
        for a in AGENTS:
            for lvl in ("slim", "core"):
                p = slim.profile(a, os.path.join(self.d, a + lvl), lvl)
                self.assertIn("args", p, (a, lvl))

    def test_rule_has_no_skill_list(self):
        """12.11: списка skills в промпте нет — skills включает человек в ЦУП (dispatcher/skills.py)"""
        r = slim.rule("hermes")
        self.assertNotIn("Available skills:", r)
        self.assertNotIn("/home/phoenix/fujion/skills", r)
        self.assertIn("Windows", r)

    def test_core_replaces_prompt(self):
        c = slim.profile("claude", self.d, "core")["args"]
        self.assertIn("--system-prompt", c)
        self.assertIn("Work loop", c[c.index("--system-prompt") + 1])
        self.assertNotIn("Available skills:", c[c.index("--system-prompt") + 1])
        s = slim.profile("claude", self.d, "slim")["args"]
        self.assertIn("--append-system-prompt", s)
        self.assertNotIn("--system-prompt", s)

    def test_claude_profiles_keep_native_commands(self):
        for level in ("core", "slim"):
            with self.subTest(level=level):
                args = slim.profile("claude", self.d, level)["args"]
                self.assertNotIn("--disable-slash-commands", args)
                self.assertNotIn("Skill", args[args.index("--tools") + 1].split(","))

    def test_prime_core_has_repl_notes(self):
        a = slim.profile("prime", self.d, "core")["args"]
        self.assertIn("-ns", a)
        self.assertIn("bash('cmd')", a[a.index("--system-prompt") + 1])

    def test_kimi_agent_file(self):
        p = slim.profile("kimi", self.d, "slim")
        af = p["args"][p["args"].index("--agent-file") + 1]
        t = open(af).read()
        self.assertIn("${base_prompt}", t)
        self.assertIn("tools: Read, Write, Edit, Bash, Grep, Glob, FetchURL, mcp__bridge__*\n", t)
        self.assertIn("builtin_product_skills = false", p["kimi_toml"])
        t = open(slim.profile("kimi", self.d, "core")["args"][1]).read()
        self.assertNotIn("${base_prompt}", t)          # core: файл агента — весь промпт
        self.assertIn("tools: Read, Write, Edit, Bash, Grep, Glob, FetchURL, mcp__bridge__*\n", t)

    def test_opencode(self):
        s = slim.profile("opencode", self.d, "slim")["opencode"]
        self.assertEqual(s["permission"]["task"], "deny")
        self.assertTrue(s["instructions"])
        c = slim.profile("opencode", self.d, "core")["opencode"]
        self.assertTrue(c["agent"]["build"]["prompt"].startswith("{file:"))

    def test_kimi_resume_restores_bound_profile(self):
        for level in ("core", "slim"):
            with self.subTest(level=level):
                profile = slim.profile("kimi", self.d, level, resume=True)
                self.assertEqual(profile["args"], [])
                self.assertIn("builtin_product_skills = false", profile["kimi_toml"])

    def test_hermes_core_env_and_soul(self):
        p = slim.profile("hermes", self.d, "core")
        self.assertEqual(p["env"], {"FUJION_CORE_PROMPT": "1"})
        self.assertEqual(p["args"], ["-t", "terminal,file,web"])
        self.assertIn("Work loop", open(p["over"][0][0]).read())
        self.assertNotIn("Hermes Agent", open(p["over"][0][0]).read())
        self.assertEqual(slim.profile("hermes", self.d, "slim").get("env"), {})

    def test_core_has_no_branding(self):
        core = open(os.path.join(slim.PROMPTS, "core.md")).read()
        for brand in ("Hermes", "opencode", "Kimi", "Claude", "Prime"):
            self.assertNotIn(brand, core)


if __name__ == "__main__":
    unittest.main()
