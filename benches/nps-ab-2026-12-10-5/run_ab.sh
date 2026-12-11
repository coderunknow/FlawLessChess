#!/bin/bash
# A/B: arm A = the previous landed tree (e2af65b), arm B = the current tree.
# Both arms are the same protocol as benches/nps-ab-2026-12-10-3/run_ab.sh: interleaved within a
# pair, within-pair order alternated, one core pinned with taskset, identical bench config.
set -u
A=${A:-/home/user/flawless-prev}
B=${B:-/home/user/flawless-cur2}
OUT=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT/raw"
printf "pair\torder\tarm\tnps\tsecs\tsig\tnodes\n" > "$OUT/results.tsv"
for p in $(seq 1 8); do
  if [ $((p % 2)) -eq 1 ]; then order="A B"; else order="B A"; fi
  for arm in $order; do
    if [ "$arm" = A ]; then bin=$A; else bin=$B; fi
    f="$OUT/raw/pair${p}_${arm}.txt"
    taskset -c 0 "$bin" bench > "$f" 2>&1
    line=$(grep -m1 "nodes in" "$f")
    nps=$(echo "$line" | sed -E 's/.*in [0-9.]+s \(([0-9]+) nps\)/\1/')
    secs=$(echo "$line" | sed -E 's/.*in ([0-9.]+)s.*/\1/')
    sig=$(grep -m1 "bench signature" "$f" | sed -E 's/.*: //')
    nodes=$(echo "$line" | sed -E 's/.* — ([0-9]+) nodes.*/\1/')
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$p" "$order" "$arm" "$nps" "$secs" "$sig" "$nodes" | tee -a "$OUT/results.tsv"
  done
done
