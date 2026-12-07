"""Tests for cause 1 — layout: the skill is in the wrong place."""

import os

from _helpers import Env


class TestLayout(Env):
    def test_singular_skill_dir(self):
        self.write(os.path.join(".claude", "skill", "demo-skill",
                                "SKILL.md"), "---\nname: demo-skill\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn(".claude/skill/demo-skill/SKILL.md", diagnosis.detail)
        self.assertEqual(
            diagnosis.fix,
            "mkdir -p .claude/skills/demo-skill && mv "
            ".claude/skill/demo-skill/SKILL.md "
            ".claude/skills/demo-skill/SKILL.md")

    def test_loose_file(self):
        self.write(os.path.join(".claude", "skills", "demo-skill.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertEqual(
            diagnosis.fix,
            "mkdir -p .claude/skills/demo-skill && mv "
            ".claude/skills/demo-skill.md "
            ".claude/skills/demo-skill/SKILL.md")

    def test_lowercase_skill_md(self):
        self.write(os.path.join(".claude", "skills", "demo-skill",
                                "skill.md"), "---\nname: demo-skill\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertEqual(
            diagnosis.fix,
            "mv .claude/skills/demo-skill/skill.md "
            ".claude/skills/demo-skill/SKILL.md")

    def test_folder_with_no_skill_md(self):
        os.makedirs(os.path.join(self.project, ".claude", "skills",
                                 "demo-skill"))
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn("create .claude/skills/demo-skill/SKILL.md",
                      diagnosis.fix)
        self.assertIn("name: demo-skill", diagnosis.fix)

    def test_nested_subdir(self):
        self.write(os.path.join("packages", "foo", ".claude", "skills",
                                "demo-skill", "SKILL.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn("packages/foo/.claude/skills/demo-skill/SKILL.md",
                      diagnosis.detail)
        self.assertIn("mv packages/foo/.claude/skills/demo-skill "
                      ".claude/skills/demo-skill", diagnosis.fix)

    def test_near_miss_order_singular_beats_loose(self):
        self.write(os.path.join(".claude", "skill", "demo-skill",
                                "SKILL.md"), "---\nname: demo-skill\n---\n")
        self.write(os.path.join(".claude", "skills", "demo-skill.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertIn(".claude/skill/demo-skill/SKILL.md", diagnosis.detail)

    def test_not_found_anywhere(self):
        diagnosis, code = self.check("nosuchskill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn("does not exist on disk", diagnosis.detail)
        self.assertEqual(
            diagnosis.fix,
            "mkdir -p .claude/skills/nosuchskill && create "
            ".claude/skills/nosuchskill/SKILL.md")
        self.assertIsNone(diagnosis.found_at)

    def test_project_skill_found(self):
        path = self.write_skill()
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)
        self.assertEqual(diagnosis.found_at,
                         ".claude/skills/demo-skill/SKILL.md")

    def test_personal_skill_found(self):
        self.write_skill(where="personal")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)
        # A fake home is shown as an absolute path, not ~/.
        self.assertTrue(diagnosis.found_at.endswith(
            ".claude/skills/demo-skill/SKILL.md"))
        self.assertIn(self.home, diagnosis.found_at)

    def test_personal_skill_found_with_fake_home(self):
        # With a fake home the display path is absolute, not ~/.
        self.write_skill(where="personal")
        diagnosis, _ = self.check("demo-skill")
        self.assertIn(self.home, diagnosis.found_at)

    def test_project_beats_personal(self):
        self.write_skill(where="project")
        self.write_skill(where="personal")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.found_at,
                         ".claude/skills/demo-skill/SKILL.md")


if __name__ == "__main__":
    import unittest
    unittest.main()
