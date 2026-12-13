#!/usr/bin/env python3
"""Summarize an interleaved A/B nps run: paired deltas, win count, min/max.

Reads the results.tsv written by run_ab.sh (pair, order, arm, nps, secs) and prints the
paired per-pair delta (B vs A), the mean/median delta, the pairwise win count and the
spread. Python 3 stdlib only (the repo tooling convention).
"""
import statistics
import sys
from collections import defaultdict


def main(path: str) -> int:
    by_pair = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        header = f.readline().strip().split("\t")
        if header[:4] != ["pair", "order", "arm", "nps"]:
            print(f"unexpected header: {header}", file=sys.stderr)
            return 1
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            pair, _order, arm, nps = parts[0], parts[1], parts[2], parts[3]
            by_pair[pair][arm] = int(nps)

    deltas = []
    print(f"{'pair':>4} {'A nps':>9} {'B nps':>9} {'delta':>8} {'delta %':>8}")
    for pair in sorted(by_pair, key=int):
        arms = by_pair[pair]
        if "A" not in arms or "B" not in arms:
            continue
        a, b = arms["A"], arms["B"]
        d = b - a
        pct = 100.0 * d / a
        deltas.append(pct)
        print(f"{pair:>4} {a:>9} {b:>9} {d:>8} {pct:>7.2f}%")
    if not deltas:
        print("no complete pairs", file=sys.stderr)
        return 1
    wins = sum(1 for d in deltas if d > 0)
    print()
    print(f"pairs          : {len(deltas)}")
    print(f"mean delta     : {statistics.mean(deltas):+.2f}%")
    print(f"median delta   : {statistics.median(deltas):+.2f}%")
    print(f"wins (B > A)   : {wins}/{len(deltas)}")
    print(f"min / max      : {min(deltas):+.2f}% / {max(deltas):+.2f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
