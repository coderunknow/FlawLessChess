#!/usr/bin/env python3
"""Regression suite: `fuzz_legal_differential.py` must only emit reachable positions.

Run: python3 scripts/test_fuzz_legal_corpus.py   (no pytest required)

Why this exists (2026-12-10). The placement half of the legal-move differential used to build
random boards and hand them to python-chess as if they were positions. Random material regularly
produces boards that no legal game can reach -- the side NOT to move standing in check, or more
material than the pawn count allows -- and python-chess reports those as `IMPOSSIBLE_CHECK` /
`TOO_MUCH_MATERIAL`. The harness classified the engine's (correct) answer as
`engine-accepts-oracle-invalid` and the suite failed on positions that are simply not chess:

    MISMATCH ('engine-accepts-oracle-invalid', '2R5/1Bn2qpB/... w - - 0 1',
              <Status.IMPOSSIBLE_CHECK: 128>)

That made the suite's result depend on the random seed rather than on the engine. A differential
harness that can fail on its own fixture generator cannot gate anything.

The suite checks three properties, all deterministic:

  A. the harness carries both guards (a collided-king skip and the STATUS_VALID filter) -- a
     static check, so a later edit that drops them is caught;
  B. the placement generator, reproduced from the harness's own constants, emits only
     STATUS_VALID boards;
  C. the harness passes end to end on several seeds with zero mismatches and a non-trivial number
     of comparisons against the real release binary.

(C) is the one that would have caught the original defect, and it is why the check is not just a
string match on the source.
"""

from __future__ import annotations

import os
import random
import re
import subprocess
import sys
from pathlib import Path

import chess

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS = REPO_ROOT / "scripts" / "fuzz_legal_differential.py"
SEEDS = (1, 2, 3)
GAMES = 40

failures = 0


def check(ok: bool, label: str, detail: str = "") -> None:
    global failures
    if ok:
        print(f"ok   {label}")
    else:
        failures += 1
        print(f"FAIL {label}" + (f": {detail}" if detail else ""))


def placement_corpus(seed: int, count: int) -> tuple[int, int]:
    """Reproduce the harness's placement generator and count unreachable boards it would emit.

    The construction mirrors `fuzz_legal_differential.py` (same constants, same RNG call order
    for the placement loop). Divergence from the real script would surface in (C), so this stays
    a check of the invariant rather than a second harness.
    """
    rnd = random.Random(seed)
    pieces = "PNBRQpnbrq"
    emitted = unreachable = 0
    for _ in range(count):
        board = chess.Board(None)
        board.set_piece_at(rnd.randrange(64), chess.Piece(chess.KING, chess.WHITE))
        k = rnd.randrange(64)
        if board.piece_at(k) is None:
            board.set_piece_at(k, chess.Piece(chess.KING, chess.BLACK))
        for _ in range(rnd.randint(0, 60)):
            sq = rnd.randrange(64)
            if board.piece_at(sq) is None:
                ch = rnd.choice(pieces)
                pt = {
                    "p": chess.PAWN,
                    "n": chess.KNIGHT,
                    "b": chess.BISHOP,
                    "r": chess.ROOK,
                    "q": chess.QUEEN,
                }[ch.lower()]
                if pt == chess.PAWN and chess.square_rank(sq) in (0, 7):
                    continue
                color = chess.WHITE if ch.isupper() else chess.BLACK
                board.set_piece_at(sq, chess.Piece(pt, color))
        board.turn = rnd.choice([chess.WHITE, chess.BLACK])
        board.castling_rights = chess.BB_EMPTY
        board.ep_square = None
        if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
            continue
        if board.status() != chess.STATUS_VALID:
            continue
        emitted += 1
        if chess.Board(board.fen()).status() != chess.STATUS_VALID:
            unreachable += 1
    return emitted, unreachable


def main() -> int:
    engine = os.environ.get("FLAWLESS_ENGINE", str(REPO_ROOT / "target" / "release" / "flawless"))
    source = HARNESS.read_text(encoding="utf-8")

    check(
        "board.king(chess.WHITE) is None or board.king(chess.BLACK) is None" in source,
        "the generator skips king-collided placements instead of crashing on them",
    )
    check(
        "if board.status() != chess.STATUS_VALID:" in source,
        "the generator filters placements through the python-chess STATUS_VALID oracle",
    )

    emitted, unreachable = placement_corpus(1, GAMES * 20)
    check(emitted > 100, "the generator still emits a non-trivial corpus", f"emitted={emitted}")
    check(
        unreachable == 0,
        "every emitted placement is a position python-chess calls valid",
        f"unreachable={unreachable} of {emitted}",
    )

    if not Path(engine).is_file():
        check(False, "harness end to end", f"engine {engine} is not built")
        print(f"\n{failures} failed")
        return 1

    for seed in SEEDS:
        proc = subprocess.run(
            [sys.executable, str(HARNESS), str(seed), str(GAMES)],
            cwd=REPO_ROOT,
            env={**os.environ, "FLAWLESS_ENGINE": engine},
            capture_output=True,
            text=True,
            timeout=1800,
        )
        compare = re.search(r"checked=(\d+) agree=(\d+)", proc.stdout)
        tail = (proc.stdout.strip().splitlines() or [""])[-1]
        check(
            proc.returncode == 0 and compare is not None and compare.group(1) == compare.group(2),
            f"seed {seed}: the differential passes end to end",
            tail,
        )
        check(
            compare is not None and int(compare.group(1)) > 1000,
            f"seed {seed}: a non-trivial number of positions was compared",
            compare.group(0) if compare else "no 'checked=' line",
        )

    print(f"\n{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
