# Kuskus

This is a file-backed skill, not a runtime CLI. Codex, Pi and OMP share [one skill](skills/kuskus/SKILL.md). Keep the [v2 receipt](.harness/manifest.json), existing user instructions and uncommitted work intact. Never commit credentials or provider state.

Start with the affected file. A wording fix may need only a diff and link check. For a behavior change, check the outcome at the affected entry point; for a shared or destructive change, also test what must *not* happen. State what ran and what remains unverified. Never bypass required CI.

- Package contract or fixture change: `python tests/run.py`. Patch whitespace: `git diff --check`.
- [Task workflow](docs/index.md#task-workflow) and [repository guide](docs/index.md): use when scope, commands, or verification are unclear.
- [README](README.md): installation, benchmarks and adapter opt-ins. Do not launch credentialed runs as part of routine verification.
