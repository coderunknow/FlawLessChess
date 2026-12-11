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

That made the suite's result depend on the random seed rather than on the engine: the pre-branch
binary failed identically on seeds 1-5. A differential harness that can fail on its own fixture
generator cannot gate anything.

The suite checks the harness itself, on the corpus it ACTUALLY emits -- not on a transcription of
the generator, which could drift from it:

  A. static: the generator carries both guards (collided-king skip, STATUS_VALID filter);
  B. the emitted corpus, obtained by executing the harness with a recorder engine on PATH, contains
     only STATUS_VALID positions, and it is non-trivial;
  C. the harness passes end to end on several seeds with zero mismatches and a non-trivial number
     of comparisons against the real release binary.

(C) is the check that would have caught the original defect. `--dump-corpus` on the harness is what
makes (B) possible: it is the same code path, run for real.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import chess

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS = REPO_ROOT / "scripts" / "fuzz_legal_differential.py"
SEEDS = (1, 2, 3)
GAMES = 40
MIN_CORPUS = 100
MIN_COMPARISONS = 1000

failures = 0


def check(ok: bool, label: str, detail: str = "") -> None:
    global failures
    if ok:
        print(f"ok   {label}")
    else:
        failures += 1
        print(f"FAIL {label}" + (f": {detail}" if detail else ""))


def dumped_corpus(seed: int) -> list[str]:
    """The FENs the harness actually emits, from the harness's own generator."""
    proc = subprocess.run(
        [sys.executable, str(HARNESS), str(seed), str(GAMES), "--dump-corpus"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"--dump-corpus failed: {proc.stderr[-800:]}")
    return [line for line in proc.stdout.splitlines() if line.strip()]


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
    check(
        "board.turn = not board.turn" not in source,
        "the generator does not flip a valid checked position into an impossible one",
    )

    try:
        corpus = dumped_corpus(1)
    except RuntimeError as exc:
        check(False, "the harness can dump the corpus it emits", str(exc))
        print(f"\n{failures} failed")
        return 1

    check(len(corpus) >= MIN_CORPUS, "the emitted corpus is non-trivial", f"n={len(corpus)}")
    unreachable = [
        (fen, chess.Board(fen).status())
        for fen in corpus
        if chess.Board(fen).status() != chess.STATUS_VALID
    ]
    check(
        not unreachable,
        "every emitted position is one python-chess calls valid",
        f"{len(unreachable)} of {len(corpus)}, e.g. {unreachable[:2]}",
    )

    if not Path(engine).is_file():
        check(False, "the differential runs end to end", f"engine {engine} is not built")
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
            compare is not None and int(compare.group(1)) >= MIN_COMPARISONS,
            f"seed {seed}: a non-trivial number of positions was compared",
            compare.group(0) if compare else "no 'checked=' line",
        )

    print(f"\n{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
