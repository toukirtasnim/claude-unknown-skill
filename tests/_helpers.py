"""Shared test helpers: a temp project + a fake home per test, so no test
ever touches the real home or the real ~/.claude.json.
"""

import json
import os
import tempfile
import unittest

from unknown_skill.diagnose import diagnose

VALID_SKILL = """\
---
name: {name}
description: A test skill.
---

# Test Skill

Do the test thing.
"""

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fake_token():
    """A token-shaped string built at runtime, never written literally.

    Day 7 lesson: test fixtures must never contain literal token-shaped
    strings — secret scanning rejects the push otherwise.
    """
    return "sk-" + "ant-" + "api03-" + "X" * 16


class Env(unittest.TestCase):
    """A temp project dir and a fake home dir, both torn down after."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._tmp.name, "project")
        self.home = os.path.join(self._tmp.name, "home")
        os.makedirs(self.project)
        os.makedirs(self.home)

    def tearDown(self):
        self._tmp.cleanup()

    # -- builders -------------------------------------------------------
    def write(self, rel_path, content, root=None):
        path = os.path.join(root or self.project, rel_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def write_skill(self, name="demo-skill", where="project",
                    content=None):
        root = self.project if where == "project" else self.home
        return self.write(
            os.path.join(".claude", "skills", name, "SKILL.md"),
            content if content is not None else VALID_SKILL.format(name=name),
            root=root)

    def write_home_json(self, data):
        path = os.path.join(self.home, ".claude.json")
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(data, str):
                handle.write(data)
            else:
                json.dump(data, handle)
        return path

    def trust_home(self, trusted_projects=(), untrusted_projects=()):
        """A fake ~/.claude.json with a populated trust record."""
        projects = {}
        for path in trusted_projects:
            projects[path] = {"hasTrustDialogAccepted": True}
        for path in untrusted_projects:
            projects[path] = {"hasTrustDialogAccepted": False}
        return self.write_home_json({"projects": projects})

    # -- diagnose -------------------------------------------------------
    def check(self, skill, **kwargs):
        kwargs.setdefault("project", self.project)
        kwargs.setdefault("home", self.home)
        return diagnose(skill, **kwargs)
