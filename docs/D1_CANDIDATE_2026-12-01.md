# Session convergence note — 2026-12-01 (`arena/f1367b7a-flawlesschess` ↔ PR #6 content)

Two parallel sessions attacked the registered king-attack weakness (DEEP_AUDIT §13) on
2026-12-01 and registered two designs for the same term name before any result:

* **Candidate N** (PR branch, `51d06ae`, PREREGISTRATION.md "Candidate N"): attacker-weighted
  king-zone danger at the classical king-attack unit scale (1/2/2/3/5/1), priced at one tempo
  (12 cp) per net unit, defender-subtracted at the same scale, no home-rank gate. Registered,
  tested, landed on the PR branch first. The repository ships THIS implementation.
* **D1** (this branch, `201d27d`, PREREGISTRATION.md "D1 research-term amendment"): an alternate
  model (material-ratio weights, quadratic-linear pricing). **RETRACTED before any result** —
  registered, never built into a measured candidate, dropped at merge `e6a010a`. The retraction
  is recorded append-only in PREREGISTRATION.md with a ledger row.

## What this branch contributes to the converged tree

1. **P1 evidence provenance (kept; REQUIRED by Candidate N's own screening plan).**
   Candidate N's stage 1 compares the SAME commit with the module on vs off. Without the fix
   this branch carries (`scripts/match.py` + `scripts/relative_benchmark.py` record the
   effective `FLAWLESS_MODULES` spec in every manifest, unset case included; aggregation fails
   closed on mixed specs), those two arms' manifests would be indistinguishable — the exact
   ambiguity the `flawless_ablate` recording was added to prevent. Regression tests:
   `test_match.py::test_e2e_module_condition_recorded`,
   `test_relative_benchmark.py::test_replicates_with_different_module_specs_cannot_be_combined`.
2. **Per-variant `"modules"` spec in the benchmark request schema** (default empty), carried to
   the candidate seat as `FLAWLESS_MODULES` — the runnable vehicle for module-vs-default
   screens through the pinned-baseline workflow. Resolver suite (42 checks) covers
   accept/reject cases; the extended profile still runs the full candidate only.
3. **Candidate-M identity note** (`docs/ABLATIONS.md`): `all` now names six terms (Candidate N
   joined `MODULE_TERMS`); the accepted five-term build (59/120, 49.17%) reproduces via the
   explicit list `FLAWLESS_MODULES=pawn_structure,fortress,progress,htn,king_safety`, and the
   manifest fix keeps every future run identity-safe regardless.

## Validation record

* All 29 registered Python suites pass on the converged tree (untruncated run 2026-12-01:
  124+46+42+104+401+100+... checks, zero failures — the full battery includes the PR branch's
  evidence-byte/merge-identity/seating audits).
* Hosted Rust validation: this sandbox has no Rust toolchain and `workflow_dispatch` is
  token-blocked (HTTP 403); the `engine-probe` push-marker dispatches carry the hosted
  `cargo build --release --locked` + `cargo test --release --locked` record
  (`benches/diagnostics/probe-*-tests.txt`). `cargo fmt --check` / `clippy -D warnings` run on
  the PR branch's CI when this content lands there.

## Evidence invariants kept

* Historical raw records untouched by this branch; `verify_evidence.py` result on the converged
  tree recorded in AGENTS_LOG (expected: exactly A/topple-0.2.1 + B/akimbo-0.1.1 incomplete
  until the recovered sets land).
* ENGINE-7 bench signature `4ba9e3cc338dcba7` and the ENGINE-4 frozen identity untouched.
* Registered seeds/thresholds/methods unchanged; D1's seeds (20261205–08) were never used and
  are burned with the retraction; Candidate N's registered seeds (20261202/20261203) govern its
  screening.
