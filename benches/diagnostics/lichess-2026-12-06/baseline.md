# Baseline record — FlawLessChess evidence-driven upgrade, Phase 1

Recorded 2026-12-06 (Asia/Ho_Chi_Minh) on the session branch `arena/0bf5075e-flawlesschess`.

## Source revision

- Working branch base: `ced0fc2` (arena/3661c211) — **fast-forwarded to `7efd0b0`**
  (`git merge --ff-only origin/main`) before this record. Rationale: `ced0fc2` was a stale
  point missing 4 accepted ENGINE-4 source files (`src/history.rs`, `src/kpk.rs`,
  `src/prof.rs`, `src/sha256.rs`) and ~210 lines of `src/uci.rs` present on main; it also
  carried ~130 lines of divergent code around the **rejected** Texel-B outcome tuning.
  The frozen engine identity (below) belongs to main's engine, which is the engine line
  the Lichess bot deployments track. Fast-forward keeps all history (no rewrite).
- Baseline commit = **`7efd0b0ed9fa638af486be1d02b064a9b82864ca`** ("diagnostics: engine
  probe results (baseline-post-merge-2026-12-06, depths 8,10,12,14)"), identical to
  `origin/main` at record time.

## Binary identity (behavioral, deterministic)

Built locally with rustc 1.100.1 (20ddd0171 2026-11-25), `cargo build --release --locked`,
RUSTFLAGS=`-Clink-self-contained=no -Clink-arg=-fuse-ld=bfd` (local linker only).

| check | frozen record (GitHub runner run 47631586945) | local rebuild (this baseline) | match |
|---|---|---|---|
| `flawless bench` signature | `cb367fdefc74746e` | `cb367fdefc74746e` | YES |
| `flawless bench` nodes_total | 27,295,392 | 27,295,392 | YES (node-exact) |
| bench config | depth=10 positions=12 threads=1 hash_mb=16 tt_entries=2097152 | identical | YES |
| perft(5) | 4,865,609 | 4,865,609 | YES |

Binary sha256 differs between environments as expected (runner builds with
`-Ctarget-cpu=x86-64-v3` under fast-CI settings): runner `d87fb43e5c95…`, local
`4b2507df1978…`. Search node counts are codegen-independent here (deterministic
single-threaded search), so the node-exact match is the identity anchor.

## Game-side identity verification (limits)

- The two Dec-6 games were played by an external lichess-bot deployment; the bot's engine
  binary is not in this repository checkout and cannot be hashed from here. Source revision
  and binary identity of the **player binary are therefore unverifiable directly** — recorded
  as a limitation.
- Behavioral identity evidence: see `analysis.json` deep_dive entries — the baseline engine's
  own move choice at the collapse positions vs the moves actually played.
- PGN integrity: both games parse legal to the terminal position; both terminations are
  checkmates consistent with the recorded results (`analysis.json`: `legal=true`,
  `result_matches_checkmate=true` for both).
- Evaluation perspective convention (verified in prior king_danger_probe work): engine
  `score cp` = side-to-move POV; all drops in analysis.json are mover-POV
  (`drop = eval_before + eval_after_raw`).

## Baseline test battery (2026-12-06, full log: `baseline-battery.log`)

- `cargo test --release --locked`: all targets green (188+1+3+3+3+45+8+…; full result lines in log).
- `cargo fmt --check`: clean. `cargo clippy --all-targets --all-features -- -D warnings`: clean.
- Python suites (CI loop, 42 files): 41/42 green on first pass; `scripts/test_run_table.py`
  failed 1/127 checks because the STATUS.md quick-run-table claim ("last `src/` change …
  `fb52308`") went stale when the branch fast-forwarded (tool resolves the last src/ change
  to `a3b351d`, the PR-#11 merge). Established remedy executed:
  `scripts/refresh_run_table.py --write` (1-line change in STATUS.md) →
  `test_run_table.py` 127/0. The remaining 14 suites (test_refresh_run_table …
  test_ci_binary_staging) then all passed (`baseline-battery-tail.log`): **42/42 green**.

## Historical baseline points (for before/after comparisons)

- `flawless bench` signature `cb367fdefc74746e` / 27,295,392 nodes (fixed-node reference).
- perft(5) 4,865,609 (movegen correctness anchor).
- Engine-probe positions (`benches/diagnostics/probe-baseline-post-merge-2026-12-06.json`):
  12 tactical trap positions × depths 8/10/12/14 with best-move/played-move flags.
