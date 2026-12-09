# Quiescence tactical-movegen A/B evidence (2026-12-08)

## Change

Quiescence (`quiesce_core` in `src/search.rs`) previously called the full `generate_legal`
move generator at every recursive quiesce node. `generate_legal` generates all pseudo-legal
moves and legally filters each via make/unmake (testing king safety), which is the dominant
per-node cost of the leaf search. Quiescence only needs **captures and promotions**, not
quiet pushes or piece development.

A new tactical move generator (`generate_pseudo_tactical` / `generate_legal_tactical` in
`src/movegen.rs`) produces exactly captures (incl. en passant) and non-capture promotions,
in the same per-piece order as `generate_pseudo_legal`. `quiesce_core` computes the
queen-evasion/threat preconditions (pure geometry, no movegen) before movegen and selects
the tactical generator by default, falling back to full `generate_legal` only when the
tactical list is empty (exact mate/stalemate detection) and when a queen-flight/threat
quiet layer is active (needs quiet moves).

## Value-identity

- **Set-equivalence**: `generate_legal_tactical` produces a set identical to filtering
  `generate_legal` by `is_capture || promo != NONE`. Direct differential over 12 positions:
  **0 mismatches**.
- **Bench signature**: `a5705924fdd4b5d1` unchanged in every A/B run.
- **Depth-14 search scores**: `score` + `bestmove` match the baseline exactly on 5 varied
  FENs (UCI `go depth 14`).
- The startpos depth-10 node count is intentionally lower (575,914 vs 578,884) because
  fewer moves are generated at quiesce leaves; the bestmove and all search values are
  unchanged.

## A/B methodology

- **Baseline**: frozen commit `c10379d64902ab512c47ecbf523c5181bfb13d64` (Merge PR #14),
  binary `/tmp/flawless-baseline`, sig `a5705924fdd4b5d1`, nodes 28,293,211.
- **Optimized**: working-tree build with quiesce tactical-movegen, binary
  `/tmp/flawless-quiesce-opt`.
- **Config**: `flawless bench` = depth 10, 12 positions, 1 thread, 16 MB TT.
- **Noise control**: `taskset -c 0` (single core), interleaved arm order (baseline then
  optimized, repeated), no concurrent load on the pinned core during each run.
- **Harness**: `scripts/ab_pinned.sh`-style 2-arm interleaved runner (`/tmp/ab_quiesce.sh`).

## Results (6 runs, interleaved, pinned to core 0)

| run | baseline nps | quiesce-opt nps | delta | sig_match |
|-----|-------------:|----------------:|------:|:---------:|
| 1   | 290,054      | 376,175         | +29.69% | YES |
| 2   | 296,375      | 382,089         | +28.92% | YES |
| 3   | 296,244      | 387,150         | +30.69% | YES |
| 4   | 297,875      | 382,528         | +28.42% | YES |
| 5   | 296,637      | 377,404         | +27.23% | YES |
| 6   | 301,246      | 383,836         | +27.42% | YES |

| arm       | mean nps | median nps | min nps | max nps |
|-----------|---------:|-----------:|--------:|--------:|
| baseline  | 296,405  | 296,506    | 290,054 | 301,246 |
| quiesce-opt | 381,530 | 382,308   | 376,175 | 387,150 |

- **Mean delta: +28.73%**, **median delta: +28.67%**, range +27.23% to +30.69%.
- **6/6 runs positive**, **6/6 runs value-identical** (bench signature matches).

## Conclusion

The quiesce tactical-movegen is a real, reproducible ~29% nps speedup with full
value-identity. It is the dominant optimization in this PR, superseding the earlier
eval-mobility+space fusion (which was value-identical but speedup-neutral: the compiler
already CSE'd the duplicate attack generation, confirmed by a 3-way A/B showing fusion-delta
within noise, +0.16%/+0.16%/+0.87%/-0.48%).
