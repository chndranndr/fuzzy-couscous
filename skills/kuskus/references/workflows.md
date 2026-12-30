# Workflows

## Discovery shared by every command

1. Resolve the target to an absolute path and verify destructive actions remain inside it.
2. Inspect repository instructions, version-control state, top-level structure, manifests, lockfiles, existing task commands, CI, docs, requirements, tests, and observability configuration.
3. Skip dependency trees, generated or build directories, binaries, caches, vendor code, and likely secrets such as `.env`, credentials, tokens, private keys, and production data.
4. Derive project kind, stacks, runnable commands, CI provider, current capabilities, interactive surface, isolation needs, and user-owned changes. Do not mistake an empty Git history for an empty directory.
5. Use this evidence order:
   - explicit user instructions;
   - executable code and configuration for current behavior;
   - PRDs or requirements for intended behavior;
   - other documentation and conventions.
6. For `auto`, estimate the smallest profile that closes the observed development loop; for an explicit profile, use it without silently widening scope.

For a requested runnable outcome, keep discovery read-only until the target and preparation scope are clear. Select one package: distinguish repository declarations from current-host availability, then propose only the missing delta. A plan does not run project code, write files, download, start services or deploy. For an Android APK use the [scoped Android recipe](android.md). For other stacks follow existing native instructions, not a speculative installer. Preserve reproducible native build/package/smoke/local-deploy commands in the local guide when applicable, not in new v2 command slots. Do not turn a host blocker into a stored readiness flag.

Ask only when a conflict changes a material product or infrastructure choice.

## Repository-local work after initialization

Start at the affected entry point and its local instructions. Protect existing user work; don't run setup again. Read the knowledge index when you need a decision or domain rule, and the receipt when you need a command or capability. Neither is required reading for a typo.

Pick verification by **what could go wrong**, not the repository profile. No risk label, written plan, non-goals list or worker handoff is required to make this choice:

| Change | Useful evidence | Stop when… |
| --- | --- | --- |
| Local and reversible, e.g. correcting a guide link | Inspect the diff and open the target or check the link. | The intended text or destination is correct; don't run an unrelated build. |
| Observable behavior, e.g. parsing a blank field | Run the public entry point with an example that distinguishes the requested behavior from the old one. For a bug, reproduce it before changing code when feasible. Use an existing test if it reaches the defect; add a regression only for a coverage gap. | The changed outcome and affected callers are covered. Don't require a new file or a ritual red/green cycle for a refactor whose existing tests already exercise the contract. |
| Consequential boundary, e.g. changing cleanup targets or a ledger write | State the invariant and affected consumers. First test against a disposable or copied fixture; include a negative control such as a user-owned file that must survive or a rejected transfer that must leave both balances unchanged. Run applicable integration and required CI checks. | The protected state and expected result have independent evidence, or the gap is clearly reported. Obtain required approvals before irreversible actions. |

These are examples, not gates to fill out. A one-line change to a deletion rule is still consequential. All paths retain mandatory CI, permission and scope boundaries. Report the outcome, what actually ran (or was blocked), and any material untested surface; do not substitute a passing unrelated check or infer whole-system correctness.

When a design depends on re-explaining an owner decision, or an important verification/skill change needs evidence, consult [engineering judgment](judgment.md). Keep only the relevant decision or measurement in the project’s existing guide.

For a repeated or high-impact failure with a reliable signal, use `harden` to extend a test, validator, type, or CI check at its actual boundary. Avoid adding a behavioral checklist to every future task.

## Verification decisions

These rules apply to repository-local work and to `harden`. Choose the smallest check that can falsify the changed contract, and describe evidence by what it actually exercised.

- A newly introduced deterministic guardrail that supports a correctness claim must reject a relevant known-broken case and accept the correct case when that is safe to exercise in isolation. Reuse the original defect as the negative control. When the control cannot be exercised, state the limitation instead of claiming the check is validated.
- A runner's success validates only its assertions and the path it exercised. Do not infer correctness of its oracle, other platforms, or the rest of the system.
- Tests must fail when the promised behavior breaks and survive internal-only restructuring. External effects and payloads are behavior when an actual consumer observes them; do not ban all mocks or call assertions categorically.
- When two fixes that share one premise fail the same gate, write down the premise and test an observation that distinguishes it from an alternative before attempting another fix. This is a diagnostic escalation trigger, not permission to disregard user-reported evidence or to run two speculative fixes deliberately.
- Parse external data at its actual trust boundaries with the existing parsers, schema, or types. Skip redundant revalidation only where the invariant is established and preserved; do not extend that trust to mutable internal state.
- Do not add a mandatory independent agent, mutation framework, or universal verification template. For a consequential claim whose assumptions remain uncertain, use a bounded independent review of the property, the oracle, and the mapping to the implementation.

Conditional procedures — activate only when the stated condition holds:

- Script or codemod: reuse existing commands first; create the smallest rerunnable tool only for bulk deterministic transformations or work that needs repeatable proof. A nontrivial one-off does not automatically require a new committed script.
- Multi-step migration or sweep: verify coherent units with the cheapest relevant check before dependent work, then run integration checks on the combined result. Do not require a rebase, commit, PR, or full suite per individual edit.
- Novel design: compare 2–3 prototypes only when a UI or architecture decision lacks a repository precedent and cannot be settled through existing constraints or cheap experiments. Set the comparison criteria from the acceptance criteria before building, select one, and stop. Existing architecture remains the default for ordinary changes.
- Data or types: inspect access patterns and shared-state invariants before structural decisions, and reuse the authoritative schema and language-native checking. No universal branded-type requirement, scaffold-first campaign, or unrelated deletion.
- Formal verification: only for a named high-impact invariant that tests cover poorly and that has a usable verification tool. State the property, the harm it prevents, the code mapping, assumptions and bounds, the negative control, and the rerun command. Prefer existing toolchains. With no applicable verifier, exercise generated inputs against real code and label that testing, not formal proof. Never weaken a property to hide a current finding or change product code outside the task.
- App verification map: create or maintain one only when the target has a real interactive, service, or CLI surface and an observed launch/drive/evidence gap. Reuse profile adapters and existing scripts; this file-backed package needs no map. Full-map audits are explicit maintenance, not per-task work. Preserve evidence during teardown and stop only the processes and resources the run created.

## Init

Resolve the profile, defaulting to `auto`, and read the matching outcomes in [profiles.md](profiles.md).

For `auto`, report the proposed `lite`, `standard`, or `full` profile and the evidence supporting it before writes. Prefer `lite` for a small self-contained runnable project, `standard` for an active project with multiple checks or surfaces, and `full` for high-autonomy, multi-surface, or agent-heavy work. An explicit profile always wins.

If the repository is empty, first inspect the optional requirements input. When it does not resolve the essential choices, conduct one concise interview covering only missing items among:

- product goal, primary user, and first runnable acceptance path;
- application shape and runtime or language;
- persistence and external integrations;
- deployment and CI target;
- security, compliance, platform, or compatibility constraints.

Do not ask for choices already present in requirements. If requirements identify the product but not a technical stack, recommend the smallest conventional stack that satisfies them and ask only if that choice would be costly to reverse.

For an existing repository:

- Preserve its architecture and package choices.
- Read all callers before changing a shared command or configuration boundary.
- Extend existing scripts and CI jobs rather than creating parallel ones.
- Preserve dirty and untracked user work. Do not stage it.
- Select project-shape adapters from existing tools; do not add browser, emulator, telemetry, or container dependencies merely to fill a profile.

- For `AGENTS.md`, retain valid constraints and import directives. For a fresh bootstrap, put the project's native check and exceptional constraints in the local map; link to `docs/index.md#task-workflow` and `.harness/manifest.json`. The index may point to existing, project-owned guidance instead of copying it. Keep existing, valid contracts (including stricter ones) on re-init, upgrade or reconcile. Propose any replacement explicitly; uncertainty is not overwrite permission.
- Install the selected profile, including the baseline operating contract, run the smallest checks that prove each changed capability, and write or update the v2 manifest from observed results. Do not mark `agent_workflow` implemented until its bootstrap content, links, command map, verification evidence, and a recorded check/test/eval command pass inspection when available. Re-running `init` must converge: no duplicate sections, scripts, workflows, dependencies, or verification entries.

## Status

Do not probe host readiness. Read the manifest and inspect its listed artifacts, commands, and verification mechanisms. Do not run project checks or write files. Report:

- current profile and detected stack;
- implemented, partial, deferred, and not-applicable capabilities;
- missing artifacts, missing commands, invalid or missing verification evidence, and obvious manifest drift;
- the smallest next action.

Use `missing`, `drifted`, and `evidence_gap` only as report labels; do not persist them as manifest statuses.

## Doctor

Run checks in the repository's cheapest fail-fast order: manifest and docs validation, recorded verification commands, static checks, targeted tests, then broader tests or builds when proportionate. Use check-only modes; do not run formatters or generators that rewrite tracked files.

Verify that:

- every manifest artifact exists and every recorded command resolves;
- every `verify` entry matches the grammar and closed `inspect:` vocabulary in [manifest.md](manifest.md) before the command or procedure is resolved;
- `AGENTS.md` points to current source-of-truth documentation;
- profile outcomes recorded as implemented have executable or deterministic evidence;
- documentation links and declared architecture, taste, and domain rules pass their mechanical checks;
- build or test caches are the only allowed filesystem side effects.

Report exact commands and pass, fail, skipped, or blocked outcomes. Do not provision tools, deploy, or run a wrapper that could download missing components. Do not repair failures during `doctor`. If a verification entry is invalid, report an evidence gap rather than trusting file presence.

## Upgrade

Read the current manifest and rescan the repository. With no requested profile, keep the current profile and refresh schema or drifted metadata. Refuse a lower profile; upgrade does not downgrade.

If the manifest is v1, migrate it using the rules in [manifest.md](manifest.md) before calculating the delta. Preserve all observed capability state and add verification evidence only after it is observed.

Compute the delta between actual capabilities and the requested profile, then apply only that delta. Preserve customizations even for files in `managed_artifacts`; the list is an ownership hint, not overwrite permission. Verified `partial`, `deferred`, and `not_applicable` outcomes are valid for an adaptive profile.

Before the final response, reopen and validate the written manifest and assert `profile` exactly equals the requested profile. Set it after every applicable outcome is represented honestly. If that assertion fails, do not say the upgrade completed; report it as partial or blocked.

## Reconcile

Use `reconcile [path]` after a material architecture, stack, command, or project-shape change:

1. Rescan executable code and configuration, repository instructions, docs, commands, tests, CI, and the current manifest.
2. Compare observed truth with `AGENTS.md`, indexed knowledge, profile assumptions, capability statuses, artifacts, and `verify` entries.
3. Report obsolete, contradictory, missing, and unverifiable assumptions with the evidence for each.
4. Update current mappings, stable verification evidence, profile reasoning, and honest capability statuses.
5. Preserve user-owned instructions and customizations. Request approval before material tracked deletion or a destructive migration.
6. Re-run the smallest affected checks and reopen the manifest.

An unchanged repository must produce no semantic changes on a second reconcile.

## Harden

Use `harden <failure-description|issue|log-path>` to close the feedback loop:

1. Ingest plain text, a readable log path, or an issue reference. Do not require a particular tracker or network service.
2. Reproduce the failure class when safe. If it cannot be reproduced or classified, report a partial result with the evidence and next action; do not invent a rule.
3. Classify the missing capability as one of:
   - knowledge gap;
   - verification gap;
   - architecture-boundary gap;
   - domain-invariant gap;
   - observability gap;
   - agent-legibility/tooling gap;
   - review gap.
4. Choose the smallest durable remediation, extending an existing guardrail for the same failure class before adding a parallel check or instruction. Keep separate cases for distinct boundary risks rather than capping the number of checks. Prefer a deterministic test, validator, lint, architecture check, or evaluation for a repeated or high-impact, reproducible failure. Use a concise instruction or knowledge update for contextual rules that cannot be checked safely.
5. Preserve existing user-owned rules and conventions. Merge rather than replace; never turn the failure into a generic manual without checking for executable enforcement first.
6. Run the new guardrail against the original failure class and the correct case where safe, add regression/evaluation evidence where practical, and update the matching manifest capability and stable `verify` entries. When the control cannot be exercised, report that limitation instead of calling the guardrail validated.

The result names the classification, changed guardrail, original failure evidence, verification outcome, preserved rules, and any remaining uncertainty.

## Planning and review loop

Small, isolated changes do not need a persistent plan. For complex migrations, architecture changes, multi-phase work, or work expected to span sessions, create a repository-local plan only when the repository has an established planning location. Use this structure:

```md
# Goal
# Acceptance criteria
# Scope / non-goals
# Current state
# Plan
# Progress
# Decisions
# Verification
# Remaining risks
```

Keep progress, decisions, and verification evidence current. Do not create a plan merely to satisfy the profile.

For non-trivial work, use a proportionate review loop:

```text
implementation
→ local deterministic verification
→ independent or primary-agent review
→ feedback resolution
→ final verification
```

Honor repository review/merge rules at the exact candidate SHA; missing gates or a changed SHA cannot inherit approval. Use an independent worker only when it materially improves confidence. Review findings that expose a recurring repository gap flow into `harden`.

## Garbage collection

Read the repository's golden rules, debt ledger, generated-file conventions, and existing cleanup commands before changing anything. `gc` reports two independent categories:

When `--dry-run` is supplied, perform the complete evidence scan and category report but do not delete, repair, or otherwise write filesystem state. Dry-run output must include the same deletion candidates the approved run would consider, and arbitrary product code must never appear in that candidate set.

### Workspace cleanup

- Remove only known generated artifacts, build output, coverage output, or caches whose regeneration path is established.
- Never treat a shared SDK, toolchain or host cache as project-owned cleanup.
- Prefer existing cleanup commands and targeted, recoverable changes.
- Name every removed target and state whether it is recoverable or reproducible.

### Entropy control

- Inspect stale or contradictory documentation, duplicated local helpers or patterns, architectural drift, dead compatibility layers with evidence, missing boundary checks, recurring anti-patterns, and degraded quality or gap ledgers.
- Prove the issue, apply the smallest correction, and run one relevant check.
- Heuristic unused-code detection alone never authorizes deleting tracked product code.

Ask before material tracked deletion or an irreversible action. Report the category, target, evidence, remediation, verification, and recovery status. Cache deletion alone cannot mark `entropy_control` as implemented.
