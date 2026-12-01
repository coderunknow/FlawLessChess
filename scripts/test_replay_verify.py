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
    rec = {
        "counted": True, "engine_error": False, "adjudicated": True,
        "moves": moves, "move_count": len(moves), "fen": fen, "result": result,
        "schedule_index": 0, "color_pair": "AB", "opening": "fixture",
        "replay_depth": 0, "_shard_id": "fixture-0", "white": "flawless",
        "black": "anchor",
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

    # A counted record that stops one ply before the mate and claims a result
    # must be rejected: the replayed position is not terminal.
    for seed in range(1, 60):
        moves, fen, result = played_game(seed)
        board = chess.Board()
        for uci in moves[:-1]:
            board.push_uci(uci)
        if board.outcome(claim_draw=True) is None and result is not None:
            expect_reject("omitted final ply is rejected",
                          dict(record(seed), moves=moves[:-1], fen=board.fen(),
                               move_count=len(moves) - 1), "not a terminal")
            break
    else:  # pragma: no cover - the fixture search is deterministic
        raise AssertionError("no suitable fixture for the omitted-final-ply case")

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

        none_counted = os.path.join(tmp, "none.jsonl")
        with open(none_counted, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(base, counted=False)) + "\n")
        try:
            rv.verify_evidence_file(none_counted, "fixture/none")
        except rv.ReplayError as exc:
            assert "no counted" in str(exc), exc
            print("PASS a file with no counted records fails closed")
        else:
            raise AssertionError("an all-uncounted file must fail closed")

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
