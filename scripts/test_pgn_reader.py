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

import json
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


def run_pgn(
    path: str | None,
    stdin_text: str | None,
    options: tuple[str, ...] = (),
) -> subprocess.CompletedProcess:
    binary = "flawless.exe" if os.name == "nt" else "flawless"
    engine = os.environ.get("FLAWLESS_ENGINE", str(REPO_ROOT / "target" / "release" / binary))
    args = [engine, "pgn", *options]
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
    binary = "flawless.exe" if os.name == "nt" else "flawless"
    engine = os.environ.get("FLAWLESS_ENGINE", str(REPO_ROOT / "target" / "release" / binary))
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

    # Text output must number moves from a custom FEN's side/fullmove fields, not restart at 1.
    black_to_move_fen = "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 42"
    black_to_move = chess.Board(black_to_move_fen)
    black_to_move.push_san("O-O")
    black_to_move.push_san("Ke2")
    black_to_move.push_san("Rf7")
    black_pgn = f'[FEN "{black_to_move_fen}"]\n\n42... O-O 43. Ke2 Rf7 *\n'
    proc = run_pgn(None, black_pgn)
    check(
        proc.returncode == 0
        and "moves: 42... O-O 43. Ke2 Rf7" in proc.stdout
        and final_fen(proc) == black_to_move.fen(),
        "text output preserves black-to-move FEN numbering",
        f"rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr[-200:]!r}",
    )
    zero_fullmove_fen = "8/8/8/8/8/8/8/K6k w - - 0 0"
    zero_fullmove_pgn = f'[FEN "{zero_fullmove_fen}"]\n\n*\n'
    proc = run_pgn(None, zero_fullmove_pgn)
    check(
        proc.returncode == 1
        and "final:" not in proc.stdout
        and "fullmove number must be at least 1" in proc.stderr,
        "a PGN FEN header with fullmove number zero fails closed",
        f"rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr[-200:]!r}",
    )
    white_to_move_fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 42"
    white_to_move = chess.Board(white_to_move_fen)
    white_to_move.push_san("O-O")
    white_pgn = f'[FEN "{white_to_move_fen}"]\n\n42. O-O *\n'
    proc = run_pgn(None, white_pgn)
    check(
        proc.returncode == 0
        and "moves: 42. O-O" in proc.stdout
        and final_fen(proc) == white_to_move.fen(),
        "text output preserves the FEN fullmove number for White",
        f"rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr[-200:]!r}",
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

    # A tag-looking line inside a multiline comment is comment text, not a new game.
    comment_tag = (
        '[Event "outer"]\n\n1. e4 {comment starts\n'
        '[Event "inside comment"]\n[Result "0-1"]\n\n'
        'still comment} e5 1-0\n'
    )
    proc = run_pgn(None, comment_tag)
    check(
        proc.returncode == 0
        and sum(line.startswith("game ") for line in proc.stdout.splitlines()) == 1
        and '[Event "outer"]' in proc.stdout
        and "inside comment" not in proc.stdout
        and final_fen(proc) == "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "header-like lines in multiline comments do not split the game",
        f"rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr[-200:]!r}",
    )

    # SAN must disambiguate all three legal knights, including same-file alternatives.
    knights_fen = "7k/8/2N5/8/8/1N6/2N5/K7 w - - 0 1"
    knights = chess.Board(knights_fen)
    expected_knights = knights.copy()
    expected_knights.push_san("N2d4")
    proc = run_pgn(
        None,
        f'[FEN "{knights_fen}"]\n\n1. N2d4 *\n',
        ("--format", "json"),
    )
    try:
        knight_record = json.loads(proc.stdout)
    except json.JSONDecodeError:
        knight_record = {}
    check(
        proc.returncode == 0
        and knight_record.get("moves_uci") == ["c2d4"]
        and knight_record.get("final_fen") == expected_knights.fen(),
        "three-knight SAN disambiguation replays the selected origin",
        f"rc={proc.returncode} record={knight_record!r} stderr={proc.stderr[-200:]!r}",
    )
    ambiguous = run_pgn(None, f'[FEN "{knights_fen}"]\n\n1. Ncd4 *\n')
    check(
        ambiguous.returncode == 1 and "Ncd4" in ambiguous.stderr,
        "a file-only SAN that remains ambiguous is rejected",
        f"rc={ambiguous.returncode} stderr={ambiguous.stderr[-200:]!r}",
    )

    # Malformed structure, header escapes, NAGs, move numbers and post-result tokens fail closed.
    for pgn, reason in (
        ("1. e4 {unfinished", "unterminated brace comment"),
        ("1. e4 (1... c5", "unterminated variation"),
        ("1. e4 ) e5", "unmatched closing variation"),
        (r'[Event "bad"quote"]' + "\n\n1. e4 1-0", "malformed header"),
        (r'[Event "bad\q"]' + "\n\n1. e4 1-0", "malformed header"),
        ("1. e4 1-0 e5", "game-result"),
        ("1. e4 1-0 0-1", "game-result"),
        ("1. e4 $ 1-0", "annotation glyph"),
        ("1. e4 $256 1-0", "annotation glyph"),
        ("1.. e4 1-0", "periods"),
        ("12 e4 1-0", "move number"),
    ):
        proc = run_pgn(None, pgn)
        check(
            proc.returncode == 1 and reason in proc.stderr and not proc.stdout.strip(),
            f"malformed PGN is rejected ({reason})",
            f"rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr[-200:]!r}",
        )

    # `--format uci` exports a complete, legal UCI position command for every game.
    uci_pgn = '[Event "line"]\n\n1. e4 e5 (1... c5) 2. Nf3 Nc6 1-0\n'
    proc = run_pgn(None, uci_pgn, ("--format", "uci"))
    want_command = "position startpos moves e2e4 e7e5 g1f3 b8c6"
    board = chess.Board()
    for token in want_command.split()[3:]:
        board.push_uci(token)
    check(
        proc.returncode == 0
        and proc.stdout.strip() == want_command
        and board.fen() == "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
        "UCI export omits variations and reconstructs the main line",
        f"rc={proc.returncode} output={proc.stdout.strip()!r} stderr={proc.stderr[-200:]!r}",
    )
    fen_command = "position fen 8/8/8/8/8/8/8/K6k w - - 0 1 moves a1b1"
    proc = run_pgn(None, fen_pgn, ("--format=uci",))
    check(
        proc.returncode == 0 and proc.stdout.strip() == fen_command,
        "UCI export preserves a custom FEN start position",
        f"rc={proc.returncode} output={proc.stdout.strip()!r}",
    )

    # Exported `position` commands must fit the same 64 KiB input limit enforced by UCI. This
    # reversible knight cycle produces a valid 65,543-byte command (seven bytes over the limit).
    cycle_tokens: list[str] = []
    for cycle in range(3276):
        first_move_number = 2 * cycle + 1
        cycle_tokens.extend(
            (f"{first_move_number}.", "Nf3", "Nf6", f"{first_move_number + 1}.", "Ng1", "Ng8")
        )
    long_pgn = " ".join(cycle_tokens) + "\n"
    for output_format in ("uci", "json"):
        proc = run_pgn(None, long_pgn, ("--format", output_format))
        check(
            proc.returncode == 1
            and not proc.stdout.strip()
            and "position command is 65543 bytes" in proc.stderr
            and "UCI input limit is 65536 bytes" in proc.stderr,
            f"oversized {output_format.upper()} export is rejected at the UCI line limit",
            f"rc={proc.returncode} stdout_len={len(proc.stdout)} stderr={proc.stderr[-200:]!r}",
        )

    # JSONL preserves duplicate/order-capable headers and escapes JSON control characters.
    json_pgn = '[Event "quote \\\" and \\\\ café\tcontrol"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
    json_pgn += '[Event "headerless result"]\n\n1. d4 d5\n'
    proc = run_pgn(None, json_pgn, ("--format", "json"))
    try:
        records = [json.loads(line) for line in proc.stdout.splitlines()]
    except json.JSONDecodeError as exc:
        records = []
        detail = f"invalid JSONL: {exc}; stdout={proc.stdout!r}"
    else:
        detail = f"rc={proc.returncode} records={records!r}"
    check(
        proc.returncode == 0
        and len(records) == 2
        and records[0]["schema_version"] == 1
        and records[0]["headers"][0]["value"] == 'quote " and \\ café\tcontrol'
        and records[0]["moves_uci"] == ["e2e4", "e7e5"]
        and records[0]["position_command"] == "position startpos moves e2e4 e7e5"
        and records[0]["final_fen"] == "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
        and records[1]["result"] is None,
        "JSONL is valid, escaped, and contains replayable per-game data",
        detail,
    )

    bad_format = run_pgn(None, "1. e4 1-0\n", ("--format", "xml"))
    check(
        bad_format.returncode == 2 and "unsupported output format" in bad_format.stderr,
        "unknown PGN output formats fail with usage status",
        f"rc={bad_format.returncode} stderr={bad_format.stderr[-200:]!r}",
    )

    print(f"\n{failures} failed")
    return 1 if failures else 0



if __name__ == "__main__":
    sys.exit(main())
