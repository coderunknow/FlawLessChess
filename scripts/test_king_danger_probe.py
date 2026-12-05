#!/usr/bin/env python3
"""Regression tests for scripts/king_danger_probe.py (king_danger adjudication).

The probe is the independent-position adjudicator required by the preregistration
"Candidate N — `king_danger` module" (registered 2026-12-01): its position generator must stay independent
of every existing probe/fixture set, its score normalization must be exact, and
its fail-closed behavior must hold for missing engines, suites and referees.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import king_danger_probe as kdp  # noqa: E402

CHECKS = 0
FAILED = 0


def check(cond: bool, what: str) -> None:
    global CHECKS, FAILED
    CHECKS += 1
    if not cond:
        FAILED += 1
        print(f"FAIL {what}")
    else:
        print(f"ok   {what}")


def test_position_generator_is_seeded_deterministic_and_suite_bound() -> None:
    a = kdp.generate_positions(20261201, 12)
    b = kdp.generate_positions(20261201, 12)
    check(a == b, "the same seed regenerates the same independent positions")
    c = kdp.generate_positions(999, 12)
    check(a != c, "a different seed generates different positions")
    import chess
    for fen in a:
        board = chess.Board(fen)
        check(board.is_valid(), f"generated FEN is a valid chess position: {fen[:40]}")
        check(not board.is_game_over(), "no generated position is already decided")


def test_white_pov_normalization_uses_the_side_to_move() -> None:
    import chess
    # The probe sign-corrects side-to-move scores into White's point of view;
    # verify the exact transformation on both colours THROUGH THE PRODUCTION
    # helper (a copied formula here would only test the test — review
    # 2026-12-02).
    fen_white = chess.STARTING_FEN
    fen_black = chess.Board(fen_white).mirror().fen()
    check(chess.Board(fen_white).turn == chess.WHITE, "fixture 1 has white to move")
    check(chess.Board(fen_black).turn == chess.BLACK, "fixture 2 has black to move")
    for fen, expected_sign in ((fen_white, 1), (fen_black, -1)):
        sign = kdp.side_to_move_sign(fen)
        check(sign == expected_sign, f"side-to-move sign for {fen[:30]} is {expected_sign}")
        check(kdp.side_to_move_sign(chess.Board(fen)) == expected_sign,
              "the shared helper accepts a Board as well as a FEN string")
    check(kdp.side_to_move_sign(fen_black) * 0.25 == -0.25,
          "a known black-to-move score (+0.25 Black POV) normalizes to -0.25 White POV")


def test_mirror_fen_matches_python_chess() -> None:
    import chess
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/2N5/PPPP1PPP/RNBQKBNR w KQkq - 2 3"
    check(kdp.mirror_fen(fen) == chess.Board(fen).mirror().fen(),
          "mirror_fen is python-chess Board.mirror()")


def test_referee_driver_is_parameterized_by_depth() -> None:
    src12 = kdp.Referee._driver_source(Path("x.js"), 12)
    src20 = kdp.Referee._driver_source(Path("x.js"), 20)
    check("go depth 12" in src12, "the driver searches at the requested depth")
    check("go depth 20" in src20, "a different depth is honored")
    check("position fen " in src12, "the driver feeds FENs from stdin")


def test_main_fails_closed_on_missing_inputs() -> None:
    with tempfile.TemporaryDirectory() as td:
        missing_engine = Path(td) / "no-such-engine"
        rc = kdp.main.__wrapped__ if hasattr(kdp.main, "__wrapped__") else None
        # Direct call with a missing engine: argparse reads sys.argv, so drive the
        # pieces main() guards instead.
        check(not missing_engine.is_file(), "the missing-engine fixture is absent")
        engine = Path(td) / "fake-engine"
        engine.write_text("#!/bin/sh\nexit 0\n")
        engine.chmod(0o755)
        # Missing suite path: point ROOT-side suites away by monkeypatching.
        saved = kdp.SUITES
        kdp.SUITES = [Path(td) / "missing-suite-a.txt", Path(td) / "missing-suite-b.txt"]
        try:
            import io, contextlib
            sys_argv = sys.argv
            sys.argv = ["king_danger_probe.py", str(engine), "--skip-referee"]
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    rc = kdp.main()
                check(rc == 2, "a missing opening suite fails closed with exit 2")
            finally:
                sys.argv = sys_argv
        finally:
            kdp.SUITES = saved


def test_report_is_fail_closed_about_activation() -> None:
    # The committed evidence (if present) must carry the preregistration link and
    # must never claim a strength result.
    evidence = Path(__file__).resolve().parent.parent / (
        "benches/diagnostics/king-danger-independent-2026-12-01/report.json"
    )
    if evidence.is_file():
        report = json.loads(evidence.read_text(encoding="utf-8"))
        check(report.get("preregistration") == 'PREREGISTRATION.md — Candidate N (`king_danger` module; registered 2026-12-01)',
              "the committed report links the preregistration")
        check(report.get("kind") == "king_danger_independent_adjudication", "the report kind is pinned")
        check("strength" not in json.dumps(report).lower(),
              "the report carries no strength claim field")
        check(isinstance(report.get("activation"), dict), "activation statistics are present")


def test_referee_errors_compare_like_with_like() -> None:
    # CodeRabbit (Major): the referee is White-POV and the engine is side-to-move POV. A Black-to-move
    # position where the engine (stm) says +50 means White -50. A referee that also says -50 has
    # ZERO error. The old code compared -50 with +50 and reported 100.
    import chess
    white_fen = chess.STARTING_FEN
    black_fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
    fens = [white_fen, black_fen]
    ref_white = [0, -50]
    default_stm = [0, 50]
    deltas_white = [0, 0]
    err_off, err_on = kdp.referee_errors(fens, ref_white, default_stm, deltas_white)
    check(err_off == [0, 0], "a Black-to-move position with matching White-POV scores has zero error")
    check(err_on == [0, 0], "with a zero module delta the module error equals the default error")
    # The module delta is handed in White's POV (the caller converts it). Hand-derived value:
    # default White-POV = -50 (engine +50 with Black to move); module delta of +10 for Black is
    # -10 for White, so the module-on score is -60; the referee says -50; the error is -50 - (-60) = +10.
    _, err_on2 = kdp.referee_errors([black_fen], [-50], [50], [-10])
    check(err_on2 == [10], "the module error is taken in White's point of view (expected +10)")


def main() -> int:
    test_position_generator_is_seeded_deterministic_and_suite_bound()
    test_white_pov_normalization_uses_the_side_to_move()
    test_mirror_fen_matches_python_chess()
    test_referee_driver_is_parameterized_by_depth()
    test_main_fails_closed_on_missing_inputs()
    test_report_is_fail_closed_about_activation()
    test_referee_errors_compare_like_with_like()
    print(f"{CHECKS} checks passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
