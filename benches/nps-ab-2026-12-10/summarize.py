#!/usr/bin/env python3
"""Aggregate the pinned interleaved A/B results (results.tsv) into the summary table."""
import statistics
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "benches/nps-ab-2026-12-10/results.tsv"
rows = [line.rstrip("\n").split("\t") for line in open(path)][1:]
a = [int(r[3]) for r in rows if r[2] == "A"]
b = [int(r[3]) for r in rows if r[2] == "B"]
# pair order: reconstruct A/B per pair in run order
pairs = {}
for r in rows:
    pairs.setdefault(int(r[0]), {})[r[2]] = int(r[3])
deltas = []
for p in sorted(pairs):
    av, bv = pairs[p]["A"], pairs[p]["B"]
    deltas.append((bv - av) / av * 100)
    print(f"| {p} | {av:,} | {bv:,} | {(bv-av)/av*100:+.2f}% |")
wins = sum(1 for d in deltas if d > 0)
print(f"- Mean delta {statistics.mean(deltas):+.2f}%, median {statistics.median(deltas):+.2f}%, "
      f"ratio-of-means {(statistics.mean(b)-statistics.mean(a))/statistics.mean(a)*100:+.2f}%")
print(f"- {wins}/{len(deltas)} pairwise wins (min {min(deltas):+.2f}%, max {max(deltas):+.2f}%)")
print(f"- Mean nps: A {statistics.mean(a):,.0f} -> B {statistics.mean(b):,.0f}")
