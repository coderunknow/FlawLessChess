#!/usr/bin/env python3
"""Phase-4 time-control adaptivity check (RC3, TC1/TC2).

Simulates the exact 180+2 blitz clock of the 2026-12-06 games and measures the
engine's first-move think time on (a) a stable early position and (b) the
critical SQYGYC2X ply-58 position, for the baseline and the candidate.

Expected (phase2-root-causes.md RC3): the baseline is position-blind — its soft
budget is the same on both positions and a single iteration can overshoot it to
`hard = min(4*soft, ...)` (the measured 14-18 s spends at 180+2). The candidate
(a) keeps the planned soft on the stable position and (b) may extend toward
hard on the critical one.
"""
import os
import subprocess
import sys

CANDIDATE = "./target/release/flawless"
BASELINE = "/tmp/base-src/target/release/flawless"

CASES = [
    ("stable (Ruy Lopez, move 6)",
     "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1",
     "180000", "180000", "2000", "2000"),
    ("critical (SQYGYC2X ply 58, M7 available)",
     "6k1/p1R4p/8/1p1q1rp1/n2B3r/7Q/5PPP/5RK1 w - - 2 30",
     "180000", "180000", "2000", "2000"),
    ("bullet (1s + 0s, stable)",
     "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1",
     "1000", "1000", "0", "0"),
]


def run(engine, fen, wt, bt, wi, bi):
    p = subprocess.Popen([engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    p.stdin.write("uci\nsetoption name Threads value 1\nisready\n")
    p.stdin.write(f"position fen {fen}\n")
    p.stdin.write(f"go wtime {wt} btime {bt} winc {wi} binc {bi}\n")
    p.stdin.flush()
    info, best = "", "?"
    while True:
        line = p.stdout.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith("info depth"):
            info = line
        if line.startswith("bestmove"):
            best = line.split(" ponder")[0]
            break
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait(timeout=30)
    time_ms = "?"
    if " time " in info:
        time_ms = info.split(" time ")[1].split()[0]
    depth = info.split(" depth ")[1].split()[0] if " depth " in info else "?"
    return best, depth, time_ms


print(f"{'case':52s} {'engine':9s} {'bestmove':10s} {'depth':>5s} {'time(ms)':>8s}")
for name, fen, wt, bt, wi, bi in CASES:
    for label, engine in (("baseline", BASELINE), ("candidate", CANDIDATE)):
        best, depth, t = run(engine, fen, wt, bt, wi, bi)
        print(f"{name:52s} {label:9s} {best:10s} {depth:>5s} {t:>8s}")
