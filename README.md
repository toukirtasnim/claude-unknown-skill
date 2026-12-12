# Claude Code unknown skill

Claude Code says `Unknown skill: <name>` and nothing on screen says why. For any Claude Code user staring at that error, this tool tells you the one cause out of seven — and the exact command or edit that fixes it.

Paste the skill name, get one named cause and one copy-pasteable fix. No live Claude Code session needed: it reads the skills folders, `SKILL.md` frontmatter, `.mcp.json`, and `~/.claude.json` on disk. Seven deliberately broken demo skills prove every diagnosis in seconds.

[![tests](https://github.com/toukirtasnim/claude-unknown-skill/actions/workflows/test.yml/badge.svg)](https://github.com/toukirtasnim/claude-unknown-skill/actions/workflows/test.yml)

![Terminal diagnosis: Unknown skill demo-skill, cause layout because the skill sits in .claude/skill instead of .claude/skills, fix is the exact mv command, 7 of 7 demos passed](assets/unknown-skill-diagnosis.svg)

**Before:** `Unknown skill: demo-skill` — and no hint whether the folder, the name, the frontmatter, trust, scope, or an MCP server is to blame.
**After:** one named cause (`layout`), the nearest match it found, and the exact `mv` that fixes it.

## Install

Requires Python 3. Standard library only — nothing to install.

```sh
git clone https://github.com/toukirtasnim/claude-unknown-skill
cd claude-unknown-skill
python3 claude-unknown-skill --help
```

That is the whole install: run it with `python3`, no setup step. Every command below uses that form.

## Quickstart

Prove the whole tool first. This runs all seven demo diagnoses on synthetic fixtures — no real skills, no real `~/.claude.json`, no `claude` binary needed.

```sh
sh examples/demo/demo.sh
```

```text
PASS layout-singular — cause: layout
PASS name-hidden-char — cause: name
PASS frontmatter-no-dashes — cause: frontmatter
PASS plugin-namespace — cause: plugin-namespace
PASS vscode-trust — cause: vscode-trust
PASS scope-cloud — cause: scope
PASS mcp-dynamic — cause: mcp
7/7 demos passed
```

Diagnose your own skill the same way — point `--project` at the project that owns it:

```sh
python3 claude-unknown-skill diagnose my-skill --project /path/to/my-project
```

Your personal skills in `~/.claude/skills/` are checked automatically, so you do not need a separate run for those.

Then diagnose a real skill. This one lives under the singular `.claude/skill/` directory instead of `.claude/skills/`, so Claude Code cannot see it.

```sh
python3 claude-unknown-skill diagnose demo-skill --project examples/demo/layout-singular
```

```text
Cause: layout — Layout — skill is in the wrong place
Problem: the skill is not in a loadable location — the nearest match is .claude/skill/demo-skill/SKILL.md
Fix: mkdir -p .claude/skills/demo-skill && mv .claude/skill/demo-skill/SKILL.md .claude/skills/demo-skill/SKILL.md
Checked: .claude/skills/demo-skill/SKILL.md, ~/.claude/skills/demo-skill/SKILL.md, .claude/skill/demo-skill/SKILL.md
```

Exit code 0 means a cause was found. Run the fix, then re-run the diagnose to confirm the skill now looks loadable.

You can also paste the exact error text. The tool matches on the stable keyword `Unknown skill`, not on an exact full-string match, so wording differences in newer Claude Code versions do not break it.

```sh
python3 claude-unknown-skill diagnose demo-skill "Unknown skill: demo-skill" --project examples/demo/layout-singular
```

If the pasted text does not contain `Unknown skill`, the tool stops and prints `Not an Unknown-skill error` with a hint to paste the exact error text. Exit code 1.

## The VS Code trust case

If every project skill vanished at once in VS Code, the cause is usually trust, not the skill. Run the demo for it:

```sh
python3 claude-unknown-skill demo vscode-trust
```

```text
Cause: vscode-trust — VS Code trust — the Dec 2 bug: folder treated as untrusted, all project skills silently vanish
Problem: project /tmp/claude-unknown-skill-demo-ennguyky is not listed as trusted in /tmp/claude-unknown-skill-demo-ennguyky/home/.claude.json — all project skills are affected, not just this one
Fix: In VS Code, trust this folder (Workspace Trust prompt → Trust Folder), restart the Claude Code extension, then re-run: claude-unknown-skill diagnose demo-skill --project /tmp/claude-unknown-skill-demo-ennguyky
Trust cross-check: claude CLI not installed — decided from /tmp/claude-unknown-skill-demo-ennguyky/home/.claude.json alone
Checked: .claude/skills/demo-skill/SKILL.md, /tmp/claude-unknown-skill-demo-ennguyky/home/.claude/skills/demo-skill/SKILL.md, /tmp/claude-unknown-skill-demo-ennguyky/home/.claude.json
PASS — demo vscode-trust: expected vscode-trust, got vscode-trust
```

The `/tmp/claude-unknown-skill-demo-…` directory is fresh on every run, so yours will differ. The trust fix is a workaround, not a repair: the bug is in the VS Code extension's call (issue #113427, still open — see Verification below). This tool detects the failure and gives the workaround. It does not patch the extension or the CLI, and there is no `workspace-trust --add` command here.

## Machine-readable output

Add `--json` to get one JSON object on stdout, nothing else:

```sh
python3 claude-unknown-skill diagnose demo-skill --project examples/demo/layout-singular --json
```

```json
{"skill": "demo-skill", "cause": "layout", "cause_name": "Layout \u2014 skill is in the wrong place", "detail": "the skill is not in a loadable location \u2014 the nearest match is .claude/skill/demo-skill/SKILL.md", "fix": "mkdir -p .claude/skills/demo-skill && mv .claude/skill/demo-skill/SKILL.md .claude/skills/demo-skill/SKILL.md", "found_at": null, "checked": [".claude/skills/demo-skill/SKILL.md", "~/.claude/skills/demo-skill/SKILL.md", ".claude/skill/demo-skill/SKILL.md"], "matched": true}
```

`demo --all --json` returns one object with a `"results"` array and a top-level `"pass"` boolean. `demo --list` lists the seven fixtures plus the `control-ok` negative control. There is no top-level `--list` for your own skills — `diagnose <name>` is the entry point, and its `Checked:` line (or the `checked` array in `--json`) shows every location it looked in.

## The 7 causes

Checks run in the order 2, 1, 3, 4, 5, 6, 7 — the name is validated first, because a bad pasted name breaks every lookup below it. The first failing check is the verdict: one cause, one fix, never a ranked list.

| # | Cause | What it means |
|---|---|---|
| 1 | Layout | Skill is in the wrong place (singular `.claude/skill/`, loose `.md` file, lowercase `skill.md`, folder with no `SKILL.md`, or a subdirectory's `.claude/skills/`) |
| 2 | Name | The name itself is invalid — hidden/control characters, a reserved name (`anthropic-skills`, `synced`), or longer than 64 characters |
| 3 | Frontmatter | `SKILL.md` exists but its frontmatter disables or misnames it (no opening `---`, no closing `---`, unparseable frontmatter, wrong `name:`, `user-invocable: false`, `disable-model-invocation: true`, `skillOverrides` off, or a `paths:` restriction) |
| 4 | Plugin namespace | Skill exists only under a plugin — call it as `/<plugin>:<name>`, not `/<name>` |
| 5 | VS Code trust | Folder treated as untrusted (Dec 2 bug) — all project skills silently vanish |
| 6 | Scope | Personal skill in a cloud/Cowork session (`--cloud`), or a synced skill whose folder has not arrived yet |
| 7 | MCP skills | Dynamic-manifest MCP skill dropped — the server's static skill list does not include it |

When no cause is found, the tool says so plainly and exits 1:

```text
No cause found — the skill looks loadable from here (found at .claude/skills/demo-skill/SKILL.md)
Checked: .claude/skills/demo-skill/SKILL.md, ~/.claude/skills/demo-skill/SKILL.md, ~/.claude.json
Hint: check the spelling in the / menu, or paste the exact error text
```

That output is from `python3 claude-unknown-skill diagnose demo-skill --project examples/demo/control-ok`, the shipped negative control.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | A cause was identified (`diagnose`), or the demo returned the expected cause (`demo`) |
| 1 | No cause found, or the pasted text is not an Unknown-skill error (`diagnose`); wrong cause or none (`demo`) |
| 2 | Usage error only — missing skill name, bad flag, missing/unreadable project or `--home` directory |

Exit code 2 is never used for a diagnosis result. A skill name that simply is not found anywhere is cause 1 (layout), exit code 0 — not a usage error.

## What it does not do

- **No auto-fixing.** It prints the fix; it never runs it and never edits a skill, a settings file, or the trust record. There is no `--fix` / `--apply` mode.
- **No live-session access.** It reads folders and files on disk. It never connects to a running Claude Code session, never replaces the `/` menu, and cannot see a live session. `--cloud` is your assertion about the session type, not something the tool detects.
- **No trigger analysis.** A skill that loads but the model never invokes is a different problem — see the neighbours below.
- **No frontmatter linting as a product.** Frontmatter is one of seven causes here, not the product.
- **No plugin validation.** The official `claude plugin validate` owns that; this tool only looks a plugin skill up by name to give the namespace fix.
- **No fixing the VS Code extension bug.** The trust fix is a workaround (trust the folder in VS Code, restart the extension, re-run the diagnose). It does not patch the extension or the CLI.
- **No network, no credentials, no execution** — except one read-only cross-check, `claude workspace-trust --json` with no arguments, skipped cleanly when the CLI is absent. The tool never passes a path argument to `workspace-trust`: that call is the bug being diagnosed.

## Neighbours — what this tool is not

This is the not-found diagnoser. It is not a trigger analyser, not a frontmatter linter, and not a plugin validator. The tools next to it:

- **[claude-skill-doctor](https://github.com/toukirtasnim/claude-skill-doctor)** (Day 1, same author) — diagnoses skills that load but the model never invokes. Different failure, no overlap: verified by grep, it contains no mention of "unknown skill" or "workspace-trust" in its code or docs (the only "vscode" hit is a `.vscode/` line in its `.gitignore`).
- **PyPI `claude-skills-doctor` v0.8.2** — a whole-system health check across every skill. It predates the 2 Dec VS Code trust bug, does not diagnose from pasted error text, and does not cover VS Code trust, plugin namespace, or cloud scope. (Version verified on PyPI, 2026-12-04.)
- **PyPI `claude-skill-check` v0.1.0** — a frontmatter linter only. Frontmatter is one of our seven causes, not the product. (Version verified on PyPI, 2026-12-04.)
- **Official `claude plugin validate`** — checks the plugin manifest and skill frontmatter only. No layout, name, trust, scope, namespace, or MCP diagnosis, and no fix text.

No other repo owns the error phrase: a GitHub search for "claude unknown skill" turns up no tool that diagnoses it.

## Troubleshooting

| Symptom | Likely reason | What to do |
|---|---|---|
| `Permission denied` running the tool | You ran it as `./claude-unknown-skill` and the file is not executable in your clone | Use the documented form: `python3 claude-unknown-skill ...` — no setup step needed |
| Exit code 2, usage error | Missing skill name, a bad flag, or a `--project` / `--home` directory that does not exist or cannot be read | Check the path exists and re-run; `python3 claude-unknown-skill --help` prints the exact usage |
| `Not an Unknown-skill error`, exit 1 | The pasted text does not contain `Unknown skill` | Paste the exact error line from the screen, or drop the pasted text and diagnose by name alone |
| `No cause found`, exit 1 | The skill looks loadable from every location the tool can see | Check the spelling in the `/` menu, confirm `--project` points at the project Claude Code was started in, or paste the exact error text |
| A demo prints `FAIL` | The tool's verdict differs from the fixture's expected cause — a real regression | Re-run `sh examples/demo/demo.sh`, then open an issue with the full output |
| `python3: command not found` | Python 3 is not installed or not on your PATH | Install Python 3; the tool needs nothing beyond the standard library |

## FAQ

**The skill is right there in `.claude/skills/`, but Claude Code says Unknown skill. Why?**
Being on disk is not enough. Run the diagnose: the usual answers are frontmatter that disables or misnames it (cause 3), a folder VS Code treats as untrusted (cause 5), or a name with a hidden character you cannot see on screen (cause 2).

**Does it need Claude Code running?**
No. It reads files on disk. The only time it touches the `claude` CLI is the optional trust cross-check, `claude workspace-trust --json` with no arguments — skipped cleanly when the CLI is not installed.

**Will it fix my skill for me?**
No. It prints the exact fix and stops. Nothing is edited, and there is no `--fix` mode. That is deliberate: the fix for a trust problem is an action in VS Code, and the fix for a bad name is a rename you should see before it happens.

**It found no cause. What now?**
The skill looks loadable from where the tool can see. Check the spelling in the `/` menu — a single wrong character is the most common leftover — or paste the exact error text so the tool can match on it.

**My skill works in the terminal but not in VS Code. Is that this bug?**
If all project skills vanished at once in VS Code, yes, that is the shape of cause 5. Trust the folder in VS Code, restart the Claude Code extension, then re-run the diagnose to confirm. If you have already trusted the folder and the skills still vanish in VS Code, using Claude Code in the terminal is the workaround reported in issue #113427 while the extension bug is open — the tool detects the untrusted-folder case, not this trusted-but-still-dropped case.

**My plugin skill will not load by its short name. What do I type?**
Plugin skills need their plugin prefix: `/<plugin>:<name>`, for example `/demo-plugin:demo-skill`. The diagnose prints the exact form for the plugin it found.

**I am in a cloud/Cowork session and my personal skill is missing. Why?**
Personal skills (`~/.claude/skills/`) never load in cloud sessions. Pass `--cloud` so the tool checks scope, then move the skill into the project: `cp -r ~/.claude/skills/<name> .claude/skills/<name>`. Without `--cloud`, a personal-only skill is a correct local setup, not a failure.

**What about a skill like `demo:checklist` from an MCP server?**
That is cause 7. If the server's static skill list does not include the skill, the dynamic-manifest skill is dropped and surfaces as `Unknown skill: demo:checklist`. The fix is to copy it into the project as a local skill and call it as `/checklist`.

**What does the 64-character name limit come from?**
The open Agent Skills spec's rule for the `name` field (up to 64 characters, lowercase letters, numbers, and hyphens), corroborated by skill-authoring guides. It is stated here as the spec rule, not as a Claude Code behaviour beyond that sourcing.

**Why does Claude Code say Unknown skill when the SKILL.md file exists?**
Existence is not loadability: wrong folder (cause 1), a hidden character in the name (cause 2), disabling frontmatter (cause 3), plugin namespacing (cause 4), VS Code trust (cause 5), cloud scope (cause 6), and a dropped MCP skill (cause 7) all produce the same error. The diagnose checks them in a fixed order and names the first one that fails.

**How do I check whether Claude Code can see my skill?**
Run `python3 claude-unknown-skill diagnose <name> --project /path/to/my-project`. Exit 0 names the blocking cause and fix; exit 1 with `No cause found` means the skill looks loadable from the locations listed in `Checked:`.

## More from this series

- [claude-unknown-command](https://github.com/toukirtasnim/claude-unknown-command) — `Unknown command: /name`: the 11 causes a slash command does not load, one fix each.
- [claude-subagent-not-used](https://github.com/toukirtasnim/claude-subagent-not-used) — a subagent Claude Code ignores: wrong folder, broken frontmatter, zero tools, deny rules.
- [claude-skill-doctor](https://github.com/toukirtasnim/claude-skill-doctor) — a skill that loads but the model never invokes it.
- [claude-hook-doctor](https://github.com/toukirtasnim/claude-hook-doctor) — a Claude Code hook that never fires.

## Verification

Verified against Claude Code 2.1.332 / 2.1.333, 2026-12-04. Sources:

- AI Parabellum, 3 Dec 2026 — "Claude Code Unknown Skill Error Fixed" (tested v2.1.332, 8 reproduced causes).
- ranthis.com, 1 Dec 2026 — "Claude Skills Not Working? 7 Mistakes Tested in 52 Runs".
- swapbiswas.com, 29 Nov 2026 — "Claude Skills Not Showing Up? Fixes by Surface and Version".
- claudeskillshelp.com, 19 Nov 2026 — "Claude Code Can't Find Your Skill? Check Location".
- Brand-new trigger, 2 Dec 2026 — VS Code trust bug, [anthropic/claude-code issue #113427](https://github.com/anthropics/claude-code/issues/113427), still open: the VS Code extension calls `claude workspace-trust --json <path>`, the CLI rejects the path argument, the folder is treated as untrusted, and all project skills / MCP / `CLAUDE.md` silently vanish — surfacing as `Unknown skill`. Re-checked 2026-12-04: still open, reproduced on 2.1.333.
- gloss.run, ~29 Nov 2026 — MCP-served skills with a "dynamic" manifest dropped, reported as `Unknown skill: fake:checklist`.

The demo suite is the proof you can run yourself: `sh examples/demo/demo.sh` — 7/7 PASS. The unit tests (`python3 -m unittest discover -s tests`) pass 119/119. Worked examples with real output live in `examples/worked-example.md`.

## License

MIT — see `LICENSE`.
