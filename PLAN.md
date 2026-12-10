# FlawLessChess — Session Plan (2026-12-10, branch `arena/3f17ca39-flawlesschess`)

## Context
- Branch: `arena/3f17ca39-flawlesschess`, base commit `f2e2fe0b03dfdcdb32604f21749537da128c2db7`
  (main tip = PR #20 merge).
- Environment rebuilt after sandbox restore (docs/ENVIRONMENT.md): Rust 1.100.1 at
  `/home/user/.toolchain/sysroot-1.100.1` (npm `@ihason/rust-portable-linux-x64@1.100.1`, component
  SHA-256SUMS verified), venv python-chess 1.11.2 + pyyaml, pinned SF19 WASM opponents
  (`ccb130d7…`/`ee4f115b…` match BENCHMARKING.md).

## Baseline (VERIFIED, frozen before changes)
- Commit `f2e2fe0b03dfdcdb32604f21749537da128c2db7`, working tree clean at start.
- `cargo fmt --all -- --check`: clean. `cargo clippy --all-targets --all-features -- -D warnings`: clean.
- `cargo test --release --locked`: 401 passed / 0 failed.
- Bench (`taskset -c 0`, config depth=10 positions=12 threads=1 hash_mb=16):
  signature `a5705924fdd4b5d1`, nodes 28,293,211 — identical to the historical anchor.
- Baseline binary copied to `/home/user/baseline/flawless-f2e2fe0` (SHA-256
  `68beb57629da09a7364fa454b16036ae70af790d99ca6bf891a1d257c1cf189d`).

## Audit findings (root-cause analysis; new search-profile timers)
Added cumulative wall-clock timers to `profile-search` (eval / has_legal_move / make+unmake,
compiled out of production). Instrumented attribution at the baseline: make+unmake 22.8%
(367.0M makes, 66 ns/pair), has_legal_move 18.8% (19.79M calls, 1012 ns/call — the full
pseudo-legal list was materialised before the early-exit filter), eval 11.6% (19.78M calls,
625 ns/call), remainder ~47% (movegen, ordering, TT, search logic + timer overhead).

## Implementation (all value-identical: same scores, same best moves, same bench nodes)
- [x] **Lazy `has_legal_move`**: candidates are probed as they are enumerated (pawns → knights →
  sliders → king → castling) and the probe returns at the first legal move — no full pseudo-legal
  list materialisation. Same legality rule as `generate_legal` (fast-path predicate + make/unmake
  for king/pinned/ep/check); one promotion representative suffices for the existence question
  (occupancy-identical across variants). Castling preconditions precede the probe.
- [x] **Position mailbox** `board: [u8; 64]` (`NO_PIECE = 255`), maintained exclusively by
  `add_piece`/`remove_piece`: O(1) moving/captured-piece identification in `make_move` (was two
  up-to-6-iteration bitboard scans), O(1) `piece_on`/`captured_piece` (used by unmake, ordering,
  delta pruning). Mailbox-vs-bitboard consistency added to `debug_check_invariants`.
- [x] **Precomputed colour-relative tie keys** in `order_and_score` (the insertion sort recomputed
  both keys on every score-tied comparison; quiet histories tie heavily at 0) — byte-identical
  order, same primary score, same tie rule.
- [x] **Enemy-queen scan gated on `flights_left > 0`** in `quiesce_core` (every consumer is
  conjunctively inert with no budget left).
- [x] **`MOVE_LIST_CAPACITY` 512 → 336** (smallest provably sufficient capacity: generator bound
  ≤ 323 for accepted positions; ~34% less stack zero-fill per `MoveList::new()`, ~14M+ lists per
  bench run; hard overflow assert unchanged as the fail-loud guard).
- [x] Instrumentation (feature `profile-search` only): cumulative ns timers — evidence for the
  attribution, zero production cost.
- [x] New tests pinning the restructured precedence (promotion-only legal set, capture-promotion
  and castling polarity) — suite 403/0.
- [x] Batteries: diftest 2321/0, perft-random 1044/0, fuzz-legal 8351/8351 (3 justified), UCI
  protocol 12/12, fuzz-uci 100/0, fen-extremes 200/0, python 42/42 (135/135 checks; the
  quick-run table regenerated with the documented branch-history-fetch remedy).
- [x] Pinned interleaved taskset A/B vs frozen baseline binary: intermediate tree (10 pairs)
  **+18.50% mean nps, +17.49% median, 10/10 wins** — `benches/nps-ab-2026-12-10/SUMMARY.md`;
  FINAL candidate with `MOVE_LIST_CAPACITY` 336 (10 pairs) **+28.08% mean nps, +28.35% median,
  10/10 wins** (min +25.32%, max +29.51%) — `benches/nps-ab-2026-12-10-2/SUMMARY.md`; value
  identity (signature `a5705924fdd4b5d1` + nodes 28,293,211) in all 40 runs.
- [x] Docs sync (PLAN.md, AGENTS_LOG.md, DESIGN_LOG.md, CHANGELOG.md, STATUS.md + run table).
- [x] Commit + push + PR + CodeRabbit review + merge + post-check.

## Result
(filled after merge)

