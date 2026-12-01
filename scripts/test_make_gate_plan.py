#!/usr/bin/env python3
"""test_make_gate_plan.py — regression tests for the gate-plan generator.

Focus: the registered §8.3 replacement mode (PREREGISTRATION.md, 2026-11-28
evening amendment). The mode must be a pure transform of a verified plan:
engine hash, threshold, time control, sample sizes, suites, seeds, controls
and the registered screening history carried verbatim; only
batches.{A,B}.anchors and the selection rule change; any other anchor set is
refused (the tool cannot tune the set).
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "scripts" / "make_gate_plan.py"
PLAN = REPO / "benches" / "gate-plan.json"
REGISTERED = ["akimbo-0.1.1", "topple-0.1.1", "topple-0.2.1", "wowl-1.3.7", "wyldchess-1.1"]


def run_tool(*extra, expect_rc=0):
    p = subprocess.run([sys.executable, str(TOOL), *extra],
                       capture_output=True, text=True, cwd=REPO)
    if expect_rc == 0 and p.returncode != 0:
        raise AssertionError(f"tool failed rc={p.returncode}: {p.stderr[-400:]}")
    return p


class TestReplacement83Mode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gate-plan-test-")
        cls.out = str(Path(cls.tmp) / "plan-8-3.json")
        run_tool("--replacement-8-3", "--batch-anchors", *REGISTERED,
                 "--out", cls.out)
        cls.new = json.load(open(cls.out))
        cls.old = json.load(open(PLAN))

    def test_engine_hash_carried_verbatim(self):
        self.assertEqual(self.old["engine_sha256"], self.new["engine_sha256"])

    def test_registered_parameters_carried_verbatim(self):
        for key in ("schema", "focus", "threshold", "time_control", "min_games",
                    "exact_counted_games", "required_openings", "games_per_opening",
                    "bootstrap", "bootstrap_seed", "controls"):
            self.assertEqual(self.old[key], self.new[key], key)

    def test_batches_anchors_are_exactly_the_registered_set(self):
        for batch in ("A", "B"):
            self.assertEqual(REGISTERED, self.new["batches"][batch]["anchors"])

    def test_suite_paths_and_hashes_carried_verbatim(self):
        for batch in ("A", "B"):
            self.assertEqual(self.old["batches"][batch]["suite_path"],
                             self.new["batches"][batch]["suite_path"])
            self.assertEqual(self.old["batches"][batch]["suite_sha256"],
                             self.new["batches"][batch]["suite_sha256"])

    def test_registered_screening_history_carried_not_recomputed(self):
        old_sel, new_sel = self.old["selection"], self.new["selection"]
        self.assertEqual(old_sel["screening_estimate"], new_sel["screening_estimate"])
        self.assertEqual(old_sel["per_anchor"], new_sel["per_anchor"])

    def test_selection_rule_cites_the_registered_replacement(self):
        rule = self.new["selection"]["rule"]
        self.assertIn("§8.3", rule)
        self.assertIn("registered 2026-11-28", rule)
        self.assertEqual(self.old["selection"]["rule"],
                         self.new["selection"]["supersedes_rule"])

    def test_refuses_any_other_anchor_set(self):
        p = run_tool("--replacement-8-3", "--batch-anchors", "topple-0.1.1", "wowl-1.3.7",
                     "--out", str(Path(self.tmp) / "x.json"), expect_rc=1)
        self.assertIn("never tunes", p.stderr)

    def test_refuses_missing_batch_anchors(self):
        p = run_tool("--replacement-8-3", "--out", str(Path(self.tmp) / "x.json"),
                     expect_rc=1)
        self.assertIn("requires --batch-anchors", p.stderr)

    def test_batch_anchors_refused_outside_replacement_mode(self):
        p = run_tool("--batch-anchors", *REGISTERED,
                     "--out", str(Path(self.tmp) / "x.json"), expect_rc=1)
        self.assertIn("only valid together with --replacement-8-3", p.stderr)

    def test_refuses_carried_plan_with_out_of_set_anchors(self):
        carried = json.loads(json.dumps(self.old))
        carried["batches"]["A"]["anchors"] = ["not-in-pool-anchor"]
        bad = str(Path(self.tmp) / "bad-carried.json")
        with open(bad, "w") as f:
            json.dump(carried, f)
        p = run_tool("--replacement-8-3", "--batch-anchors", *REGISTERED,
                     "--from-plan", bad, "--out", str(Path(self.tmp) / "x.json"),
                     expect_rc=1)
        self.assertIn("outside the", p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
