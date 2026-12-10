#!/usr/bin/env bash
# Pinned interleaved A/B: eval term restructure (bookkeeping bypass + precomputed pawn masks)
# + shared legality-context legality filter, vs the frozen baseline.
#   A = /home/user/baseline/flawless-b4ca652  (branch base commit b4ca652 = main tip,
#       PR #22 merge; SHA-256 6f963f00651570b291262b2672ea210d90ef60359d6817004f3d2299252bc5d3)
#   B = target/release/flawless               (this branch)
# Protocol: 8 pairs, taskset -c 0 both arms, within-pair order alternated per pair
# (odd pair A->B, even pair B->A) to spread thermal/load drift.
# Value identity gate: every run must report bench signature a5705924fdd4b5d1 and
# 28,293,211 nodes, or the run is void (the script exits non-zero on violation).
# Min-noise measures: CPU-pinned, no other load, fixed bench config (depth 10, 12 positions,
# 1 thread, 16 MB hash), wall nps taken from the bench line itself.
set -u
cd "$(dirname "$0")/../.." || exit 1
A=/home/user/baseline/flawless-b4ca652
B=./target/release/flawless
DIR=benches/nps-ab-2026-12-10-3
mkdir -p "$DIR/raw"
SUMMARY="$DIR/results.tsv"
echo -e "pair\torder\tarm\tnps\tsecs\tsignature\tnodes" > "$SUMMARY"

run_arm() {
  local pair=$1 order=$2 arm=$3 bin=$4
  local out="$DIR/raw/pair${pair}_${order}_${arm}.txt"
  taskset -c 0 "$bin" bench > "$out" 2>&1
  local line sig nodes
  line=$(grep -E "^bench: 12 positions" "$out" | tail -1)
  sig=$(grep -E "^bench signature:" "$out" | tail -1 | awk '{print $3}')
  nodes=$(echo "$line" | sed -E 's/.*— ([0-9]+) nodes.*/\1/')
  local secs nps
  secs=$(echo "$line" | sed -E 's/.*in ([0-9.]+)s.*/\1/')
  nps=$(echo "$line" | sed -E 's/.*\(([0-9]+) nps\).*/\1/')
  echo -e "${pair}\t${order}\t${arm}\t${nps}\t${secs}\t${sig}\t${nodes}" >> "$SUMMARY"
  echo "pair $pair $order $arm: nps=$nps secs=$secs sig=$sig nodes=$nodes"
  if [ "$sig" != "a5705924fdd4b5d1" ] || [ "$nodes" != "28293211" ]; then
    echo "VALUE IDENTITY VIOLATION in pair $pair $arm" >&2
    exit 1
  fi
}

for pair in $(seq 1 8); do
  if [ $((pair % 2)) -eq 1 ]; then
    run_arm "$pair" 1 A "$A"
    run_arm "$pair" 2 B "$B"
  else
    run_arm "$pair" 1 B "$B"
    run_arm "$pair" 2 A "$A"
  fi
done
echo "ALL RUNS COMPLETE — value identity held in all 16 runs"
