#!/usr/bin/env python3
"""Regression suite for the PGN reader (`flawless pgn`, src/pgn.rs).

Run: python3 scripts/test_pgn_reader.py   (no pytest required)

The reader is an oracle-checked feature: python-chess generates random legal games, the suite
writes them as PGN (with move numbers, comments, NAGs and result tokens), and the engine's
reported final FEN must equal python-chess's final FEN exactly. It also pins the parser's
robustness (variations, multiple games, FEN headers, headerless input, stdin) and its failure
mode (a corrupted SAN token is an error, never a silent skip).

The engine binary is taken from $FLAWLESS_ENGINE or target/release/flawless.
"""

from __future__ import annotations

import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import chess

REPO_ROOT = Path(__file__).resolve().parent.parent
SEEDS = (1, 2, 3, 4)
GAMES_PER_SEED = 25
MIN_GAMES = 50
TOTAL = len(SEEDS) * GAMES_PER_SEED

failures = 0


def check(ok: bool, label: str, detail: str = "") -> None:
    global failures
    if ok:
        print(f"ok   {label}")
    else:
        failures += 1
        print(f"FAIL {label}" + (f": {detail}" if detail else ""))


def run_pgn(path: str | None, stdin_text: str | None) -> subprocess.CompletedProcess:
    engine = os.environ.get("FLAWLESS_ENGINE", str(REPO_ROOT / "target" / "release" / "flawless"))
    args = [engine, "pgn"]
    if path is not None:
        args.append(path)
    else:
        args.append("-")
    return subprocess.run(
        args,
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=600,
    )


def random_game_pgn(rng: random.Random) -> tuple[str, str]:
    """A random legal game as PGN text plus python-chess's final FEN."""
    board = chess.Board()
    sans: list[str] = []
    # 10..60 plies, stopping early on a terminal position.
    for _ in range(rng.randint(10, 60)):
        if board.is_game_over():
            break
        mv = rng.choice(list(board.legal_moves))
        sans.append(board.san(mv))
        board.push(mv)
    if board.is_checkmate():
        result = "1-0" if board.turn == chess.BLACK else "0-1"
    elif board.is_stalemate() or board.is_insufficient_material() or board.can_claim_fifty_moves():
        result = "1/2-1/2"
    else:
        result = "*"
    lines = ['[Event "random"]', '[Site "python-chess"]', f'[Result "{result}"]', ""]
    # Render with move numbers, a comment on one move and a NAG on another.
    text = ""
    for i, san in enumerate(sans):
        if i % 2 == 0:
            text += f"{i // 2 + 1}. "
        text += san
        if i == 2:
            text += " {a random comment}"
        if i == 3:
            text += " $1"
        text += " "
    text += result
    lines.append(text)
    return "\n".join(lines) + "\n", board.fen()


def final_fen(proc: subprocess.CompletedProcess) -> str | None:
    for line in proc.stdout.splitlines():
        if line.startswith("final: "):
            return line[len("final: "):].strip()
    return None


def main() -> int:
    engine = os.environ.get("FLAWLESS_ENGINE", str(REPO_ROOT / "target" / "release" / "flawless"))
    if not Path(engine).is_file():
        check(False, "engine binary present", engine)
        print(f"\n{failures} failed")
        return 1

    checked = 0
    for seed in SEEDS:
        rng = random.Random(seed)
        for g in range(GAMES_PER_SEED):
            pgn, want = random_game_pgn(rng)
            with tempfile.NamedTemporaryFile("w", suffix=".pgn", delete=False) as fh:
                fh.write(pgn)
                path = fh.name
            try:
                proc = run_pgn(path, None)
            finally:
                os.unlink(path)
            got = final_fen(proc)
            ok = proc.returncode == 0 and got == want
            checked += ok
            if not ok:
                check(
                    False,
                    f"seed {seed} game {g}: final FEN matches python-chess",
                    f"rc={proc.returncode} got={got!r} want={want!r} stderr={proc.stderr[-200:]!r}",
                )
    check(checked >= MIN_GAMES, "a non-trivial number of random games replayed", f"n={checked}")
    check(checked == TOTAL, "every random game replayed exactly", f"{checked}/{TOTAL}")

    # A hand-written game with a variation, NAGs and a result.
    sample = (
        '[Event "Test"]\n[Result "1-0"]\n\n'
        "1. e4 {king pawn} e5 (1... c5 2. Nf3) 2. Nf3 Nc6 3. Bb5 a6 $1 "
        "4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 1-0\n"
    )
    want = "r1bq1rk1/2pnbppp/p2p1n2/1p2p3/3PP3/1BP2N1P/PP3PP1/RNBQR1K1 w - - 1 11"
    with tempfile.NamedTemporaryFile("w", suffix=".pgn", delete=False) as fh:
        fh.write(sample)
        path = fh.name
    try:
        proc = run_pgn(path, None)
    finally:
        os.unlink(path)
    check(
        proc.returncode == 0 and final_fen(proc) == want,
        "comments, variations and NAGs are stripped and the main line replays",
        f"rc={proc.returncode} got={final_fen(proc)!r}",
    )

    # Multiple games in one file.
    two = '[Event "A"]\n\n1. e4 e5 1-0\n[Event "B"]\n\n1. d4 d5 0-1\n'
    finals = []
    with tempfile.NamedTemporaryFile("w", suffix=".pgn", delete=False) as fh:
        fh.write(two)
        path = fh.name
    try:
        proc = run_pgn(path, None)
    finally:
        os.unlink(path)
    finals = [l for l in proc.stdout.splitlines() if l.startswith("final: ")]
    check(
        proc.returncode == 0 and len(finals) == 2,
        "two games in one file are both replayed",
        f"rc={proc.returncode} finals={finals}",
    )

    # A FEN header starts the replay from that position.
    fen_pgn = '[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n\n1. Kb1 0-1\n'
    proc = run_pgn(None, fen_pgn)
    check(
        proc.returncode == 0
        and final_fen(proc) == "8/8/8/8/8/8/8/1K5k b - - 1 1",
        "a FEN header sets the start position",
        f"rc={proc.returncode} got={final_fen(proc)!r}",
    )

    # Headerless movetext is accepted.
    proc = run_pgn(None, "1. e4 e5 2. Nf3 1-0\n")
    check(
        proc.returncode == 0
        and final_fen(proc) == "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
        "headerless movetext is one game",
        f"rc={proc.returncode} got={final_fen(proc)!r}",
    )

    # `;` line comments (after a move and on their own line) are stripped; a `;` inside a
    # `{}` comment is text, not a line-comment start.
    semi = "1. e4 e5 ; line comment\n; whole-line comment\n2. Nf3 { a ; b } Nc6 1-0\n"
    proc = run_pgn(None, semi)
    check(
        proc.returncode == 0
        and final_fen(proc) == "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
        "semicolon line comments are stripped and a semicolon inside braces is kept",
        f"rc={proc.returncode} got={final_fen(proc)!r} stderr={proc.stderr[-200:]!r}",
    )

    # A corrupted SAN token is an error (exit 1), never a silent skip.
    proc = run_pgn(None, "1. e4 e5 2. Ke3 1-0\n")
    check(
        proc.returncode == 1 and "Ke3" in proc.stderr and "final:" not in proc.stdout,
        "an illegal SAN token fails loudly",
        f"rc={proc.returncode} stderr={proc.stderr[-200:]!r}",
    )

    print(f"\n{failures} failed")
    return 1 if failures else 0



if __name__ == "__main__":
    sys.exit(main())
