"""Tests for causes 4 (plugin namespace), 6 (scope) and 7 (MCP)."""

import json
import os

from _helpers import Env, fake_token


class TestPlugin(Env):
    def test_project_plugin(self):
        self.write(os.path.join(".claude", "plugins", "demo-plugin",
                                "skills", "demo-skill", "SKILL.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "plugin-namespace")
        self.assertIn(".claude/plugins/demo-plugin/skills/demo-skill/"
                      "SKILL.md", diagnosis.detail)
        self.assertEqual(diagnosis.fix,
                         "call it as /demo-plugin:demo-skill, not "
                         "/demo-skill")

    def test_personal_plugin(self):
        self.write(os.path.join(".claude", "plugins", "my-plugin",
                                "skills", "demo-skill", "SKILL.md"),
                   "---\nname: demo-skill\n---\n", root=self.home)
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "plugin-namespace")
        self.assertIn("/my-plugin:demo-skill", diagnosis.fix)

    def test_loadable_skill_beats_plugin(self):
        self.write_skill(where="project")
        self.write(os.path.join(".claude", "plugins", "demo-plugin",
                                "skills", "demo-skill", "SKILL.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_plugin_with_bad_frontmatter_in_project_wins(self):
        # Cause 3 runs before cause 4: a broken project SKILL.md is the
        # verdict even when a plugin copy exists.
        self.write_skill(content="---\nname: wrong\n---\n")
        self.write(os.path.join(".claude", "plugins", "demo-plugin",
                                "skills", "demo-skill", "SKILL.md"),
                   "---\nname: demo-skill\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")


class TestScope(Env):
    def test_cloud_personal_only(self):
        self.write_skill(where="personal")
        diagnosis, code = self.check("demo-skill", cloud=True)
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "scope")
        self.assertIn("never load in cloud/Cowork sessions",
                      diagnosis.detail)
        self.assertIn("cp -r ", diagnosis.fix)
        self.assertIn(".claude/skills/demo-skill", diagnosis.fix)

    def test_personal_only_without_cloud_is_fine(self):
        # Without --cloud the tool must not guess the session type.
        self.write_skill(where="personal")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_cloud_project_skill_is_fine(self):
        self.write_skill(where="project")
        diagnosis, code = self.check("demo-skill", cloud=True)
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_synced_skill_not_yet_synced(self):
        # Name appears in ~/.claude.json, no folder anywhere.
        self.write_home_json({
            "projects": {},
            "syncedSkills": ["demo-skill"],
        })
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "scope")
        self.assertIn("claude.ai-synced", diagnosis.detail)
        self.assertIn("let the claude.ai sync finish", diagnosis.fix)

    def test_synced_name_not_in_config_is_layout(self):
        self.write_home_json({"projects": {}})
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "layout")
        self.assertIn("does not exist", diagnosis.detail)

    def test_name_inside_a_path_does_not_false_positive(self):
        # A project path that merely contains the skill name is not a
        # synced skill: the quoted-string search must not match it.
        self.write_home_json({
            "projects": {
                "/home/demo/code/demo-skill": {"hasTrustDialogAccepted": True}
            }
        })
        diagnosis, _ = self.check("demo-skill")
        self.assertNotEqual(diagnosis.cause, "scope")
        self.assertEqual(diagnosis.cause, "layout")

    def test_scope_never_prints_tokens(self):
        # ~/.claude.json can hold credentials next to the skill name.
        # The scope detail must never echo file contents.
        token = fake_token()
        self.write_home_json(
            '{"projects": {}, "syncedSkills": ["demo-skill"], '
            '"apiKey": "%s"}' % token)
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "scope")
        self.assertNotIn(token, diagnosis.detail)
        self.assertNotIn(token, json.dumps(diagnosis.to_json()))


class TestMcp(Env):
    def _write_mcp(self, servers, root=None):
        return self.write(".mcp.json", json.dumps({"mcpServers": servers}),
                          root=root or self.project)

    def test_dynamic_manifest_skill_dropped(self):
        self._write_mcp({"demo": {"command": "demo-server",
                                  "skills": ["other-skill"]}})
        diagnosis, code = self.check("demo:checklist")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "mcp")
        self.assertIn('server "demo"', diagnosis.detail)
        self.assertIn("not in its static skill list", diagnosis.detail)
        self.assertIn("create .claude/skills/checklist/SKILL.md",
                      diagnosis.fix)
        self.assertIn("call it as /checklist", diagnosis.fix)

    def test_server_with_no_static_list(self):
        # No skills key at all: the skill is absent from the static list.
        self._write_mcp({"demo": {"command": "demo-server"}})
        diagnosis, _ = self.check("demo:checklist")
        self.assertEqual(diagnosis.cause, "mcp")

    def test_skill_in_static_list_is_not_mcp(self):
        self._write_mcp({"demo": {"command": "demo-server",
                                  "skills": ["checklist"]}})
        diagnosis, _ = self.check("demo:checklist")
        self.assertNotEqual(diagnosis.cause, "mcp")
        self.assertEqual(diagnosis.cause, "layout")

    def test_server_missing_is_not_mcp(self):
        self._write_mcp({"other": {"command": "other-server",
                                   "skills": []}})
        diagnosis, _ = self.check("demo:checklist")
        self.assertNotEqual(diagnosis.cause, "mcp")
        self.assertEqual(diagnosis.cause, "layout")

    def test_home_config_mcp_servers(self):
        self.write(".mcp.json", json.dumps({"mcpServers": {}}))
        self.write_home_json({"mcpServers": {
            "demo": {"command": "demo-server", "skills": ["other"]}}})
        # The home .claude.json is only read for mcpServers when the
        # project .mcp.json has no matching server.
        diagnosis, _ = self.check("demo:checklist")
        self.assertEqual(diagnosis.cause, "mcp")

    def test_no_colon_never_mcp(self):
        self._write_mcp({"demo": {"command": "demo-server",
                                  "skills": ["other-skill"]}})
        diagnosis, _ = self.check("checklist")
        self.assertNotEqual(diagnosis.cause, "mcp")
        self.assertEqual(diagnosis.cause, "layout")

    def test_colon_name_passes_name_check(self):
        # ":" is printable ASCII, so a namespaced name is a valid name.
        self._write_mcp({"demo": {"command": "demo-server",
                                  "skills": ["other-skill"]}})
        diagnosis, _ = self.check("demo:checklist")
        self.assertNotEqual(diagnosis.cause, "name")


if __name__ == "__main__":
    import unittest
    unittest.main()
