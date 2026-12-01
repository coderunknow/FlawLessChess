# Correctness audit — main @ 6ab5b33 (branch arena/b9596823-flawlesschess)

Date: 2026-12-01 (UTC). Scope: the checked-out `main` baseline on this session branch.
This record does **not** cover PR #6 (`arena/247fe7df-flawlesschess`), which is not present on this branch.

## Environment

- Toolchain: rustc/cargo 1.99.0 (installed from the npm `@toolchain-bin` packages pinned in `docs/ENVIRONMENT.md`).
- Python: 3.11.2 venv at `/home/user/.venv`, `chess==1.11.2` (python-chess, test-only).
- Host: Linux, 2 vCPU. Binary: `target/release/flawless`, sha256 `423d7f323c245ff0dc7ac03a849280f4de53b5d26d6d1475df90f9ba59e7a1a2`.

## Mandatory gates (exit codes)

| Command | Exit |
|---|---|
| `cargo fmt --all -- --check` | 0 |
| `cargo clippy --release --all-targets --locked -- -D warnings` | 0 |
| `cargo test --release --locked` | 0 (49 + 3 + 3 + 3 + 43 + 12 + 51 + 11 tests passed, 0 failed) |
| `cargo build --release --locked` | 0 |

## CI-equivalent Python suites (all exit 0)

`scripts/test_aggregate_60.py`, `test_make_batch_dispatch.py`, `test_match.py` (111 checks),
`test_mate_proof_classify.py`, `test_merge_batch_runs.py`, `test_power_analysis.py`, `test_probe_io.py`,
`test_rating_estimator.py` (65 checks), `test_recover_download.py`, `test_reduced_sample.py`, `test_windows_artifact.py`.

## Correctness and protocol probes

| Probe | Result |
|---|---|
| `scripts/diftest.py` (differential vs python-chess, depth 2) | PASSED, 2321 positions, 0 mismatches |
| `scripts/perft_random_differential.py` | PASS, 302 positions, 906 checks, 0 failures |
| `scripts/perft_oracle.py --check` (startpos d4, Kiwipete d3, CPW pos 3 d4, CPW pos 4 d3, pos 5 d3) | MATCH on all 5 |
| `scripts/uci_protocol_probe.py` | 12/12 |
| `scripts/uci_malformed_probe.py` | 37/37 |
| `scripts/fuzz_uci_grammar.py 7 200` | 200 sessions, 0 failures |
| `scripts/fuzz_interleave.py` | 0 failures |
| `scripts/fuzz_fen_extremes.py` | 200 cases, 0 failures |
| `scripts/fuzz_legal_differential.py` | 8351 checked, 0 disagreements (3 engine-rejected legal moves justified by material bound) |
| Mate-in-1 (Ra8#, Qxf7#) at `go depth 8` | bestmove legal, delivers mate (verified with python-chess) |
| Terminal: checkmate, stalemate, KK, adjacent kings | `bestmove 0000` on checkmate/stalemate; adjacent-king FEN rejected with `info string` error |

## Determinism

`flawless bench` signature on this build: `141943aa23b3fc68`, identical on two runs (5.0–6.0 s, ~619k nps, 3.12M nodes at depth 10).

## Findings

**Confirmed defects: none** in the probes above.

**Harness artifacts (not engine defects, recorded to avoid false positives):**

1. Piping `go depth N` and `quit` together makes the engine stop the search at once (`info nodes 1`, first generated move). The engine behaves as the UCI spec allows: `quit` must exit as soon as possible. Probes must wait for `bestmove` before sending `quit`. Verified: with a 4 s delay before `quit`, the same position reports `info depth 1 ... score mate 1` and `bestmove a1a8`.
2. An unquoted shell variable split a FEN into multiple argv entries. The engine rejected the partial FEN with exit 1 (`expected at least 4 fields`). Quoting fixed it.

**Identity note (not a defect, but important for the mandate):**

- The ENGINE-7 signature `4ba9e3cc338dcba7` does **not** appear in this `main` checkout. The `main` bench signature is `141943aa23b3fc68`.
- The ENGINE-4 binary SHA-256 `bbf9582d…c329` and source commit `cb7242cb…` do not appear in this checkout. `git cat-file` reports the commit as absent from this clone.
- This branch therefore cannot verify either historical identity. Those identities belong to PR #6 / its branch and were not audited here.

## Not done in this pass

- No code changes: no confirmed defects were found on this baseline, so none were fixed.
- Search-strength experiments, NPS/perf work, KPK/Syzygy/SMP/NNUE investigation, and campaign evidence recovery were not performed. They need a preregistered design and, for campaign work, the PR #6 branch.
