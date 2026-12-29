"""Offline JSONL report. Historical logs remain readable and clearly labelled."""
import json
import statistics
from collections import defaultdict
from pathlib import Path


def fmt(n, digits=4):
    return "n/a" if n is None else f"{n:.{digits}f}"


def total(values):
    return sum(values) if all(v is not None for v in values) else None


def measured(rows, field):
    observed = [r[field] for r in rows if isinstance(r, dict) and isinstance(r.get(field), bool)]
    return f"{sum(observed)}/{len(observed)}" if observed else "n/a"


def report(path):
    if not path.is_file():
        print(f"no log at {path}")
        return 1
    rows = []
    for i, text in enumerate(path.read_text().splitlines(), start=1):
        if text.strip():
            try:
                rows.append(json.loads(text))
            except ValueError:
                raise ValueError(f"invalid JSONL at line {i} in {path}")
    groups = defaultdict(list)
    for row in rows:
        if row.get("phase") == "setup":
            print(f"setup {row.get('arm', 'historical')} {row.get('setup_id', '(unlinked)')}: "
                  f"seconds={fmt(row.get('seconds'), 2)} tokens={fmt((row.get('tokens') or {}).get('total'), 0)} "
                  f"cost_usd={fmt(row.get('cost_usd'), 6)} success={row.get('success', 'n/a')}")
        if row.get("phase") == "task":
            key = (row.get("run_id", "historical"), row.get("provider", "unspecified"),
                   row.get("model", "unknown"), row["arm"], row.get("context_hash", "unversioned"))
            groups[key].append(row)
    # Ledger over the supplied file: actual setup attempts (including failed
    # attempts), all task attempts, plus any linked cached setup not in the log.
    # The per-run comparison below instead charges one successful setup per arm.
    tasks = [r for r in rows if r.get("phase") == "task"]
    setups = [r for r in rows if r.get("phase") == "setup"]
    linked = {r["setup_id"] for r in setups if r.get("setup_id")}
    imported = {}
    for task in tasks:
        setup = task.get("setup") or {}
        if setup.get("setup_id") and setup["setup_id"] not in linked:
            imported[setup["setup_id"]] = setup
    missing_history = any(r.get("arm") in ("treatment", "lean", "legacy") and not r.get("setup") for r in tasks)
    billed = [*tasks, *setups, *imported.values()]
    money = total([r.get("cost_usd") for r in billed]) if not missing_history else None
    wins = sum(bool(r.get("pass")) for r in tasks)
    if billed:
        print(f"ledger: attempts={len(tasks)} setup_attempts_in_log={len(setups)} "
              f"carry_in_setups={len(imported)} total_usd={fmt(money, 6)} "
              f"cost_per_verified_success_usd={fmt(money / wins if wins and money is not None else None, 6)}")
    if not groups:
        print("no task rows")
    for (run, provider, model, arm, context), cells in sorted(groups.items()):
        print(f"\nrun={run} provider={provider} model={model} arm={arm} context={context}")
        successful = sum(bool(c.get("pass")) for c in cells)
        prices = [c.get("cost_usd") for c in cells]  # include failures/timeouts
        spend = total(prices)
        # One-time cost for the exact setup producing this context, even when
        # reused from another log. Don't silently equate missing history to zero.
        setup = cells[0].get("setup")
        one_off = setup.get("cost_usd") if setup else (None if arm in ("treatment", "legacy", "lean") else 0)
        per_success = None if (not successful or one_off is None or spend is None) else (spend + one_off) / successful
        print(f"verified={successful}/{len(cells)} timeouts={sum(bool(c.get('timeout')) for c in cells)} "
              f"retries={sum(c.get('retries', 0) for c in cells)} task_usd={fmt(spend, 6)} "
              f"setup_once_usd={fmt(one_off, 6)} cost_per_verified_success_usd={fmt(per_success, 6)}")
        for task in sorted({c["task_id"] for c in cells}):
            t = [c for c in cells if c["task_id"] == task]
            tokens = [(c.get("tokens") or {}).get("total") for c in t]
            seconds = [c.get("seconds") for c in t]
            median = lambda vs: statistics.median(vs) if None not in vs else None
            print(f"  {task}: pass={sum(bool(c.get('pass')) for c in t)}/{len(t)} "
                  f"median_seconds={fmt(median(seconds), 2)} median_tokens={fmt(median(tokens), 0)} "
                  f"authored={measured([c.get('mutation') for c in t], 'authored_tests')} "
                  f"pins_when_measured={measured([c.get('mutation') for c in t], 'pins_mutant')} "
                  f"verify_first_when_observed={measured([c.get('correctness') for c in t], 'verified_before_edit')}")
    return 0
