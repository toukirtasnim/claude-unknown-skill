"""Tests for cause 5 — VS Code trust (the Dec 2 bug).

The tool must NEVER call `claude workspace-trust --json <path>` with a
path argument. These tests assert on behaviour (the file record decides)
and on the CLI-absent note; the no-path-argument rule is also checked by
inspecting the call site in test_cli.py.
"""

import os

from _helpers import Env


class TestTrust(Env):
    def test_untrusted_project(self):
        self.write_skill(where="project")
        self.trust_home(untrusted_projects=["/some/other/project"])
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "vscode-trust")
        self.assertIn("all project skills are affected, not just this one",
                      diagnosis.detail)
        self.assertIn("In VS Code, trust this folder", diagnosis.fix)
        self.assertIn("restart the Claude Code extension", diagnosis.fix)
        self.assertIn("re-run: claude-unknown-skill diagnose demo-skill",
                      diagnosis.fix)
        self.assertNotIn("workspace-trust --add", diagnosis.fix)
        self.assertIn("claude CLI not installed", diagnosis.trust_note)

    def test_trusted_project(self):
        self.write_skill(where="project")
        self.trust_home(trusted_projects=[self.project])
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_trusted_ancestor_covers_project(self):
        # Trust extends to subfolders: trusting the parent trusts the
        # project inside it.
        self.write_skill(where="project")
        parent = os.path.dirname(self.project)
        self.trust_home(trusted_projects=[parent])
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_explicit_false_is_untrusted(self):
        self.write_skill(where="project")
        self.trust_home(untrusted_projects=[self.project])
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "vscode-trust")

    def test_no_config_file_is_inconclusive(self):
        self.write_skill(where="project")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)
        self.assertIn("no readable trust record", diagnosis.trust_note)

    def test_empty_projects_map_is_inconclusive(self):
        self.write_skill(where="project")
        self.write_home_json({"projects": {}})
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_invalid_json_is_inconclusive(self):
        self.write_skill(where="project")
        self.write_home_json("{not json")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_trust_does_not_fire_for_personal_skills(self):
        # Trust hides project skills; a personal skill does not need the
        # project to be trusted.
        self.write_skill(where="personal")
        self.trust_home(untrusted_projects=["/some/other/project"])
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_trust_does_not_fire_when_skill_missing(self):
        # A skill that is not on disk in the project cannot be blamed on
        # trust — the layout fallback answers instead.
        self.trust_home(untrusted_projects=["/some/other/project"])
        diagnosis, _ = self.check("demo-skill")
        self.assertNotEqual(diagnosis.cause, "vscode-trust")
        self.assertEqual(diagnosis.cause, "layout")

    def test_trust_after_frontmatter(self):
        # Frontmatter (cause 3) runs before trust (cause 5).
        self.write_skill(content="---\nname: wrong\n---\n")
        self.trust_home(untrusted_projects=["/some/other/project"])
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")

    def test_trusted_folders_list_shape(self):
        # Defensive support for a trustedFolders list in ~/.claude.json.
        self.write_skill(where="project")
        self.write_home_json({"trustedFolders": [self.project]})
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)


if __name__ == "__main__":
    import unittest
    unittest.main()
