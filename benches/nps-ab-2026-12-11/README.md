# Interleaved nodes/s A/B: base `ba93d66` vs e06f44c (2026-12-11)

- Base binary: `ba93d66` release build, SHA-256 `5e67c9811d065018e3360295f112eb10eba5fcf5daf8e52aa9e86da5ee97de5d`.
- New binary: release build of the branch head (king-attack fusion, packed space table, `& 63`
  slider indexing), SHA-256 `1c336e77d26d14346ba0…` (full hash in the AGENTS_LOG entry).
- Command: `taskset -c 0 <binary> bench` (depth 10, 12 positions, 1 thread, 16 MB hash). Three
  interleaved pairs, order alternated per pair (`ab.py`). Raw rows: `ab_bench_pairs.json`.
- Value identity: every run prints signature `a5705924fdd4b5d1` and 28,293,211 nodes.
- Result (first run, 3 pairs, `ab_bench_pairs.json`): mean 821,179 vs 876,248 nps, ratio 1.067. This
  was superseded by the longer run below; it is kept as recorded.
- Result (final run, 10 pairs, `ab_bench_pairs_10rep.json`, binary `346031e`, SHA-256 prefix
  `e150b8b7`): base mean 816,219 nps (sd 11,240; range 788,792–829,217), new mean 847,879 nps (sd
  12,201; range 823,834–866,857). Ratio of means 1.039; median pair ratio 1.042; pair ratios
  1.018–1.049; new faster in 10 of 10 pairs. The ranges overlap, so the effect is small and
  sandbox-specific.
- Eval micro-benchmark (`flawless bench_eval`, 300,000 evaluations per position, `taskset -c 0`,
  three runs, ns per evaluation for the four built-in positions): base 385/400/169/410 vs new
  340/345/143/350 (about -13%).
- Caveats: 2 shared vCPUs in the sandbox, measured with timing noise of several percent between
  runs. Not measured on the Windows reference machine. The sandbox build did not use CPU-specific
  flags.

## Search-level identity (base vs new, same positions)

- `search_identity.py <new-binary> 200 6`: 200 seeded legal random-walk positions (python-chess,
  seed 20261211), `go depth 6` on each binary over UCI. Compared: bestmove, the final `info depth 6`
  score, and the node count.
- Result: 200 positions, **0 mismatches** on bestmove, score and nodes (run in about 98 s).
