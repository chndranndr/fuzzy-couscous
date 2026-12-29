"""Held out of the worktree until the task session ends. Expected outputs by hand."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from pipeline import aggregate, cli


class GroupedReport(unittest.TestCase):
    def call_cli(self, csv, *flags):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "measurements.csv"
            p.write_text(csv)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main([str(p), "--column", "x", *flags])
            return out.getvalue().splitlines()

    def test_groups_missing_weights_quotes_sort_order_and_legacy_top(self):
        csv = ('w,zone,x\n2,z,0\n3,"a,q",6\n1,"a,q",2\n1,z,9\n0,skip,9\n'
               ',other,2\n4,z,\n1,z,\n')
        self.assertEqual(self.call_cli(csv, "--weight", "w", "--group-by", "zone", "--top", "3"),
                         ["mean\t4.6667", "group_a,q\t5.0000", "group_z\t3.0000",
                          "top_1\t9.0000", "top_2\t9.0000", "top_3\t6.0000"])

    def test_existing_client(self):
        self.assertEqual(self.call_cli("x,z\n0,q\n,q\n2,q\n", "--top", "8"),
                         ["mean\t1.0000", "top_1\t2.0000", "top_2\t0.0000"])
        self.assertEqual(aggregate.top_n([4, 1, 4], 2), [4, 4])
        self.assertEqual(aggregate.top_n([4, 1, 4], -1), [])

    def test_usable_negative_is_rejected_but_missing_observation_skipped(self):
        with self.assertRaises((ValueError, SystemExit)):
            self.call_cli("x,z,w\n7,a,-2\n", "--group-by", "z", "--weight", "w")
        self.assertEqual(self.call_cli("x,z,w\n,a,-2\n7,b,0\n", "--group-by", "z", "--weight", "w"),
                         ["mean\t7.0000"])

    def test_half_config_rejected(self):
        for option, value in [("--group-by", "z"), ("--weight", "w")]:
            with self.subTest(option=option), self.assertRaises((ValueError, SystemExit)):
                self.call_cli("x,z,w\n7,a,2\n", option, value)
