"""Tests for the hand-rolled frontmatter parser and the cause 3 checks."""

import os

from unknown_skill.frontmatter import as_bool, parse_frontmatter
from _helpers import Env, VALID_SKILL


class TestParser(Env):
    def test_valid_frontmatter_parses(self):
        fm = parse_frontmatter(VALID_SKILL.format(name="demo-skill"))
        self.assertTrue(fm.opening_ok)
        self.assertIsNotNone(fm.closing_index)
        self.assertIsNone(fm.unparseable)
        self.assertEqual(fm.fields["name"], "demo-skill")
        self.assertEqual(fm.fields["description"], "A test skill.")

    def test_missing_opening_dashes(self):
        fm = parse_frontmatter("# Title\n\n---\nname: x\n---\n")
        self.assertFalse(fm.opening_ok)
        self.assertIsNone(fm.closing_index)

    def test_missing_closing_dashes(self):
        fm = parse_frontmatter("---\nname: demo-skill\n")
        self.assertTrue(fm.opening_ok)
        self.assertIsNone(fm.closing_index)

    def test_empty_file(self):
        fm = parse_frontmatter("")
        self.assertFalse(fm.opening_ok)

    def test_quoted_values_stripped(self):
        fm = parse_frontmatter('---\nname: "demo-skill"\n'
                               "description: 'does things'\n---\n")
        self.assertEqual(fm.fields["name"], "demo-skill")
        self.assertEqual(fm.fields["description"], "does things")

    def test_list_values(self):
        fm = parse_frontmatter("---\nname: demo-skill\npaths:\n"
                               "  - /a/b\n  - /c/d\n---\n")
        self.assertEqual(fm.fields["paths"], ["/a/b", "/c/d"])

    def test_skill_overrides_map(self):
        fm = parse_frontmatter('---\nname: demo-skill\nskillOverrides:\n'
                               '  demo-skill: "off"\n  other: on\n---\n')
        self.assertEqual(fm.fields["skillOverrides"],
                         {"demo-skill": "off", "other": "on"})

    def test_comments_and_blanks_skipped(self):
        fm = parse_frontmatter("---\n# a comment\n\nname: demo-skill\n"
                               "\n# another\n---\n")
        self.assertIsNone(fm.unparseable)
        self.assertEqual(fm.fields["name"], "demo-skill")

    def test_unparseable_top_level_line(self):
        fm = parse_frontmatter("---\nname: demo-skill\njust some text\n"
                               "---\n")
        self.assertIsNotNone(fm.unparseable)
        self.assertEqual(fm.unparseable[0], 3)

    def test_unparseable_top_level_list(self):
        fm = parse_frontmatter("---\n- stray\n---\n")
        self.assertIsNotNone(fm.unparseable)

    def test_unparseable_tab_indent(self):
        fm = parse_frontmatter("---\nname: demo-skill\n\tweird: 1\n---\n")
        self.assertIsNotNone(fm.unparseable)

    def test_deep_nesting_skipped_not_unparseable(self):
        # A real SKILL.md hooks: block nests two levels deep; the parser
        # must not call that unparseable.
        text = ("---\nname: demo-skill\nhooks:\n  PreToolUse:\n"
                "    - matcher: Bash\n      hooks:\n"
                "        - type: command\n---\n")
        fm = parse_frontmatter(text)
        self.assertIsNone(fm.unparseable)
        self.assertEqual(fm.fields["name"], "demo-skill")

    def test_block_scalar_continuation(self):
        text = ("---\nname: demo-skill\ndescription: |\n"
                "  A long description\n  wrapped over lines.\n---\n")
        fm = parse_frontmatter(text)
        self.assertIsNone(fm.unparseable)
        self.assertIn("long description", fm.fields["description"])

    def test_colon_inside_value(self):
        fm = parse_frontmatter("---\nname: demo-skill\ndescription: "
                               "Use when: x, then: y\n---\n")
        self.assertEqual(fm.fields["description"], "Use when: x, then: y")

    def test_as_bool(self):
        self.assertIs(as_bool("true"), True)
        self.assertIs(as_bool("False"), False)
        self.assertIs(as_bool("off"), False)
        self.assertIs(as_bool("yes"), True)
        self.assertIsNone(as_bool("maybe"))
        self.assertIsNone(as_bool(None))


class TestCause3(Env):
    def test_no_dashes_line_1(self):
        self.write_skill(content="# Demo Skill\n\n---\nname: demo-skill\n"
                                 "description: x\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 0)
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn('line 1', diagnosis.detail)
        self.assertIn('# Demo Skill', diagnosis.detail)
        self.assertIn("make line 1 of .claude/skills/demo-skill/SKILL.md "
                      "exactly ---", diagnosis.fix)

    def test_no_closing_dashes(self):
        self.write_skill(content="---\nname: demo-skill\ndescription: x\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("no closing ---", diagnosis.detail)
        self.assertIn("add a closing --- line", diagnosis.fix)

    def test_name_mismatch(self):
        self.write_skill(content=VALID_SKILL.format(name="other-name"))
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("name: other-name", diagnosis.detail)
        self.assertIn("name: demo-skill (it currently says name: "
                      "other-name)", diagnosis.fix)

    def test_missing_name_key(self):
        self.write_skill(content="---\ndescription: x\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("no name: key", diagnosis.detail)
        self.assertIn("name: demo-skill", diagnosis.fix)

    def test_user_invocable_false(self):
        self.write_skill(content="---\nname: demo-skill\n"
                                 "user-invocable: false\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("user-invocable: false", diagnosis.detail)
        self.assertIn("user-invocable: true", diagnosis.fix)

    def test_disable_model_invocation(self):
        self.write_skill(content="---\nname: demo-skill\n"
                                 "disable-model-invocation: true\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("disable-model-invocation: true", diagnosis.detail)
        self.assertIn("delete the disable-model-invocation: true line",
                      diagnosis.fix)

    def test_skill_overrides_off(self):
        self.write_skill(content='---\nname: demo-skill\nskillOverrides:\n'
                                 '  demo-skill: "off"\n---\n')
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn('to "off"', diagnosis.detail)
        self.assertIn('sets demo-skill to "off"', diagnosis.fix)

    def test_skill_overrides_off_unquoted(self):
        self.write_skill(content="---\nname: demo-skill\nskillOverrides:\n"
                                 "  demo-skill: off\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")

    def test_skill_overrides_other_skill_ignored(self):
        self.write_skill(content='---\nname: demo-skill\nskillOverrides:\n'
                                 '  other-skill: "off"\n---\n')
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_paths_restriction(self):
        self.write_skill(content="---\nname: demo-skill\npaths:\n"
                                 "  - /some/other/project\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("paths", diagnosis.detail)
        self.assertIn("remove the paths: restriction", diagnosis.fix)

    def test_paths_covering_project_passes(self):
        self.write_skill(content="---\nname: demo-skill\npaths:\n"
                                 "  - %s\n---\n" % self.project)
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_paths_scalar_covering_project(self):
        self.write_skill(content="---\nname: demo-skill\npaths: %s\n---\n"
                                 % self.project)
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)

    def test_unparseable_frontmatter(self):
        self.write_skill(content="---\nname: demo-skill\njust text\n---\n")
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(diagnosis.cause, "frontmatter")
        self.assertIn("unparseable", diagnosis.detail)
        self.assertIn("rewrite the frontmatter block", diagnosis.fix)

    def test_subcheck_order_name_before_invocable(self):
        # (c) fires before (d) even when both are wrong.
        self.write_skill(content="---\nname: wrong\n"
                                 "user-invocable: false\n---\n")
        diagnosis, _ = self.check("demo-skill")
        self.assertIn("name: wrong", diagnosis.detail)

    def test_valid_frontmatter_no_cause(self):
        self.write_skill()
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)
        self.assertIn("No cause found", diagnosis.detail)

    def test_hooks_block_does_not_false_positive(self):
        content = ("---\nname: demo-skill\nhooks:\n  PreToolUse:\n"
                   "    - matcher: Bash\n---\n")
        self.write_skill(content=content)
        diagnosis, code = self.check("demo-skill")
        self.assertEqual(code, 1)
        self.assertIsNone(diagnosis.cause)


if __name__ == "__main__":
    import unittest
    unittest.main()
