#!/usr/bin/env python3
"""Regression checks for replay_verify.py and for verify_evidence.py's legal-replay wiring (EV-R1).

Every synthetic case is built from a real, legally played fixture game (generated here with
python-chess, not copied from committed evidence) so the positive control proves the checker
accepts genuine games and each negative case flips exactly one property. The committed-evidence
checks use the evidence that exists on this branch (benches/evidence/...).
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

REPO = os.path.join(HERE, os.pardir)
CAP_PLY = 300


def played_game(seed: int):
    """Deterministic random game: (moves, final fen, result or None when the ply cap is hit)."""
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


REASON_OF = {
    "CHECKMATE": "checkmate",
    "STALEMATE": "stalemate",
    "FIFTY_MOVES": "fifty_moves",
    "SEVENTYFIVE_MOVES": "fifty_moves",
    "THREEFOLD_REPETITION": "threefold_repetition",
    "FIVEFOLD_REPETITION": "threefold_repetition",
    "INSUFFICIENT_MATERIAL": "insufficient_material",
}


def record(seed: int, **over) -> dict:
    moves, fen, _ = played_game(seed)
    board = chess.Board()
    for uci in moves:
        board.push_uci(uci)
    outcome = board.outcome(claim_draw=True)
    reason = REASON_OF.get(outcome.termination.name) if outcome is not None else None
    rec = {
        "counted": True, "engine_error": False, "adjudicated": True,
        "moves": moves, "move_count": len(moves), "fen": fen,
        "result": outcome.result() if outcome is not None else None,
        "reason": reason, "schedule_index": 0, "color_pair": "AB",
        "opening": "fixture", "replay_depth": 0, "_shard_id": "fixture-0",
        "white": "flawless", "black": "anchor",
    }
    rec.update(over)
    return rec


def terminated_record(min_seed: int = 1, **over) -> dict:
    """First fixture seed at or after `min_seed` whose game the rules terminate."""
    for seed in range(min_seed, min_seed + 200):
        _, _, result = played_game(seed)
        if result is not None:
            return record(seed, **over)
    raise AssertionError("no rules-terminated fixture game found")  # pragma: no cover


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


def clock_record(start=("e2e4", "e7e5", "g1f3"), **over) -> dict:
    board = chess.Board()
    for uci in start:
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


def write_jsonl(path: str, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")


def main() -> int:
    base = terminated_record()
    expect_accept("legal counted fixture replays", base)

    expect_reject("illegal move is rejected",
                  dict(base, moves=["e2e5"] + base["moves"][1:]), "illegal")
    expect_reject("non-UCI token is rejected", dict(base, moves=["zzzz"]), "not UCI")
    expect_reject("empty move list is rejected", dict(base, moves=[]), "no moves")
    truncated = chess.Board()
    for uci in base["moves"][:-1]:
        truncated.push_uci(uci)
    expect_reject("truncated move list is rejected",
                  dict(base, moves=base["moves"][:-1], fen=truncated.fen(),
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

    # Registered clock forfeits (scripts/match.py: the flagged side records <= 0, the winner > 0).
    info = expect_accept("clock forfeit by the side to move replays", clock_record())
    assert info["termination"] == "CLOCK_FORFEIT_B", info
    expect_accept("clock forfeit with a negative loser clock replays",
                  clock_record(clock_ms_at_end={"w": 4012, "b": -1130}))
    white_rec = clock_record(start=("e2e4", "e7e5"), result="0-1",
                             clock_ms_at_end={"w": -5, "b": 1200})
    info = expect_accept("clock forfeit with white losing replays", white_rec)
    assert info["termination"] == "CLOCK_FORFEIT_W", info
    expect_reject("clock forfeit whose flagged side keeps a remainder is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": 250}),
                  "contradicts the harness semantics")
    expect_reject("clock forfeit whose winner's clock is exhausted is rejected",
                  clock_record(clock_ms_at_end={"w": 0, "b": 0}), "contradicts the harness semantics")
    expect_reject("clock forfeit awarding the game to the flagged side is rejected",
                  clock_record(result="0-1"), "means 1-0")
    expect_reject("clock forfeit without a usable clock is rejected",
                  clock_record(clock_ms_at_end=None), "no usable clock_ms_at_end")
    expect_reject("clock forfeit with extra clock keys is rejected",
                  clock_record(clock_ms_at_end={"w": 4012, "b": 0, "x": 1}),
                  "no usable clock_ms_at_end")
    expect_reject("clock forfeit with a non-numeric clock is rejected",
                  clock_record(clock_ms_at_end={"w": "4012", "b": 0}), "is not a number")
    expect_reject("flag claimed on a rules-decided position is rejected",
                  dict(base, reason="flag",
                       clock_ms_at_end={"w": 0, "b": 5000} if base["result"] == "0-1"
                       else {"w": 5000, "b": 0}),
                  "already decided by the rules")

    # Reason integrity.
    expect_reject("unknown ending reason on a counted record is rejected",
                  dict(base, reason="adjudicated"), "not a registered ending reason")
    expect_reject("missing ending reason on a counted record is rejected",
                  dict(base, reason=None), "not a registered ending reason")
    expect_reject("reason contradicting the replayed termination is rejected",
                  dict(base, reason="checkmate") if base["result"] == "1/2-1/2"
                  else dict(base, reason="stalemate"), "ended by")

    # ---- committed evidence present on this branch -----------------------------
    flag_heavy = os.path.join(REPO, "benches", "evidence", "control", "flawless-self", "games.jsonl")
    if os.path.exists(flag_heavy):
        report = rv.verify_evidence_file(flag_heavy, "committed/control-flawless-self")
        assert report["counted_replayed"] == 240, report
        assert sum(v for k, v in report["terminations"].items()
                   if k.startswith("CLOCK_FORFEIT")) >= 100, report
        print(f"PASS committed flag-heavy control replays ({report['counted_replayed']} games, "
              f"terminations {report['terminations']})")
        with open(flag_heavy, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        target = next(i for i, r in enumerate(rows)
                      if r.get("counted") and r.get("reason") == "flag")
        rows[target]["result"] = "0-1" if rows[target]["result"] == "1-0" else "1-0"
        with tempfile.TemporaryDirectory() as tmp:
            tampered = os.path.join(tmp, "games.jsonl")
            write_jsonl(tampered, rows)
            try:
                rv.verify_evidence_file(tampered, "tampered-flag")
            except rv.ReplayError as exc:
                assert "clock forfeit of side" in str(exc), exc
                print("PASS a flipped result on a committed flag game is rejected")
            else:
                raise AssertionError("a tampered flag result must be rejected")

    committed = os.path.join(REPO, "benches", "evidence", "screening-2", "topple-0.1.1", "games.jsonl")
    if os.path.exists(committed):
        report = rv.verify_evidence_file(committed, "committed/screening-2/topple-0.1.1")
        assert report["counted_replayed"] == 120, report
        print(f"PASS committed screening-2/topple-0.1.1 replays ({report['counted_replayed']} games)")
        with open(committed, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        target = next(i for i, r in enumerate(rows)
                      if r.get("counted") and r.get("result") == "1/2-1/2")
        rows[target]["result"] = "1-0"
        with tempfile.TemporaryDirectory() as tmp:
            tampered = os.path.join(tmp, "games.jsonl")
            write_jsonl(tampered, rows)
            try:
                rv.verify_evidence_file(tampered, "tampered")
            except rv.ReplayError as exc:
                assert "replay proves" in str(exc), exc
                print("PASS a drawn committed game flipped to 1-0 is rejected by replay")
            else:
                raise AssertionError("a tampered result must be rejected by replay")

    # File-level behaviour.
    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good.jsonl")
        write_jsonl(good, [base, dict(base, counted=False, result="*", moves=["e2e4"], move_count=1)])
        report = rv.verify_evidence_file(good, "fixture/good")
        assert report["counted_replayed"] == 1, report
        print("PASS uncounted records are skipped, counted ones replayed")

        none_counted = os.path.join(tmp, "none.jsonl")
        write_jsonl(none_counted, [dict(base, counted=False, result="*",
                                        reason="move_cap_unadjudicated")])
        try:
            rv.verify_evidence_file(none_counted, "fixture/none")
        except rv.ReplayError as exc:
            assert "no counted" in str(exc), exc
            print("PASS a file with no counted records fails closed")
        else:
            raise AssertionError("an all-uncounted file must fail closed")

        hidden = os.path.join(tmp, "hidden.jsonl")
        write_jsonl(hidden, [base, dict(base, counted=False)])
        try:
            rv.verify_evidence_file(hidden, "fixture/hidden")
        except rv.ReplayError as exc:
            assert "uncounted non-error attempt" in str(exc), exc
            print("PASS a scored game hidden behind counted=false is rejected")
        else:
            raise AssertionError("an unscored attempt carrying a result must fail closed")

        forfeited = os.path.join(tmp, "forfeited.jsonl")
        write_jsonl(forfeited, [base, dict(base, counted=False, engine_error=True,
                                           error_side="black", result="1-0",
                                           reason="illegal_move")])
        report = rv.verify_evidence_file(forfeited, "fixture/forfeited")
        assert report["counted_replayed"] == 1, report
        print("PASS an engine-error forfeit attempt stays uncounted without failing the audit")

    # The audit must be fail-closed on import: no python-chess, no gate.
    env = dict(os.environ)
    env["PYTHONPATH"] = HERE
    probe = subprocess.run(
        [sys.executable, "-c", "import sys; sys.modules['chess'] = None; import replay_verify"],
        cwd=HERE, env=env, capture_output=True, text=True,
    )
    assert probe.returncode != 0 and "python-chess is required" in (probe.stdout + probe.stderr), (
        probe.returncode, probe.stdout, probe.stderr)
    print("PASS a missing rules oracle aborts instead of downgrading the gate")

    print("\nall replay_verify checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
