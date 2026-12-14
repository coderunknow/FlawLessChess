# nps A/B — per-search evaluation cache + optional UCI features (2026-12-13)

Question: does the always-on per-search evaluation cache (the only non-default-off change in
this branch — Skill Level / UCI_ShowWDL / Debug Log File are inert at their defaults) speed up
the bench workload without changing any search value?

Protocol: identical to `../nps-ab-2026-12-13/` — `./run_ab.sh <A> <B> 10 .`, both arms pinned
to core 0 (`taskset -c 0`), alternating within-pair order (odd pairs A→B, even B→A), EVERY run
gated on the frozen bench fingerprint (`bench_signature: 3bf8b925538adbe2`,
`nodes_total: 49989600`): a run with any other value voids the whole measurement (rc=1). All
20 runs passed the gate. The machine was idle apart from this harness.

Arms:

- **A** = baseline `1fef15bdeda7d23c9cfb5f197366ae4b2951edd1` (PR #31 head), built with
  Rust 1.100.1, `cargo build --release --locked`, binary SHA-256
  `7390e4052e73a0fcdd03714432547a6f2227f3713b2da3208c7643f63bdc80b7`
  (`/home/user/baseline/flawless-1fef15b`).
- **B** = branch head (F1 WDL + F2 Skill + F3 Debug Log default-off + the eval cache),
  same toolchain/flags, binary SHA-256
  `ebe447307417f9af26f2506af753f527afc47e46ee40553b48c9e707d6d5f055`
  (`target/release/flawless`).
- `summarize.py` copied unchanged from `../nps-ab-2026-12-13/`, SHA-256
  `1237dc946b3f868913d9401e58f307a3ac890389881887bd5aa0d0d1f0ec12db`
  (`summarize.py` in this folder is byte-identical to it).

Results (raw per-run lines in `raw/`, tab-separated numbers in `results.tsv`, `run.log` has
the full harness transcript):

| pair | A nps | B nps | delta | delta % |
|---:|---:|---:|---:|---:|
| 1 | 1179704 | 1232929 | +53225 | +4.51% |
| 2 | 1224847 | 1268708 | +43861 | +3.58% |
| 3 | 1212196 | 1227938 | +15742 | +1.30% |
| 4 | 1266524 | 1297698 | +31174 | +2.46% |
| 5 | 1310058 | 1261411 | −48647 | −3.71% |
| 6 | 1215285 | 1287796 | +72511 | +5.97% |
| 7 | 1222716 | 1287536 | +64820 | +5.30% |
| 8 | 1304825 | 1377647 | +72822 | +5.58% |
| 9 | 1190479 | 1354204 | +163725 | +13.75% |
| 10 | 1169477 | 1375524 | +206047 | +17.62% |

**mean +5.64% · median +4.91% · wins 9/10 · min/max −3.71% / +17.62%.** The one lost pair (5)
is within this harness's known run-to-run spread (the same magnitude of outlier appears in the
opposite direction in pairs 9–10); the paired mean/median and the 9/10 win count are the read.

Value identity (the cache is only acceptable if it is transparent): bench signature + node
total identical in all 20 gated runs, plus a randomized cross-binary equivalence harness
(`equivalence_ab.py`, seeded python-chess positions played to random depths, compared through
the real UCI interface): **105 positions, 2 seeds, depths 5 and 7 — 0 mismatches** on
`bestmove`, last-`info` score AND node count between A and B. The only theoretical residual is
a 64-bit Zobrist collision inside the direct-mapped cache (documented in `src/search.rs`
`EvalCacheEntry`), the same class of bound the external-book lookup documents.

Profile evidence behind the optimization (instrumented `search-profile`, 12 positions, depth
10, 49,989,600 nodes — timers inflate absolute per-call costs, use the shares): `evaluate`
was **33.9% of runtime with 35,803,381 calls** (≈0.72 evals/node, quiescence stand-pats
dominate); the cache removes repeat computations of the same (position, halfmove) pair.

Environment: 2 vCPU / 3.8 GiB arena sandbox, Debian bookworm, gcc 12.2, Rust 1.100.1
(`20ddd017`), `lto=fat, codegen-units=1`, single thread. Same caveat as every `nps-ab-*` here:
one sandbox, wall-clock nps; the engine's own value gate is the frozen bench fingerprint.
