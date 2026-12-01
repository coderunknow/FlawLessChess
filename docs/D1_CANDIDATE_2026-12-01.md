# D1 candidate integration note (session branch `arena/f1367b7a-flawlesschess`, 2026-12-01)

This session runs on its own branch (Arena session-branch policy), fast-forwarded to PR #6's
content (`5b12711` lineage). Everything here is a strict superset of the PR branch at the merge
base, authored to be merged into `arena/247fe7df-flawlesschess` when that branch's owners
choose to. Nothing here touches historical evidence, registered identities, or the shipped
default behaviour.

## What this branch adds (top to bottom)

1. **P1 evidence provenance (required fix).** `scripts/match.py` and `scripts/relative_benchmark.py`
   now record the effective `FLAWLESS_MODULES` spec in every manifest (unset case included),
   exactly like `FLAWLESS_ABLATE`. Before this, a module run and a classical run from the same
   commit/seed/binary hash produced indistinguishable manifests — evidence identity was
   ambiguous by construction. `relative_benchmark.py` aggregation fails closed on replicates
   with different module specs. Regression tests: `test_match.py::test_e2e_module_condition_recorded`,
   `test_relative_benchmark.py::test_replicates_with_different_module_specs_cannot_be_combined`.

2. **D1 research term `king_danger` (registered follow-up, DEEP_AUDIT §13).** `src/eval.rs` +
   `src/ablation.rs` + `src/main.rs`. The term replaces the `king_safety` danger component when
   its explicit module name is enabled; it is never swept into `all` (the accepted candidate-M
   block), so the ENGINE-7 build stays reproducible and the default path is byte-identical
   (bench signature `4ba9e3cc338dcba7` — the `anchor-verify` gate). Design, constants and the
   exactly-once classification rules are registered in `PREREGISTRATION.md` ("D1 research-term
   amendment 2026-12-01") **before any match result**. Docs: `docs/ABLATIONS.md` TERMS table
   synced; `AGENTS_LOG.md` session entry.

3. **Benchmark request schema: per-variant `"modules"` spec** carried to the candidate seat as
   `FLAWLESS_MODULES` (default empty; extended profile unchanged — full candidate only).
   Resolver suite `scripts/test_benchmark_request_resolver.py` (42 checks) covers the
   accept/reject cases.

## Validation on this branch

* All 26 registered Python suites pass locally (untruncated output recorded in AGENTS_LOG).
* Hosted Rust validation: this sandbox has no Rust toolchain (static.rust-lang.org unreachable)
  and `workflow_dispatch` is blocked for the sandbox token (HTTP 403), so the CI recipe
  (`cargo fmt --check`, `clippy -D warnings`, `cargo test --release --locked`, `cargo build
  --release --locked`) cannot be triggered directly. The `engine-probe` push-marker dispatch
  (run label `d1-candidate-2026-12-01`) runs `cargo build --release --locked` AND
  `cargo test --release --locked` on this tree and commits the logs to
  `benches/diagnostics/probe-d1-candidate-2026-12-01-*.txt` — treat those committed logs as the
  validation record. `cargo fmt --check` / `clippy -D warnings` remain unverified here and must
  be run on the PR branch (CI) when this content is merged there.

## Evidence invariants kept

* Historical raw records untouched (append-only log entries; no file under `benches/evidence/`
  modified). `verify_evidence.py` still reports exactly the two incomplete sets
  (A/topple-0.2.1 rev 72; B/akimbo-0.1.1 rev 73) and nothing else.
* ENGINE-7 dev identity (bench signature `4ba9e3cc338dcba7`) and ENGINE-4 frozen identity
  (`bbf9582d…`, commit `cb7242c…`) untouched; no signature or identity file edited.
* Registered seeds, thresholds and statistical methods unchanged. The D1 registration uses NEW
  seeds (20261205–20261208); the superseded seeds (20261201, 20261124/25/26) are never reused.

## Suggested integration order for the PR branch

1. Cherry-pick/merge `644771a` (provenance fix) — independent, self-contained, tested.
2. Merge `201d27d` (D1 term) + `643806c` (request schema) + `7e3c8ce` (preregistration).
3. Run the CI recipe on the merged head (fmt/clippy are the two gates not covered by the probe).
4. Dispatch the screening request (`benches/benchmark-request.json` revision 7+) per the
   registration; classify per PREREGISTRATION.md exactly once.
