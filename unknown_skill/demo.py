"""The demo library: 8 fixtures of deliberately broken skills, one per
cause plus a negative control, runnable offline with fake homes.

Each fixture lives in examples/demo/<fixture-id>/ and holds a minimal fake
project tree (and, where the cause needs it, a fake home), a one-line
README.md stating what it breaks, and a demo.json manifest naming the
skill, the expected cause, and the flags the diagnosis needs:

  {"skill": "demo-skill", "expected": "layout"}
  {"skill": "demo-skill", "expected": "scope", "home": "home",
   "cloud": true}
  {"skill": "demoskill", "expected": "name", "generate": "zwsp",
   "template": "template/SKILL.md", "zwsp_after": "demo"}

`demo <fixture-id>` copies the fixture to a fresh temp dir (a cold state
every run — no real skills, no real ~/.claude.json, no claude binary),
generates anything the fixture cannot store in git (the zero-width-space
folder name in name-hidden-char — a UTF-8 filename that may not survive
every transport), runs diagnose on it, and prints PASS when the returned
cause equals the expected one.

`demo --all` runs the 7 cause fixtures (not the control) and prints a
PASS/FAIL table. `demo control-ok` runs the negative control and passes
when no cause is found.
"""

import json
import os
import shutil
import tempfile

from .diagnose import diagnose

DEMO_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "demo")

# The 7 cause fixtures, in cause-table order.
FIXTURE_IDS = ["layout-singular", "name-hidden-char", "frontmatter-no-dashes",
               "plugin-namespace", "vscode-trust", "scope-cloud",
               "mcp-dynamic"]
CONTROL_ID = "control-ok"
ALL_DEMO_IDS = FIXTURE_IDS + [CONTROL_ID]

# U+200B ZERO WIDTH SPACE — the invisible character in the
# name-hidden-char fixture. Built here, never typed into a filename.
ZWSP = "\u200b"


def _load_manifest(fixture_dir):
    with open(os.path.join(fixture_dir, "demo.json"), "r",
              encoding="utf-8") as handle:
        return json.load(handle)


def _materialise(fixture_dir, manifest, workdir):
    """Copy the fixture tree to the temp project dir and generate anything
    that cannot be stored in git (the ZWSP folder name)."""
    shutil.copytree(fixture_dir, workdir, dirs_exist_ok=True)
    if manifest.get("generate") == "zwsp":
        template = os.path.join(workdir, manifest["template"])
        prefix = manifest.get("zwsp_after", "")
        suffix = manifest["skill"][len(prefix):]
        bad_name = prefix + ZWSP + suffix
        bad_dir = os.path.join(workdir, ".claude", "skills", bad_name)
        os.makedirs(bad_dir, exist_ok=True)
        shutil.copyfile(template, os.path.join(bad_dir, "SKILL.md"))
        # The template is scaffolding, not part of the broken skill.
        os.remove(template)
        try:
            os.rmdir(os.path.dirname(template))
        except OSError:
            pass


def run_demo(fixture_id):
    """Run one demo fixture from a cold state.

    Returns a dict: {"demo": id, "expected": cause-or-None,
    "actual": cause-or-None, "pass": bool, "diagnosis": {...},
    "trust_note": ...}. Raises FileNotFoundError for an unknown fixture
    and ValueError for a malformed manifest.
    """
    fixture_dir = os.path.join(DEMO_DIR, fixture_id)
    if not os.path.isdir(fixture_dir):
        raise FileNotFoundError("no demo fixture %r" % fixture_id)
    manifest = _load_manifest(fixture_dir)
    expected = manifest.get("expected")
    with tempfile.TemporaryDirectory(prefix="claude-unknown-skill-demo-") as workdir:
        _materialise(fixture_dir, manifest, workdir)
        home = None
        if manifest.get("home"):
            home = os.path.join(workdir, manifest["home"])
        diagnosis, _exit = diagnose(
            manifest["skill"],
            project=workdir,
            cloud=bool(manifest.get("cloud")),
            home=home)
    return {
        "demo": fixture_id,
        "expected": expected,
        "actual": diagnosis.cause,
        "pass": diagnosis.cause == expected,
        "diagnosis": diagnosis.to_json(),
        "trust_note": diagnosis.trust_note,
    }


def list_demos():
    """[(fixture id, one-line README)] for --list, causes then control."""
    rows = []
    for fixture_id in ALL_DEMO_IDS:
        readme = os.path.join(DEMO_DIR, fixture_id, "README.md")
        try:
            with open(readme, "r", encoding="utf-8") as handle:
                first = handle.read().strip().splitlines()[0]
        except (OSError, IndexError):
            first = ""
        rows.append((fixture_id, first))
    return rows
