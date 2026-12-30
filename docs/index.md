# Kuskus Repository Guide

## Intent

Kuskus is a file-backed skill package that makes repositories easier for coding agents to understand, run, verify, review, and maintain. The repository ships one shared `skills/kuskus/SKILL.md`, reference guidance, static fixture checks, an OMP marketplace catalog, and a private root package manifest for OMP plugin discovery.

## Source map

- [README.md](../README.md): supported commands, runtime-specific installation, migration, and package structure.
- [Skill contract](../skills/kuskus/SKILL.md): invocation and operating instructions.
- [Reference guidance](../skills/kuskus/references/): profile outcomes, workflows, manifest schema, and acceptance criteria.
- [Static suite](../tests/run.py): deterministic contract checks, fixture evidence, and optional adapter protocol.
- [Android recipe](../skills/kuskus/references/android.md): scoped planning, approval and fresh APK proof. Run `python tests/android_offline.py` when changing it. [Judgment](../skills/kuskus/references/judgment.md): owner decisions, measurement and cost-aware ablation.
- [Marketplace catalog](../.omp-plugin/marketplace.json): OMP marketplace and root-plugin declaration.
- [CI workflow](../.github/workflows/self-eval.yml): static suite and patch-whitespace checks.

## Task workflow

For a wording correction, inspect the edited text and link. If a command or capability changes, use the [affected operation](../skills/kuskus/references/workflows.md) and run `python tests/run.py`; confirm the changed entry point rather than relying on an unrelated passing check. For risky changes, include a safe failure case (for example, a copied fixture containing tracked user work that cleanup must leave untouched). Do not access providers for normal checks.

## Stable package decisions

1. Keep one runtime-neutral skill body at `skills/kuskus/SKILL.md`; Codex, Pi, and OMP use the same file.
2. Expose the repository root as the OMP plugin source instead of duplicating the skill under another plugin directory.
3. Keep the `.harness/manifest.json` receipt namespace stable while the user-facing skill identity is Kuskus.
4. Keep the clean cutover: old Harness invocation and E2E environment names are migration inputs, not supported aliases.
5. Initialization bootstraps a concise repository-local operating contract in `AGENTS.md` for every ordinary engineering task; Kuskus commands remain setup and maintenance entry points.
6. Keep root `package.json` private and identity-only so OMP can scan the marketplace junction without adding extension code or runtime dependencies.
7. The lean candidate scales verification to the change, not the installed profile. Existing stricter contracts stand; handle deterministic high-impact or repeated failure at its executable boundary.

These are package constraints, not a second historical decision log. Update the source files above when the contract changes.

## Quality and reliability

- `python tests/run.py` covers manifest grammar, migration helpers, fixture profile selection, read-only behavior, convergence, garbage-collection categories, runtime-install documentation, and migration guidance.
- CI runs the same static suite and `git diff --check`.
- `python tests/run.py --e2e` is an explicit adapter protocol over copied fixtures; an OMP adapter is bundled but not required by the static contract.
- `scripts/omp_e2e.py` implements the adapter protocol; the small `scripts/bench.py` fixture benchmark separately grades bootstrap evidence and read-only effects.
- Preview the A/B matrix with `python scripts/bench/ab_bench.py --tasks t1-blank-cells --arms bare,minimal,domain-only,legacy,lean --reps 1 --seed 42`. `--graders-only` exercises reference fixes without model calls. Compare correctness, preserved work and resource usage; creating a new test file is not itself a success criterion.
- [Historical benchmark report](benchmark-report.md): prior runs compared bare, placebo and a heavier initialized harness. The lean candidate has no live performance claim. Keep the earlier treatment pinned and distinct during ablation.

## Security

The package contains instructions, fixture data, and benchmark tooling only. Do not add secrets, credentials, private keys, production data, or provider-specific authentication state. The bundled OMP adapter and the `--e2e` protocol run outside this repository's static suite and spend agent tokens.

## Maintenance and deferred work

- No long-lived runtime process exists, so application logging, startup health, and interactive legibility are not applicable to this package.
- No project-specific generated workspace exists, so cleanup remains deferred rather than inventing a destructive command.
- The credentialed prompt-level E2E full matrix is available through the bundled OMP adapter but stays out of CI because each case spends agent tokens.
- Live ablation (including preparation of initialized arms) requires explicit authorization and provider capacity. Keep plans, offline grader checks and prior logs separate from live results.
- Add a repository-local execution plan only for a complex migration or multi-session change; trivial documentation edits do not need one.
