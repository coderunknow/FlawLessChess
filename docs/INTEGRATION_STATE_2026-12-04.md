# PR #11 integration state — 2026-12-04 (Phase 0 record)

Verified from local refs and GitHub metadata before any further edits. This record distinguishes
**code readiness against the stacked base** from **readiness to integrate into `main`**.

## Verified state (checked 2026-12-04)

| Item | Value |
|---|---|
| PR #11 | OPEN, unmerged, `arena/18c59da3-flawlesschess` → `arena/3661c211-flawlesschess` |
| PR #11 head | `ca19c08ef0bbcfc80500869bdec80337ed07a289` (= mission verified HEAD) |
| PR #11 base branch tip | `ced0fc2bbd2a8c9407c90438db71ebf9f716b1d2` |
| PR #10 | **CLOSED 2026-12-03, NOT merged** (`mergedAt: null`), head `arena/3661c211-flawlesschess` |
| `main` | `6ab5b334` (PR #5 merge) — common ancestor of the whole stack |
| PR #11 vs its base | 15 commits, 85 files, +23,042/−121 |
| PR #11 stack vs `main` | 570 commits (everything PR #10 was meant to integrate, plus PR #11) |
| Rust baseline on HEAD | 315/0 (re-verified on a restored toolchain: rustc 1.99.0 b940084d7) |

## Which changes belong to the inherited PR #10 base

Everything at or below `ced0fc2` is the **stacked base**: the unified integration content of the
closed-unmerged PR #10 (Texel tooling and validation, run-table generation, UCI hardening,
historical benchmark machinery, and the whole PR #6–#9-era engine line). None of it is in `main`.
PR #11 does not modify that base; it builds on top of it.

## Which changes are unique to PR #11 (`ced0fc2..ca19c08`)

1. `55c85a6` — exact KPK solver + `examples/kpk_dump.rs` + `scripts/kpk_verify.py` (662,704-state
   independent verification, 0 mismatch).
2. `f9567bc` — bench evidence fingerprint (binary SHA-256 / source SHA / nodes / config).
3. `bda45f3` — ENGINE-9 registration + preregistered milestone benchmark.
4. `c113160` — Texel dataset label-source reporting, self-play corpus option, unbounded-fit diagnostic.
5. `d9d0259` — `build.rs`: track the HEAD symref target so the embedded source SHA cannot go stale.
6. `4e9f1e5` — stage-1 screen evidence (vs `ced0fc2`, vs `98e5cd9`), Texel validation results, ledgers.
7. `82fecb5` — status: restore the canonical generated run-table view (fixes hosted CI).
8. `3a2324a` — KPK review round: overlay below realized promotion, warm-up rehearsal, hardening.
9. `cebb878` — **move-ordering upgrade**: continuation history + capture history (`src/history.rs`).
10. `27e9097` — prereg: protocol 2 (3×200, seeds 20262021-23).
11. `308a3d4` — **history persistence across moves** (aged between searches, reset on `ucinewgame`).
12. `569acd7` — prereg: protocol 3 (3×200, seeds 20262031-33).
13–15. `faf19d3`, `fbda518`, `ca19c08` — AGENTS_LOG/STATUS/PR records, protocol-3 evidence manifests.

ENGINE-10 (protocol-3 candidate) = `308a3d4`, binary `45c05091…`; measured +27.27 Elo
[95% CI +1.16, +52.51] vs frozen pre-upgrade baseline `3a2324a` at 100 ms/move (600 games,
237/173/190). Relative claim only; absolute rating unmeasured.

## What must happen before this code can be integrated into `main`

The PR as it stands is **code-ready against its stacked base** but **not integrable into `main`**:

1. **The PR #10 dependency is unresolved.** PR #11's base branch is the head branch of a PR that was
   closed without merging. GitHub will not merge PR #11 into `main` through that base; merging PR #11
   as-is would only land the code on `arena/3661c211-flawlesschess`, still not in `main`.
2. **Owner action required (not an agent decision):** the repository owner must choose an integration
   path, e.g. (a) reopen/merge PR #10 first, then retarget or rebase PR #11 onto `main`;
   (b) retarget PR #11 to `main` accepting a 570-commit diff and re-review; or (c) open a fresh
   integration PR from a branch containing the whole stack. Retargeting PR #11 silently is forbidden
   by this task, so this decision is escalated to the owner with this record.
3. Until (2) happens, PR #11 remains OPEN and unmerged against `arena/3661c211-flawlesschess`, and
   all readiness claims are scoped to that base.

## Historical decisions that remain untouched

- ENGINE-7/8/9 identities, all preregistrations, seeds (consumed 20262001, 20262021-23, 20262031-33;
  reserved 20262002-04), manifests and every historical benchmark result — append-only, never
  rewritten. Protocol verdicts stand as recorded (protocols 1–2 INCONCLUSIVE, protocol 3 POSITIVE at
  its pre-registered criterion).
- HCE default weights, KPK legal-reasoner behavior outside this PR's scope, `runs_manifest.py`, the
  `arena/247fe7df` generated run table (known BRANCH-constant debt, kept as-is).
- No workflow, branch-protection, release, or PR-base changes in this task.


## 2026-12-05 verification addendum (appended; the 2026-12-04 snapshot above is historical)

Session: correctness, harness hardening and measured-performance work on PR #11, plus the
controlled Rust 1.99.0 → 1.100.1 toolchain promotion that preceded it.

**PR #11 state at the end of this session:** HEAD = the commit adding this addendum (tip of
`arena/18c59da3-flawlesschess`; its parent is `8150c47`), **34 commits** over base `ced0fc2`,
**123 files changed** (≈33.8k insertions). PR #11 remains OPEN and unmerged against
`arena/3661c211-flawlesschess`; no retarget/merge/close was performed.

**Work completed (2026-12-05), oldest first:**

| Commit | Change |
|---|---|
| `bed9eab` | bench metadata records the compile toolchain (`rustc:` line; legacy signature byte-for-byte unchanged) |
| `7843702` | six clippy 0.1.100 lints fixed with behavior-identical rewrites |
| `a5faf1e` | pinned Rust 1.99.0 → 1.100.1 (validated: identical search behavior, timing within runner noise; MSRV 1.80 job kept) |
| `6649687` | **UCI/KPK initialization race closed** — evaluator mode frozen per search; worker TT state carries the evaluator generation and pre-init bounds are invalidated at re-homing (engine-owned, active-worker and finished-uncollected cases); 5 deterministic regression tests |
| `a97e465` | texel opponent classifier: `import re` NameError fixed; exact `candidate`/`baseline` aliases (never `candidate-stockfish`); 12 new tests |
| `7810817` | same-commit no-op guard compares effective configurations exactly (disabled-module ablation is a no-op); single-run summary records both ablate masks; 3 dead tests registered (which exposed that provenance gap) |
| `27c0e79` | `history_lmr` zombie ablation term removed; Rust/Python vocabularies synchronized; live-consumer + vocabulary-sync regressions |
| `8150c47` | clippy follow-up on the new registry test (rustfmt/clippy 0.1.100 clean) |

**Validation (2026-12-05, Rust 1.100.1, release, `--locked`):**
`cargo fmt --all --check` clean; `cargo clippy --release --all-targets --all-features -- -D warnings`
clean; `cargo test --release --locked` **328/0** (5 new lifecycle/evaluator tests + 1 registry
consumer test); all `scripts/test_*.py` **42/42 suites green** (incl. test_texel_fit 23,
test_relative_benchmark 173 checks); `flawless bench` **27,295,392 nodes, signature
`cb367fdefc74746e`** (unchanged across every change); `flawless perft 5` = **4,865,609**.
Hosted CI on the exact final HEAD is verified on the PR #11 checks (all jobs incl. `msrv (rust
1.80)` and `windows x64 release artifact`), quoted in the session report.

**Qsearch optimization attempt (2026-12-05) — investigated and REVERTED:** with the
`profile-search` instrumentation (89% of nodes in qsearch at the bench workload), three
low-risk opportunities were implemented (per-move classification dedup in the quiesce filter
and search loops; bounded stack buffer replacing the quiet-mate `Vec`) and measured in
interleaved paired runs on the fixed 27,295,392-node bench (identical signatures on every
binary): the combined patch was **slower in 7/7 pairs** (median ≈ +1%, worst +6.8% — the
512-entry per-node stack buffer outweighs the removed allocation), and the classification
dedup alone was noise-neutral (5 pairs, mixed signs). Per the pre-stated decision rule the
change is **not retained**; the search tree is byte-for-byte the tree before the attempt.

**Remaining integration blocker (unchanged from 2026-12-04):** PR #10 is CLOSED and unmerged,
so PR #11's base `arena/3661c211` still stacks an unmerged PR. The owner decision remains
open: (a) merge PR #10 then retarget PR #11 to `main`, (b) retarget PR #11 to `main` accepting
the full-stack diff and re-review, or (c) a fresh integration PR containing the whole stack.
Until then PR #11 stays OPEN against `arena/3661c211-flawlesschess` and all readiness claims
are scoped to that base. Historical records (protocols 1–4, evidence, seeds, manifests) are
untouched by this session.
