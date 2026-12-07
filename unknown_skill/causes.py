"""The 7-cause table — the product. One cause, one deterministic local check,
one exact fix. The table is the source of truth for diagnose matching and
output; do not add an 8th cause, merge causes, or change a fix without a
named source.

Check order is 2, 1, 3, 4, 5, 6, 7 (name first — a bad pasted name breaks
every lookup below it — then the table order).
"""

# check order: name first, then the table order
CHECK_ORDER = ["name", "layout", "frontmatter", "plugin-namespace",
               "vscode-trust", "scope", "mcp"]

CAUSES = {
    "layout": {
        "number": 1,
        "name": "Layout — skill is in the wrong place",
        "short": "skill in the wrong place",
    },
    "name": {
        "number": 2,
        "name": "Name — the name itself is invalid",
        "short": "the name itself is invalid",
    },
    "frontmatter": {
        "number": 3,
        "name": "Frontmatter — SKILL.md exists but its frontmatter "
                "disables or misnames it",
        "short": "SKILL.md frontmatter disables or misnames it",
    },
    "plugin-namespace": {
        "number": 4,
        "name": "Plugin namespace — skill exists, but only under a plugin",
        "short": "skill only under a plugin — needs /plugin:name",
    },
    "vscode-trust": {
        "number": 5,
        "name": "VS Code trust — the Dec 2 bug: folder treated as "
                "untrusted, all project skills silently vanish",
        "short": "folder treated as untrusted (VS Code, Dec 2 bug)",
    },
    "scope": {
        "number": 6,
        "name": "Scope — personal skill in a cloud/Cowork session, or a "
                "synced skill not yet synced",
        "short": "personal skill in a cloud session, or not yet synced",
    },
    "mcp": {
        "number": 7,
        "name": "MCP skills — dynamic-manifest skill dropped",
        "short": "dynamic-manifest MCP skill dropped",
    },
}

CAUSE_TABLE_HELP = """\
The 7 causes (checked in order 2, 1, 3, 4, 5, 6, 7 — one cause, one fix):
  1 layout            skill in the wrong place
  2 name              the name itself is invalid
  3 frontmatter       SKILL.md frontmatter disables or misnames it
  4 plugin-namespace  skill only under a plugin — needs /plugin:name
  5 vscode-trust      folder treated as untrusted (VS Code, Dec 2 bug)
  6 scope             personal skill in a cloud session, or not yet synced
  7 mcp               dynamic-manifest MCP skill dropped

Exit codes: 0 = a cause was identified · 1 = no cause found, or the pasted
text is not an Unknown-skill error · 2 = usage error (missing name, bad
flag, project/home dir missing or unreadable). Exit code 2 is never used
for a diagnosis result — only for usage / input errors."""
