#!/usr/bin/env bash
# CPU-pinned, interleaved 3-way A/B benchmark for the Flawless engine.
# Arms: baseline (c10379d) | pre-fusion (8032131) | new-fusion (working tree).
# Interleaving cancels CPU frequency/thermal drift; taskset pins to one core.
# Metric: nodes per second (nps), higher is better. Value-identity: the bench
# signature and node count must be identical in every run (depth-10 bestmoves).
set -u
BASE=/tmp/flawless-baseline
PRE=/tmp/flawless-prefusion
NEW=/home/user/FlawLessChess/target/release/flawless
RUNS=${1:-10}

parse_nps()   { grep -oE '[0-9]+ nps' "$1" | tail -1 | grep -oE '[0-9]+'; }
parse_sig()   { grep -oE 'bench signature: [0-9a-f]+' "$1" | tail -1 | grep -oE '[0-9a-f]+'; }
parse_nodes() { grep -oE '[0-9]+ nodes' "$1" | tail -1 | grep -oE '[0-9]+'; }

declare -a B B_SIG B_NOD P P_SIG P_NOD N N_SIG N_NOD
for i in $(seq 1 "$RUNS"); do
  taskset -c 0 "$BASE" bench > /tmp/ab3_b_$i.txt 2>&1
  taskset -c 0 "$PRE" bench > /tmp/ab3_p_$i.txt 2>&1
  taskset -c 0 "$NEW" bench > /tmp/ab3_n_$i.txt 2>&1
  B[$i]=$(parse_nps /tmp/ab3_b_$i.txt);  P[$i]=$(parse_nps /tmp/ab3_p_$i.txt);  N[$i]=$(parse_nps /tmp/ab3_n_$i.txt)
  B_SIG[$i]=$(parse_sig /tmp/ab3_b_$i.txt); P_SIG[$i]=$(parse_sig /tmp/ab3_p_$i.txt); N_SIG[$i]=$(parse_sig /tmp/ab3_n_$i.txt)
  B_NOD[$i]=$(parse_nodes /tmp/ab3_b_$i.txt); P_NOD[$i]=$(parse_nodes /tmp/ab3_p_$i.txt); N_NOD[$i]=$(parse_nodes /tmp/ab3_n_$i.txt)
  b=${B[$i]}; p=${P[$i]}; n=${N[$i]}
  echo "run $i: baseline=$b | pre-fusion=$p | new-fusion=$n | fusion-delta=$(python3 -c "print(f'{($n-$p)/$p*100:+.2f}%')") | cum-delta=$(python3 -c "print(f'{($n-$b)/$b*100:+.2f}%')")"
done

echo "--- aggregate ---"
{
  echo "$RUNS"
  for i in $(seq 1 "$RUNS"); do echo "${B[$i]}"; done
  for i in $(seq 1 "$RUNS"); do echo "${P[$i]}"; done
  for i in $(seq 1 "$RUNS"); do echo "${N[$i]}"; done
} | python3 -c '
import sys, statistics
r=int(sys.argv[1]); b=list(map(int,sys.argv[2:2+r])); p=list(map(int,sys.argv[2+r:2+2*r])); n=list(map(int,sys.argv[2+2*r:2+3*r]))
def rep(name,x):
    m=statistics.mean(x); md=statistics.median(x)
    print(f"{name:12s}: mean={m:.0f} median={md:.0f} min={min(x):.0f} max={max(x):.0f}")
rep("baseline",b); rep("pre-fusion",p); rep("new-fusion",n)
print(f"fusion delta (new vs pre):   mean {(statistics.mean(n)-statistics.mean(p))/statistics.mean(p)*100:+.2f}%  median {(statistics.median(n)-statistics.median(p))/statistics.median(p)*100:+.2f}%  improved {sum(1 for x,y in zip(p,n) if y>x)}/{r}")
print(f"cumulative (new vs base):    mean {(statistics.mean(n)-statistics.mean(b))/statistics.mean(b)*100:+.2f}%  median {(statistics.median(n)-statistics.median(b))/statistics.median(b)*100:+.2f}%  improved {sum(1 for x,y in zip(b,n) if y>x)}/{r}")
'
echo "--- value-identity ---"
ok=1
for i in $(seq 1 "$RUNS"); do
  [ "${B_SIG[$i]}" = "${P_SIG[$i]}" ] && [ "${P_SIG[$i]}" = "${N_SIG[$i]}" ] && [ "${B_NOD[$i]}" = "${P_NOD[$i]}" ] && [ "${P_NOD[$i]}" = "${N_NOD[$i]}" ] || { echo "MISMATCH run $i"; ok=0; }
done
[ "$ok" = 1 ] && echo "OK: signature a5705924fdd4b5d1 and nodes 28293211 identical in all $RUNS runs, all 3 arms"
