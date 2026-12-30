---
name: kuskus
description: Initialize, inspect, upgrade, reconcile, harden, and clean repository-local workflows for coding agents. Use when a user invokes $kuskus in Codex or /skill:kuskus in Pi/OMP, asks to initialize or maintain a repository harness, or explicitly asks to revise its operating contract. After initialization, ordinary repository work follows the generated AGENTS.md contract; do not rerun setup commands merely because a feature task is in progress.
metadata:
  short-description: Build an adaptive agent-ready coding workflow
---

# Kuskus

Build the shortest reliable path from a requested change to observable evidence. Adapt the existing project; do not install a workflow for its own sake.

## Operating contract

Setup commands maintain the repository. Ordinary work starts at its `AGENTS.md`, not here. Bootstrap a short local map: the constraints that cannot be inferred from the code, a working check command, and links to the local workflow and receipt. Follow local context as needed; don't duplicate the map into every reference.

Use the cheapest check that would notice a wrong result. Widen the check when an interface, important invariant or irreversible effect is at stake; never skip mandatory checks or approvals. The [task workflow](references/workflows.md#repository-local-work-after-initialization) shows examples. Profiles choose installed capabilities, not the number of steps in a task.

## Commands

- `$kuskus init [auto|lite|standard|full] [requirements-path]`: initialize the current directory. Default to `auto`.
- `$kuskus status [path]`: report capabilities and drift without running checks or changing files.
- `$kuskus doctor [path]`: run safe checks and report failures without changing tracked files.
- `$kuskus upgrade [lite|standard|full] [path]`: add only the delta to the requested profile. With no profile, refresh the current profile and manifest schema.
- `$kuskus reconcile [path]`: rescan repository truth and align stale instructions, documentation, mappings, and manifest evidence without deleting tracked artifacts.
- `$kuskus harden <failure-description|issue|log-path>`: convert an observed failure into the smallest durable, verified guardrail.
- `$kuskus gc [--dry-run] [path]`: report and, after approval where required, perform conservative workspace cleanup and semantic entropy control. `--dry-run` never writes or deletes.

Treat natural-language equivalents as the same commands. For `init`, a supplied path is requirements input unless the user explicitly identifies a target directory; the target otherwise remains the current directory. For other commands, a supplied path is the target. `harden` accepts plain text, an issue reference, or a readable log path; it does not require a specific issue tracker.

## Route the request

Use the requested operation's section in [workflows](references/workflows.md). Consult [profiles](references/profiles.md) to choose installed outcomes, the [schema](references/manifest.md) when reading or writing a receipt, and [acceptance](references/acceptance.md) for the operation's evidence. Load the [Android recipe](references/android.md) only for an Android artifact, and [engineering judgment](references/judgment.md) only for a material decision, handoff or skill evaluation. Do not load unrelated sections for ordinary repository work.

## Delegation and boundaries

Keep tiny changes local. Delegate a bounded piece only when authorized and useful; the primary agent retains approval, verification and reporting. A mandatory worker count or model is not a safety check. If a worker fails, respect the user's execution constraints rather than silently substituting a worker.

- Preserve valid user instructions, imports, dirty work, and existing tooling. Merge or propose a conflict; don't replace. Ask before a material product choice or any irreversible action.
- Do not read likely secrets, provision external resources, create automations, commit, push, open a PR, or merge. `reconcile` must not delete tracked artifacts without approval. `harden` needs approval beyond established guardrail surfaces.
- Reuse existing tests, task runners, CI and observability. Turn a repeated or high-impact, reproducible failure into an executable guardrail where safe. Leave context-dependent judgment in short guidance.
- Report in the user's language; preserve the repository language (English if none). For maintenance, report target/profile, material changes and preserved work, observed checks, and any deferred or blocked outcomes. Never claim a live or interactive path was tested when it wasn't.
