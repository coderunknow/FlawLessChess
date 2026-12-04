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
