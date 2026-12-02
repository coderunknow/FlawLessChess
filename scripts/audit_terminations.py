#!/usr/bin/env python3
"""Independent audit of every committed game's termination and result.

`verify_evidence.py` already replays the moves of canonical evidence and checks
the opening book, the hashes, the provenance and the seating. This audit asks a
different and narrower question, over *every* committed evidence file rather
than the canonical ones:

  * for each non-flag record, does an independent replay (python-chess) end in
    the termination the record claims?
  * does the recorded result agree with that ending (checkmate awards the win
    to the side that delivered it; draws must be recorded as draws)?
  * for each `flag` record, is the side that lost actually out of time, and is
    the winner never out of time?

The `flag` rule is not replayed by chess rules -- a clock is not in the move
list -- but it is still checkable against the record's own `clock_ms_at_end`:
a flag can only be a loss for a side whose clock reached zero. That invariant
is what the campaign's evidence has been checked against here, and it is the
one an inverted or fabricated clock table would break.

Exit status is 0 only when every record agrees. This script writes nothing.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter

import chess

TERMINATIONS = {
    chess.Termination.CHECKMATE: "checkmate",
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient_material",
    chess.Termination.THREEFOLD_REPETITION: "threefold_repetition",
    chess.Termination.FIFTY_MOVES: "fifty_moves",
    chess.Termination.SEVENTYFIVE_MOVES: "seventyfive_moves",
}
WINNER_OF = {"1-0": "w", "0-1": "b"}
LOSER_OF = {"1-0": "b", "0-1": "w"}


def audit_file(path: str) -> tuple[Counter, list[str]]:
    counts: Counter = Counter()
    problems: list[str] = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if not rec.get("counted"):
                continue
            reason = rec.get("reason")
            result = rec.get("result")
            where = f"{path}:{lineno}"
            counts[reason] += 1

            if reason == "flag":
                clock = rec.get("clock_ms_at_end") or {}
                if result not in WINNER_OF:
                    problems.append(f"{where}: flag recorded as {result!r}")
                    continue
                winner, loser = WINNER_OF[result], LOSER_OF[result]
                if winner not in clock or loser not in clock:
                    problems.append(f"{where}: flag record has no clock for both sides")
                    continue
                if clock[loser] > 0:
                    problems.append(
                        f"{where}: {loser} lost on time with {clock[loser]} ms left")
                if clock[winner] <= 0:
                    problems.append(
                        f"{where}: {winner} won on time with {clock[winner]} ms")
                continue

            board = chess.Board()
            try:
                for uci in rec["moves"]:
                    board.push_uci(uci)
            except Exception as exc:  # noqa: BLE001 - any failure is a finding
                problems.append(f"{where}: illegal move in replay: {exc}")
                continue
            outcome = board.outcome(claim_draw=True)
            termination = TERMINATIONS.get(outcome.termination) if outcome else None
            if termination != reason:
                problems.append(
                    f"{where}: reason {reason!r} but the replay ends by {termination!r}")
            if reason == "checkmate":
                # After a mate it is the MATED side's turn, so the winner is
                # the other colour. (Fool's mate ends with WHITE to move and
                # black having delivered mate, so turn == WHITE means 0-1.)
                expected = "0-1" if board.turn == chess.WHITE else "1-0"
                if result != expected:
                    problems.append(
                        f"{where}: checkmate recorded {result!r}, replay says {expected!r}")
            elif result != "1/2-1/2":
                problems.append(f"{where}: {reason} recorded as {result!r}")
    return counts, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default="benches/evidence",
                    help="evidence root to walk (default: benches/evidence)")
    ap.add_argument("--quiet", action="store_true", help="print only the summary")
    args = ap.parse_args(argv)

    paths = sorted(glob.glob(os.path.join(args.root, "**", "games.jsonl"),
                             recursive=True))
    if not paths:
        print(f"no games.jsonl under {args.root!r}", file=sys.stderr)
        return 2
    totals: Counter = Counter()
    all_problems: list[str] = []
    for path in paths:
        counts, problems = audit_file(path)
        totals.update(counts)
        all_problems.extend(problems)
        if problems and not args.quiet:
            for line in problems:
                print(f"PROBLEM {line}")

    print(f"files={len(paths)} counted={sum(totals.values())} "
          f"problems={len(all_problems)}")
    print("reasons: " + " ".join(f"{k}={v}" for k, v in sorted(totals.items())))
    return 1 if all_problems else 0


if __name__ == "__main__":
    sys.exit(main())
