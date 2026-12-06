#!/usr/bin/env python3
"""Regression tests for the eval-symmetry probe's score parsing.

Defect class (found 2026-12-01): the probe demanded an `info depth D` line for
the REQUESTED depth. A decided position (a mate within the requested depth)
early-exits iterative deepening — the real engine answers `go depth 4` with a
depth-1 `score mate 1` and never prints a depth-4 line, so a random sampled
mate-in-1 crashed the informational probe with
`RuntimeError: no depth-4 score ...` instead of comparing the (symmetric)
mate scores. parse_best_score takes the highest COMPLETED depth instead.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_symmetry_probe import parse_best_score  # noqa: E402

DEPTH_4_CP_LINES = [
    "info depth 1 seldepth 2 multipv 1 score cp 12 nodes 64 nps 64000 time 0 pv d8h4",
    "info depth 2 seldepth 3 multipv 1 score cp 8 nodes 200 nps 60000 time 0 pv d8h4 e1f1",
    "info depth 3 seldepth 5 multipv 1 score cp 15 nodes 900 nps 50000 time 0 pv d8h4 e1f1 d8d4",
    "info depth 4 seldepth 6 multipv 1 score cp 11 nodes 2500 nps 48000 time 0 pv d8h4 e1f1 d8d4 a1b1",
    "bestmove d8h4",
]

MATE_EARLY_EXIT_LINES = [
    "info depth 1 seldepth 2 multipv 1 score mate 1 nodes 64 nps 64000 time 0 pv d8h4",
    "bestmove d8h4",
]

MATE_IN_2_LINES = [
    "info depth 1 seldepth 2 multipv 1 score cp 30000 nodes 64 nps 64000 time 0 pv a1b1",
    "info depth 2 seldepth 4 multipv 1 score mate 2 nodes 180 nps 60000 time 0 pv a1b1 b8c8 a1a8",
    "bestmove a1b1",
]


class TestParseBestScore(unittest.TestCase):
    def test_takes_the_highest_completed_depth(self) -> None:
        self.assertEqual(("cp", 11), parse_best_score(DEPTH_4_CP_LINES, "fen"))

    def test_mate_early_exit_at_depth_1_is_accepted(self) -> None:
        # The 2026-12-01 defect: this exact shape (go depth 4 on a mate-in-1,
        # FEN r1bq1bnr/pppp1ppp/2nkp3/8/2P2PP1/N6P/PP1PP3/R1BQKBNR b KQ - 2 5)
        # raised "no depth-4 score" and crashed the probe.
        self.assertEqual(("mate", 1), parse_best_score(MATE_EARLY_EXIT_LINES, "fen"))

    def test_mate_at_higher_completed_depth(self) -> None:
        self.assertEqual(("mate", 2), parse_best_score(MATE_IN_2_LINES, "fen"))

    def test_a_lower_depth_line_never_overrides_a_higher_one(self) -> None:
        lines = [
            "info depth 4 seldepth 6 multipv 1 score cp 11 nodes 2500 nps 48000 time 0 pv d8h4",
            "info depth 2 seldepth 3 multipv 1 score cp 8 nodes 200 nps 60000 time 0 pv d8h4 e1f1",
        ]
        self.assertEqual(("cp", 11), parse_best_score(lines, "fen"))

    def test_highest_depth_wins_regardless_of_line_order(self) -> None:
        lines = [
            "info depth 3 seldepth 5 multipv 1 score cp 15 nodes 900 nps 50000 time 0 pv d8h4",
            "info depth 1 seldepth 2 multipv 1 score cp 12 nodes 64 nps 64000 time 0 pv d8h4",
        ]
        self.assertEqual(("cp", 15), parse_best_score(lines, "fen"))

    def test_scoreless_output_raises(self) -> None:
        with self.assertRaises(RuntimeError):
            parse_best_score(["bestmove 0000"], "fen")

    def test_negative_cp_scores_parse(self) -> None:
        lines = ["info depth 2 score cp -145 nodes 10 nps 5 time 0 pv a1a2", "bestmove a1a2"]
        self.assertEqual(("cp", -145), parse_best_score(lines, "fen"))

    def test_mate_negative_scores_parse(self) -> None:
        lines = ["info depth 3 score mate -3 nodes 10 nps 5 time 0 pv a1a2", "bestmove a1a2"]
        self.assertEqual(("mate", -3), parse_best_score(lines, "fen"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
