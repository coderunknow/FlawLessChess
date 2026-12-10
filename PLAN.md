# FlawLessChess — Session Plan (2026-12-09, branch `arena/bd4f1316-flawlesschess`)

> **Continuation (post-merge):** PR #19 merged (`ab446ba`), PR #20 merged (`f2e2fe0`). Second
> optimization landed on the same branch: one-List move generation (+8.62% mean nps vs the
> frozen `f2e2fe0` baseline, `benches/nps-ab-2026-12-09-3/`) + random-walk equivalence fuzz.
> Batteries and value identity re-verified on the final tree (402/0).

## Context
- Branch: `arena/bd4f1316-flawlesschess`, base commit `3836743404b67cfe4044346692e1f7419ee175a9` (main tip = PR #18 merge).
- Environment rebuilt after sandbox restore (docs/ENVIRONMENT.md): Rust 1.100.1 at
  `/home/user/.toolchain/sysroot-1.100.1` (npm `@ihason/rust-portable-linux-x64@1.100.1`, bundle
  SHA-256 verified), venv python-chess 1.11.2 + pyyaml, pinned SF19 WASM opponents
  (`ccb130d7…`/`ee4f115b…` match BENCHMARKING.md).

## Baseline (VERIFIED, frozen before changes)
- Commit `3836743404b67cfe4044346692e1f7419ee175a9`, working tree clean at start.
- `cargo fmt --all -- --check`: clean. `cargo clippy --all-targets --all-features -- -D warnings`: clean.
- `cargo test --release --locked`: 397 passed / 0 failed.
- Bench (`taskset -c 0`, config depth=10 positions=12 threads=1 hash_mb=16):
  signature `a5705924fdd4b5d1`, nodes 28,293,211 — identical to the historical anchor.
- Baseline binary copied to `/home/user/baseline/flawless-3836743` (SHA-256
  `7aeb239f63c759c4e57a8b0106a64eaa4585ea4a5454a512281a0038f5c59187`).

## Audit findings (root-cause analysis of the hot path)
Profile record docs/SEARCH_PROFILE_2026-12-04.md: quiescence = 89% of nodes; eval ≤ ~9% of
per-node time (DESIGN_LOG 2026-12-09); movegen/legality is the lever. Structural waste found in
`quiesce_core` (src/search.rs), **value-identical** removal targets:
1. **Movegen before stand-pat**: every qsearch node generates moves before the stand-pat beta
   cutoff, which discards them. Most qsearch nodes cut at stand-pat.
2. **Full legal fallback for terminal detection**: when the tactical list is empty (quiet leaf),
   the code generates the ENTIRE legal move list just to tell stalemate from "no captures".
   `has_legal_move` (early-exit) answers the same question far cheaper.
3. **Queen-scan gating**: `queen_evasion` (per-queen `is_attacked`) is computed even when
   `flights_left == 0`, where every consumer of the mask is provably inert.
4. **`is_repetition`**: counts the whole hash window; only needs to know whether 2 matches exist
   (early exit at 2) — matters in long games.

## Implementation (all value-identical: same scores, same best moves, same bench nodes)
- [x] Fast-leaf path in `quiesce_core` for `initial_moves.is_none() && !in_chk && !quiet_possible`:
  draws → `has_legal_move` terminal test → stand-pat (beta cutoff) → tactical search. Old path
  (in check / queen layers / reused move list) kept byte-for-byte.
- [x] Queen-evasion mask computation gated on `flights_left > 0`.
- [x] `is_repetition` early exit at 2 hash matches.
- [x] Instrumentation (feature `profile-search` only): counters for fast-leaf hits / stand-pat
  cutoffs — evidence for the change, zero production cost.
- [x] New tests pinning the restructured precedence (fast-vs-historical equivalence on identical
  nodes, draw precedence before stand-pat ×2, repetition boundaries) — suite 401/0.
- [x] Batteries: diftest 2321/0, perft-random 906/0, fuzz-legal 8351/8351 (3 justified),
  UCI protocol 12/12, malformed 37/37, Python 42/42 (135/135 checks; quick-run table
  regenerated with the documented branch-history-fetch remedy).
- [x] Pinned interleaved taskset A/B vs frozen baseline binary (10 pairs): **+4.98% mean nps,
  +5.88% median, 10/10 wins**, value identity (signature `a5705924fdd4b5d1` + nodes
  28,293,211) in all 20 runs — `benches/nps-ab-2026-12-09-2/SUMMARY.md`.
- [x] Docs sync (PLAN.md, AGENTS_LOG.md, DESIGN_LOG.md, CHANGELOG.md, STATUS.md + run table).
- [x] Commit + push + PR + CodeRabbit review + merge + post-check.

## Result
**MERGED** — PR #19 merged into `main` as `ab446ba` at 2026-12-10T01:17:47Z, post-merge CI on
`main` green. Value identity proven (identical tree), speed +4.98% mean nps vs the frozen
`3836743` baseline under the min-noise protocol. CodeRabbit review completed: no actionable
comments, Merge Risk Minimal. No known blockers.
