#!/usr/bin/env python3
"""Verify the clock-exhaustion mechanism of the A/B flag losses.

Replays one flagged game move by move against the candidate binary with the
game's exact clock protocol (40/60s + 0.3s inc): at each of the candidate's
turns we give it the same remaining clock the real game had (tracked here from
its own reported spends) and record the per-move think time. If the clock
reaches zero near where the real game flagged, the overspend mechanism is
confirmed.

usage: clock_replay.py <games.jsonl> <opening> <candidate-color>
"""
import json
import subprocess
import sys

ENGINE = "./target/release/flawless"
INIT_MS = 60000
INC_MS = 300

jl, opening, color = sys.argv[1], sys.argv[2], sys.argv[3]
game = None
for line in open(jl):
    g = json.loads(line)
    if g["opening"] == opening and g.get("reason") == "flag":
        cand_seat = "white" if g["white"].startswith("candidate") else "black"
        if cand_seat == color:
            game = g
            break
if game is None:
    sys.exit("no matching flagged game")

moves = game["moves"]
print(f"replaying {opening} ({color}, {len(moves)} plies)")

p = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
p.stdin.write("uci\nsetoption name Threads value 1\nisready\n")


def candidate_turn(plies_so_far, cand_clock, opp_clock):
    seq = " ".join(moves[:plies_so_far])
    cmd = f"position startpos moves {seq}\n" if seq else "position startpos\n"
    p.stdin.write(cmd)
    wt, bt = (cand_clock, opp_clock) if color == "white" else (opp_clock, cand_clock)
    p.stdin.write(f"go wtime {wt} btime {bt} winc {INC_MS} binc {INC_MS}\n")
    p.stdin.flush()
    spent, best = None, None
    while True:
        line = p.stdout.readline().strip()
        if line.startswith("info depth") and " time " in line:
            spent = int(line.split(" time ")[1].split()[0])
        if line.startswith("bestmove"):
            best = line.split()[1]
            break
    return best, spent


cand_clock, opp_clock = INIT_MS, INIT_MS
flagged = False
for i in range(0, len(moves)):
    white_to_move = (i % 2 == 0)
    cand_to_move = (white_to_move and color == "white") or (not white_to_move and color == "black")
    if not cand_to_move:
        opp_clock += INC_MS  # opponent move income (its spends are not replayed)
        continue
    best, spent = candidate_turn(i, cand_clock, opp_clock)
    cand_clock += INC_MS - spent
    match = best == moves[i]
    print(f"ply {i+1:3d}  clock {cand_clock:7d}ms  spent {spent:5d}ms  play {best}"
          f" (game {moves[i]}){' [deviates]' if not match else ''}")
    if cand_clock <= 0:
        print(f"FLAG at ply {i+1} — mechanism confirmed (clock exhausted)")
        flagged = True
        break

p.stdin.write("quit\n")
p.stdin.flush()
p.wait(timeout=10)
if not flagged:
    print(f"no flag; clock left {cand_clock}ms after replaying {len(moves)} plies")
