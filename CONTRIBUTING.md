# Contributing

Issues and pull requests welcome. Please:

- Run `python3 -m unittest discover -s tests` and `sh examples/demo/demo.sh` before opening a PR; both must pass.
- Keep the tool standard-library only, offline, and read-only — it prints the fix, it never applies it.
- Examples must stay fictional — no real people, projects, paths, or employer data.
- If you change output wording, update the README example output to match exactly.
- A new cause needs a deliberately broken demo fixture under `examples/demo/` proving it.
