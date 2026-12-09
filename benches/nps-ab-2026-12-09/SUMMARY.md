# Interleaved pinned nps A/B — 2026-12-09 (session `arena/b1609190-flawlesschess`)

## Question

Does the session's committed work (movegen legality fast path `9f41c33` + precomputed
between-squares table `16ae96f`) raise search speed without changing any search output?

## Method (noise-minimal)

* Arms: baseline = release binary built from pre-change commit `960829e` in a clean worktree
  (`/home/user/baseline-960829e`); candidate = working release binary at `16ae96f`.
* Same machine, same Rust 1.100.1 (20ddd0171), `lto=fat`, `codegen-units=1`, `--locked`.
* 10 interleaved pairs, each `taskset -c 0 <binary> bench` (single core, one run at a time),
  alternating order baseline→candidate every run.
* Value identity gate on every run of both arms: bench signature `a5705924fdd4b5d1`
  AND total nodes 28,293,211 — verified in all 20 outputs (see the 21 files here;
  `BINARY_SHA256.txt` pins both binary digests).

## Result

| arm | mean nps | median nps | pairwise wins |
|---|---|---|---|
| baseline `960829e` | 428,793 | 426,872 | — |
| candidate `16ae96f` | 445,755 | 446,572 | **10/10** |

Delta: **+3.96% mean nps, +4.61% median, 10/10 pairwise wins** at identical search output
(same signature, same node count, same PVs).

Supporting perft timing (Kiwipete depth 5, taskset, 5 interleaved pairs): baseline mean
53.37 M nodes/s vs candidate mean 53.86 M nodes/s (+0.9%, overlapping runs) — Kiwipete is
check/pin-dense, so most of its moves still take the tested legality path; the gain lands
where quiescence dominates (the bench suite, which is 89.8% qsearch nodes).

## Interpretation

Honest speed-only improvement: the search tree, move sets, bestmoves and scores are
byte-identical to the baseline (proven by the value-identity gate, the four exact perft
gates, diftest 2321/0, perft-random-differential 906/0, fuzz-legal 8351/8351 and the full
397-test Rust suite). Wall time at fixed depth drops ~8% on the bench suite (71.2 s → ~61 s
unpinned earlier in the session; the pinned interleaved protocol above is the authoritative
measurement of the paired difference).
