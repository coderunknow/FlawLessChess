# Search profiling — 2026-12-04 (Phase 4 record)

Instrumentation: feature `profile-search` (`src/prof.rs`), compiled out of the production
binary entirely — the hot path pays nothing. Method: `flawless search-profile` runs the fixed
12-position bench set at depth 10 with one `Searcher` per position (identical plumbing to
`flawless bench`), accumulating counters. Falsifiability check: the instrumented run reports
**27,295,392 nodes — the exact un-instrumented bench count** — so the counters demonstrably
do not change the search.

Raw data: this document's companion run, reproduced by
`cargo build --release --features profile-search && ./target/release/flawless search-profile`.

## Where the effort goes (depth 10, 12 bench positions)

| Counter | Value | Reading |
|---|---|---|
| internal nodes | 3,079,728 | 11% of all nodes |
| quiescence nodes | 24,215,664 | **89% of all nodes** — qsearch dominates wall time |
| TT probes / cutoffs | 3,079,104 / 196,162 | 6.4% of internal nodes end on a TT cutoff |
| NMP tries / cutoffs | 62,063 / 35,397 | 57% of null probes fail high |
| futility / RFP prunes | 61,619 / 249,967 | RFP is the workhorse shallow prune |
| check extensions | 38,657 | bounded by EXT_BUDGET=3 as designed |
| aspiration fail low/high | 6 / 6 | windows (±25 after depth 5) rarely re-search |
| moves tried per internal node | 0.98 | ordering is excellent |
| **cutoffs on move 1** | **97.8%** | move ordering already extracts most ordering value |
| LMR reduced moves | 447,384 | |
| **LMR re-searches (reduced fail-highs)** | **374 (0.084%)** | the log-log table is very safe |

Node distribution by ply is in the raw output (`prof: nodes_by_ply=...`).

## The history-aware LMR question (audited hypothesis)

Move ordering sorts quiet moves by history (butterfly + continuation + progress/HTN), so
move *index* is a proxy for history. Does an explicit history term on the LMR reduction add
independent information, or does it double-count the ordering? The profiler answers this
directly: within one move-index bucket, the history score separates the moves that raised
alpha from those that did not.

Per move-index bucket, all depths pooled (hist = butterfly + continuation at order time):

| idx | tried | cutoff % | avg hist (all) | avg hist (cutoff) | avg hist (non-cutoff) | gap |
|---|---|---|---|---|---|---|
| 0 | 201,825 | 78.6% | 7,884 | 9,895 | 480 | **+9,415** |
| 1 | 71,311 | 5.9% | 276 | 696 | 250 | **+446** |
| 2 | 77,854 | 1.6% | 142 | 471 | 136 | **+334** |
| 3 | 78,616 | 0.7% | 61 | 244 | 60 | **+184** |
| 4 | 77,873 | 0.4% | 25 | 114 | 24 | +90 |
| ≥5 | ~500k | ≤0.3% | ~0 | small | ~0 | ~0 |

Among the moves LMR actually reduces (idx ≥ 3, depth ≥ 3), the reduced-search fail-highs
carry distinctly more history than the silent moves — e.g. idx 3: avg 790 (fail-high) vs
154 (non-fail-high); idx 4: 141 vs 57; idx 5: 101 vs 31.

**Conclusion.** History carries information the move index does not (the gap is positive in
every bucket with signal), so a history-aware reduction term is not pure double-counting.
However the exposed cost of the current table is tiny (0.084% re-search rate), so the change
must be judged by playing strength, not by node count — and it is implemented conservatively
(bounded ±1 ply, only where a reduction already applies, never for captures/promotions/checks,
not in sparse positions, root guard preserved) and behind the ablation switch `history_lmr`
so the incremental effect is measurable in a same-commit A/B.

## Audit notes (architecture pass)

* Move-ordering bands: disjoint, compile-time asserted (`BAND_*`, three `const _: ()` checks);
  capture sub-order bounded inside the SEE band; quiet band range asserted against history caps.
* History: bounded gravity updates (caps ±100k/±20k/±8k), depth² steps, per-search aging,
  cross-move persistence (UCI take/return with TT), `ucinewgame` reset; no hot-path allocation.
* TT: contextual key (halfmove + remaining extension budget) prevents cross-context bound
  reuse; cutoffs require depth sufficiency and skip fifty-claim nodes; root-restriction scores
  never stored.
* LMR: log-log table ln(d)·ln(i)·0.6 clamped to depth−1; quiet moves only; no reductions of
  checks (mover or child), promotions, captures; sparse (≤6 pieces) excluded; F-59 root guard.
* Aspiration: ±25 after depth 5, widen ×3 + 20; 12 total failures in the profiled run.
* NMP: depth ≥ 3, > 13 pieces, non-PV, non-fifty-claim, non-pawn-material guard; R = 2 + d/4.
* Futility d ≤ 2 (margin 150·d), RFP d ≤ 3 (margin 150·d) with the queen-attack seal guard.
* Draw-rule precedence (insufficient material → in-tree repetition with mate precedence →
  fifty-move claim handling with legal-move horizon) audited against R-02a/R-02b/R-12; mate
  distance scoring sign-correct.
* Deadlines: node cap, soft/hard clocks, `stop` checks after every recursive call; UCI worker
  take/return of TT + histories covers stop/ponderhit/repeated-go/ucinewgame/panic paths
  (protocol_regressions covers each).
* Memory: all history/TT structures fixed-size or pre-reserved; KPK build now fallible
  (Phase 2); no hot-path allocation in the node loop (verified: move lists are inline arrays).
