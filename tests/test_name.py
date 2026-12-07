"""Tests for cause 2 — the name itself is invalid (checked first)."""

import os

from _helpers import Env

ZWSP = "\u200b"


class TestName(Env):
    def test_clean_name_passes_name_check(self):
        # A clean name that is nowhere on disk falls through to cause 1.
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertEqual(code, 0)

    def test_zero_width_space_in_pasted_name(self):
        diagnosis, code = self.check("demo" + ZWSP + "skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("U+200B", diagnosis.detail)
        self.assertIn("zero-width space", diagnosis.detail)
        self.assertIn("U+200B", diagnosis.fix)
        self.assertIn("demoskill", diagnosis.fix)

    def test_control_character(self):
        diagnosis, _ = self.check("demo\x01skill")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("U+0001", diagnosis.detail)
        self.assertIn("control character", diagnosis.detail)

    def test_angle_bracket(self):
        diagnosis, _ = self.check("demo<skill")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("'<'", diagnosis.detail)

    def test_slash(self):
        diagnosis, _ = self.check("demo/skill")
        self.assertEqual(diagnosis.cause, "name")

    def test_backslash(self):
        diagnosis, _ = self.check("demo\\skill")
        self.assertEqual(diagnosis.cause, "name")

    def test_non_ascii(self):
        diagnosis, _ = self.check("démos-skill")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("U+00E9", diagnosis.detail)

    def test_reserved_anthropic_skills(self):
        diagnosis, _ = self.check("anthropic-skills")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("reserved by Claude Code", diagnosis.detail)
        self.assertIn("rename the skill folder and the name: line in its SKILL.md", diagnosis.fix)

    def test_reserved_synced(self):
        diagnosis, _ = self.check("synced")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("reserved", diagnosis.detail)

    def test_name_too_long(self):
        long_name = "a" * 100
        diagnosis, _ = self.check(long_name)
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("100 characters", diagnosis.detail)
        self.assertIn("at most 64", diagnosis.detail)

    def test_name_65_chars_fails(self):
        diagnosis, _ = self.check("b" * 65)
        self.assertEqual(diagnosis.cause, "name")

    def test_name_64_chars_passes_name_check(self):
        # Exactly 64 chars: the name check passes; the layout fallback
        # (cause 1, "does not exist") is what fires.
        diagnosis, _ = self.check("c" * 64)
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn("does not exist", diagnosis.detail)

    def test_name_check_beats_layout(self):
        # A bad name must never be reported as "skill not found".
        self.write_skill(name="demo-skill")
        diagnosis, _ = self.check("demo" + ZWSP + "skill")
        self.assertEqual(diagnosis.cause, "name")
        self.assertNotIn("does not exist", diagnosis.detail)

    def test_on_disk_hidden_char_folder(self):
        # The folder on disk hides a ZWSP; the user types the visible name.
        bad = "demo" + ZWSP + "skill"
        self.write(os.path.join(".claude", "skills", bad, "SKILL.md"),
                   "---\nname: demoskill\n---\n")
        diagnosis, code = self.check("demoskill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn("U+200B", diagnosis.detail)
        self.assertIn("U+200B", diagnosis.fix)
        self.assertIn("demoskill", diagnosis.fix)

    def test_on_disk_hidden_char_in_personal_dir(self):
        bad = "demo" + ZWSP + "skill"
        self.write(os.path.join(".claude", "skills", bad, "SKILL.md"),
                   "---\nname: demoskill\n---\n", root=self.home)
        diagnosis, _ = self.check("demoskill")
        self.assertEqual(diagnosis.cause, "name")
        self.assertIn(".claude/skills", diagnosis.detail)
        self.assertIn(self.home, diagnosis.detail)

    def test_case_difference_is_not_a_hidden_char(self):
        # Demo-Skill vs demoskill: no offending characters, so cause 2
        # must not fire on the folder scan.
        self.write(os.path.join(".claude", "skills", "Demo-Skill",
                                "SKILL.md"), "---\nname: Demo-Skill\n---\n")
        diagnosis, _ = self.check("demoskill")
        self.assertNotEqual(diagnosis.cause, "name")


if __name__ == "__main__":
    import unittest
    unittest.main()
