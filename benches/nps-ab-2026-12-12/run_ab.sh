#!/usr/bin/env bash
# Min-noise interleaved A/B nps harness (the protocol used by every nps-ab-* folder).
#
# Usage: ./run_ab.sh <arm-a-binary> <arm-b-binary> <pairs> <outdir>
#
# Both arms run pinned to core 0, alternating the within-pair order (odd pairs A->B, even
# pairs B->A) so thermal/load drift cannot favour one arm. EVERY run must print the frozen
# bench signature and node total or the whole measurement is void (exit 1): the change under
# test is a pure optimisation, so any node-count difference means the arms are not comparable.
set -euo pipefail

A=${1:?arm A binary}
B=${2:?arm B binary}
PAIRS=${3:-10}
OUT=${4:?outdir}
EXPECT_SIG=a5705924fdd4b5d1
EXPECT_NODES=28293211

mkdir -p "$OUT/raw"
: > "$OUT/results.tsv"
printf 'pair\torder\tarm\tnps\tsecs\n' >> "$OUT/results.tsv"

run_one() { # $1 pair, $2 order, $3 arm label, $4 binary
  local out
  out=$(taskset -c 0 "$4" bench 2>&1)
  local sig nodes line nps secs
  sig=$(sed -n 's/.*bench_signature: \(.*\)/\1/p' <<<"$out" | head -1)
  nodes=$(sed -n 's/.*nodes_total: \(.*\)/\1/p' <<<"$out" | head -1)
  line=$(grep -E '^bench: .* nodes in ' <<<"$out" | head -1)
  if [ "$sig" != "$EXPECT_SIG" ] || [ "$nodes" != "$EXPECT_NODES" ]; then
    echo "VOID: $3 run $1 reported signature=$sig nodes=$nodes (expected $EXPECT_SIG $EXPECT_NODES)" >&2
    exit 1
  fi
  nps=$(sed -n 's/.*(\([0-9]*\) nps)/\1/p' <<<"$line")
  secs=$(sed -n 's/.* nodes in \([0-9.]*\)s.*/\1/p' <<<"$line")
  printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$nps" "$secs" >> "$OUT/results.tsv"
  printf '%s' "$line" > "$OUT/raw/$1-$3.txt"
  echo "pair $1 $2 $3 ${nps} nps (${secs}s)"
}

for ((p = 1; p <= PAIRS; p++)); do
  if ((p % 2 == 1)); then
    run_one "$p" "A->B" A "$A"
    run_one "$p" "A->B" B "$B"
  else
    run_one "$p" "B->A" B "$B"
    run_one "$p" "B->A" A "$A"
  fi
done

python3 "$(dirname "$0")/summarize.py" "$OUT/results.tsv"
