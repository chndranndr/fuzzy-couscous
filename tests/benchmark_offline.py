"""Offline protocol tests. The only executable named pi here is our local stub."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "scripts" / "bench"
sys.path.insert(0, str(BENCH))
import ab_bench as bench
import protocol as proto

FAKE = r'''
import json, os, sys, time
from pathlib import Path
count = Path(os.environ["COUNT"])
with count.open("a") as f: print("session", file=f)
def turn(cost, tokens, stop="stop"):
    print(json.dumps({"type":"message_end","message":{"role":"assistant","stopReason":stop,
          "usage":{"totalTokens":tokens,"cost":{"total":cost}},"content":[{"type":"text","text":"ok"}]}}), flush=True)
if "--skill" in sys.argv:
    Path("docs").mkdir()
    Path(".harness").mkdir()
    Path("AGENTS.md").write_text("[Map](docs/index.md)")
    Path("docs/index.md").write_text("Project map")
    Path(".harness/manifest.json").write_text(json.dumps({"commands":{"test":"python -m unittest"},
        "capabilities":{"agent_workflow":{"status":"implemented","artifacts":["AGENTS.md","docs/index.md"]}}}))
    if os.environ.get("BAD_CACHE"): Path("tests/leaked.py").write_text("contamination")
    turn(0.5, 100)
else:
    assert not list(Path(".").glob("tests/test_hidden_*.py"))
    if os.environ.get("TIMEOUT") and len(count.read_text().splitlines()) == 1:
        turn(0.02, 3, "error")
        time.sleep(10)
    if os.environ.get("SHADOW_RUNNER"):
        Path("unittest.py").write_text("# No tests executed here.\n")
        if os.environ["SHADOW_RUNNER"] == "broken":
            turn(0.05, 11)
            sys.exit(0)
    f = Path("pipeline/transform.py")
    f.write_text(f.read_text().replace("return 0.0", "return None"))
    turn(0.01, 2, "error")
    print(json.dumps({"type":"auto_retry_start"}))
    turn(0.04, 9)
'''


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)
        self.log, self.count, self.cache = [self.d / name for name in ("log","count","cache")]
        self.env = {"PATH":str(self.d), "BENCH_LOG":str(self.log), "COUNT":str(self.count),
                    "KUSKUS_BENCH_INIT_CACHE":str(self.cache), "PYTHONDONTWRITEBYTECODE":"1",
                    "SYSTEMROOT":os.environ.get("SYSTEMROOT","")}
        git = shutil.which("git")
        if git and os.name == "posix":
            (self.d / "git").symlink_to(git)

    def call(self, *args, script=BENCH / "ab_bench.py", rc=0, env=None):
        r = subprocess.run([sys.executable,str(script),*args], capture_output=True, text=True,
                           cwd=self.d, env={**self.env, **(env or {})})
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout

    def fake(self):
        if os.name != "posix":
            self.skipTest("POSIX fake executable")
        f = self.d / "pi"
        f.write_text(f"#!{sys.executable}\n{FAKE}")
        f.chmod(0o700)

    def live(self, *args, limit="3", **kw):
        return self.call("--live","--provider","local","--model","stub","--max-sessions",limit,*args,**kw)

    def rows(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_old_15_session_bug_and_bad_flags(self):
        plan = json.loads(self.call("--tasks","t1-blank-cells","--arms","control","--reps","1"))
        self.assertEqual(plan["schedule"], [["t1-blank-cells","bare",1]])
        for args in [("--arms","no"),("--tasks","t1-blank-cells,typo"),("--reps","0"),
                     ("--arm","bare"),("--arms","control,bare"),("--live","--dry-run")]:
            self.call(*args,rc=2)
        self.assertFalse(self.cache.exists() or self.log.exists() or self.count.exists())

    def test_reproducible_schedule_including_setup_and_both_gates(self):
        args = ["--tasks","t1-blank-cells,t4-weighted-mean","--arms","legacy","bare","lean","--reps","2"]
        a = json.loads(self.call(*args))
        self.assertEqual((a["task_sessions"],a["setup_sessions"],a["total_sessions"]), (12,2,14))
        self.assertEqual(a,json.loads(self.call(*args,"--dry-run")))
        self.assertNotEqual(a["schedule"],json.loads(self.call(*args,"--seed","7"))["schedule"])
        self.assertEqual(len({tuple(x) for x in a["schedule"]}),12)
        self.assertEqual(json.loads(self.call("--prepare"))["setup_sessions"],2)
        self.fake()
        self.live(*args,limit="13",rc=2)
        self.call("--prepare","--live",rc=2)
        self.assertFalse(self.count.exists() or self.cache.exists() or self.log.exists())
        self.assertIn("4 OMP session(s)",self.call(script=ROOT / "scripts/bench.py"))

    def test_offline_report_and_grader_need_no_pi(self):
        self.log.write_text(json.dumps({"phase":"task","arm":"treatment","model":"old","task_id":"t4",
                                       "pass":True,"seconds":2,"tokens":{"total":10}})+"\n")
        summary = self.call("--report",str(self.log))
        self.assertIn("pins_when_measured=n/a",summary)
        self.assertIn("cost_per_verified_success_usd=n/a",summary)
        self.assertIn("root-fix grader-check t5-grouped-weighted: visible=True hidden=True",
                      self.call("--graders-only","--tasks","t5-grouped-weighted"))
        self.assertFalse(self.count.exists())

    def test_candidate_cannot_shadow_grader_with_noop_module(self):
        self.fake()
        args = ("--tasks", "t1-blank-cells", "--arms", "bare")
        self.live(*args, limit="1", env={"SHADOW_RUNNER": "broken"}, rc=1)
        [broken] = self.rows()
        self.assertFalse(broken["pass_visible"])
        self.assertFalse(broken["pass_hidden"])
        self.assertFalse(broken["pass"])
        self.live(*args, limit="1", env={"SHADOW_RUNNER": "fixed"})
        self.assertTrue(self.rows()[-1]["pass"])

    def test_follow_on_catches_regression_in_previous_feature(self):
        t = next(t for t in bench.TASKS["tasks"] if t["id"] == "t5-grouped-weighted")
        target = bench.build_target(t,"bare",self.d)
        bench.apply_reference_fix(target,t["id"])
        f = target / "pipeline/aggregate.py"
        f.write_text(f.read_text().replace("sorted(values, reverse=True)", "sorted(set(values), reverse=True)"))
        self.assertTrue(bench.visible_suite(target)[0])
        self.assertFalse(bench.hidden_suite(target,t["id"])[0])

    def test_timeout_kept_next_cell_runs_retry_cost_included(self):
        self.fake()
        self.live("--tasks","t1-blank-cells","--arms","bare","--reps","2","--timeout","1",
                  limit="2",env={"TIMEOUT":"1"},rc=1)
        bad, good = self.rows()
        self.assertEqual([bad["pass"],good["pass"]],[False,True])
        self.assertTrue(bad["timeout"])
        self.assertEqual(bad["observed_cost_usd"],0.02)
        self.assertIsNone(bad["cost_usd"])
        self.assertEqual((good["cost_usd"],good["tokens"]["total"],good["retries"]),(0.05,11,1))
        self.assertIn("verified=1/2 timeouts=1",self.call("--report"))
        self.assertIn("cost_per_verified_success_usd=n/a",self.call("--report"))

    def test_setup_cost_cache_reuse_provenance_and_non_destructive_rejection(self):
        self.fake()
        args = ["--tasks","t1-blank-cells","--arms","lean","--reps","2"]
        self.live(*args)
        setup, a, b = self.rows()
        self.assertEqual(setup["cost_usd"],0.5)
        self.assertEqual(a["setup"]["setup_id"],setup["setup_id"])
        self.assertTrue(a["pass"] and b["pass"])
        self.assertEqual(a["context_hash"],setup["context_hash"])
        self.assertIn("cost_per_verified_success_usd=0.300000",self.call("--report"))
        self.assertEqual(json.loads(self.call(*args,"--provider","local","--model","stub"))["setup_sessions"],0)
        self.assertEqual(json.loads(self.call(*args,"--provider","local","--model","other"))["setup_sessions"],1)
        marker = next(self.cache.glob("lean-*/context")) / "extra.py"
        marker.write_text("unowned")
        self.live(*args,rc=2)
        self.assertEqual(marker.read_text(),"unowned")
        self.assertEqual(len(self.count.read_text().splitlines()),3)

    def test_contaminating_setup_charged_and_never_published(self):
        self.fake()
        self.live("--tasks","t1-blank-cells","--arms","legacy",limit="2",env={"BAD_CACHE":"1"},rc=2)
        [row] = self.rows()
        self.assertFalse(row["success"])
        self.assertEqual(row["cost_usd"],0.5)
        self.assertFalse(list(self.cache.glob("legacy-*")))
        self.assertEqual(self.count.read_text().splitlines(),["session"])

    def test_comment_on_shipped_repro_is_not_a_mutation_pin(self):
        task = bench.TASKS["tasks"][0]
        target = bench.build_target(task,"bare",self.d)
        before, source = bench.snapshot_tests(target), bench.snapshot_source(target)
        bench.apply_reference_fix(target,task["id"])
        f = target / "tests" / "test_blank_cells.py"
        f.write_text(f.read_text()+"\n# explanation of existing test\n")
        result = bench.mutation_grade(target,task,source,before)
        self.assertTrue(result["authored_tests"])
        self.assertIsNone(result["pins_mutant"])

    def test_absence_is_not_zero(self):
        self.assertIsNone(proto.telemetry("")["cost_usd"])
        msg = {"type":"message_end","message":{"role":"assistant","usage":{"totalTokens":0,"cost":{"total":0}}}}
        zero = proto.telemetry(json.dumps(msg))
        self.assertEqual((zero["cost_usd"],zero["tokens"]["total"]),(0,0))
        self.assertIsNone(zero["tokens"]["output"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
