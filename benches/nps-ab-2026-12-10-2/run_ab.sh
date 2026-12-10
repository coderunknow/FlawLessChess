#!/usr/bin/env bash
# Pinned interleaved A/B: lazy has_legal_move + mailbox + order-key precompute
# vs the frozen baseline.
#   A = /home/user/baseline/flawless-f2e2fe0  (base commit f2e2fe0 = main tip =
#       PR #20 merge, SHA-256 68beb57629da09a7364fa454b16036ae70af790d99ca6bf891a1d257c1cf189d)
#   B = target/release/flawless               (this branch, commit 04699ec (lazy has_legal_move + mailbox + order keys + capacity 336), SHA-256 29c6a196…)
# Protocol: 10 pairs, taskset -c 0 both arms, alternating within-pair order to spread
# thermal/load drift (odd pair: A then B; even pair: B then A). Every run must report
# bench signature a5705924fdd4b5d1 and 28293211 nodes (value identity) or the run is void.
# Min-noise measures: CPU-pinned, no other load, fixed bench config (depth 10, 12 positions,
# 1 thread, 16 MB hash), wall nps taken from the bench line itself.
set -u
cd "$(dirname "$0")/../.." || exit 1
A=/home/user/baseline/flawless-f2e2fe0
B=./target/release/flawless
DIR=benches/nps-ab-2026-12-10-2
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

for pair in $(seq 1 10); do
  if [ $((pair % 2)) -eq 1 ]; then
    run_arm "$pair" 1 A "$A"
    run_arm "$pair" 2 B "$B"
  else
    run_arm "$pair" 1 B "$B"
    run_arm "$pair" 2 A "$A"
  fi
done
echo "ALL RUNS COMPLETE — value identity held in all 20 runs"
