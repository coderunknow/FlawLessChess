#!/usr/bin/env python3
"""Regression tests for scripts/texel_fit.py (development tool).

Run: python3 scripts/test_texel_fit.py   (python-chess optional; the chess tests skip without it)

Covers the pure pieces that decide what a fit is allowed to see: the primary-corpus inclusion
rule, duplicate removal by move list, the game-level split, the engine-exact reconstruction of
the total (including truncation toward zero, which Python's // does not do), and the
position-sampling rule (both parities of side to move, illegal moves rejected).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import texel_fit as tf  # noqa: E402

try:
    import chess  # noqa: F401
    HAVE_CHESS = True
except ImportError:  # pragma: no cover - environment dependent
    HAVE_CHESS = False


def row(phase, fortress, tempo, total, terms):
    """Builds one `flawless features` row: 4 header fields then (mg, eg) per term."""
    assert len(terms) == 2 * len(tf.TERM_NAMES)
    return [str(phase), str(fortress), str(tempo), str(total)] + [str(v) for v in terms]


class InclusionRule(unittest.TestCase):
    def test_counted_decisive_and_draw_games_are_kept(self):
        base = {"counted": True, "engine_error": False, "reason": "checkmate", "result": "1-0"}
        self.assertTrue(tf.include_game(base))
        self.assertTrue(tf.include_game(dict(base, result="1/2-1/2", reason="threefold_repetition")))

    def test_flag_engine_error_uncounted_and_unknown_results_are_excluded(self):
        base = {"counted": True, "engine_error": False, "reason": "checkmate", "result": "1-0"}
        self.assertFalse(tf.include_game(dict(base, reason="flag")))
        self.assertFalse(tf.include_game(dict(base, engine_error=True)))
        self.assertFalse(tf.include_game(dict(base, counted=False)))
        self.assertFalse(tf.include_game(dict(base, result="*")))

    def test_duplicate_move_lists_share_a_key(self):
        a = tf.game_key(["e2e4", "e7e5"])
        b = tf.game_key(["e2e4", "e7e5"])
        c = tf.game_key(["d2d4", "d7d5"])
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


class SplitAndCounts(unittest.TestCase):
    def test_split_is_deterministic_and_covers_all_three_sets(self):
        seen = set()
        for i in range(2000):
            key = tf.game_key([str(i)])
            self.assertEqual(tf.split_of(key), tf.split_of(key))
            seen.add(tf.split_of(key))
        self.assertEqual(seen, {"train", "val", "heldout"})

    def test_split_proportions_are_roughly_70_15_15(self):
        counts = {"train": 0, "val": 0, "heldout": 0}
        n = 4000
        for i in range(n):
            counts[tf.split_of(tf.game_key([str(i), "x"]))] += 1
        self.assertAlmostEqual(counts["train"] / n, 0.70, delta=0.03)
        self.assertAlmostEqual(counts["val"] / n, 0.15, delta=0.03)
        self.assertAlmostEqual(counts["heldout"] / n, 0.15, delta=0.03)


class ReconstructionIsEngineExact(unittest.TestCase):
    def test_truncates_toward_zero_like_the_engine(self):
        # mg=-1, eg=0, phase=12: num = -12; Rust/C truncation gives 0, Python's // gives -1.
        terms = [0] * (2 * len(tf.TERM_NAMES))
        terms[0] = -1
        terms[1] = 0
        predicted, _ = tf.reconstruct_total(row(12, 0, 12, 0, terms), white_to_move=True)
        self.assertEqual(predicted, 0 + 12)

    def test_side_to_move_flips_the_tapered_score_and_adds_tempo(self):
        terms = [0] * (2 * len(tf.TERM_NAMES))
        terms[0] = 100  # material mg = +100 for White
        terms[1] = 100  # material eg = +100
        r = row(24, 0, 12, 0, terms)
        white, _ = tf.reconstruct_total(r, white_to_move=True)
        black, _ = tf.reconstruct_total(r, white_to_move=False)
        self.assertEqual(white, 100 + 12)
        self.assertEqual(black, -100 + 12)

    def test_phase_interpolates_middlegame_and_endgame(self):
        terms = [0] * (2 * len(tf.TERM_NAMES))
        terms[0] = 240  # mg
        terms[1] = 0    # eg
        mg_only, _ = tf.reconstruct_total(row(24, 0, 0, 0, terms), True)
        eg_only, _ = tf.reconstruct_total(row(0, 0, 0, 0, terms), True)
        self.assertEqual(mg_only, 240)
        self.assertEqual(eg_only, 0)

    def test_column_order_matches_the_engine_term_names(self):
        # The engine prints terms in TERM_NAMES order. The fit depends on this, so pin it.
        self.assertEqual(tf.TERM_NAMES[0], "material")
        self.assertEqual(tf.TERM_NAMES[1], "pst")
        self.assertEqual(tf.TERM_NAMES[3], "passed")
        self.assertEqual(tf.TERM_NAMES[5], "rook_file")
        self.assertEqual(tf.TERM_NAMES[9], "king_safety")
        self.assertEqual(len(tf.TERM_NAMES), 12)


@unittest.skipUnless(HAVE_CHESS, "python-chess not installed")
class Sampling(unittest.TestCase):
    def test_positions_start_at_ply_eight_every_third_ply(self):
        import chess

        moves = ["g1f3", "g8f6", "b1c3", "b8c6", "d2d4", "d7d5", "c1f4", "c8f5", "e2e3", "e7e6"]
        fens = list(tf.sample_positions(moves, 0.5, chess.Board))
        # Ply counts n with n>=8 and n%3==0 among 1..10 are {9}: exactly one sample.
        self.assertEqual(len(fens), 1)

    def test_both_sides_to_move_are_sampled(self):
        import chess

        moves = []
        # A long quiet shuffle: knights back and forth, legal throughout.
        cycle = ["g1f3", "g8f6", "f3g1", "f6g8"]
        for i in range(60):
            moves.append(cycle[i % 4])
        fens = list(tf.sample_positions(moves, 0.5, chess.Board))
        stms = {f.split()[1] for f in fens}
        self.assertEqual(stms, {"w", "b"})

    def test_illegal_move_is_rejected(self):
        import chess

        with self.assertRaises(ValueError):
            list(tf.sample_positions(["e2e4", "e2e5"], 0.5, chess.Board))


class OpponentClass(unittest.TestCase):
    """Engine-identity classification (scripts/texel_fit.py opponent_class): the
    `re`-import NameError of 2026-12-05 and the exact-alias rule are pinned here."""

    @staticmethod
    def cls(white, black):
        return tf.opponent_class({"white": white, "black": black})

    # -- selfplay: Flawless vs Flawless ---------------------------------
    def test_plain_selfplay(self):
        self.assertEqual(self.cls("flawless", "flawless"), "selfplay")

    def test_selfplay_is_case_insensitive(self):
        self.assertEqual(self.cls("Flawless", "FLAWLESS"), "selfplay")

    def test_selfplay_mixes_names_aliases_and_versioned_builds(self):
        self.assertEqual(self.cls("flawless-308a3d4", "candidate"), "selfplay")
        self.assertEqual(self.cls("baseline", "flawless-44cc0e364ac65e8a"), "selfplay")
        self.assertEqual(self.cls("candidate", "baseline"), "selfplay")

    def test_versioned_build_names_are_flawless(self):
        self.assertTrue(tf.is_flawless("flawless-308a3d4"))
        self.assertTrue(tf.is_flawless("flawless-44cc0e364ac65e8a"))
        self.assertTrue(tf.is_flawless("Flawless 0.1.0-dev.1"))

    # -- vs_other: one Flawless, one other engine ------------------------
    def test_vs_other(self):
        self.assertEqual(self.cls("candidate", "topple-0.1.1"), "vs_other")
        self.assertEqual(self.cls("akimbo-0.1.1", "flawless"), "vs_other")
        self.assertEqual(self.cls("flawless-308a3d4", "wowl-1.3.7"), "vs_other")

    # -- other_vs_other: neither side is Flawless -------------------------
    def test_other_vs_other(self):
        self.assertEqual(self.cls("topple-0.1.1", "wowl-1.3.7"), "other_vs_other")

    def test_missing_names_are_other_vs_other(self):
        self.assertEqual(self.cls("", ""), "other_vs_other")
        self.assertEqual(self.cls("stockfish", ""), "other_vs_other")

    # -- identity edge cases (review 2026-12-05) -------------------------
    def test_alias_prefixes_are_other_engines(self):
        # `candidate-stockfish` must never classify as Flawless.
        self.assertFalse(tf.is_flawless("candidate-stockfish"))
        self.assertFalse(tf.is_flawless("baseline-stockfish"))
        self.assertEqual(self.cls("candidate-stockfish", "stockfish"), "other_vs_other")
        self.assertEqual(self.cls("candidate-stockfish", "flawless"), "vs_other")

    def test_substring_lookalikes_are_other_engines(self):
        self.assertFalse(tf.is_flawless("superflawlessbot"))
        self.assertFalse(tf.is_flawless("notflawless"))
        self.assertFalse(tf.is_flawless("flawlessbot"))
        self.assertEqual(self.cls("superflawlessbot", "superflawlessbot"), "other_vs_other")

    def test_empty_and_whitespace_names_are_not_flawless(self):
        self.assertFalse(tf.is_flawless(""))
        self.assertFalse(tf.is_flawless("   "))
        self.assertFalse(tf.is_flawless("-"))

    def test_non_string_names_are_rejected_safely(self):
        # Malformed evidence rows must not crash the classifier (the old code
        # raised NameError on every non-empty name).
        self.assertFalse(tf.is_flawless(None))
        self.assertEqual(self.cls(None, "flawless"), "vs_other")


if __name__ == "__main__":
    unittest.main()
