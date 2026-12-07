#!/usr/bin/env python3
"""Pool A/B match blocks and report the candidate's score with a 95% CI.

Reads every `ab-match*/games.jsonl` under this directory, groups by engine
name, and prints W/D/L, score percentage, an Elo point estimate, and a
normal-approximation 95% confidence interval. The mandate's rule applies:
no Elo claim unless the interval excludes zero.
"""
import json
import math
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
CANDIDATE = "candidate-phase3"

games = []
for d in sorted(os.listdir(HERE)):
    p = os.path.join(HERE, d, "games.jsonl")
    if os.path.isfile(p):
        for line in open(p):
            g = json.loads(line)
            g["_block"] = d
            games.append(g)

if not games:
    sys.exit("no games found")

wins = losses = draws = 0
excluded = []
per_block = {}
for g in games:
    w, b, r = g["white"], g["black"], g["result"]
    # Unadjudicated move-cap games and clock-accounting artifacts are excluded,
    # never scored (the mandate: never fabricate results).
    if g.get("reason") == "move_cap_unadjudicated":
        excluded.append((g["_block"], g.get("schedule_index"), g.get("reason")))
        continue
    if (g.get("wall_seconds") or 0) > 3600:
        excluded.append((g["_block"], g.get("schedule_index"), "wall-clock jump artifact"))
        continue
    blk = per_block.setdefault(g["_block"], Counter())
    blk["games"] += 1
    if r == "1/2-1/2":
        draws += 1
        blk["D"] += 1
    elif (r == "1-0" and w == CANDIDATE) or (r == "0-1" and b == CANDIDATE):
        wins += 1
        blk["W"] += 1
    else:
        losses += 1
        blk["L"] += 1

n = wins + draws + losses
score = (wins + 0.5 * draws) / n
p = score
se = math.sqrt(p * (1 - p) / n) if n > 1 else float("nan")
lo, hi = p - 1.96 * se, p + 1.96 * se

def to_elo(s):
    s = min(max(s, 1e-9), 1 - 1e-9)
    return 400.0 * math.log10(s / (1 - s))

print(f"blocks: {sorted(per_block)}")
for d, c in sorted(per_block.items()):
    print(f"  {d}: {c['W']}W {c['D']}D {c['L']}L ({c['games']} games)")
print(f"pooled: {wins}W {draws}D {losses}L  score {p*100:.1f}%  (n={n})")
if excluded:
    print(f"excluded ({len(excluded)}):", excluded)
print(f"Elo point estimate: {to_elo(p):+.1f}")
print(f"95% CI (score): [{lo*100:.1f}%, {hi*100:.1f}%] -> [{to_elo(lo):+.1f}, {to_elo(hi):+.1f}] Elo")
print("VERDICT:", "significant" if (lo > 0.5 or hi < 0.5) else "INCONCLUSIVE (CI includes 50%)")
reasons = Counter(g.get("reason", "?") for g in games)
print("terminations:", dict(reasons))
