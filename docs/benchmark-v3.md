# V3: measuring the value of context, not ceremony

No new model outcome or speedup is claimed. [V2](benchmark-report.md) recorded
60/60 passes on four small Python tasks with one model. Its generated treatment
typically consumed 2.6–3.2× as many tokens for the same pass rate. Avoid treating
test creation, verify-first, trace counts or prose adherence as a success criterion.

## Run without a provider

```sh
python tests/benchmark_offline.py
python scripts/bench/ab_bench.py --graders-only
python scripts/bench/ab_bench.py --tasks t1-blank-cells --arms control --reps 1
python scripts/bench/ab_bench.py --tasks t5-grouped-weighted --arms bare,minimal,domain-only,legacy,lean --reps 2 --seed 42 --dry-run
python scripts/bench/ab_bench.py --prepare
python scripts/bench/ab_bench.py --report path/to/results.jsonl
```

No command above spawns Pi. Both benchmark drivers default to preview. The
first single-cell plan is **1 task + 0 setup**. The five-arm example with an
empty cache is **10 tasks + 2 setup**. Provider and model are explicit; use the
same values in a preview as in the authorized run to see cache hits. Preview
prints the entire seeded shuffled schedule; unknown and duplicate names fail.
`KUSKUS_BENCH_GRADERS_ONLY=1` still works. `--prepare --arms lean` previews
only lean initialization. The separate four-case OMP smoke driver is
`python scripts/bench.py`; it too requires `--live` before running cases.

## The experiment

| Arm | Context available in an otherwise identical starting worktree |
|---|---|
| `bare` (alias `control`) | No added instructions. |
| `minimal` | Only the repository's public test command. |
| `domain-only` | Stable CSV domain conventions; no workflow or verification instructions. |
| `legacy` (aliases `treatment`, `full`) | Init with the baseline skill files extracted from local Git commit `0f48ffb9ee4ee3e225103c9b631f51e69ddbca8f`. Requires this Git object, e.g. a full clone. No network fetch. |
| `lean` | Init with the working checkout's skill contents, identified by hash. |
| `placebo` (optional) | Exact historical generic layout/commands guide; not the minimal arm. |

The two generated arms are newly prepared controls for this protocol, **not**
byte-identical reproductions of earlier unpublished caches. The same init
prompt, corpus and constraints apply to both. Only added AGENTS.md, Markdown
under docs/, and .harness/manifest.json enter a task worktree. Contexts
are keyed by arm, corpus, skill, provider and model, and hashed again on
reuse. Extra source/test files, escaping links, symbolic links in artifacts
and modified corpus files are rejected. Invalid existing caches are never
erased automatically. A corrupt cache blocks that selection; use a new
`--cache-dir`. Custom `KUSKUS_INIT_COMMAND` adapters are not accepted in live
mode because their session counts/metering cannot be guaranteed.

**T5** begins with T2's working top-N interface, then asks for a grouped
weighted CLI report while preserving existing clients. Its oracle independently
checks output ordering, weighted vs unweighted statistics, blanks, zero vs
negative weights, quoted labels, tied ranks and incomplete options. A test
demonstrates that a plausible regression passing the public suite fails the
follow-on grader. This is a standardized starting fix, not a continuation of
each agent's own T2 patch. One corpus, five tasks: publish per-task results,
not a general claim about programming ability.

## Deliberate live operation only

After reviewing the preview and agreeing to model spending, the operator can
repeat the same matrix with `--live --provider PROVIDER --model MODEL
--max-sessions N`. Both selections must name an available Pi configuration.
A live prepare uses the same gates. `N` is the ceiling on **spawned Pi sessions**,
including missing setup, **not** a dollar or API-call cap: Pi may use multiple
turns and internal retries. Use independent provider budget limits. No automatic
rerun/resume. `--timeout` bounds each Pi process (default 900 seconds).
Set `BENCH_LOG` to an experiment-specific private JSONL path; transcripts may
contain model output. Record Python/Pi versions and pin the provider model;
a seed makes schedule order reproducible, not provider outputs.

A task is verified only if the session exits cleanly and protected artifacts,
the pristine public tests, and held-out checks pass. Each grader starts from
a fresh task fixture with only the candidate's `pipeline/` files copied in.
Python imports the trusted unittest runner in isolated mode before exposing that
worktree to imports. Agent-added top-level files cannot replace the grader.
Agent-authored mutation tests run separately after the quality gate. A timeout stays a failed attempt.
Partial usage and billed error turns are retained; absent prices/tokens and
unmeasured mutation results are **n/a**, not free or false. Only comparable
run/provider/model/arm/context groups are reported together. The per-arm
cold-start metric is (all task spending + the producing setup once) / verified
successes. The whole-log ledger additionally includes failed setup attempts,
plus producing setups carried in once if cached in another log. Include all
related attempts in the experiment log, even failed standalone prepares.
Missing cost, historical setup provenance, or no verified successes means
no exact cost per success. This is reported usage, not a billing invoice.

**Isolation limit:** the grader and reference code are not copied into the
task worktree or prompt. A shared-host process is **not** a security sandbox:
the benchmark repo is public and the process may access host paths or home
configuration. For externally credible blinding, isolate/mount only the task
workspace, keep grader files outside that boundary, restrict network and
record ambient tool configuration separately. Do not expose secrets, use
untrusted adapters, or run candidate code on sensitive hosts.

For a decision, compare paired tasks/seeds with the same model and multiple
reps; examine verified rate and prior-feature regressions first, **then**
end-to-end cost per verified success and time. Declare what degradation and
cost difference matter before running. Too few reps or universal passes means
inconclusive; it does not justify adding workflow back by default.
