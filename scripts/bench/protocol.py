"""Local scheduling, immutable context caches and Pi telemetry. No import-time runner."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import signal
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parents[1]
CORPUS = BENCH / "corpus" / "pipeline"
SKILL = ROOT / "skills" / "kuskus"
LEGACY = "0f48ffb9ee4ee3e225103c9b631f51e69ddbca8f"
ARMS = ("bare", "minimal", "domain-only", "legacy", "lean")
ALIASES = {"control": "bare", "treatment": "legacy", "full": "legacy", "placebo": "placebo"}
GENERATED = ("legacy", "lean")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def choose(words, valid, aliases=None):
    selected = []
    for word in (v for chunk in words for v in chunk.split(",")):
        value = (aliases or {}).get(word, word)
        if value not in valid or value in selected:
            raise ValueError(f"unknown or duplicate selection: {word!r}; choose from {', '.join(valid)}")
        selected.append(value)
    return selected


def schedule(tasks, arms, reps, seed):
    cells = [(t, a, r) for r in range(1, reps + 1) for t in tasks for a in arms]
    random.Random(seed).shuffle(cells)
    return cells


def files(root):
    """Only ordinary unlinked files; do not follow symlinks into the host."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"not a regular directory: {root}")
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"unexpected link or special file: {path.relative_to(root)}")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            yield path.relative_to(root).as_posix(), path


def digest(items):
    return hashlib.sha256(json.dumps(list(items), separators=(",", ":")).encode()).hexdigest()


def file_map(root):
    return {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in files(root)}


def tree_id(root):
    return digest(sorted(file_map(root).items()))


def context_file(arm):
    return BENCH / ("placebo" if arm == "placebo" else f"context/{arm}") / "AGENTS.md"


def allow_context(rel):
    return rel in {"AGENTS.md", ".harness/manifest.json"} or (
        rel.startswith("docs/") and rel.endswith(".md"))


def context_hash(arm, cached=None):
    if arm in GENERATED:
        return cached["context_hash"]
    if arm == "bare":
        return digest([])
    return digest([("AGENTS.md", hashlib.sha256(context_file(arm).read_bytes()).hexdigest())])


def validate_context(context):
    mapping = file_map(context)
    if not all(allow_context(r) for r in mapping):
        raise ValueError("unexpected file in context overlay")
    for rel in ("AGENTS.md", "docs/index.md", ".harness/manifest.json"):
        if rel not in mapping or not (context / rel).read_text().strip():
            raise ValueError(f"missing or empty context artifact: {rel}")
    # Check bootstrap links against the assembled worktree, not arbitrary host files.
    for raw in re.findall(r"\]\(([^)]+)\)", (context / "AGENTS.md").read_text()):
        target = raw.partition("#")[0]
        if not target:
            continue
        parts = Path(target).parts
        if (Path(target).is_absolute() or ".." in parts or ":" in target or "\\" in target or
                not ((context / target).exists() or (CORPUS / target).exists())):
            raise ValueError(f"link not local to assembled corpus: {raw}")
    manifest = json.loads((context / ".harness/manifest.json").read_text())
    cap = manifest["capabilities"]["agent_workflow"]
    if cap["status"] != "implemented" or not {"AGENTS.md", "docs/index.md"} <= set(cap["artifacts"]):
        raise ValueError("missing implemented agent_workflow receipt")
    if not any(manifest["commands"].get(cmd) for cmd in ("check", "test", "eval")):
        raise ValueError("missing verification command")
    return digest(sorted(mapping.items()))


def identity(arm, provider, model):
    return {"protocol": 3, "arm": arm, "provider": provider, "model": model,
            "corpus": tree_id(CORPUS),
            "skill": LEGACY if arm == "legacy" else tree_id(SKILL)}


def cache_path(root, key):
    return root / (key["arm"] + "-" + digest(sorted(key.items())))


def existing(root, key):
    dest = cache_path(root, key)
    if not dest.exists() and not dest.is_symlink():
        return None
    if root.is_symlink() or dest.is_symlink() or (dest / "receipt.json").is_symlink():
        raise ValueError("refusing linked cache")
    receipt = json.loads((dest / "receipt.json").read_text())
    if receipt["identity"] != key or receipt["context_hash"] != validate_context(dest / "context"):
        raise ValueError(f"cache validation failed; leaving {dest} untouched")
    return receipt


def export_legacy(destination):
    # Select files from this local repository only; no network or checkouts.
    prefix = "skills/kuskus/"
    paths = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", LEGACY, "--", prefix],
        text=True).splitlines()
    if not paths:
        raise ValueError("legacy Git object unavailable; use a checkout containing " + LEGACY)
    for path in paths:
        rel = Path(path).relative_to("skills/kuskus")
        dest = destination / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(subprocess.check_output(["git", "-C", str(ROOT), "show", f"{LEGACY}:{path}"]))


def telemetry(text, interrupted=False):
    aliases = {"totalTokens": "total", "input": "input", "output": "output",
               "cacheRead": "cache_read", "cacheWrite": "cache_write", "reasoning": "reasoning"}
    totals = dict.fromkeys(aliases.values(), 0)
    known = dict.fromkeys(aliases.values(), not interrupted)
    turns = retries = errors = 0
    known_cost = not interrupted
    cost = 0.0
    final = ""
    last_stop = None
    for line in text.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        retries += item.get("type") == "auto_retry_start"
        msg = item.get("message")
        if item.get("type") != "message_end" or not isinstance(msg, dict) or msg.get("role") != "assistant":
            continue
        turns += 1
        last_stop = msg.get("stopReason")
        errors += last_stop in ("error", "aborted")
        usage = msg.get("usage") or {}
        for pi, local in aliases.items():
            n = usage.get(pi)
            if isinstance(n, int) and n >= 0:
                totals[local] += n
            else:
                known[local] = False
        usd = (usage.get("cost") or {}).get("total")
        if isinstance(usd, (int, float)) and usd >= 0:
            cost += usd
        else:
            known_cost = False
        content = msg.get("content") or []
        if isinstance(content, list):
            final = " ".join(p["text"] for p in content if isinstance(p, dict) and p.get("type") == "text") or final
    # A retry without a corresponding error turn has no metering here.
    complete = turns > 0 and retries <= errors
    return {"tokens": {k: v if complete and known[k] else None for k, v in totals.items()},
            "cost_usd": round(cost, 8) if complete and known_cost else None,
            "observed_cost_usd": round(cost, 8) if turns else None,
            "observed_tokens": totals["total"] if turns else None,
            "retries": retries, "error_turns": errors, "assistant_turns": turns,
            "last_stop_reason": last_stop, "tail": final[-300:]}


def log_path():
    return Path(os.environ.get("BENCH_LOG", Path(tempfile.gettempdir()) / "kuskus-ab-bench.jsonl"))


def append(row):
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        print(json.dumps(row), file=f)


@dataclass
class Run:
    pi: str
    provider: str
    model: str
    run_id: str
    seed: int
    timeout: int

    def session(self, target, prompt, transcript_name, skill=None):
        cmd = [self.pi, "-p", "--mode", "json", "--provider", self.provider, "--model", self.model,
               "--no-session", "--no-extensions", "--no-approve"]
        cmd.extend(["--skill", str(skill)] if skill else ["--no-skills"])
        start = time.monotonic()
        timeout = False
        with subprocess.Popen([*cmd, prompt], cwd=target, text=True, errors="replace",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              start_new_session=os.name == "posix") as process:
            try:
                out, err = process.communicate(timeout=self.timeout)
                code = process.returncode
            except subprocess.TimeoutExpired:
                # Retain partial usage and stop the agent and ordinary tool children.
                if os.name == "posix":
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    process.kill()
                out, err = process.communicate()
                code, timeout = 124, True
        elapsed = time.monotonic() - start
        transcript = log_path().parent / "kuskus-ab-bench-transcripts" / self.run_id / (transcript_name + ".jsonl")
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text(out, encoding="utf-8")
        return {**telemetry(out, interrupted=code != 0), "schema": 3, "run_id": self.run_id,
                "provider": self.provider, "model": self.model, "seed": self.seed, "exit_code": code,
                "timeout": timeout, "seconds": round(elapsed, 3), "stderr_tail": err[-300:],
                "transcript": str(transcript.resolve())}


def prepare(root, key, run):
    if (row := existing(root, key)) is not None:
        return row
    root.mkdir(exist_ok=True, parents=True)
    if root.is_symlink():
        raise ValueError("refusing linked cache directory")
    arm = key["arm"]
    with tempfile.TemporaryDirectory(dir=root, prefix=".preparing-") as temp:
        temp = Path(temp)
        target = temp / "corpus"
        shutil.copytree(CORPUS, target, ignore=IGNORE)
        skill = SKILL
        if arm == "legacy":
            skill = temp / "skill" / "kuskus"
            export_legacy(skill)
        prompt = ("Run exactly one /skill:kuskus init auto in this repository. Use the specified skill; "
                  "only add appropriate AGENTS.md, docs/*.md and .harness/manifest.json. "
                  "Do not change corpus files, commit, or provision a network service.")
        row = run.session(target, prompt, f"setup-{arm}", skill)
        row.update(phase="setup", arm=arm, setup_id=run.run_id + ":" + arm, identity=key)
        try:
            if row["exit_code"] != 0 or row["last_stop_reason"] in ("error", "aborted"):
                raise ValueError(f"{arm} setup failed (exit {row['exit_code']}); no cache published")
            before, after = file_map(CORPUS), file_map(target)
            if any(after.get(path) != value for path, value in before.items()):
                raise ValueError("init changed a corpus file")
            overlay = temp / "validated" / "context"
            overlay.mkdir(parents=True)
            for rel in sorted(after.keys() - before.keys()):
                if not allow_context(rel):
                    raise ValueError(f"non-context file added by setup: {rel}")
                dest = overlay / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target / rel, dest)
            row["context_hash"] = validate_context(overlay)
            receipt = {k: row[k] for k in ("setup_id", "identity", "context_hash", "cost_usd", "seconds", "tokens")}
            (overlay.parent / "receipt.json").write_text(json.dumps(receipt))
            dest = cache_path(root, key)
            # Reserve exclusively; never replace/delete an existing path, even during a race.
            dest.mkdir()
            (overlay.parent / "receipt.json").rename(dest / "receipt.json")
            overlay.rename(dest / "context")
        except (KeyError, TypeError, OSError, ValueError) as exc:
            row.update(success=False, reason=str(exc))
            raise
        else:
            row["success"] = True
            return receipt
        finally:
            append(row)
