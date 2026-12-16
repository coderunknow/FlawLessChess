# Historical session plan — 2026-12-10 (`arena/8916e2f0-flawlesschess`)

> Superseded by the active branch work recorded in `STATUS.md` and PR #33. The branch, baseline,
> and completion claims below are a dated snapshot, not instructions or live status.

## Context
- Branch: `arena/8916e2f0-flawlesschess`, base commit `b4ca6529d389bc4052aac915f498dca4f3d9487b`
  (`main` tip = PR #22 merge).
- Environment rebuilt after a sandbox restore (docs/ENVIRONMENT.md): Rust 1.100.1 at
  `/home/user/.toolchain/sysroot-1.100.1`, venv `/home/user/.venv` (python-chess 1.11.2 + pyyaml),
  clone unshallowed. Pinned SF19 opponents not re-provisioned (no strength run this session).

## Baseline (VERIFIED, frozen before changes)
- Commit `b4ca652`, working tree clean.
- `cargo fmt --all -- --check`: clean. `cargo clippy --all-targets --all-features -- -D warnings`: clean.
- `cargo test --release --locked`: 401 passed / 0 failed.
- Bench (`taskset -c 0`, config depth=10 positions=12 threads=1 hash_mb=16):
  signature `a5705924fdd4b5d1`, nodes 28,293,211.
- Baseline binary preserved: `/home/user/baseline/flawless-b4ca652` (SHA-256 `6f963f00…`).

## Audit findings (root-cause, measured — docs/SEARCH_PROFILE_2026-12-10.md)
Make/unmake runs 12.96 times per node; 215 M of the 366 M pairs per bench run are legality
filters. Of 149.8 M filtered candidates, 92.5 M are single-check non-king moves that neither
capture nor block the checker — provably illegal. `evaluate` runs 0.70 times per node at
~220–250 ns, and its 12-entry per-term vector is pure bookkeeping under the identity weights.
The `profile-search` wall timers are too expensive per call to attribute cost (recorded caveat).

## Implementation (all value-identical: same scores, same best moves, same bench nodes)
- [x] **`eval::search_total`**: the search path skips the per-term vector when the active weight
  set is the identity; `breakdown` / `term_vector` (tuner, CLI) unchanged; non-identity weights fall
  back to the full breakdown.
- [x] **Precomputed pawn geometry** (`ADJACENT_FILES`, `AHEAD_RANKS`, `PASSED_SPAN`) built from the
  same scalar formulas, with exhaustive equivalence tests (including all 2^16 pawn placements).
- [x] **One shared legality filter** (`keeps_legal` + `LegalCtx`) for `generate_legal` and
  `generate_legal_tactical` (was two near-identical loops).
- [x] **Single-checker evasion prefilter**: non-king moves off the check ray are dropped without
  make/unmake; en-passant destinations exempt (the ep capture can remove the checker from its side
  square). Bug caught by the bench value-identity gate and pinned by a python-chess fixture.
- [x] Tests: python-chess-verified evasion fixtures (6), seeded random-walk prefilter equivalence,
  exhaustive mask-table equivalence, passed-pawn-table equivalence — suite 408/0.
- [x] Batteries: diftest 2321/0, fuzz-legal 8351/8351, perft-random 906/0, UCI 12/12, malformed
  37/37, fuzz-uci 100/0, perft(5) 4,865,609, perft(6) 119,060,324, Python 42/42.
- [x] Pinned interleaved A/B vs the frozen baseline: **+15.49% mean nps, +15.87% median, 8/8 wins**,
  value identity in all 16 runs — `benches/nps-ab-2026-12-10-3/`.
- [x] Docs sync (this file, AGENTS_LOG, DESIGN_LOG, CHANGELOG, STATUS, SEARCH_PROFILE_2026-12-10).

## Result
Branch green locally (fmt, clippy `--all-targets --all-features -D warnings`, 408/0, perft gates,
bench anchor preserved). PR/CI follow. The move-generation half is a provable work reduction but
**not** separately shown to be faster on this bench (median −1.2%, inside noise); only the
evaluation half has a demonstrated, reproducible speedup.
