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

## 2026-12-06 integration-audit addendum (appended; the two snapshots above remain historical)

Session: full evidence-driven integration audit of PR #11 and its inherited PR #10 base, to establish
the exact remaining requirements for integrating the whole stack into `main`. Audit-only: no PR or
branch was merged, reopened, retargeted, closed, or force-pushed; no code behavior, benchmark anchor,
historical evidence, seed, or preregistration was changed.

### A. Verified state at the audit head

| Item | Value (verified 2026-12-06) |
|---|---|
| PR #11 | OPEN, `MERGEABLE`, merge state `CLEAN`, base `arena/3661c211-flawlesschess` |
| PR #11 head | **`c1baca8631d774708d4cd0883fc6af6791945aa3`** (`c1baca8`), 36 commits / 125 changed files over `ced0fc2` (+34,012/−245) |
| PR #10 | **CLOSED 2026-12-03T16:46Z, NOT merged**, head `arena/3661c211-flawlesschess` = **`ced0fc2`** |
| `main` | `6ab5b3349264` (PR #5 merge) — common ancestor of the stack; **`protected: false`, rulesets `[]`** (re-verified; the classic protection detail endpoints remain 403 for this token, which is moot while the branch is unprotected) |
| Exact dependency chain | `main` `6ab5b334` → **555 commits** → `ced0fc2` (PR #10 tip; = body-cited `838ec0b` + `f3aedd7` + `ced0fc2`) → **36 commits** → `c1baca8` (PR #11 tip). Total **591 commits**, **494 files, +190,890/−1,087** vs `main` |
| Hosted checks on `c1baca8` | CI `47509556050` green (ubuntu-latest, windows-latest, msrv 1.80, windows x64 release artifact); anchor-verify `47509556162` green — but its **deep jobs (build-anchors, `verify-flawless`/WANT_SIG) SKIPPED** behind the deliberate-verify gate (top commit was docs-only); local battery on `c1baca8` verified bench `cb367fdefc74746e` / 27,295,392, perft(5) 4,865,609, 328/0 Rust, 42/42 Python, KPK oracle 662,704/0/0 |
| Hosted checks on `ced0fc2` | 4 runs all `success` on the exact SHA (CI `47052284364`, anchor-verify `47052284356`, anchor-research `47052284467`, concurrency-smoke `47052284421`) |
| Review threads | PR #10: 13 total / 0 unresolved (body record; the `/pulls/{n}/threads` endpoint 404s for this token, re-checked 2026-12-06). PR #11: 30 total / 30 resolved (session record). PR #11 reviewDecision is empty (no formal approval state) |

### B. PR #10 reconciliation against current source (task 1–2; supersedes the readiness record where noted)

| Historical item (PR #10 record) | Status at `c1baca8` | Evidence |
|---|---|---|
| **ENGINE-8 identity decision** (blocker 1; §12.2) | **OPEN — owner decision, REFRAMED below** | Node-count chain and identity analysis in §C |
| **Quiet-mate quiescence** (Major 8 deferral; FAILURE_LEDGER 2026-12-02) | **RESOLVED by PR #11** | `docs/Search_Correctness_2026-12-03.md` §1; gate bounded to the queen layers; tests `quiet_mate_is_kept_by_queen_flight_quiescence`, `quiet_mate_gate_is_bounded_to_the_queen_layers`, `quiet_mate_gate_is_colour_symmetric` in `src/search.rs`; nodes 35,098,299 → 35,101,104 (+0.008%), signature preserved |
| **TT cutoff ignored the check-extension budget** (deferred, default-active) | **RESOLVED by PR #11** | `docs/Search_Correctness_2026-12-03.md` §2; contextual key mixes halfmove clock + remaining extension budget (`EXT_BUDGET = 3`); test `extension_budget_context_separates_entries` (`src/tt.rs`); nodes +0.61%, depth-6 corpus −27.6% |
| **Independent review of the final head** (M10) | **OPEN** | PR #10: final head never independently reviewed (CodeRabbit quota; self-review labelled as such). PR #11: two CodeRabbit rounds (30 threads, all resolved) covered `ced0fc2..1cfa611`; the 11 commits after that review (`bed9eab`…`c1baca8`) and PR #10's two trailing commits (`f3aedd7`, `ced0fc2`) have **no independent review coverage** (CodeRabbit check on `c1baca8` = `skipping`) |
| **Branch protection unreadable (403)** (M-BP) | **PARTIALLY RESOLVED — fact established** | Re-verified 2026-12-06: `branches/main` → `protected: false`; `rulesets` → `[]`. `main` has **no protection at all**; the 403 on the classic detail endpoints has no practical consequence while unprotected. Whether `main` *should* require checks/reviews is an **owner decision** |
| **Outpost revert** (owner; legacy ledger decision (e), PR #9 proposal) | **OPEN — owner decision** | The tree KEEPS the enemy-blocker fix (ENGINE-8 component; `src/eval.rs`, one-step push block exact for ranks 4..=5 / 2..=3; tests `b7_w`/`b7_m`/`no_b7_w` in `tests/correctness.rs`). Per `docs/LEGACY_PR_LEDGER_2026-12-02.md`, reverting would change the ENGINE-8 identity and require new identity + evidence |
| **~90 unverified Minors + deferred campaign-tooling Majors** (§12.3) | **OPEN — recorded, still unverified** | Index preserved: PR #10 review `6152691904` (57 KB; 29 actionable blocks) + inline comment `4771045595`. File-level supersession: of 22 finding-referenced files, **5 were changed by PR #11** (`engine-probe.yml`, `rating-run.yml`, `match.py`, `test_job_plan.py`, `src/eval.rs`) — findings there sit in changed context and PR #11's rounds re-reviewed those diffs; **17 are unchanged** — findings keep their PR #10 status verbatim (incl. `refresh_run_table.py` BRANCH debt, `rating_estimator.py` joint-eligibility, `merge_batch_runs.py`, `verify_evidence.py`, `test_recovery_dispatch.py`) |
| Five review-thread fixes (M1 ablation race `kogr`, M2 Windows `.exe` hash `lCiw`, M3 cancel/cleanup `l4Du`/`mcEj`, M12 `match.py` limits `mqpc`) | **ALL PRESENT in current source** | `override_is_not_visible_to_other_threads` (`src/ablation.rs:281`); positive-limit guards (`scripts/match.py`); `test_evidence_out_rejects_traversal_under_the_prefix`; declared-`shard_index` authority (`scripts/collect_completed_shards.py`). PR #11 did not regress them |
| Advisory benchmark `46868510958` (M7) | **CLOSED** | Completed: 35.0% (14.0/40), `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE`; diagnostic only, not tuned against |
| ENGINE-4 reconciliation (M8), legacy PR closures (M11) | **DONE as recorded** | PRs #2, #6–#9 closed unmerged; branches preserved; PR #7 excluded from release history |
| M5 gap: `actions/*` pinned to major tags | **OPEN (hardening)** | `actions/{cache,checkout,download-artifact,upload-artifact}@v4`, `setup-python@v5` unchanged |
| M2 artifact-contents gap (download EOF) | **LOW / functionally covered** | `windows-latest` job runs the PE check + `scripts/test_windows_artifact.py` (24/24) on every CI; the old blob-download inspection gap is not a live risk |
| Rating gate FAIL on canonical evidence | **UNCHANGED — not a merge requirement** | Standing policy (PR #10 §2): rating campaigns gate nothing in this stack. No campaign was dispatched, modified, or cancelled |

### C. ENGINE-8 identity: exact facts for the owner decision

The bench signature `cb367fdefc74746e` (WANT_SIG, `anchor-verify.yml` L250) hashes only
`(fen, depth, bestmove)` — it is a **PV-compatibility anchor, not a tree identity**. The tree
evolved as follows (all depth-10, 12 positions; signature invariant at every step):

| Stage | Commit | Bench nodes | Registration |
|---|---|---|---|
| ENGINE-8, quiet-threat OFF (pre-`8d6a78e`) | `c582611`-era | 33,956,679 | ENGINE-8 identity read from hosted run 46840312359 (`a2e9f3f`) |
| ENGINE-8, quiet-threat ON (default-active) | `8d6a78e` | 35,098,299 | the undecided tree change (PR #10 blocker 1) |
| + quiet-mate quiescence fix | PR #11 (Search_Correctness §1) | 35,101,104 | measured +0.008%; 3 regression tests |
| + TT extension-budget fix | PR #11 (Search_Correctness §2) | 35,313,900 | measured +0.61%; = frozen baseline `3a2324a` |
| + ENGINE-10 histories | `308a3d4` | **27,295,392** | **ENGINE-10 registered** (binary `45c05091…`); protocols 1–3 preregistered; +27.3 Elo [95% CI +1.2, +52.5] screening-only vs `3a2324a` |
| current head (P4 `history_lmr` reverted `462bd65`; qsearch attempt measured-slower and reverted) | `c1baca8` | 27,295,392 | behavior-identical to ENGINE-10 default; verified |

**Owner decision required (unchanged in kind, sharpened in scope):** ratify the identity chain above
(ENGINE-8 name applies to `a2e9f3f`-era records; the current tree is ENGINE-10 + measured correctness
fixes under their own registrations), **or** require fresh identity verification for the stack before
any gate claims. No campaign or gate is affected by the choice (rating gates are not stack-merge
requirements). Nothing here re-labels or mixes identities.

### D. Stale or contradictory documentation found (task 4)

1. **PR #10 body** cites head `838ec0b`; the actual final head is `ced0fc2` (`f3aedd7` eval opt-in
   per-term weights — identity-default, rejected `WEIGHTS_TEXEL_B` opt-in only — plus a docs commit).
   Both trailing commits have hosted CI green on `ced0fc2` but no recorded independent review.
   Not edited (historical record; append-only policy).
2. **PR10_MERGE_READINESS §2/M6** node count `33,956,679` — stale by its own §12.2 note; superseded
   by the §C chain above.
3. **This file's 2026-12-04 snapshot** ("15 commits, 85 files", "570 commits") — superseded by
   §A (36/125; 591). The 2026-12-05 addendum's "34 commits, 123 files" is likewise historical.
4. **FAILURE_LEDGER** quiet-mate and TT-budget deferral entries — superseded by the PR #11 fixes
   (§B). Ledger stays append-only; resolution recorded here.
5. **STATUS.md** top block and root **MERGE_READINESS.md** — historical (2026-12-01 / PR #1 era)
   with their own scope banners; current-state blocks appended 2026-12-06. No rewrite.
6. **PR #11 body** — current (counts and validation matrix updated 2026-12-06 to `c1baca8`).

### E. Prioritized integration checklist (task 6; acceptance criteria per item)

**P0 — owner decisions (nothing below can proceed to merge without 1–4):**

1. **Integration path** for the stack: (a) restore/merge PR #10 then retarget/rebase PR #11 onto it,
   (b) retarget PR #11 to `main` (591-commit diff + full re-review), or (c) fresh integration PR
   containing the stack. _Acceptance:_ an explicit owner choice recorded in this file; the resulting
   PR shows the full stack diff (494 files vs `main`) with CI + anchor-verify green on its head.
2. **ENGINE-8 identity ratification** (§C): accept the identity chain, or commission fresh identity
   verification. _Acceptance:_ a dated owner decision appended here; `WANT_SIG` handling unchanged
   unless the owner commissions an explicit re-anchor with new evidence.
3. **Outpost revert decision** (legacy (e)): keep the enemy-blocker fix (current tree) or revert
   (new identity + new evidence required). _Acceptance:_ dated owner decision appended here.
4. **Independent review of the final stack head** covering the post-review gap
   (`bed9eab`…`c1baca8`, `f3aedd7`, `ced0fc2`): CodeRabbit quota restored, a human reviewer, or an
   explicit owner waiver citing this audit's adversarial record. _Acceptance:_ a review of the final
   head that finds nothing blocking (or a waiver), followed by green hosted CI on that same head;
   any later push re-triggers both.

**P1 — integration-time verification (agent-actionable once a path exists):**

5. Full gate battery on the exact integration head: `cargo fmt --all --check`; `cargo clippy
   --release --all-targets --all-features -- -D warnings`; `cargo test --release --locked`
   (328+ tests); all `scripts/test_*.py` (42 suites); KPK oracle `cargo run --release --example
   kpk_dump | scripts/kpk_verify.py` (662,704 / 0 / 0); `flawless bench` = `cb367fdefc74746e` /
   27,295,392; `flawless perft 5` = 4,865,609. _Acceptance:_ every number exact on that head.
6. **Hosted deep verification on that head:** anchor-verify's `verify-flawless` (WANT_SIG) and
   anchor builds must RUN (workflow_dispatch, or a code-touching top commit) — the
   deliberate-verify gate skipped them on `c1baca8`. _Acceptance:_ green anchor-verify run whose
   `Verify bench signature and hash` step is executed, not skipped.
7. Docs sync at merge time: this file + `AGENTS_LOG.md` + `STATUS.md` + PR description cite the
   integration head and the P0 decisions. _Acceptance:_ no stale head/commit counts in any
   current-state claim.

**P2 — bounded follow-ups (non-blocking per the standing scope policy; scheduled, not hidden):**

8. Triage the PR #10 finding index (review `6152691904`, 29 actionable + recorded Minors): each
   item dispositioned fixed / verified-not-an-issue / waived-with-reason, prioritizing the 17
   unchanged files. _Acceptance:_ a disposition file citing per-item evidence.
9. `refresh_run_table.py` BRANCH-constant debt (legacy generated table) and
   `rating_estimator.py` joint-eligibility — fix with tests when the rating tooling next runs.
   _Acceptance:_ tests that fail on the current behavior.

**P3 — hardening:**

10. Pin `actions/*` to commit SHAs (M5); inspect the Windows artifact blob at release time (M2
    residue). _Acceptance:_ pinned workflow file + one recorded artifact inspection.

**Verdict scope:** the stack content is **CODE-READY** (evidence above). It is **NOT
INTEGRATION-READY** until P0.1 selects a path and P0.4 covers the review gap; it is **NOT
MERGE-READY** until P0.1–P0.4 and P1.5–P1.7 are green on the exact integration head. Green CI alone
is never sufficient, and no strength or absolute-rating claim is made anywhere in this record.

---

## Addendum 2026-12-05 — final integration-readiness pass (branch tip `5fb04d0`)

This addendum closes the P2.8 finding-triage item and records the verified
battery on the branch tip. Owner decisions remain open and undecided here.

### Findings disposition — CodeRabbit review `6152691904` (PR #10) + 2 inline + 1 session finding

All 29 actionable findings verified against source before acting. Fixes are
minimal and each carries a regression test verified to fail on the pre-fix
source (stash-and-rerun) and pass on the fixed source.

| ID | File | Severity (review) | Disposition | Evidence |
|----|------|-------------------|-------------|----------|
| F0 | test_workflow_concurrency.py:729 | Major | FIXED `546e5ca` | identity now derived from the dispatch itself; wrong-design dispatch fails closed |
| F1 | test_workflow_concurrency.py:118 | — | FIXED `546e5ca` | `concurrency: <group>` string shorthand normalizes; None strictly = absent |
| F2 | test_workflow_injection.py:99 | — | FIXED `297d040` | `workflow_files()` covers .yml + .yaml; canary test pins it |
| F3 | engine-probe.yml:137 | — | FIXED `e056472` (pre-existing, verified) | engine-probe fail-closed JSON; tests pass on tree |
| F4 | anchor-verify.yml:67 | P1 | FIXED `297d040` | gate diffs the whole PR UPDATE (prev-run head..new head, merge-base fallback), not just the top commit |
| F5 | cancel-stale-runs.yml:306 | — | FIXED `3bcc494` (pre-existing, verified) | push-filter; cancel-stale tests green |
| F6 | match.py:1123 | Major | FIXED `cd83ae9` | recovered panics attributed per-engine (`error_engines`); per-engine failure limit now reachable |
| F7 | match-parallel-validation.yml:171 | — | FIXED `297d040` | marker goes to stderr; GITHUB_ENV not poisoned |
| F8 | match-parallel-validation.yml:305 | — | FIXED `297d040` | analyzer layout fixed via symlinked {root}/{arm} dirs |
| F9 | test_job_plan.py:189 | — | FIXED `546e5ca` | generator gained `--evidence-root`; tests run on isolated synthetic evidence; new fail-closed negative case |
| F10 | make_batch_dispatch.py:383 | — | DISPOSITIONED — deferred with evidence | `plan_jobs` fail-closes at `MATRIX_JOB_LIMIT=256` ("split the campaign across dispatches"): no invalid plan is ever produced and the shipped rating-240-v1 wave (240 jobs) runs within it. Executing the registered-but-inactive `rating-360-v1` design (360 slots) needs a multi-wave dispatch + workflow "initial wave complete" semantics — a change to how a PREREGISTERED design executes, which must not land as a drive-by fix. Track as an explicit protocol change (see open items). |
| F11 | rating-run.yml:5 | — | SUPERSEDED | the dispatch-loading path it targeted was reworked (workflow_dispatch-only, schema/identity/plan validation); the reviewed lines no longer exist; now pinned by test_recovery_dispatch |
| F12 | calibration_contract.py:85 | — | FIXED `d8281e9` | `_num` guard rejects NaN/inf/bool before all arithmetic |
| F13 | merge_batch_runs.py:129 | — | FIXED `a3cbd04` + dispositioned | non-numeric shard id now fails closed (was mid-audit crash). Schedule-index source: the shard-math equality is retained — state-space analysis shows the proposed "recorded values + containment + global coverage" accepts exactly the same PASSED merges (math blocks partition the schedule; shard ids disjoint; any short block leaves holes the coverage check rejects) |
| F14 | derive_canonical_environment.py:74 | Major | FIXED `a3cbd04` | duplicate schedule_index rejected before set collapse (each slot recorded exactly once) |
| F15 | derive_canonical_environment.py:190 | Major | FIXED `a3cbd04` | `--write` only ADDS missing fields; disagreeing committed fields report CONFLICT and leave the manifest unchanged |
| F16 | power_analysis_v2.py:580 | Major | FIXED `5fb04d0` | screening games must record the expected opponent (the label's pool key — verified against real committed evidence) in either color order |
| F17 | rating_estimator.py:342 | Major | FIXED `cd95efb` | opening-set agreement validated on ALL input anchors before exclusions; three fixtures aligned (old suite passed with mixed suites exactly because of the gap) |
| F18 | rating_estimator.py:772 | Major | FIXED `cd95efb` | joint gate set (boundary+saturation exclusions in EITHER batch) computed BEFORE estimates; same set feeds both batches + combine |
| F19 | verify_evidence.py:577 | Major | FIXED `a3cbd04` | `verify_reconstructed_merge`: canonical rows must BE the runs' counted records; digests alone proved self-consistency only; changed/missing/additional rows rejected |
| F20 | test_recovery_dispatch.py:40 | — | FIXED `546e5ca` | dispatch design asserted to be rating-240-v1; other designs refused |
| F21 | replay_verify.py:227 | — | FIXED `d8281e9` | non-finite clock readings rejected before comparison |
| F22 | replay_verify.py:143 | Major | FIXED `d8281e9` | moves past a rules end (75-move/fivefold; claimable threefold/50-move) rejected as fabricated continuation |
| F23 | replay_verify.py:265 | Major | FIXED `d8281e9` | non-boolean `counted` fails verification |
| F24 | test_king_danger_probe.py:54 | — | FIXED `5fb04d0` | shared `side_to_move_sign` helper; black-to-move score pinned through production logic |
| F25 | src/eval.rs:489 | — | DECLINED | behavior change to shipped evaluation; per standing policy needs its own measurement protocol, not a drive-by fix |
| F26 | rating_estimator.py:937 | — | FIXED `cd95efb` | all-excluded batch reports "no estimate available" and exits 1 instead of crashing |
| inline-1 | score_summary_overview.py | Minor | DISPOSITIONED — cosmetic alias | wrapper delegates to score_summary.py; naming only, no behavior risk |
| inline-2 | text_windows_zip.py | Minor | DISPOSITIONED — no action | stdlib-only script; any interpreter suffices; ci.yml's 3.11 build is unrelated |
| session | match.py / relative_benchmark.py (FLAWLESS_EVAL_WEIGHTS) | Major (session audit) | FIXED `cd83ae9` | effective per-engine weights recorded in match records; relative_benchmark pins identity weights and records runner provenance |

### Verified battery on `5fb04d0` (2026-12-05, rustc 1.100.1 `20ddd0171`, python-chess 1.11.2)

* `cargo fmt --all --check` — clean; release Clippy `--all-targets --all-features -D warnings` — clean
* `cargo test --release --locked` — **328 passed / 0 failed**
* Python suites — **42/42 green** (incl. test_rating_estimator 120, test_match 146,
  test_relative_benchmark 148, test_workflow_concurrency 213, test_workflow_injection 241,
  test_evidence_bytes 185, test_run_table 127, test_merge_identity, test_merge_batch_runs,
  test_king_danger_probe 46)
* `flawless bench` — **`cb367fdefc74746e` / 27,295,392 nodes** (exact recorded identity)
* `perft_oracle.py --check 5` — **4,865,609 = MATCH**
* `kpk_dump | kpk_verify.py` — **662,704 / 0 / 0** (missing 0, spurious 0, mismatches 0)
* Hosted CI on `5fb04d0`: ci.yml + anchor-verify.yml triggered by the code-touching push — see
  run links in the PR; anchor-verify's deep jobs RUN under the fixed gate (a code-touching
  update sets `run=true`; the previous deliberate-verify gap that skipped deep jobs on
  `c1baca8` is closed by `297d040`).

### Open owner decisions (unchanged; recorded, not decided)

1. **Integration path A/B/C.** (A) restore/merge PR #10 then retarget #11; (B) retarget PR #11
   to `main` and merge as one integration PR; (C) fresh integration PR from the stack.
   _Recommendation for the owner to accept or reject: **B** — PR #11's base IS the PR #10
   head, so all of PR #10's content already sits in its history (nothing to restore in A);
   the stack verifies green as a unit with full incremental review history preserved (no
   force-push, no new PR); C re-derives identical content while losing that history.
   PR #10 closure left no gaps: `f3aedd7` sound (300-FEN totals invariance, bench unchanged),
   `ced0fc2` docs-only._
2. **ENGINE-8 identity** `cb367fdefc74746e` — ratify the existing identity or require a fresh
   verification run. The signature is reproduced exactly on `5fb04d0`; ENGINE-10
   (`308a3d4`) is unaffected either way.
3. **Outpost fix** — keep or revert (`docs/LEGACY_PR_LEDGER_2026-12-02.md` L115-116).
4. **Independent review vs explicit waiver** — 11 commits (`bed9eab..c1baba8`) and `f3aedd7`
   had no independent review before closure; CodeRabbit quota reached on PR #10; the seven
   triage commits above are mine (self-review only, not independent). CodeRabbit on the PR #11
   head was attempted and its result is recorded in the PR.
5. **Main branch-protection policy** — `main` is `protected:false` with no rulesets; whether to
   enable protection before any integration merge is an owner policy call.
6. _(non-owner, scheduled)_ F10 multi-wave dispatch for `rating-360-v1` as an explicit protocol
   change; `refresh_run_table.py` BRANCH-constant debt.

**Verdict scope (unchanged):** content is CODE-READY and now fully triaged; it becomes
INTEGRATION-READY only when the owner picks a path and rules on review/waiver, and
MERGE-READY only when the battery above is re-confirmed on the exact integration head. No
strength or absolute-rating claim is made; the documented rating-gate FAIL is policy, not a
merge blocker.

## 2026-12-05 final state (path B mandate)

Head `10b10ce` (= `29870c8`…`75ed7ba` → `0034346` restore → `2dc0ef2` review
fixes → `d8adb56` F10 schema 2 → `5b44d60` outpost KEEP record → `14ca679`
ENGINE-8 verification record → `aa2f0e8` battery record → `d476d51`/`10b10ce`
docs). All owner decisions executed (decision log below). Acceptance battery
re-run on the exact head `10b10ce`: fmt · clippy · cargo 329/0 (incl. UCI
lifecycle + failure-handling) · Python 42/42 · KPK 662,704/0/0 · perft(5)
4,865,609 · bench cb367fdefc74746e/27,295,392. Code surfaces byte-identical to
the deep-verified `5b44d60` (anchor-verify 47593619082, all jobs RAN). Review
threads 39/39 resolved (each individually, with fail-on-old evidence). CodeRabbit
final-head review blocked by the OSS manual-review restriction (recorded; not
fabricated). PR diff vs `main`: 608 commits / 496 files.

## Append-only decision/evidence log

`docs/DECISION_LOG_2026-12-05.md` is the append-only decision/evidence log for
this mandate: the owner decisions as received (path B, ENGINE-8 fresh
verification, self-review waiver, branch-protection out of scope, F10
commission, outpost investigation), the outpost KEEP decision with its full
before/after evidence, and the CodeRabbit lifecycle record.
