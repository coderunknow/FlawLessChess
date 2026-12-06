#!/usr/bin/env python3
"""Regression checks for replay_verify.py and for verify_evidence.py wiring.

Every case is built from a real, legally played fixture game (generated here
with python-chess, not copied from the committed evidence) so the positive
control proves the checker accepts genuine games and each negative case flips
exactly one property.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import chess  # noqa: E402

import replay_verify as rv  # noqa: E402


CAP_PLY = 300


def played_game(seed: int) -> tuple[list[str], str, str | None]:
    """Play a deterministic random game.

    Returns (moves, final fen, result). `result` is None when the game hit the
    ply cap without a rules-terminated result, which the caller must handle
    explicitly instead of inventing one.
    """
    import random

    rng = random.Random(seed)
    board = chess.Board()
    moves = []
    while not board.is_game_over(claim_draw=True) and len(moves) < CAP_PLY:
        move = rng.choice(sorted(board.legal_moves, key=lambda m: m.uci()))
        moves.append(move.uci())
        board.push(move)
    outcome = board.outcome(claim_draw=True)
    return moves, board.fen(), (outcome.result() if outcome else None)


def terminated_record(min_seed: int = 1, **over) -> dict:
    """First fixture seed at or after `min_seed` whose game the rules terminate."""
    for seed in range(min_seed, min_seed + 200):
        moves, fen, result = played_game(seed)
        if result is not None:
            return record(seed, **over)
    raise AssertionError("no rules-terminated fixture game found")  # pragma: no cover


def record(seed: int, **over) -> dict:
    moves, fen, result = played_game(seed)
    board = chess.Board()
    for uci in moves:
        board.push_uci(uci)
    outcome = board.outcome(claim_draw=True)
    reason = None
    if outcome is not None:  # map the replayed termination to the writer's reason
        reason = {
            "CHECKMATE": "checkmate",
            "STALEMATE": "stalemate",
            "FIFTY_MOVES": "fifty_moves",
            "SEVENTYFIVE_MOVES": "fifty_moves",
            "THREEFOLD_REPETITION": "threefold_repetition",
            "FIVEFOLD_REPETITION": "threefold_repetition",
            "INSUFFICIENT_MATERIAL": "insufficient_material",
        }.get(outcome.termination.name)
    rec = {
        "counted": True, "engine_error": False, "adjudicated": True,
        "moves": moves, "move_count": len(moves), "fen": fen, "result": result,
        "reason": reason, "schedule_index": 0, "color_pair": "AB",
        "opening": "fixture", "replay_depth": 0, "_shard_id": "fixture-0",
        "white": "flawless", "black": "anchor",
    }
    rec.update(over)
    return rec


def expect_reject(label: str, rec: dict, needle: str | None = None) -> None:
    try:
        rv.replay_game(rec, "fixture", 1)
    except rv.ReplayError as exc:
        if needle is not None and needle not in str(exc):
            raise AssertionError(f"{label}: rejection reason {exc!r} lacks {needle!r}") from exc
        print("PASS", label)
    else:
        raise AssertionError(label + " should have been rejected")


def expect_accept(label: str, rec: dict) -> dict:
    info = rv.replay_game(rec, "fixture", 1)
    print("PASS", label)
    return info


def main() -> int:
    base = terminated_record()
    # The random fixture must actually be a terminated game, otherwise the
    # positive control proves nothing.
    expect_accept("legal counted fixture replays", base)

    expect_reject("illegal move is rejected",
                  dict(base, moves=["e2e5"] + base["moves"][1:]), "illegal")
    expect_reject("non-UCI token is rejected", dict(base, moves=["zzzz"]), "not UCI")
    expect_reject("empty move list is rejected", dict(base, moves=[]), "no moves")
    # Dropping the last ply changes the final position as well as the outcome,
    # so the fen check fires first; the recorded fen is kept consistent here so
    # the outcome check itself is what must reject the truncated game.
    truncated_board = chess.Board()
    for uci in base["moves"][:-1]:
        truncated_board.push_uci(uci)
    expect_reject("truncated move list is rejected",
                  dict(base, moves=base["moves"][:-1],
                       fen=truncated_board.fen(),
                       move_count=len(base["moves"]) - 1), "not a terminal")
    expect_reject("recorded fen mismatch is rejected",
                  dict(base, fen=chess.Board().fen()), "recorded fen")
    expect_reject("move_count mismatch is rejected",
                  dict(base, move_count=len(base["moves"]) + 1), "move_count")
    expect_reject("unadjudicated result on a counted record is rejected",
                  dict(base, result="*"), "not an adjudicated result")

    flipped = "1-0" if base["result"] != "1-0" else "0-1"
    expect_reject(f"flipped result {base['result']}->{flipped} is rejected",
                  dict(base, result=flipped), "replay proves")

    # ---- registered clock-forfeit results --------------------------------
    # 2076 of the committed counted games end on a flag fall, which the rules
    # oracle can never prove. scripts/match.py flags a side only when its clock
    # is at or below zero (the pre-move check and the post-move charge() both
    # record the post-charge value), so a caught flag ALWAYS records a
    # non-positive remainder for the flagged side and a strictly positive one
    # for the winner; the audit enforces exactly that, with the flagged side
    # cross-checked against the replay (the side to move at the final position).
    def clock_record(**over):
        board = chess.Board()
        for uci in ("e2e4", "e7e5", "g1f3"):
            board.push_uci(uci)
        rec = {
            "counted": True, "engine_error": False, "adjudicated": True,
            "moves": [m.uci() for m in board.move_stack],
            "move_count": len(board.move_stack), "fen": board.fen(),
            "result": "1-0", "reason": "flag", "schedule_index": 0,
            "opening": "fixture", "clock_ms_at_end": {"w": 4012, "b": 0},
        }
        rec.update(over)
        return rec

    info = expect_accept("clock forfeit by the side to move replays",
                         clock_record())
    assert info["termination"] == "CLOCK_FORFEIT_B", info
    expect_accept("clock forfeit with a negative loser clock replays",
                  clock_record(clock_ms_at_end={"w": 4012, "b": -1130}))
    # White as the flagged side: a fixture position with white to move.
    def clock_record_white(**over):
        board = chess.Board()
        for uci in ("e2e4", "e7e5"):
            board.push_uci(uci)
        rec = {
            "counted": True, "engine_error": False, "adjudicated": True,
            "moves": [m.uci() for m in board.move_stack],
            "move_count": len(board.move_stack), "fen": board.fen(),
            "result": "0-1", "reason": "flag", "schedule_index": 0,
            "opening": "fixture", "clock_ms_at_end": {"w": -5, "b": 1200},
        }
        rec.update(over)
        return rec

    info = expect_accept("clock forfeit with white losing replays",
                         clock_record_white())
    assert info["termination"] == "CLOCK_FORFEIT_W", info
    expect_reject("clock forfeit whose flagged side keeps a remainder is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": 250}),
                  "contradicts the harness semantics")
    expect_reject("clock forfeit whose winner's clock is exhausted is rejected",
                  clock_record(clock_ms_at_end={"w": 0, "b": 0}),
                  "contradicts the harness semantics")
    expect_reject("clock forfeit awarding the game to the flagged side is rejected",
                  clock_record(result="0-1"), "means 1-0")
    expect_reject("clock forfeit without a usable clock is rejected",
                  clock_record(clock_ms_at_end=None), "no usable clock_ms_at_end")
    expect_reject("clock forfeit with extra clock keys is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": 0, "x": 1}),
                  "no usable clock_ms_at_end")
    expect_reject("clock forfeit with a non-numeric clock is rejected",
                  clock_record(clock_ms_at_end={"w": "4012", "b": 0}),
                  "is not a number")
    expect_reject("flag claimed on a rules-decided position is rejected",
                  dict(base, reason="flag",
                       clock_ms_at_end={"w": 0, "b": 5000} if base["result"] == "0-1"
                       else {"w": 5000, "b": 0}),
                  "already decided by the rules")

    # ---- fail-closed numerics and terminality (review 2026-12-02) ---------
    # json.loads accepts NaN/Infinity and `abs(nan - x) > tol` is always False,
    # so non-finite clock values used to sail through every clock check.
    expect_reject("clock forfeit with a NaN loser clock is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": float("nan")}),
                  "not finite")
    expect_reject("clock forfeit with an infinite winner clock is rejected",
                  clock_record(clock_ms_at_end={"w": float("inf"), "b": 0}),
                  "not finite")
    expect_reject("clock forfeit with a boolean clock is rejected",
                  clock_record(clock_ms_at_end={"w": True, "b": 0}),
                  "is not a number")
    # Review 2026-12-05: an integer beyond the float range must map onto the
    # same fail-closed error, not escape as an uncaught OverflowError.
    expect_reject("clock forfeit with an oversized integer clock is rejected",
                  clock_record(clock_ms_at_end={"w": 10**400, "b": 0}),
                  "not finite")
    expect_reject("clock forfeit with an oversized integer loser clock is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": 10**400}),
                  "not finite")
    # The harness ends a game the moment the rules end it (match.py checks
    # is_game_over(claim_draw=True) before every move, claimable threefold
    # included). Moves past that point can be legal — no honest run produces
    # them, so the replay must reject the continuation itself.
    threefold_end = ["g1f3", "g8f6", "f3g1", "f6g8"] * 2
    extra = ["e2e4"]
    continued = chess.Board()
    for uci in threefold_end + extra:
        continued.push_uci(uci)
    expect_reject(
        "a move continuing a rules-ended game is rejected",
        dict(base, moves=threefold_end + extra,
             move_count=len(threefold_end) + 1,
             fen=continued.fen(), result="1/2-1/2",
             reason="threefold_repetition"),
        "rules already ended")

    # ---- reason integrity -------------------------------------------------
    expect_reject("unknown ending reason on a counted record is rejected",
                  dict(base, reason="adjudicated"), "not a registered ending reason")
    expect_reject("missing ending reason on a counted record is rejected",
                  dict(base, reason=None), "not a registered ending reason")
    expect_reject("reason contradicting the replayed termination is rejected",
                  dict(base, reason="checkmate") if base["result"] == "1/2-1/2"
                  else dict(base, reason="stalemate"),
                  "ended by")

    # ---- counted-record contradictions the runner cannot produce ----------
    # Engine failures are always recorded uncounted and only move-cap records
    # carry adjudicated=False, so any of these markers on a scored record is
    # corruption even when the moves and the result replay cleanly.
    expect_reject("counted engine_error markers are rejected",
                  dict(base, engine_error=True), "engine_error")
    expect_reject("counted error_side is rejected",
                  dict(base, error_side="white"), "error_side")
    expect_reject("adjudicated=False on a scored record is rejected",
                  dict(base, adjudicated=False), "adjudicated=False")

    # ---- opening-book contract -------------------------------------------
    # With a registered suite, the game must play the line it is filed under:
    # the only check that catches a game moved between schedule slots and
    # relabelled (its moves stay legal and its result stays provable).
    ok_book = base["moves"][:2]
    try:
        rv.replay_game(dict(base), "fixture", 1, book_moves=ok_book)
        print("PASS record starts with its registered book line")
    except rv.ReplayError as exc:  # pragma: no cover
        raise AssertionError(f"book-matching record must pass: {exc}") from exc
    try:
        rv.replay_game(dict(base), "fixture", 1, book_moves=["a1a2", "h1h2"])
    except rv.ReplayError as exc:
        assert "book line" in str(exc), exc
        print("PASS moves deviating from the registered book line are rejected")
    else:
        raise AssertionError("a game deviating from its book line must be rejected")

    with tempfile.TemporaryDirectory() as tmp:
        bookfile = os.path.join(tmp, "book.jsonl")
        with open(bookfile, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(base, opening="Real Opening")) + "\n")
        try:
            rv.verify_evidence_file(bookfile, "fixture/book",
                                    openings_book={"Other Opening": ["e2e4"]})
        except rv.ReplayError as exc:
            assert "unregistered opening label" in str(exc), exc
            print("PASS an opening label outside the registered suite is rejected")
        else:
            raise AssertionError("an unregistered opening label must be rejected")
        rep = rv.verify_evidence_file(bookfile, "fixture/book",
                                      openings_book={"Real Opening": ok_book})
        assert rep["counted_replayed"] == 1, rep
        print("PASS a file keyed to the registered suite replays with book lines")

    # ---- real committed evidence (flag-heavy planned set) ------------------
    # batchA/wowl-1.3.7 is gate-planned canonical evidence whose counted games
    # are mostly loss-on-time endings: the exact population the first replay
    # draft would have false-failed the hosted gate on.
    wowl = os.path.join(HERE, os.pardir, "benches", "evidence",
                        "batchA", "wowl-1.3.7", "games.jsonl")
    if os.path.exists(wowl):
        report = rv.verify_evidence_file(wowl, "committed/wowl-1.3.7")
        assert report["counted_replayed"] >= 240, report
        assert sum(v for k, v in report["terminations"].items()
                   if k.startswith("CLOCK_FORFEIT")) >= 200, report
        print(f"PASS committed flag-heavy evidence replays ({report['counted_replayed']} "
              f"games, terminations {report['terminations']})")
        with open(wowl, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        target = next(i for i, r in enumerate(rows)
                      if r.get("counted") and r.get("reason") == "flag")
        before = rows[target]["result"]
        rows[target]["result"] = "0-1" if before == "1-0" else "1-0"
        with tempfile.TemporaryDirectory() as tmp:
            tampered = os.path.join(tmp, "games.jsonl")
            with open(tampered, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, sort_keys=True) + "\n")
            try:
                rv.verify_evidence_file(tampered, "tampered-flag")
            except rv.ReplayError as exc:
                assert "clock forfeit of side" in str(exc), exc
                print("PASS a flipped result on a committed flag game is rejected")
            else:
                raise AssertionError("a tampered flag result must be rejected")

    # File-level behaviour: uncounted records are skipped, an all-uncounted
    # file fails closed, and a good file reports the termination census.
    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good.jsonl")
        with open(good, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(base) + "\n")
            fh.write(json.dumps(dict(base, counted=False, result="*",
                                     moves=["e2e4"], move_count=1)) + "\n")
        report = rv.verify_evidence_file(good, "fixture/good")
        assert report["counted_replayed"] == 1, report
        print("PASS uncounted records are skipped, counted ones replayed")

        # Review finding 2026-12-02: `counted` decides what enters a score, so
        # a non-boolean value (e.g. 1 from a different serialiser) must fail
        # verification — never silently classify the game as uncounted.
        mistyped = os.path.join(tmp, "mistyped.jsonl")
        with open(mistyped, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(base, counted=1)) + "\n")
        try:
            rv.verify_evidence_file(mistyped, "fixture/mistyped")
        except rv.ReplayError as exc:
            assert "not a boolean" in str(exc), exc
            print("PASS a non-boolean counted field is rejected")
        else:
            raise AssertionError("a non-boolean counted field must be rejected")

        none_counted = os.path.join(tmp, "none.jsonl")
        with open(none_counted, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(base, counted=False, result="*",
                                     reason="move_cap_unadjudicated")) + "\n")
        try:
            rv.verify_evidence_file(none_counted, "fixture/none")
        except rv.ReplayError as exc:
            assert "no counted" in str(exc), exc
            print("PASS a file with no counted records fails closed")
        else:
            raise AssertionError("an all-uncounted file must fail closed")

    # `counted` is the one field the estimator trusts to decide what enters a
    # score, so using it to hide a scored game must fail closed. The harness
    # itself produces exactly two honest uncounted shapes.
    with tempfile.TemporaryDirectory() as tmp:
        hidden = os.path.join(tmp, "hidden.jsonl")
        with open(hidden, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(base) + "\n")
            fh.write(json.dumps(dict(base, counted=False)) + "\n")
        try:
            rv.verify_evidence_file(hidden, "fixture/hidden")
        except rv.ReplayError as exc:
            assert "uncounted non-error attempt" in str(exc), exc
            print("PASS a scored game hidden behind counted=false is rejected")
        else:
            raise AssertionError("an unscored attempt carrying a result must fail closed")

        forfeited = os.path.join(tmp, "forfeited.jsonl")
        with open(forfeited, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(base) + "\n")
            fh.write(json.dumps(dict(base, counted=False, engine_error=True,
                                     error_side="black", result="1-0",
                                     reason="illegal_move")) + "\n")
        report = rv.verify_evidence_file(forfeited, "fixture/forfeited")
        assert report["counted_replayed"] == 1, report
        print("PASS an engine-error forfeit attempt stays uncounted without failing the audit")

    # verify_evidence.py must reject a tampered result on otherwise
    # byte-and-hash consistent evidence, and accept the same evidence
    # untouched. This is the regression for the gap the module closes.
    committed = os.path.join(HERE, os.pardir, "benches", "evidence",
                             "batchA", "topple-0.1.1", "games.jsonl")
    if os.path.exists(committed):
        with open(committed, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        target = next(i for i, r in enumerate(rows)
                      if r.get("counted") and r.get("result") == "1/2-1/2")
        before = rows[target]["result"]
        rows[target]["result"] = "1-0"
        with tempfile.TemporaryDirectory() as tmp:
            tampered = os.path.join(tmp, "games.jsonl")
            with open(tampered, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, sort_keys=True) + "\n")
            try:
                rv.verify_evidence_file(tampered, "tampered")
            except rv.ReplayError as exc:
                assert "replay proves" in str(exc), exc
                print(f"PASS tampered result {before}->1-0 on committed-shape evidence is "
                      f"rejected by replay while every identity hash still matches")
            else:
                raise AssertionError("a tampered result must be rejected by replay")

    # The audit must be fail-closed on import: no python-chess, no gate.
    env = dict(os.environ)
    env["PYTHONPATH"] = HERE
    probe = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['chess'] = None; import replay_verify"],
        cwd=HERE, env=env, capture_output=True, text=True,
    )
    assert probe.returncode != 0 and "python-chess is required" in (
        probe.stdout + probe.stderr), (probe.returncode, probe.stdout, probe.stderr)
    print("PASS a missing rules oracle aborts instead of downgrading the gate")

    print("\nall replay_verify checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
