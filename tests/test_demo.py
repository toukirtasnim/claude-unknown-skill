"""Tests for the demo library and the demo script (the success test)."""

import json
import os
import subprocess
import sys
import unittest

from unknown_skill.demo import (ALL_DEMO_IDS, CONTROL_ID, FIXTURE_IDS,
                                list_demos, run_demo)
from _helpers import REPO_ROOT


class TestDemo(unittest.TestCase):
    def test_all_cause_fixtures_pass(self):
        for fixture_id in FIXTURE_IDS:
            result = run_demo(fixture_id)
            self.assertTrue(result["pass"],
                            "%s: expected %s, got %s"
                            % (fixture_id, result["expected"],
                               result["actual"]))
            self.assertEqual(result["actual"], result["expected"])

    def test_control_ok_returns_no_cause(self):
        result = run_demo(CONTROL_ID)
        self.assertTrue(result["pass"])
        self.assertIsNone(result["actual"])
        self.assertIsNone(result["expected"])

    def test_demo_json_shape(self):
        result = run_demo("vscode-trust")
        obj = {"demo": result["demo"], "expected": result["expected"],
               "actual": result["actual"], "pass": result["pass"],
               "diagnosis": result["diagnosis"]}
        self.assertEqual(set(obj.keys()),
                         {"demo", "expected", "actual", "pass", "diagnosis"})
        self.assertEqual(obj["diagnosis"]["cause"], "vscode-trust")
        self.assertTrue(obj["diagnosis"]["matched"])
        self.assertIn("all project skills are affected",
                      obj["diagnosis"]["detail"])

    def test_unknown_fixture_raises(self):
        with self.assertRaises(FileNotFoundError):
            run_demo("no-such-fixture")

    def test_list_demos(self):
        rows = list_demos()
        self.assertEqual([row[0] for row in rows], ALL_DEMO_IDS)
        for _, line in rows:
            self.assertTrue(line)

    def test_demo_sh_runs_all_seven(self):
        # The spec's success test step 1: sh examples/demo/demo.sh,
        # all 7 PASS, exit 0.
        proc = subprocess.run(
            ["sh", "examples/demo/demo.sh"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for fixture_id in FIXTURE_IDS:
            self.assertIn("PASS %s" % fixture_id, proc.stdout)
        self.assertIn("7/7 demos passed", proc.stdout)

    def test_demo_fixtures_are_self_contained(self):
        # Every fixture has its README one-liner and its manifest.
        for fixture_id in ALL_DEMO_IDS:
            base = os.path.join(REPO_ROOT, "examples", "demo", fixture_id)
            self.assertTrue(os.path.isfile(os.path.join(base, "README.md")))
            with open(os.path.join(base, "demo.json"),
                      encoding="utf-8") as handle:
                manifest = json.load(handle)
            self.assertIn("skill", manifest)
            self.assertIn("expected", manifest)


if __name__ == "__main__":
    unittest.main()
