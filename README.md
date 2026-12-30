# Kuskus

A file-backed skill for making repositories easier for coding agents to understand, run, verify, and maintain across Codex, pi, and OMP.

It follows the ideas in [OpenAI's Harness Engineering guide](https://openai.com/index/harness-engineering/), while staying adaptive: existing stacks and tooling are reused instead of replaced with a fixed template.

## What it does

```text
$kuskus init [auto|lite|standard|full] [requirements-path]
$kuskus status [path]
$kuskus doctor [path]
$kuskus upgrade [lite|standard|full] [path]
$kuskus reconcile [path]
$kuskus harden <failure-description|issue|log-path>
$kuskus gc [--dry-run] [path]
```
The command contract is shared across runtimes: use `$kuskus ...` in Codex and `/skill:kuskus ...` in Pi or OMP.

`init` defaults to `auto`. It inspects repository complexity, project shape, existing capabilities, and expected autonomy, reports the selected profile and reasoning before writes, then reuses the repository's own stack. Explicit `lite`, `standard`, or `full` always wins.

`harden` turns an observed failure into the smallest durable guardrail. It accepts plain text, an issue reference, or a log path; it does not require a particular issue tracker.

`reconcile` rescans repository truth against instructions, documentation, and the manifest after an architectural change. It updates mappings and verification evidence, but requests approval before material deletion.

`gc --dry-run` performs the same evidence scan without deleting or repairing anything. It labels every finding as `workspace_cleanup` or `entropy_control`; arbitrary product code is never a deletion candidate.

The repository is a file-backed skill package rather than a runtime CLI. Its zero-dependency static/reference suite is runnable with:

```text
python tests/run.py
```

These checks validate documented contracts and deterministic fixture models; they do not claim that Codex or pi executed the prompt-level skill. A credentialed E2E adapter can exercise the real skill against copied fixtures:

```text
KUSKUS_E2E_COMMAND=<adapter> python tests/run.py --e2e
```

The adapter receives `<operation> <fixture-path>` for `init`, `status`, `doctor`, `upgrade`, `reconcile`, `harden`, and `gc-dry-run`. E2E checks assert init/reconcile convergence and read-only status/doctor/dry-run behavior; `--e2e` exits nonzero when the adapter is unset. CI runs the static suite because credentialed agent execution may require local authentication.

Preparing an Android build? Use the [on-demand recipe](skills/kuskus/references/android.md) to inspect one selected Gradle target, reuse existing tools, and distinguish a plan from a verified fresh APK. Its optional Python helpers are part of the skill, not new Kuskus commands. `python tests/android_offline.py` tests them with synthetic data only.

A bundled OMP adapter and a small benchmark driver ship in `scripts/`:

```text
# POSIX shell
KUSKUS_E2E_COMMAND="python <repo>/scripts/omp_e2e.py" python tests/run.py --e2e
# Windows PowerShell
$env:KUSKUS_E2E_COMMAND = "python <repo>/scripts/omp_e2e.py"; python tests/run.py --e2e
```

Use `python scripts/bench/ab_bench.py --tasks t1-blank-cells --arms bare,minimal,domain-only,legacy,lean --reps 1 --seed 42` to **preview** the ablation; `--graders-only` exercises reference fixes offline. The legacy arm is pinned to the pre-candidate skill; lean uses this checkout. Provider-backed benchmarking is opt-in. The [previous benchmark report](docs/benchmark-report.md) concerns the historical harness only: all 60 cells passed while the treatment used more tokens. It does not establish that lean is cheaper or better.

The separate `scripts/bench.py` exercises init and the read-only status, doctor and dry-run cleanup on fixture copies. Its live mode and the E2E adapter above may consume provider quota; neither is necessary for the static suite.

## Profiles

| Profile | Intended use |
| --- | --- |
| `lite` | Runnable baseline, concise repository knowledge, core checks, and minimum CI. |
| `standard` | Lite plus structured knowledge, health signals, smoke evals, architecture checks, execution planning, and maintenance commands. |
| `full` | Standard plus project-shape-aware legibility, workspace/session isolation, representative evals, review loops, quality tracking, and independent entropy control. |

Profiles are cumulative but not rigid. A capability can be marked `partial`, `deferred`, or `not_applicable` when the repository or its infrastructure does not support it yet.

## Repository work after initialization

**Lean is an evaluation candidate, not a proven replacement.** To try it before adoption, use this candidate checkout on a copied repository and run `init auto` there. Existing valid contracts, stricter project rules and required CI remain in force; don't replace a team's contract just to shorten it.

`AGENTS.md` gives the native check and points to details on demand. A full-profile repo can verify a broken documentation link by opening its destination. A lite-profile repo changing cleanup rules should instead exercise the command in a disposable fixture and prove that a user-owned file survives. A profile describes what's **installed**, not how much ceremony every task owes. See the [task workflow](skills/kuskus/references/workflows.md#repository-local-work-after-initialization).

Run the check that would catch a wrong result, add coverage when it is missing, and state what remains untested. Delegate only when authorized and useful: the primary agent owns approval and final verification, and small changes don't need a separate reviewer.

## Install

The skill body is shared across runtimes; discovery paths and explicit invocation syntax differ.

### Codex

Expose `skills/kuskus` at `~/.agents/skills/kuskus`, the canonical user-level Agents skill location.

Windows PowerShell:

```powershell
git clone https://github.com/chndranndr/fuzzy-couscous.git
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.agents\skills"
New-Item -ItemType Junction -Path "$env:USERPROFILE\.agents\skills\kuskus" -Target "$PWD\fuzzy-couscous\skills\kuskus"
```

macOS or Linux:

```bash
git clone https://github.com/chndranndr/fuzzy-couscous.git
mkdir -p ~/.agents/skills
ln -s "$(pwd)/fuzzy-couscous/skills/kuskus" ~/.agents/skills/kuskus
```

The deprecated `~/.codex/skills/kuskus` compatibility location remains supported. On the next Codex turn, invoke `$kuskus init auto`.

### Pi

Pi discovers the same skill from either of these global paths:

```text
~/.pi/agent/skills/kuskus
~/.agents/skills/kuskus
```

For a project-local install, use `.pi/skills/kuskus` or `.agents/skills/kuskus`. Copy or symlink the repository's `skills/kuskus` directory, then invoke `/skill:kuskus init auto`.

### OMP

Add the Git marketplace, then install the `kuskus` plugin globally:

```text
omp plugin marketplace add chndranndr/fuzzy-couscous
omp plugin install kuskus@kuskus
```

After installation, invoke `/skill:kuskus init auto`. OMP installs the same `skills/kuskus/SKILL.md` discovered by Pi.

The root `package.json` is a private, identity-only manifest for OMP's installed-plugin scan; it declares no extensions or runtime dependencies. Skill discovery remains at `skills/kuskus/SKILL.md`.

## Migrating from Harness

Update existing installs rather than keeping a second skill copy:

| Previous | Kuskus |
| --- | --- |
| `$harness ...` | `$kuskus ...` |
| `HARNESS_E2E_COMMAND` | `KUSKUS_E2E_COMMAND` |
| `harness/` skill link | `skills/kuskus/` skill link |

`.harness/manifest.json` remains unchanged for compatibility with existing persisted receipts. Kuskus does not provide a `$harness` alias; update the invocation, link target, and E2E environment variable.

## Ground rules

Kuskus preserves existing architecture, package choices, CI, tests, observability, documentation, and uncommitted work. It does not provision cloud resources, read likely secrets, create automations, or commit and push changes on behalf of a project.

Repository state remains the source of truth. `.harness/manifest.json` is a v2 receipt and capability map; its `verify` entries point to stable local commands or deterministic inspection procedures.

Workspace cleanup and semantic entropy control are separate capabilities. Cache/build deletion never proves that stale documentation, architectural drift, duplicated patterns, or missing boundary checks were addressed.

## Structure

```text
AGENTS.md
package.json
.harness/
└── manifest.json
.github/
└── workflows/self-eval.yml
.omp-plugin/
└── marketplace.json
docs/
└── index.md
scripts/
├── bench.py
├── omp_e2e.py
└── bench/
    ├── ab_bench.py
    ├── corpus/pipeline/
    ├── hidden/
    ├── overlays/
    ├── placebo/
    └── tasks.json
skills/
└── kuskus/
    ├── SKILL.md
    ├── agents/openai.yaml
    └── references/
        ├── acceptance.md
        ├── manifest.md
        ├── profiles.md
        └── workflows.md
tests/
├── fixtures/
└── run.py
```
