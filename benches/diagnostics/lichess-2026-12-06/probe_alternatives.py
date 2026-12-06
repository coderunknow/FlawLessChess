#!/usr/bin/env python3
"""Phase-2 root-cause probes (v2): complete-iteration MultiPV at the collapse positions.

v1 lesson: a node cap can abort a MultiPV sweep mid-iteration; aborted root-move scores
are discarded and the partial emission loses the true best move. v2 groups info lines
by depth and reports the deepest COMPLETE MultiPV set, with caps large enough to finish.

Answers, per position:
  A. SQYGYC2X ply 60 (before 30...Rf8): is Rf8 the longest defense (mate-distance)?
  B. SQYGYC2X ply 57 (before 29.Qh3): does the engine find White's Qh3 and at what eval?
  C. hjuZPsZx ply 79 (before 40.Qe1): are the alternatives all mate-in-1 (i.e. Qe1 forced)?
  D. SQYGYC2X ply 64 (before 32...Qxg2+): mate distances per alternative.
  E. SQYGYC2X ply 58 (before 29...Rh4): alternatives at fresh TT.
"""
import json
import re
import subprocess
import sys

ENGINE = "target/release/flawless"


class Engine:
    def __init__(self, path):
        self.p = subprocess.Popen([path, "uci"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)
        self.p.stdin.write("uci\n"); self.p.stdin.flush()
        while True:
            l = self.p.stdout.readline()
            if not l or l.strip() == "uciok":
                break

    def set_option(self, name, value):
        self.p.stdin.write(f"setoption name {name} value {value}\n")
        self.p.stdin.flush()
        self.p.stdin.write("isready\n"); self.p.stdin.flush()
        while True:
            l = self.p.stdout.readline()
            if not l or l.strip() == "readyok":
                break

    def go(self, fen, depth, nodes, k):
        self.set_option("MultiPV", k)
        self.p.stdin.write(f"position fen {fen}\n")
        self.p.stdin.write(f"go depth {depth} nodes {nodes}\n")
        self.p.stdin.flush()
        per_depth = {}   # depth -> {idx: line}
        bestmove = None
        while True:
            l = self.p.stdout.readline()
            if not l:
                break
            if l.startswith("info ") and " pv " in l and "multipv " in l \
                    and "upperbound" not in l and "lowerbound" not in l:
                d = int(re.search(r"depth (\d+)", l).group(1))
                i = int(re.search(r"multipv (\d+)", l).group(1))
                per_depth.setdefault(d, {})[i] = l.strip()
            if l.startswith("bestmove"):
                bestmove = l.split()[1] if len(l.split()) > 1 else None
                break
        return bestmove, per_depth

    def close(self):
        self.p.stdin.write("quit\n"); self.p.stdin.flush(); self.p.wait()


def score_of(line):
    return re.search(r"score (cp -?\d+|mate -?\d+)", line).group(1)


def show(tag, fen, depth, nodes, k):
    eng = Engine(ENGINE)
    bm, per_depth = eng.go(fen, depth, nodes, k)
    eng.close()
    print(f"\n== {tag}")
    print(f"   fen: {fen}")
    print(f"   bestmove: {bm}")
    complete = None
    for d in sorted(per_depth):
        if len(per_depth[d]) == k:
            complete = d
    if complete is None:
        complete = max(per_depth)
        print(f"   (no complete MultiPV set; showing deepest partial: depth {complete})")
    else:
        print(f"   deepest complete set: depth {complete}")
    for i in sorted(per_depth[complete]):
        l = per_depth[complete][i]
        mv = re.search(r" pv (\S+)", l).group(1)
        pv = re.search(r" pv (.+)$", l).group(1)
        print(f"   #{i:<2} {mv:<6} {score_of(l):<10} pv {pv[:56]}")


def fen_before(gid, ply):
    import chess
    g = byid[gid]
    board = chess.Board()
    for p in g["plies"]:
        if p["ply"] == ply:
            return board.fen()
        board.push_uci(p["move"])
    return None


A = json.load(open("benches/diagnostics/lichess-2026-12-06/analysis.json"))
byid = {g["game_id"]: g for g in A["games"]}

CAP = "200000000"
show("A: before 30...Rf8 (SQYGYC2X ply 60, Black) — longest defense?",
     fen_before("SQYGYC2X", 60), 12, CAP, 8)
show("A2: same, depth 13", fen_before("SQYGYC2X", 60), 13, CAP, 8)
show("B: before 29.Qh3 (SQYGYC2X ply 57, White) — find Qh3?",
     fen_before("SQYGYC2X", 57), 13, CAP, 4)
show("C: before 40.Qe1 (hjuZPsZx ply 79, White) — Qe1 forced?",
     fen_before("hjuZPsZx", 79), 13, CAP, 8)
show("D: before 32...Qxg2+ (SQYGYC2X ply 64, Black) — mate distances",
     fen_before("SQYGYC2X", 64), 13, CAP, 8)
show("E: before 29...Rh4 (SQYGYC2X ply 58, Black) — alternatives",
     fen_before("SQYGYC2X", 58), 13, CAP, 8)
