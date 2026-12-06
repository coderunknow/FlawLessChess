#!/usr/bin/env python3
"""Phase-4 fixed-time replay of the 2026-12-06 failure positions.

For each failure position (derived from `games.pgn` at an exact ply, so the FENs
can never drift from the evidence), runs `go movetime` on the built engine in two
configurations:

  candidate = shipped default (king_attack ON + adaptive time management)
  ablate    = same binary, FLAWLESS_ABLATE=king_attack (eval term reverted; this
              also restores the pre-change fixed-depth bench signature exactly)

Fixed-time (not fixed-depth) because the collapses happened under a clock: the
question is what the engine plays with ~2 s of thought — the think budget the
engine actually had in the critical phase of hjuZPsZx.
"""
import io
import os
import subprocess
import sys

import chess.pgn

ENGINE = sys.argv[1] if len(sys.argv) > 1 else "./target/release/flawless"
MOVETIME = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
HERE = os.path.dirname(os.path.abspath(__file__))
PGN = os.path.join(HERE, "games.pgn")

# (game index in games.pgn, ply 1-based, label) — labels follow
# phase1-findings.md / phase2-root-causes.md numbering.
POSITIONS = [
    (1, 57, "SQYGYC2X after 29.Qh3 (Black to move; the game played Rh4??)"),
    (1, 58, "SQYGYC2X after 29...Rh4 (White to move; mate-in-7 available)"),
    (1, 56, "SQYGYC2X before 29.Qh3 (White to move; engine endorsed at d14/15)"),
    (0, 76, "hjuZPsZx after 38...Rxd2?? (White to move; 39.Kb1! refutes)"),
    (0, 78, "hjuZPsZx after 39...Rd2 (White to move; 40.Qe1 forced)"),
    (0, 66, "hjuZPsZx after 33...Rc2 (White to move; the activity bleed)"),
]


def fen_after(game, ply):
    board = game.board()
    for i, move in enumerate(game.mainline_moves(), 1):
        board.push(move)
        if i == ply:
            return board.fen()
    raise SystemExit(f"ply {ply} not in game")


def run(fen, env):
    menv = dict(os.environ)
    menv.update(env)
    p = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, env=menv, bufsize=1)
    p.stdin.write("uci\nsetoption name Threads value 1\nisready\n")
    p.stdin.write(f"position fen {fen}\n")
    p.stdin.write(f"go movetime {MOVETIME}\n")
    p.stdin.flush()
    best, info = "?", ""
    while True:
        line = p.stdout.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith("info depth"):
            info = line
        if line.startswith("bestmove"):
            best = line
            break
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait(timeout=30)
    return best, info


games = []
pgn_text = open(PGN).read()
while True:
    g = chess.pgn.read_game(io.StringIO(pgn_text))
    if g is None:
        break
    games.append(g)
    # advance past this game
    idx = pgn_text.find("[Event ", 1)
    pgn_text = pgn_text[idx:] if idx > 0 else ""

print(f"engine={ENGINE} movetime={MOVETIME}ms")
for gi, ply, label in POSITIONS:
    fen = fen_after(games[gi], ply)
    print(f"\n== ply {ply}: {label}\n   fen {fen}")
    for name, env in (("candidate", {}), ("ablate", {"FLAWLESS_ABLATE": "king_attack"})):
        best, info = run(fen, env)
        print(f"  {name:9s} {best.split(' ponder')[0]:22s} | {info}")
