# Worked example — diagnosing a real "Unknown skill"

A skill called `demo-skill` lives in the project, but under the singular
`.claude/skill/` directory instead of `.claude/skills/`. Claude Code
says `Unknown skill: demo-skill`. This is the `layout-singular` demo
fixture; run it yourself with:

```
./claude-unknown-skill diagnose demo-skill --project examples/demo/layout-singular
```

## Output

```
Cause: layout — Layout — skill is in the wrong place
Problem: the skill is not in a loadable location — the nearest match is .claude/skill/demo-skill/SKILL.md
Fix: mkdir -p .claude/skills/demo-skill && mv .claude/skill/demo-skill/SKILL.md .claude/skills/demo-skill/SKILL.md
Checked: .claude/skills/demo-skill/SKILL.md, ~/.claude/skills/demo-skill/SKILL.md, .claude/skill/demo-skill/SKILL.md
```

Exit code 0 — a cause was identified. The fix is the exact move: run
it, then re-run the diagnose to confirm the skill now loads (exit 1,
"No cause found").

## Same diagnosis as JSON

```
./claude-unknown-skill diagnose demo-skill --project examples/demo/layout-singular --json
```

```json
{"skill": "demo-skill", "cause": "layout", "cause_name": "Layout — skill is in the wrong place", "detail": "the skill is not in a loadable location — the nearest match is .claude/skill/demo-skill/SKILL.md", "fix": "mkdir -p .claude/skills/demo-skill && mv .claude/skill/demo-skill/SKILL.md .claude/skills/demo-skill/SKILL.md", "found_at": null, "checked": [".claude/skills/demo-skill/SKILL.md", "~/.claude/skills/demo-skill/SKILL.md", ".claude/skill/demo-skill/SKILL.md"], "matched": true}
```

## A second example — a namespaced MCP skill

```
./claude-unknown-skill diagnose demo:checklist --project examples/demo/mcp-dynamic
```

```
Cause: mcp — MCP skills — dynamic-manifest skill dropped
Problem: MCP server "demo" is configured in .mcp.json but "checklist" is not in its static skill list — dynamic-manifest skills are dropped and surface as Unknown skill: demo:checklist
Fix: Copy the skill into the project as a local skill: create .claude/skills/checklist/SKILL.md with the skill's content, then call it as /checklist
Checked: .claude/skills/demo:checklist/SKILL.md, ~/.claude/skills/demo:checklist/SKILL.md, .claude/skill/demo:checklist/SKILL.md, .claude/skills/demo:checklist.md, .claude/skills/demo:checklist/skill.md, .claude/skills/demo:checklist/, */.claude/skills/demo:checklist/SKILL.md, .claude/plugins/*/skills/demo:checklist/SKILL.md, ~/.claude/plugins/*/skills/demo:checklist/SKILL.md, ~/.claude.json, .mcp.json
```

## Try every cause

```
sh examples/demo/demo.sh        # all 7 causes, one PASS line each
./claude-unknown-skill demo --list
./claude-unknown-skill demo vscode-trust   # the Dec 2 VS Code trust bug
```

Each demo fixture is a deliberately broken skill you can inspect under
`examples/demo/<cause-id>/` — the diagnosis you just saw is the verdict
on a skill you can read.
