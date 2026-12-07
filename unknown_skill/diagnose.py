"""The diagnose engine: check the skill layer by layer, return one named
cause and the exact fix.

Check order is fixed: 2 (name), 1 (layout), 3 (frontmatter), 4 (plugin
namespace), 5 (VS Code trust), 6 (scope), 7 (MCP). The first failing check
is the verdict; never two causes, never a ranked list.

Sources pinned in the code comments:
- The 64-character name limit is the open Agent Skills spec's `name`
  field rule (up to 64 characters, lowercase letters, numbers and
  hyphens), corroborated by multiple skill-authoring guides and by
  Anthropic's own skill documentation as summarised in those guides;
  verified by web search 2026-12-04. The demo fixture uses a 100-char
  name so its verdict does not depend on the exact boundary.
- The VS Code trust record lives in ~/.claude.json as
  projects.<absolute-path>.hasTrustDialogAccepted (verified against
  Claude Code v2.1.312/v2.1.330 write-ups, 2026-12-04). Trust extends
  to subfolders of a trusted folder, and a git repository root covers
  the whole repo — so a trusted ancestor counts as trusted.
- The Dec 2 VS Code trust bug: anthropic/claude-code issue #113427,
  still open 2026-12-02 — the extension calls
  `claude workspace-trust --json <path>`, which the CLI rejects, so the
  folder is treated as untrusted. This tool NEVER passes a path argument
  to `workspace-trust`: it reads ~/.claude.json and, only as a cross-
  check, runs `claude workspace-trust --json` with NO arguments.
- The MCP dynamic-manifest case: gloss.run, ~29 Nov 2026 — a server
  whose static skill list does not include the skill drops it, surfacing
  as `Unknown skill: <namespace>:<name>`.

The tool is read-only: it reads skills folders, SKILL.md files, .mcp.json
and ~/.claude.json. It never edits anything, never runs a
fix, never makes a network call, never reads or prints API keys/tokens.
"""

import glob
import json
import os
import re
import shutil
import subprocess

from .causes import CAUSES
from .frontmatter import as_bool, parse_frontmatter

RESERVED_NAMES = ("anthropic-skills", "synced")
MAX_NAME_LENGTH = 64  # open Agent Skills spec; see module docstring

# Characters that are never valid in a skill name: anything outside
# printable ASCII 0x20-0x7E, plus < > / \ .
_BAD_NAME_CHARS = set("<>/\\")

# Human-readable names for the invisible characters users most often
# paste or inherit by accident.
_INVISIBLE_NAMES = {
    0x200B: "zero-width space",
    0x200C: "zero-width non-joiner",
    0x200D: "zero-width joiner",
    0xFEFF: "byte order mark",
    0x00A0: "non-breaking space",
    0x2007: "figure space",
    0x202F: "narrow no-break space",
    0x2060: "word joiner",
}


class UsageError(Exception):
    """Input/usage error — exit code 2, never a diagnosis result."""


class Diagnosis(object):
    """One diagnosis: the verdict, the evidence, the fix."""

    def __init__(self, skill):
        self.skill = skill
        self.cause = None            # cause id, or None when no cause found
        self.cause_name = None
        self.detail = ""
        self.fix = ""
        self.found_at = None         # display path where found, or None
        self.checked = []            # display paths/locations searched
        self.matched = False
        self.trust_note = None       # human-output note, trust verdicts only

    def set_cause(self, cause_id, detail, fix):
        self.cause = cause_id
        self.cause_name = CAUSES[cause_id]["name"]
        self.detail = detail
        self.fix = fix
        self.matched = True

    def to_json(self):
        """The exact --json shape from the spec: these 8 keys, nothing else."""
        return {
            "skill": self.skill,
            "cause": self.cause,
            "cause_name": self.cause_name,
            "detail": self.detail,
            "fix": self.fix,
            "found_at": self.found_at,
            "checked": self.checked,
            "matched": self.matched,
        }


def escape_invisible(name):
    """Render a name with every offending character escaped as U+XXXX.

    Used so a hidden character is shown, never silently dropped: e.g.
    "demo<U+200B>skill".
    """
    out = []
    for ch in name:
        code = ord(ch)
        if code < 0x20 or code > 0x7E or ch in _BAD_NAME_CHARS:
            out.append("U+%04X" % code)
        else:
            out.append(ch)
    return "".join(out)


def _offending_chars(name):
    """(position, char) pairs for every character failing cause 2(a)."""
    bad = []
    for i, ch in enumerate(name):
        code = ord(ch)
        if code < 0x20 or code > 0x7E or ch in _BAD_NAME_CHARS:
            bad.append((i, ch))
    return bad


def _describe_char(ch):
    code = ord(ch)
    name = _INVISIBLE_NAMES.get(code)
    if name:
        return "U+%04X (%s)" % (code, name)
    if code < 0x20 or code == 0x7F:
        return "U+%04X (control character)" % code
    if ch in _BAD_NAME_CHARS:
        return "'%s' (U+%04X)" % (ch, code)
    return "U+%04X" % code


def _clean_name(name):
    """The pasted name with the offending characters removed."""
    clean = "".join(
        ch for ch in name
        if 0x20 <= ord(ch) <= 0x7E and ch not in _BAD_NAME_CHARS)
    clean = re.sub(r"[^a-z0-9-]", "", clean.lower())
    return clean or "my-skill"


class _Context(object):
    """Resolved project/home roots plus per-run display helpers."""

    def __init__(self, project, home):
        self.project = os.path.abspath(project)
        self.home = os.path.abspath(home)
        self.real_home = os.path.abspath(os.path.expanduser("~"))

    def project_display(self, rel_path):
        """A project path as the user sees it: relative to the project."""
        return rel_path.replace(os.sep, "/")

    def home_display(self, rel_path):
        """A config-root path: ~/.claude/... for the real home, else absolute."""
        if self.home == self.real_home:
            return "~/" + rel_path.replace(os.sep, "/")
        return os.path.join(self.home, rel_path).replace(os.sep, "/")


def _read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


# --------------------------------------------------------------------------
# Cause 2 — name
# --------------------------------------------------------------------------

def _check_name(ctx, name, diagnosis):
    """Validate the pasted name, then scan the skills folders for a folder
    whose name matches only after the hidden characters are stripped.

    Returns True if cause 2 fired.
    """
    bad = _offending_chars(name)
    if bad:
        shown = ", ".join(
            "%s at position %d" % (_describe_char(ch), pos)
            for pos, ch in bad)
        detail = ("the pasted name %s contains a hidden or invalid "
                  "character: %s — the visible name does not match any "
                  "folder on disk"
                  % (escape_invisible(name), shown))
        clean = _clean_name(name)
        fix = ("Rename the skill folder to a plain name using only "
               "lowercase letters, numbers, and hyphens: mv "
               ".claude/skills/%s .claude/skills/%s"
               % (escape_invisible(name), clean))
        diagnosis.set_cause("name", detail, fix)
        return True
    if name in RESERVED_NAMES:
        detail = ("the name %r is reserved by Claude Code" % name)
        fix = ("rename the skill folder and the name: line in its "
               "SKILL.md to a name Claude Code does not reserve")
        diagnosis.set_cause("name", detail, fix)
        return True
    if len(name) > MAX_NAME_LENGTH:
        detail = ("the name is %d characters long — skill names are at "
                  "most %d characters" % (len(name), MAX_NAME_LENGTH))
        clean = name[:MAX_NAME_LENGTH].rstrip("-") or "my-skill"
        fix = ("Rename the skill folder to a plain name using only "
               "lowercase letters, numbers, and hyphens: mv "
               ".claude/skills/%s .claude/skills/%s"
               % (escape_invisible(name), clean))
        diagnosis.set_cause("name", detail, fix)
        return True
    # The pasted name is clean — but the folder on disk may not be. A
    # folder whose name matches only after the hidden/invalid characters
    # are stripped is the same cause: the lookup misses because of the
    # invisible character, not because the skill is absent. Only
    # offending characters count here — a folder that merely differs by
    # case is not a hidden-character problem.
    def _strip_offending(text):
        return "".join(
            ch for ch in text
            if 0x20 <= ord(ch) <= 0x7E and ch not in _BAD_NAME_CHARS)

    for skills_dir, display_dir in (
            (os.path.join(ctx.project, ".claude", "skills"),
             ctx.project_display(".claude/skills")),
            (os.path.join(ctx.home, ".claude", "skills"),
             ctx.home_display(".claude/skills"))):
        if not os.path.isdir(skills_dir):
            continue
        for folder in sorted(os.listdir(skills_dir)):
            if folder == name:
                continue
            if _strip_offending(folder) == name and folder != name:
                bad_on_disk = _offending_chars(folder)
                shown = ", ".join(
                    "%s at position %d" % (_describe_char(ch), pos)
                    for pos, ch in bad_on_disk)
                detail = ("the folder %s/%s exists but its name contains "
                          "a hidden or invalid character: %s — the visible "
                          "name %r does not match the folder on disk"
                          % (display_dir, escape_invisible(folder), shown,
                             name))
                fix = ("Rename the skill folder to a plain name using only "
                       "lowercase letters, numbers, and hyphens: mv "
                       "%s/%s %s/%s"
                       % (display_dir, escape_invisible(folder),
                          display_dir, name))
                diagnosis.set_cause("name", detail, fix)
                return True
    return False


# --------------------------------------------------------------------------
# Cause 1 — layout
# --------------------------------------------------------------------------

def _check_layout(ctx, name, diagnosis):
    """Search the loadable paths, then the near-misses in spec order.

    Returns (found_location, near_miss) where found_location is
    "project" / "personal" / None and near_miss is the (kind, path) of the
    first near-miss found, or None. Fires cause 1 itself when a near-miss
    is found; otherwise the caller continues (a plugin, trust, scope or
    MCP cause may still explain a skill that is absent here).
    """
    project_skill = os.path.join(ctx.project, ".claude", "skills", name,
                                 "SKILL.md")
    personal_skill = os.path.join(ctx.home, ".claude", "skills", name,
                                  "SKILL.md")
    diagnosis.checked.append(
        ctx.project_display(".claude/skills/%s/SKILL.md" % name))
    diagnosis.checked.append(
        ctx.home_display(".claude/skills/%s/SKILL.md" % name))
    if os.path.isfile(project_skill):
        diagnosis.found_at = ctx.project_display(
            ".claude/skills/%s/SKILL.md" % name)
        return "project", None
    if os.path.isfile(personal_skill):
        diagnosis.found_at = ctx.home_display(
            ".claude/skills/%s/SKILL.md" % name)
        return "personal", None

    # Near-misses, in the spec's order. All are project-relative: the fix
    # texts move the skill into the project's .claude/skills/.
    candidates = [
        ("singular",
         os.path.join(ctx.project, ".claude", "skill", name, "SKILL.md"),
         ".claude/skill/%s/SKILL.md" % name),
        ("loose-file",
         os.path.join(ctx.project, ".claude", "skills", "%s.md" % name),
         ".claude/skills/%s.md" % name),
        ("lowercase",
         os.path.join(ctx.project, ".claude", "skills", name, "skill.md"),
         ".claude/skills/%s/skill.md" % name),
    ]
    for kind, path, display in candidates:
        diagnosis.checked.append(ctx.project_display(display))
        if os.path.isfile(path):
            return None, (kind, display)
    # Folder exists but holds no SKILL.md.
    folder = os.path.join(ctx.project, ".claude", "skills", name)
    diagnosis.checked.append(
        ctx.project_display(".claude/skills/%s/" % name))
    if os.path.isdir(folder):
        return None, ("no-file", ".claude/skills/%s/" % name)
    # Skill defined in a subdirectory, not the project root: walk the
    # project tree (at most 3 levels deep, skipping hidden dirs and the
    # usual heavy ones) for <subdir>/.claude/skills/<name>/SKILL.md.
    # Shallowest match wins, then the lexicographically first path, so
    # the result is deterministic.
    diagnosis.checked.append(
        ctx.project_display("*/.claude/skills/%s/SKILL.md" % name))
    nested = _find_nested_skill(ctx.project, name)
    if nested is not None:
        return None, ("nested-subdir",
                      "%s/.claude/skills/%s/SKILL.md" % (nested, name))
    return None, None


def _find_nested_skill(project, name):
    """Relative subdir path holding .claude/skills/<name>/SKILL.md, or None.

    Bounded walk: 3 levels, hidden dirs and heavy dirs skipped.
    """
    skip = {".git", "node_modules", "__pycache__", ".venv", "venv"}
    best = None
    for dirpath, dirnames, _filenames in os.walk(project):
        rel = os.path.relpath(dirpath, project)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth > 3:
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in skip)
        if rel == ".":
            continue
        candidate = os.path.join(dirpath, ".claude", "skills", name,
                                 "SKILL.md")
        if os.path.isfile(candidate):
            if best is None or (depth, rel) < best:
                best = (depth, rel)
    return best[1].replace(os.sep, "/") if best else None


def _layout_fix(name, kind, display):
    if kind == "singular":
        return ("mkdir -p .claude/skills/%s && mv .claude/skill/%s/SKILL.md "
                ".claude/skills/%s/SKILL.md" % (name, name, name))
    if kind == "loose-file":
        return ("mkdir -p .claude/skills/%s && mv .claude/skills/%s.md "
                ".claude/skills/%s/SKILL.md" % (name, name, name))
    if kind == "lowercase":
        return ("mv .claude/skills/%s/skill.md .claude/skills/%s/SKILL.md"
                % (name, name))
    if kind == "no-file":
        return ("create .claude/skills/%s/SKILL.md with frontmatter "
                '"name: %s" on line 1 (see cause 3)' % (name, name))
    if kind == "nested-subdir":
        subdir = display.split("/.claude/")[0]
        return ("mv %s/.claude/skills/%s .claude/skills/%s "
                "(Claude Code reads the project root's .claude/skills/, "
                "not a subdirectory's)" % (subdir, name, name))
    return ""


# --------------------------------------------------------------------------
# Cause 3 — frontmatter
# --------------------------------------------------------------------------

def _check_frontmatter(ctx, name, diagnosis, skill_path):
    """Check the found SKILL.md's frontmatter, sub-checks (a)-(g) in order.

    Returns True if cause 3 fired.
    """
    try:
        text = _read_text(skill_path)
    except OSError:
        return False
    display = diagnosis.found_at
    fm = parse_frontmatter(text)

    def fail(sub, detail, fix):
        diagnosis.set_cause("frontmatter", detail, fix)
        return True

    # (a) line 1 is exactly ---
    if not fm.opening_ok:
        first = text.splitlines()[0] if text.splitlines() else "(empty file)"
        return fail(
            "a",
            'line 1 of %s is "%s", not "---" — the frontmatter block '
            "never starts" % (display, first),
            "make line 1 of %s exactly --- — move the title below the "
            "frontmatter block" % display)
    # (b) a closing --- exists
    if fm.closing_index is None:
        return fail(
            "b",
            "no closing --- line in %s — the frontmatter block never ends"
            % display,
            "add a closing --- line after the frontmatter in %s" % display)
    # Unparseable frontmatter is itself a fail, at step (b)/(c).
    if fm.unparseable is not None:
        lineno, line = fm.unparseable
        return fail(
            "c",
            'frontmatter in %s is unparseable (line %d: "%s") — the name: '
            "key cannot be confirmed" % (display, lineno, line.strip()),
            "rewrite the frontmatter block between the two --- lines so it "
            "parses as YAML with a name: key")
    # (c) name: key whose value equals the folder name
    folder_name = os.path.basename(os.path.dirname(skill_path))
    fm_name = fm.fields.get("name")
    if not isinstance(fm_name, str) or fm_name != folder_name:
        lineno = fm.line_numbers.get("name")
        if lineno is None:
            return fail(
                "c",
                "no name: key in the frontmatter of %s — the folder is %r"
                % (display, folder_name),
                "add a name: line to the frontmatter: name: %s"
                % folder_name)
        current = fm.fields.get("name")
        return fail(
            "c",
            'line %d of %s says "name: %s" but the folder is %r'
            % (lineno, display, current, folder_name),
            "change the name: line in the frontmatter to name: %s (it "
            "currently says name: %s)" % (folder_name, current))
    # (d) user-invocable: false is not set
    if as_bool(fm.fields.get("user-invocable")) is False:
        lineno = fm.line_numbers.get("user-invocable")
        return fail(
            "d",
            'line %d of %s says "user-invocable: false" — the skill is '
            "disabled for direct invocation" % (lineno, display),
            "delete the user-invocable: false line, or set it to "
            "user-invocable: true")
    # (e) disable-model-invocation: true is not set
    if as_bool(fm.fields.get("disable-model-invocation")) is True:
        lineno = fm.line_numbers.get("disable-model-invocation")
        return fail(
            "e",
            'line %d of %s says "disable-model-invocation: true" — the '
            "model may not invoke the skill" % (lineno, display),
            "delete the disable-model-invocation: true line")
    # (f) skillOverrides does not set this skill to "off"
    overrides = fm.fields.get("skillOverrides")
    if isinstance(overrides, dict):
        value = overrides.get(folder_name)
        if isinstance(value, str) and value.strip().strip("'\"").lower() == "off":
            lineno = fm.value_lines.get(("skillOverrides", folder_name))
            return fail(
                "f",
                'line %d of %s sets skillOverrides %s to "off"'
                % (lineno, display, folder_name),
                'remove the skillOverrides entry that sets %s to "off"'
                % folder_name)
    # (g) a paths: field does not restrict activation away from the project
    paths = fm.fields.get("paths")
    if paths is not None:
        entries = paths if isinstance(paths, list) else [paths]
        entries = [e for e in entries if isinstance(e, str)]
        if not _paths_cover_project(ctx, entries):
            lineno = fm.line_numbers.get("paths")
            return fail(
                "g",
                'line %d of %s restricts the skill to paths %s, which do '
                "not include this project" % (lineno, display, entries),
                "remove the paths: restriction, or add this project path "
                "to it")
    return False


def _paths_cover_project(ctx, entries):
    """True if any paths: entry is the project dir or an ancestor of it."""
    if not entries:
        return False
    project = ctx.project
    for entry in entries:
        expanded = os.path.expanduser(entry.strip())
        if not os.path.isabs(expanded):
            expanded = os.path.join(ctx.project, expanded)
        entry_abs = os.path.normpath(expanded)
        if project == entry_abs or project.startswith(entry_abs + os.sep):
            return True
    return False


# --------------------------------------------------------------------------
# Cause 4 — plugin namespace
# --------------------------------------------------------------------------

def _check_plugin(ctx, name, diagnosis):
    """Search the plugin skills dirs. Returns True if cause 4 fired."""
    diagnosis.checked.append(
        ctx.project_display(".claude/plugins/*/skills/%s/SKILL.md" % name))
    diagnosis.checked.append(
        ctx.home_display(".claude/plugins/*/skills/%s/SKILL.md" % name))
    for base, display_base in (
            (os.path.join(ctx.project, ".claude", "plugins"),
             ctx.project_display(".claude/plugins")),
            (os.path.join(ctx.home, ".claude", "plugins"),
             ctx.home_display(".claude/plugins"))):
        pattern = os.path.join(base, "*", "skills", name, "SKILL.md")
        for path in sorted(glob.glob(pattern)):
            plugin = os.path.basename(
                os.path.dirname(os.path.dirname(os.path.dirname(path))))
            display = "%s/%s/skills/%s/SKILL.md" % (display_base, plugin,
                                                     name)
            detail = ("the skill exists only under the plugin %r, at %s — "
                      "plugin skills must be called with their plugin "
                      "prefix" % (plugin, display))
            fix = ("call it as /%s:%s, not /%s"
                   % (plugin, name, name))
            diagnosis.set_cause("plugin-namespace", detail, fix)
            return True
    return False


# --------------------------------------------------------------------------
# Cause 5 — VS Code trust
# --------------------------------------------------------------------------

def _trust_record_trusted(ctx, record, project):
    """True if the trust record lists the project (or a trusted ancestor)
    as trusted. The record is ~/.claude.json: projects.<abs path>
    .hasTrustDialogAccepted — see the module docstring."""
    projects = record.get("projects")
    if isinstance(projects, dict):
        path = project
        while True:
            entry = projects.get(path)
            if isinstance(entry, dict) and entry.get("hasTrustDialogAccepted") is True:
                return True
            parent = os.path.dirname(path)
            if parent == path:
                break
            path = parent
    trusted_folders = record.get("trustedFolders")
    if isinstance(trusted_folders, list):
        for folder in trusted_folders:
            if isinstance(folder, str):
                folder_abs = os.path.normpath(os.path.expanduser(folder))
                if project == folder_abs or project.startswith(folder_abs + os.sep):
                    return True
    return False


def _cli_trust_paths():
    """Run `claude workspace-trust --json` with NO arguments and return the
    list of trusted paths it reports, or None if the CLI is absent, fails,
    or its output cannot be understood.

    NEVER pass a path argument to workspace-trust: that is the Dec 2 bug
    itself (anthropic/claude-code issue #113427) — the CLI rejects the
    argument and the extension treats the folder as untrusted.
    """
    if shutil.which("claude") is None:
        return None
    try:
        proc = subprocess.run(
            ["claude", "workspace-trust", "--json"],
            capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None
    paths = []

    def walk(node):
        if isinstance(node, list):
            for item in node:
                if isinstance(item, str) and os.path.isabs(item):
                    paths.append(item)
                else:
                    walk(item)
        elif isinstance(node, dict):
            for key in ("trustedFolders", "trusted", "folders", "paths",
                        "projects"):
                if key in node:
                    walk(node[key])
            # A projects-style map: keys are absolute paths.
            for key in node:
                if isinstance(key, str) and os.path.isabs(key):
                    paths.append(key)

    walk(data)
    return paths


def _check_trust(ctx, name, diagnosis, found_location):
    """Check whether the project path is listed as trusted.

    Only runs when the skill was found in the project on disk: trust hides
    project skills, it cannot explain a skill that is not on disk at all.
    A missing record, or a record with no trust information, is
    inconclusive — it does not fire. Returns True if cause 5 fired.
    """
    if found_location != "project":
        return False
    trust_path = os.path.join(ctx.home, ".claude.json")
    diagnosis.checked.append(ctx.home_display(".claude.json"))
    try:
        record = _read_json(trust_path)
    except (OSError, ValueError):
        diagnosis.trust_note = (
            "Trust cross-check: no readable trust record in %s — "
            "nothing to check" % ctx.home_display(".claude.json"))
        return False
    if not isinstance(record, dict):
        diagnosis.trust_note = (
            "Trust cross-check: %s is not a trust record — nothing to "
            "check" % ctx.home_display(".claude.json"))
        return False
    projects = record.get("projects")
    trusted_folders = record.get("trustedFolders")
    # A record with no trust decisions in it (no projects entries, no
    # trusted-folders list) carries no signal: absence from an empty
    # record is not evidence the folder is untrusted, so the check is
    # inconclusive and does not fire.
    has_trust_info = (isinstance(projects, dict) and len(projects) > 0) or (
        isinstance(trusted_folders, list) and len(trusted_folders) > 0)
    if not has_trust_info:
        diagnosis.trust_note = (
            "Trust cross-check: %s holds no trust record — nothing to "
            "check" % ctx.home_display(".claude.json"))
        return False
    trusted = _trust_record_trusted(ctx, record, ctx.project)
    cli_paths = _cli_trust_paths()
    if cli_paths is None:
        diagnosis.trust_note = (
            "Trust cross-check: claude CLI not installed — decided "
            "from %s alone" % ctx.home_display(".claude.json"))
    else:
        cli_trusted = any(
            ctx.project == p or ctx.project.startswith(p + os.sep)
            for p in cli_paths)
        if cli_trusted:
            trusted = True
            diagnosis.trust_note = (
                "Trust cross-check: claude workspace-trust --json lists "
                "this folder as trusted")
        else:
            diagnosis.trust_note = (
                "Trust cross-check: claude workspace-trust --json agrees "
                "the folder is not trusted")
    if trusted:
        return False
    detail = ("project %s is not listed as trusted in %s — all project "
              "skills are affected, not just this one"
              % (ctx.project, ctx.home_display(".claude.json")))
    fix = ("In VS Code, trust this folder (Workspace Trust prompt → "
           "Trust Folder), restart the Claude Code extension, then "
           "re-run: claude-unknown-skill diagnose %s --project %s"
           % (name, ctx.project))
    diagnosis.set_cause("vscode-trust", detail, fix)
    return True


# --------------------------------------------------------------------------
# Cause 6 — scope
# --------------------------------------------------------------------------

def _check_scope(ctx, name, diagnosis, found_location, cloud):
    """Two sub-checks: (a) --cloud + personal-only; (b) name in
    ~/.claude.json but no folder anywhere (a synced skill that has not
    arrived yet). Returns True if cause 6 fired.
    """
    if cloud and found_location == "personal":
        detail = ("the skill exists only in %s — personal skills never "
                  "load in cloud/Cowork sessions"
                  % ctx.home_display(".claude/skills/%s/" % name))
        fix = ("move the skill into the project so the cloud session can "
               "see it: cp -r %s .claude/skills/%s"
               % (ctx.home_display(".claude/skills/%s" % name), name))
        diagnosis.set_cause("scope", detail, fix)
        return True
    if diagnosis.found_at is None:
        trust_path = os.path.join(ctx.home, ".claude.json")
        if ctx.home_display(".claude.json") not in diagnosis.checked:
            diagnosis.checked.append(ctx.home_display(".claude.json"))
        try:
            raw = _read_text(trust_path)
        except OSError:
            return False
        # Search for the exact name as a quoted JSON string (a key or a
        # value), so a project path that merely contains the name does not
        # false-positive. The detail names the file and the name found —
        # never the matching line itself: a line in ~/.claude.json can
        # sit next to credentials, and this tool never prints them.
        if '"%s"' % name in raw:
            detail = ("the skill name %r appears in %s but no skill "
                      "folder exists on this machine — a claude.ai-synced "
                      "skill whose folder has not arrived yet"
                      % (name, ctx.home_display(".claude.json")))
            fix = ("open Claude Code on desktop, let the claude.ai sync "
                   "finish, then re-run the diagnosis — the skill is known "
                   "to your account but its folder has not synced to this "
                   "machine yet")
            diagnosis.set_cause("scope", detail, fix)
            return True
    return False


# --------------------------------------------------------------------------
# Cause 7 — MCP
# --------------------------------------------------------------------------

def _mcp_servers(ctx, diagnosis):
    """Yield (server name, server dict, display path) from the project's
    .mcp.json and ~/.claude.json mcpServers, in that order."""
    project_mcp = os.path.join(ctx.project, ".mcp.json")
    home_config = os.path.join(ctx.home, ".claude.json")
    for entry in (ctx.project_display(".mcp.json"),
                  ctx.home_display(".claude.json")):
        if entry not in diagnosis.checked:
            diagnosis.checked.append(entry)
    for path, display in ((project_mcp, ctx.project_display(".mcp.json")),
                          (home_config, ctx.home_display(".claude.json"))):
        try:
            data = _read_json(path)
        except (OSError, ValueError):
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            continue
        for server_name, server in sorted(servers.items()):
            if isinstance(server, dict):
                yield server_name, server, display


def _check_mcp(ctx, name, diagnosis):
    """Only runs for a namespaced name (ns:short). If the server exists but
    the short name is absent from its static skill list, the skill was
    dropped as a dynamic-manifest skill. Returns True if cause 7 fired.
    """
    if ":" not in name:
        return False
    namespace, short = name.split(":", 1)
    if not namespace or not short:
        return False
    for server_name, server, display in _mcp_servers(ctx, diagnosis):
        if server_name != namespace:
            continue
        static = server.get("skills")
        static_list = static if isinstance(static, list) else []
        if short in static_list:
            return False
        detail = ('MCP server "%s" is configured in %s but "%s" is not in '
                  "its static skill list — dynamic-manifest skills are "
                  "dropped and surface as Unknown skill: %s"
                  % (namespace, display, short, name))
        fix = ("Copy the skill into the project as a local skill: create "
               ".claude/skills/%s/SKILL.md with the skill's content, then "
               "call it as /%s" % (short, short))
        diagnosis.set_cause("mcp", detail, fix)
        return True
    return False


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def diagnose(skill, error_text=None, project=None, cloud=False, home=None):
    """Run the 7-cause checks in the fixed order.

    Returns (Diagnosis, exit_code): 0 = a cause was identified,
    1 = no cause found, or the pasted text is not an Unknown-skill error,
    2 = usage error (raised as UsageError by the caller — see below).
    Raises UsageError for a missing/unreadable project or home dir.
    """
    if not skill or not skill.strip():
        raise UsageError("no skill name given")
    project = project or os.getcwd()
    if not os.path.isdir(project) or not os.access(project, os.R_OK):
        raise UsageError("project directory %r does not exist or is not "
                         "readable" % project)
    home = home or os.path.expanduser("~")
    if not os.path.isdir(home) or not os.access(home, os.R_OK):
        raise UsageError("--home path %r does not exist or is not readable"
                         % home)

    ctx = _Context(project, home)
    diagnosis = Diagnosis(skill)

    # The pasted error text is the gate: if it does not contain
    # "Unknown skill", this is not the error this tool diagnoses.
    if error_text is not None and "unknown skill" not in error_text.lower():
        diagnosis.detail = ('Not an Unknown-skill error — paste the exact '
                            'error text from the screen, e.g. "Unknown '
                            'skill: %s"' % skill)
        diagnosis.fix = ('paste the exact error text from the screen, e.g. '
                         '"Unknown skill: %s"' % skill)
        return diagnosis, 1

    # Cause 2 — name first: a bad pasted name breaks every lookup below.
    if _check_name(ctx, skill, diagnosis):
        return diagnosis, 0

    # Cause 1 — layout (near-miss fires here; "not found anywhere" waits
    # for causes 4-7 to have their chance, and is the fallback below).
    found_location, near_miss = _check_layout(ctx, skill, diagnosis)
    if near_miss is not None:
        kind, display = near_miss
        detail = ("the skill is not in a loadable location — the nearest "
                  "match is %s" % ctx.project_display(display))
        diagnosis.set_cause("layout", detail, _layout_fix(skill, kind,
                                                           display))
        return diagnosis, 0

    # Cause 3 — frontmatter, only when a SKILL.md was found.
    if diagnosis.found_at is not None:
        skill_path = (os.path.join(ctx.project, ".claude", "skills", skill,
                                   "SKILL.md")
                      if found_location == "project" else
                      os.path.join(ctx.home, ".claude", "skills", skill,
                                   "SKILL.md"))
        if _check_frontmatter(ctx, skill, diagnosis, skill_path):
            return diagnosis, 0

    # Cause 4 — plugin namespace (only when not loadable by short name).
    if diagnosis.found_at is None and _check_plugin(ctx, skill, diagnosis):
        return diagnosis, 0

    # Cause 5 — VS Code trust (project skills only).
    if _check_trust(ctx, skill, diagnosis, found_location):
        return diagnosis, 0

    # Cause 6 — scope.
    if _check_scope(ctx, skill, diagnosis, found_location, cloud):
        return diagnosis, 0

    # Cause 7 — MCP.
    if _check_mcp(ctx, skill, diagnosis):
        return diagnosis, 0

    # Fallback: nothing explained it. If the skill is nowhere on disk,
    # that is cause 1 with the "does not exist" fix; if it was found and
    # every check passed, it looks loadable.
    if diagnosis.found_at is None:
        detail = ('the skill "%s" does not exist on disk — it is not in '
                  "the project, personal, or plugin skills folders" % skill)
        fix = ("mkdir -p .claude/skills/%s && create "
               ".claude/skills/%s/SKILL.md" % (skill, skill))
        diagnosis.set_cause("layout", detail, fix)
        return diagnosis, 0

    diagnosis.detail = ("No cause found — the skill looks loadable from "
                        "here (found at %s)" % diagnosis.found_at)
    diagnosis.fix = ("check the spelling in the / menu, or paste the exact "
                     "error text")
    return diagnosis, 1
