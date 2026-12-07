"""Wrapper tests: invoke the `claude-unknown-skill` wrapper exactly as a
user would after cloning — via sys.executable, so the suite passes 100%
on a raw clone where the executable bit was lost on upload (Day 3
lesson). No test in this repo relies on the wrapper being executable.
"""

import os
import subprocess
import sys
import unittest

from _helpers import REPO_ROOT

WRAPPER = os.path.join(REPO_ROOT, "claude-unknown-skill")


def run_wrapper(*argv, **kwargs):
    return subprocess.run(
        [sys.executable, WRAPPER] + list(argv),
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
        **kwargs)


class TestWrapper(unittest.TestCase):
    def test_version(self):
        proc = run_wrapper("--version")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("claude-unknown-skill", proc.stdout)

    def test_help(self):
        proc = run_wrapper("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("The 7 causes", proc.stdout)

    def test_diagnose_layout_fixture(self):
        proc = run_wrapper(
            "diagnose", "demo-skill", "--project",
            "examples/demo/layout-singular")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Cause: layout", proc.stdout)
        self.assertIn(".claude/skill/demo-skill/SKILL.md", proc.stdout)
        self.assertIn("mkdir -p .claude/skills/demo-skill && mv "
                      ".claude/skill/demo-skill/SKILL.md "
                      ".claude/skills/demo-skill/SKILL.md", proc.stdout)

    def test_demo_all(self):
        proc = run_wrapper("demo", "--all")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("7/7 demos passed", proc.stdout)

    def test_python_module_entrypoint(self):
        proc = subprocess.run(
            [sys.executable, "-m", "unknown_skill", "--version"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("claude-unknown-skill", proc.stdout)


if __name__ == "__main__":
    unittest.main()
