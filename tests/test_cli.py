"""Tests for the CLI surface: flags, exit codes, --json shape, --help."""

import io
import json
import os
import re
import sys
from contextlib import redirect_stdout, redirect_stderr

from unknown_skill.cli import main
from unknown_skill import __version__
from _helpers import Env, REPO_ROOT


def run_cli(argv):
    """Run main(argv), capturing stdout/stderr; return (exit, out, err)."""
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
    except SystemExit as exc:
        code = exc.code
    return code, out.getvalue(), err.getvalue()


class TestCli(Env):
    def test_version(self):
        code, out, _ = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn(__version__, out)

    def test_top_help(self):
        code, out, _ = run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("diagnose", out)
        self.assertIn("demo", out)
        self.assertIn("layout", out)
        self.assertIn("vscode-trust", out)
        self.assertIn("Exit codes", out)

    def test_diagnose_help(self):
        code, out, _ = run_cli(["diagnose", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--project", out)
        self.assertIn("--cloud", out)
        self.assertIn("--home", out)
        self.assertIn("test override", out)

    def test_no_args_is_usage_error(self):
        code, _, err = run_cli([])
        self.assertEqual(code, 2)

    def test_diagnose_no_name_is_usage_error(self):
        code, _, err = run_cli(["diagnose"])
        self.assertEqual(code, 2)
        self.assertIn("skill name", err)

    def test_bad_flag_is_usage_error(self):
        code, _, _ = run_cli(["diagnose", "demo-skill", "--nope"])
        self.assertEqual(code, 2)

    def test_missing_project_dir_is_usage_error(self):
        code, _, err = run_cli(["diagnose", "demo-skill", "--project",
                                "/definitely/not/a/dir"])
        self.assertEqual(code, 2)
        self.assertIn("project directory", err)

    def test_missing_home_is_usage_error(self):
        code, _, err = run_cli(["diagnose", "demo-skill", "--home",
                                "/definitely/not/a/home"])
        self.assertEqual(code, 2)
        self.assertIn("--home", err)

    def test_error_text_gate(self):
        code, out, _ = run_cli(["diagnose", "demo-skill",
                                "Something else broke",
                                "--project", self.project,
                                "--home", self.home])
        self.assertEqual(code, 1)
        self.assertIn("Not an Unknown-skill error", out)
        self.assertIn("paste the exact error text", out)

    def test_error_text_gate_case_insensitive(self):
        self.write_skill()
        code, out, _ = run_cli(["diagnose", "demo-skill",
                                "UNKNOWN SKILL: demo-skill",
                                "--project", self.project,
                                "--home", self.home])
        # Contains "Unknown skill" (any case): diagnosis proceeds, and the
        # skill loads fine, so no cause is found.
        self.assertEqual(code, 1)
        self.assertIn("No cause found", out)

    def test_error_text_matching_proceeds(self):
        self.write(os.path.join(".claude", "skill", "demo-skill",
                                "SKILL.md"), "---\nname: demo-skill\n---\n")
        code, out, _ = run_cli(["diagnose", "demo-skill",
                                "Unknown skill: demo-skill",
                                "--project", self.project,
                                "--home", self.home])
        self.assertEqual(code, 0)
        self.assertIn("Cause: layout", out)

    def test_json_shape_cause_found(self):
        self.write(os.path.join(".claude", "skill", "demo-skill",
                                "SKILL.md"), "---\nname: demo-skill\n---\n")
        code, out, _ = run_cli(["diagnose", "demo-skill", "--json",
                                "--project", self.project,
                                "--home", self.home])
        self.assertEqual(code, 0)
        obj = json.loads(out)
        self.assertEqual(set(obj.keys()),
                         {"skill", "cause", "cause_name", "detail", "fix",
                          "found_at", "checked", "matched"})
        self.assertEqual(obj["skill"], "demo-skill")
        self.assertEqual(obj["cause"], "layout")
        self.assertEqual(obj["cause_name"],
                         "Layout — skill is in the wrong place")
        self.assertTrue(obj["matched"])
        self.assertIsNone(obj["found_at"])
        self.assertIsInstance(obj["checked"], list)
        self.assertTrue(obj["checked"])

    def test_json_shape_no_cause(self):
        self.write_skill()
        code, out, _ = run_cli(["diagnose", "demo-skill", "--json",
                                "--project", self.project,
                                "--home", self.home])
        self.assertEqual(code, 1)
        obj = json.loads(out)
        self.assertIsNone(obj["cause"])
        self.assertIsNone(obj["cause_name"])
        self.assertFalse(obj["matched"])
        self.assertEqual(obj["found_at"],
                         ".claude/skills/demo-skill/SKILL.md")

    def test_json_is_only_stdout(self):
        self.write_skill()
        code, out, err = run_cli(["diagnose", "demo-skill", "--json",
                                  "--project", self.project,
                                  "--home", self.home])
        self.assertEqual(err, "")
        json.loads(out)  # must parse as exactly one JSON object

    def test_human_output_lines(self):
        self.write(os.path.join(".claude", "skill", "demo-skill",
                                "SKILL.md"), "---\nname: demo-skill\n---\n")
        code, out, _ = run_cli(["diagnose", "demo-skill",
                                "--project", self.project,
                                "--home", self.home])
        self.assertEqual(code, 0)
        self.assertIn("Cause: layout", out)
        self.assertIn("Problem: ", out)
        self.assertIn("Fix: mkdir -p .claude/skills/demo-skill", out)
        self.assertIn("Checked: ", out)

    def test_demo_list(self):
        code, out, _ = run_cli(["demo", "--list"])
        self.assertEqual(code, 0)
        for fixture in ("layout-singular", "name-hidden-char",
                        "frontmatter-no-dashes", "plugin-namespace",
                        "vscode-trust", "scope-cloud", "mcp-dynamic"):
            self.assertIn(fixture, out)
        self.assertIn("control-ok", out)

    def test_demo_unknown_id_is_usage_error(self):
        code, _, err = run_cli(["demo", "no-such-cause"])
        self.assertEqual(code, 2)
        self.assertIn("unknown demo", err)

    def test_demo_no_args_is_usage_error(self):
        code, _, err = run_cli(["demo"])
        self.assertEqual(code, 2)

    def test_demo_all_json_shape(self):
        code, out, _ = run_cli(["demo", "--all", "--json"])
        self.assertEqual(code, 0)
        obj = json.loads(out)
        self.assertTrue(obj["pass"])
        self.assertEqual(len(obj["results"]), 7)
        for item in obj["results"]:
            self.assertEqual(set(item.keys()),
                             {"demo", "expected", "actual", "pass",
                              "diagnosis"})
            self.assertTrue(item["pass"])
            self.assertEqual(item["expected"], item["actual"])

    def test_workspace_trust_never_called_with_a_path(self):
        # The Dec 2 bug is calling `claude workspace-trust --json <path>`.
        # Statically assert the only workspace-trust invocation list in
        # the engine is the no-args form.
        with open(REPO_ROOT + "/unknown_skill/diagnose.py",
                  encoding="utf-8") as handle:
            source = handle.read()
        invocations = re.findall(
            r"\[[^\]]*\"workspace-trust\"[^\]]*\]", source)
        self.assertEqual(invocations,
                         ['["claude", "workspace-trust", "--json"]'])


if __name__ == "__main__":
    import unittest
    unittest.main()
