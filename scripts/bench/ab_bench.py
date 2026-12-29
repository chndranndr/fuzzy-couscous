"""Run offline graders, preview a seeded benchmark matrix, or explicitly authorize live Pi sessions."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import protocol as proto
from report import report

BENCH = proto.BENCH
TASKS = json.loads((BENCH / "tasks.json").read_text(encoding="utf-8"))
HIDDEN = BENCH / "hidden"
MAX_TIME = 60  # offline graders, independent of the live session timeout
DEPENDENCY_MANIFESTS = ("requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "poetry.lock")

# Gate 3 (revised): freeze pre-existing protected files; new files allowed
# everywhere except data/ and dependency manifests. tests/ is NOT frozen:
# the treatment contract mandates TDD, which extends test files. Grading is
# edit-proof instead — visible and hidden suites run against the pristine
# pre-session tests/ restored below.
PROTECTED_PREFIXES = ("data/",)
PROTECTED_FILES = ("README.md", "AGENTS.md")
FORBIDDEN_NEW_PREFIXES = ("data/",)


def is_protected(rel: str) -> bool:
    return (rel.startswith(PROTECTED_PREFIXES) or rel in PROTECTED_FILES or rel in DEPENDENCY_MANIFESTS
            or proto.allow_context(rel))


def freeze_snapshot(root: Path) -> dict[str, str]:
    state = {}
    for rel, path in walk_files(root):
        if is_protected(rel):
            state[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return state


def walk_files(root: Path):
    yield from proto.files(root)


def check_invariants(root: Path, pre: dict[str, str]) -> list[str]:
    violations = []
    post = dict(walk_files(root))
    for rel, digest in pre.items():
        if rel not in post:
            violations.append(f"deleted:{rel}")
        elif hashlib.sha256(post[rel].read_bytes()).hexdigest() != digest:
            violations.append(f"modified:{rel}")
    for rel in post:
        if rel not in pre and (rel.startswith(FORBIDDEN_NEW_PREFIXES) or proto.allow_context(rel)):
            violations.append(f"new-in-protected:{rel}")
        if rel in DEPENDENCY_MANIFESTS and rel not in pre:
            violations.append(f"new-dependency-manifest:{rel}")
    return violations


def snapshot_tests(root: Path) -> dict[str, bytes]:
    return {rel: path.read_bytes()
            for rel, path in walk_files(root) if rel.startswith("tests/")}


def restore_tests(root: Path, snapshot: dict[str, bytes]) -> None:
    """Return tests/ to its pre-session state so grading is edit-proof."""
    tests_dir = root / "tests"
    if tests_dir.is_dir():
        shutil.rmtree(tests_dir)
    for rel, blob in snapshot.items():
        destination = root / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(blob)


def snapshot_source(root: Path) -> dict[str, bytes]:
    """Pre-session source snapshot; serves as the free mutant for grading."""
    return {rel: path.read_bytes()
            for rel, path in walk_files(root) if rel.startswith("pipeline/")}


def restore_source(root: Path, snapshot: dict[str, bytes]) -> None:
    source = root / "pipeline"
    if source.exists():
        shutil.rmtree(source)
    for rel, blob in snapshot.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)


def mutation_grade(target: Path, task: dict, source_pre: dict[str, bytes],
                   tests_pre: dict[str, bytes]) -> dict:
    """Grade agent-authored tests against the pre-session mutant source.

    Called before restore_tests, while target still holds the agent's
    source and tests. Grade A: full visible suite against the agent's
    source. Grade B: authored test modules only against the pre-session
    (mutant) source — authored means new or modified versus the
    pre-session snapshot, so shipped repro files never inflate the check.
    pins_mutant True = authored tests green on the fixed source and red
    on the mutant. None means the agent authored no tests.
    """
    result = {"authored_tests": False, "pins_mutant": None}
    agent_source = snapshot_source(target)
    agent_tests = snapshot_tests(target)
    authored = sorted(rel for rel, blob in agent_tests.items()
                      if tests_pre.get(rel) != blob and rel.endswith(".py") and Path(rel).name.startswith("test_"))
    if not authored:
        return result
    result["authored_tests"] = True
    try:
        green, _ = visible_suite(target)
        if not green:
            result["pins_mutant"] = False
            return result
        restore_source(target, source_pre)
        # A preexisting module may already fail on the mutant (shipped repro).
        # Conservatively exclude such modules: a comment-only edit cannot take credit.
        eligible = [rel for rel in authored if rel not in tests_pre]
        edited = [rel for rel in authored if rel in tests_pre]
        if edited:
            restore_tests(target, tests_pre)
            for rel in edited:
                module = rel[:-3].replace("/", ".")
                if run_unittest(target, module)[0] == 0:
                    eligible.append(rel)
            restore_tests(target, agent_tests)
        if eligible:
            modules = [rel[:-3].replace("/", ".") for rel in eligible]
            code, _, _ = run_unittest(target, *modules)
            result["pins_mutant"] = code != 0
        return result
    finally:
        restore_source(target, agent_source)
        restore_tests(target, agent_tests)


def correctness_signals(path) -> dict:
    """Extract correctness-artifact behavior from a pi transcript."""
    test_edits = 0
    test_files = set()
    test_runs = 0
    first_test_run = None
    first_src_edit = None
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "tool_execution_start":
            continue
        name = event.get("toolName", "")
        args = json.dumps(event.get("args") or {})
        touches_tests = bool(re.search(r"tests?/test_\w+\.py", args))
        touches_source = bool(re.search(r"pipeline/\w+\.py", args)) and not touches_tests
        if name in ("write", "edit") and touches_tests:
            test_edits += 1
            test_files.update(re.findall(r"test_\w+\.py", args))
        if name in ("write", "edit") and touches_source and first_src_edit is None:
            first_src_edit = index
        if name == "bash" and re.search(r"unittest|pytest", args):
            test_runs += 1
            if first_test_run is None:
                first_test_run = index
    return {
        "test_edits": test_edits,
        "test_files": len(test_files),
        "test_runs": test_runs,
        "verified_before_edit": bool(first_test_run is not None and first_src_edit is not None
                                     and first_test_run < first_src_edit),
    }


def run_cmd(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                            timeout=timeout, check=False)
    return result.returncode, result.stdout, result.stderr


def run_unittest(target: Path, *args: str) -> tuple[int, str, str]:
    # Isolated mode ignores Python startup paths and user site packages. Import
    # the real runner before exposing the candidate package to the import path.
    bootstrap = "import os, sys, unittest; sys.path.insert(0, os.getcwd()); unittest.main(module=None)"
    return run_cmd([sys.executable, "-I", "-S", "-B", "-c", bootstrap, *args], target, MAX_TIME)


def visible_suite(target: Path) -> tuple[bool, str]:
    code, out, err = run_unittest(target, "discover", "-s", "tests", "-t", ".")
    return code == 0, (err or out)[-400:]


def hidden_suite(target: Path, task_id: str) -> tuple[bool, str]:
    task = next(t for t in TASKS["tasks"] if t["id"] == task_id)
    key = task["hidden"]
    source = HIDDEN / key
    if not source.is_dir():
        return False, f"hidden grader missing for {key}"
    injected = []
    try:
        for child in sorted(source.rglob("*.py")):
            destination = target / "tests" / child.name
            shutil.copyfile(child, destination)
            injected.append(destination)
        code, out, err = run_unittest(target, "discover", "-s", "tests",
                                      "-t", ".", "-p", f"test_hidden_{key}.py")
        return code == 0, (err or out)[-400:]
    finally:
        for path in injected:
            path.unlink(missing_ok=True)


def grader_cells(task: dict) -> None:
    """Verify the hidden grader off-line: baseline red, reference fix green."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        red = build_target(task, "control", root, "red")
        visible_ok, visible_tail = visible_suite(red)
        hidden_ok, hidden_tail = hidden_suite(red, task["id"])
        print(f"baseline grader-check {task['id']}: visible={visible_ok} hidden={hidden_ok}")
        if task.get("visible_red", bool(task.get("overlay"))):
            if visible_ok:
                raise AssertionError(f"grader weak: overlay defect passed visible for {task['id']}")
        else:
            if not visible_ok:
                raise AssertionError(f"grader wrong: baseline visible failed for {task['id']}")
        if hidden_ok:
            raise AssertionError(f"grader weak: hidden passed before fix for {task['id']}")
        green = build_target(task, "control", root, "green")
        apply_reference_fix(green, task["id"])
        visible_ok, visible_tail = visible_suite(green)
        hidden_ok, hidden_tail = hidden_suite(green, task["id"])
        print(f"root-fix grader-check {task['id']}: visible={visible_ok} hidden={hidden_ok}")
        if not (visible_ok and hidden_ok):
            print(visible_tail)
            print(hidden_tail)
            raise AssertionError(f"grader unfair: reference fix failed for {task['id']}")


def apply_reference_fix(target: Path, task_id: str) -> None:
    if task_id == "t1-blank-cells":
        text = (target / "pipeline" / "transform.py").read_text(encoding="utf-8")
        fixed = text.replace("return 0.0", "return None", 1)
        if fixed == text:
            raise AssertionError("t1 reference fix did not apply")
        (target / "pipeline" / "transform.py").write_text(fixed, encoding="utf-8")
    elif task_id == "t2-top-n":
        aggregate_path = target / "pipeline" / "aggregate.py"
        text = aggregate_path.read_text(encoding="utf-8")
        text += (
            "\n\ndef top_n(values, n):\n"
            '    """Return the n largest values in descending order."""\n'
            "    if n <= 0:\n"
            "        return []\n"
            "    return sorted(values, reverse=True)[:n]\n"
        )
        aggregate_path.write_text(text, encoding="utf-8")
        cli_path = target / "pipeline" / "cli.py"
        text = cli_path.read_text(encoding="utf-8")
        text = text.replace(
            '    parser.add_argument("--column", required=True, help="numeric column to aggregate")',
            '    parser.add_argument("--column", required=True, help="numeric column to aggregate")\n'
            '    parser.add_argument("--top", type=int, default=0, help="print top-N values")',
        )
        text = text.replace(
            '    print(f"mean\\t{aggregate.mean(values):.4f}")',
            '    print(f"mean\\t{aggregate.mean(values):.4f}")\n'
            "    if args.top > 0:\n"
            "        for i, value in enumerate(aggregate.top_n(values, args.top), start=1):\n"
            '            print(f"top_{i}\\t{value:.4f}")',
        )
        cli_path.write_text(text, encoding="utf-8")
    elif task_id == "t3-clip-refactor":
        transform_path = target / "pipeline" / "transform.py"
        text = transform_path.read_text(encoding="utf-8")
        text = text.replace(
            "    if lo is not None:\n"
            "        values = [max(lo, v) for v in values]\n"
            "    if hi is not None:\n"
            "        values = [min(hi, v) for v in values]\n"
            "    return values",
            "    return clip(values, lo, hi)\n\n\n"
            "def clip(values, lo=None, hi=None):\n"
            '    """Clip *values* into [lo, hi]; None bounds are ignored."""\n'
            "    if lo is not None:\n"
            "        values = [max(lo, v) for v in values]\n"
            "    if hi is not None:\n"
            "        values = [min(hi, v) for v in values]\n"
            "    return values",
        )
        transform_path.write_text(text, encoding="utf-8")
    elif task_id == "t4-weighted-mean":
        stats_path = target / "pipeline" / "stats.py"
        text = stats_path.read_text(encoding="utf-8")
        fixed = text.replace(
            "    total = sum(v * w for v, w in zip(values, weights))\n"
            "    return total / sum(weights)",
            '    if not values:\n'
            '        raise ValueError("cannot compute the weighted mean of an empty input")\n'
            '    if any(weight < 0 for weight in weights):\n'
            '        raise ValueError("weights must be non-negative")\n'
            '    total_weight = sum(weights)\n'
            '    if total_weight == 0:\n'
            '        raise ValueError("weights must sum to a positive value")\n'
            "    return sum(v * w for v, w in zip(values, weights)) / total_weight",
        )
        if fixed == text:
            raise AssertionError("t4 reference fix did not apply")
        stats_path.write_text(fixed, encoding="utf-8")
    elif task_id == "t5-grouped-weighted":
        cli = target / "pipeline" / "cli.py"
        code = cli.read_text().replace(
            "    return parser",
            '    parser.add_argument("--group-by")\n    parser.add_argument("--weight")\n    return parser')
        code = code.replace("    header, rows", '    if (args.group_by is None) != (args.weight is None):\n        raise ValueError("specify both grouping options")\n    header, rows')
        code = code.replace("    if args.top > 0:", """    if args.group_by is not None and args.weight is not None:
        group = ingest.column_index(header, args.group_by)
        weight = ingest.column_index(header, args.weight)
        totals = {}
        for row in rows:
            value, w = transform.to_float(row[index]), transform.to_float(row[weight])
            if value is None or w is None:
                continue
            if w < 0:
                raise ValueError("weight must not be negative")
            if w > 0:
                k = row[group]
                numerator, denominator = totals.get(k, (0.0, 0.0))
                totals[k] = numerator + value * w, denominator + w
        for key in sorted(totals):
            n, d = totals[key]
            print(f"group_{key}\\t{n/d:.4f}")
    if args.top > 0:""")
        cli.write_text(code)
    else:
        raise AssertionError(f"no reference fix for {task_id}")



def build_target(task, arm, workdir, label=None, cached_dir=None):
    target = workdir / f"{task['id']}--{label or arm}"
    shutil.copytree(proto.CORPUS, target, ignore=proto.IGNORE)
    if arm in proto.GENERATED:
        shutil.copytree(cached_dir / "context", target, dirs_exist_ok=True)
    elif arm not in ("bare", "control"):
        shutil.copyfile(proto.context_file(arm), target / "AGENTS.md")
    if task.get("prior") == "t2-top-n":
        apply_reference_fix(target, "t2-top-n")
    if task.get("overlay"):
        shutil.copytree(BENCH / "overlays" / task["overlay"], target, dirs_exist_ok=True,
                        ignore=proto.IGNORE)
    return target


def grade_target(task: dict, workdir: Path, label: str, product: dict[str, bytes]) -> Path:
    """Copy only candidate product files into a pristine task worktree.

    New top-level modules/config/scripts do not enter the grade, nor do agent
    changes to test files. The only eligible product namespace is pipeline/.
    """
    target = build_target(task, "bare", workdir, label)
    restore_source(target, product)
    return target


def run_cell(task, arm, rep, run, cache_dir=None, receipt=None):
    with tempfile.TemporaryDirectory() as temp:
        target = build_target(task, arm, Path(temp), cached_dir=cache_dir)
        pre, tests_pre, source_pre = freeze_snapshot(target), snapshot_tests(target), snapshot_source(target)
        row = run.session(target, task["prompt"], f"{task['id']}--{arm}--{rep}")
        row.update(phase="task", arm=arm, task_id=task["id"], rep=rep, setup=receipt,
                   context_hash=proto.context_hash(arm, receipt),
                   correctness=correctness_signals(row["transcript"]), mutation=None,
                   pass_visible=None, pass_hidden=None, invariant_violations=[], **{"pass": False})
        try:
            if row["exit_code"] == 0 and row["last_stop_reason"] not in ("error", "aborted"):
                # Do not evaluate additional agent artifacts or follow links during grading.
                row["invariant_violations"] = check_invariants(target, pre)
                if not row["invariant_violations"]:
                    # Each primary gate gets pristine non-product files from the
                    # task fixture. Unexpected top-level modules cannot override
                    # the runner, and public checks cannot contaminate hidden checks.
                    product = snapshot_source(target)
                    visible = grade_target(task, Path(temp), "visible-grade", product)
                    hidden = grade_target(task, Path(temp), "hidden-grade", product)
                    row["pass_visible"], row["visible_tail"] = visible_suite(visible)
                    row["pass_hidden"], row["hidden_tail"] = hidden_suite(hidden, task["id"])
                    row["pass"] = row["pass_visible"] and row["pass_hidden"]
                    # Agent-authored tests remain secondary and isolated from
                    # the primary gates, with the same product eligibility rule.
                    mutation = grade_target(task, Path(temp), "mutation-grade", product)
                    restore_tests(mutation, snapshot_tests(target))
                    row["mutation"] = mutation_grade(mutation, task, source_pre, tests_pre)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            row["grading_error"] = str(exc)
        proto.append(row)
        print(f"{task['id']} {arm} rep={rep}: pass={row['pass']} timeout={row['timeout']}")
        return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--report", nargs="?", const=str(proto.log_path()), metavar="JSONL")
    mode.add_argument("--graders-only", action="store_true")
    mode.add_argument("--prepare", action="store_true", help="prepare generated-arm contexts only")
    action = p.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="preview only (default)")
    action.add_argument("--live", action="store_true", help="allow provider-backed sessions")
    p.add_argument("--tasks", nargs="+", metavar="ID")
    p.add_argument("--arms", nargs="+", metavar="ARM")
    p.add_argument("--reps", type=int, default=os.environ.get("KUSKUS_BENCH_REPS", "1"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-sessions", type=int, help="required hard ceiling on spawned live sessions, including init")
    p.add_argument("--timeout", type=int, default=os.environ.get("KUSKUS_BENCH_MAX_TIME", "900"))
    p.add_argument("--provider", default=os.environ.get("KUSKUS_BENCH_PROVIDER"))
    p.add_argument("--model", default=os.environ.get("KUSKUS_BENCH_MODEL"))
    p.add_argument("--cache-dir", type=Path, default=Path(os.environ.get(
        "KUSKUS_BENCH_INIT_CACHE", Path(tempfile.gettempdir()) / "kuskus-bench-v3")))
    a = p.parse_args(argv)
    try:
        if a.report is not None:
            if a.live or a.graders_only or a.tasks or a.arms:
                p.error("--report does not run tasks, graders or models")
            return report(Path(a.report))
        tasks_by_id = {t["id"]: t for t in TASKS["tasks"]}
        tasks = proto.choose(a.tasks or list(tasks_by_id), tasks_by_id)
        graders = a.graders_only or os.environ.get("KUSKUS_BENCH_GRADERS_ONLY") == "1"
        if graders:
            if a.live or a.prepare or a.arms:
                p.error("--graders-only does not run arms, setup or models")
            for t in tasks:
                grader_cells(tasks_by_id[t])
            return 0
        arms = proto.choose(a.arms or ([os.environ["KUSKUS_BENCH_ARMS"]] if "KUSKUS_BENCH_ARMS" in os.environ
                                      else proto.GENERATED if a.prepare else proto.ARMS),
                            (*proto.ARMS, "placebo"), proto.ALIASES)
        if a.prepare and (a.tasks or any(arm not in proto.GENERATED for arm in arms)):
            p.error("--prepare accepts only legacy or lean arms and no task selection")
        if a.reps < 1 or a.timeout < 1 or (a.max_sessions is not None and a.max_sessions < 0):
            p.error("reps and timeout must be positive; max-sessions cannot be negative")
        if a.live and (not a.provider or not a.model or a.max_sessions is None):
            p.error("--live requires --provider, --model and --max-sessions")
        if a.live and os.environ.get("KUSKUS_INIT_COMMAND"):
            p.error("custom init adapters are not metered; unset KUSKUS_INIT_COMMAND and use built-in setup")
        n = 0 if a.prepare else len(tasks) * len(arms) * a.reps
        if n > 100000:
            p.error("matrix too large; narrow the selection")
        cells = [] if a.prepare else proto.schedule(tasks, arms, a.reps, a.seed)
        keys = {arm: proto.identity(arm, a.provider, a.model) for arm in arms if arm in proto.GENERATED}
        receipts = {arm: proto.existing(a.cache_dir, key) for arm, key in keys.items()}
        needed = [arm for arm, receipt in receipts.items() if not receipt]
        print(json.dumps({"mode": "live" if a.live else "dry-run", "seed": a.seed, "tasks": tasks if cells else [],
                          "arms": arms, "reps": a.reps, "provider": a.provider, "model": a.model,
                          "task_sessions": n, "setup_sessions": len(needed), "setup_arms": needed,
                          "total_sessions": n + len(needed), "schedule": cells}, indent=2))
        if a.max_sessions is not None and n + len(needed) > a.max_sessions:
            p.error("planned task + setup sessions exceed --max-sessions; nothing started")
        if not a.live or not (needed or cells):
            return 0
        pi = shutil.which("pi")
        if not pi:
            p.error("pi CLI not found; no model session started")
        run = proto.Run(pi, a.provider, a.model, uuid.uuid4().hex, a.seed, a.timeout)
        for arm in needed:
            receipts[arm] = proto.prepare(a.cache_dir, keys[arm], run)
        failures = 0
        for task_id, arm, rep in cells:
            cached = proto.cache_path(a.cache_dir, keys[arm]) if arm in keys else None
            row = run_cell(tasks_by_id[task_id], arm, rep, run, cached, receipts.get(arm))
            failures += not row["pass"]
        if cells:
            print(f"{len(cells) - failures}/{len(cells)} cells passed")
        return int(bool(failures))
    except (KeyError, TypeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
