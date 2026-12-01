# Session task ledger — 2026-12-01 (branch `arena/f1367b7a-flawlesschess`, deadline 2026-12-02 04:00Z)

Status vocabulary: DONE / IN PROGRESS / BLOCKED / NOT APPLICABLE. Every row is backed by an
artifact (commit, run id, script output). Final report is issued at/after the deadline.

## A. Repo audit (Rust engine + Python tooling + workflows + docs + evidence infra)

| item | status | evidence |
|---|---|---|
| Whole-repo audit (engine, harness, workflows, docs, evidence) | DONE | this session + the parallel PR-branch sessions' audit chain (DEEP_AUDIT 2026-11-29-30, REVIEW_DISPOSITION, INDEPENDENT_VERIFICATION 2026-12-01) |
| KPK / Syzygy / SMP / NNUE scope inspection (completeness, correctness, integration, deps, perf, tests, fallback) | DONE | docs/ENDGAME_SURVEY_2026-11-30.md + docs/ARCHITECTURE_STATUS_2026-12-01.md (PR branch): KPK absent (registered next step); Syzygy root-only (probe() always Unavailable); SMP Threads clamped to 1 (single-threaded fallback); NNUE = Evaluator-trait seam only; no stub described as working functionality |

## B. Chess correctness + UCI reliability (priority 1)

| item | status | evidence |
|---|---|---|
| P0 correctness defects | DONE | all P0-class findings fixed on the PR branch (mate-distance TT fix `b1fc0c5`, queen-flight/quiet-threat mechanisms preserved, EXT_BUDGET >= 3 kept); no open P0 on the converged tree |
| Regression coverage for the fixes | DONE | suites: protocol_regressions (119), uci_smoke, tactical_needles, mate_proofs (F-64 class), fuzz_seeded (104), concurrency_tests (65) — all green locally on converged tree; hosted Rust gate via engine-probe (build + release tests committed as logs) |
| UCI `eval`/`bench` output plumbing for the new breakdown field | DONE | `src/main.rs` prints `king_danger` (auto-merged Candidate N line); uci_smoke asserts format |

## C. Historical identity / experimental integrity (priority 2)

| item | status | evidence |
|---|---|---|
| ENGINE-7 dev identity immutable (bench `4ba9e3cc338dcba7`, 52,972,222 nodes) | DONE | not edited; anchor-verify pins it; default-path eval unchanged by Candidate N (module default OFF) |
| ENGINE-4 frozen identity (binary `bbf9582d…`, commit `cb7242c…`, design rating-240-v1, seeds 20261121/22) | DONE | not edited; manifests unchanged by this branch |
| Candidate M ACCEPTED record preserved | DONE | ledger row intact; reproduction recipe recorded (docs/ABLATIONS.md identity note: explicit 5-name module list — `all` now names six terms after Candidate N) |
| Candidate P stays REJECTED | DONE | ledger intact; no trap-geometry narrowing revived |
| P1 evidence identity fix (FLAWLESS_MODULES in manifests) | DONE | commits 644771a (+ tests: 124/46-check suites); REQUIRED by Candidate N's same-commit stage-1 — without it the arms are indistinguishable |
| D1 duplicate design | DONE (retracted) | PREREGISTRATION.md: D1 RETRACTED before any result, ledger row; implementation dropped at merge e6a010a |

## D. Evidence integrity / reproducibility (priority 3)

| item | status | evidence |
|---|---|---|
| verify_evidence fail-closed | DONE | FAIL text names exactly batch-A/topple-0.2.1 (missing merged set) and nothing else at 19:00Z; the two recovered sets (rev 74/75) are in flight |
| Raw-record immutability | DONE (PR branch) | test_evidence_bytes.py (104 checks) pins raw bytes; manifests extended with derived audit fields only (hardware family, schedule) |
| Seating/merge identity audits | DONE (PR branch) | test_verify_seating.py, test_merge_identity.py, derive_canonical_environment.py — all green |
| Historical evidence untouched by this session | DONE | this session's own commits (644771a..e045363) touch zero files under `benches/evidence/` (verified per-commit); the evidence tree on this branch is the campaign's own appended records plus the PR branch's derived-manifest audit extensions (merged through e6a010a; raw games bytes pinned by test_evidence_bytes.py) |

## E. Regression prevention (priority 4)

| item | status | evidence |
|---|---|---|
| Full Python battery on converged tree | DONE | 29/29 suites green (124+121+104+100+46+42+401+65+119+… checks), run 2026-12-01 untruncated |
| Workflow concurrency rules | DONE | test_workflow_concurrency.py (401 checks) green |
| Schema/reject-closure of the request resolver | DONE | test_benchmark_request_resolver.py (42 checks) incl. the new modules accept/reject cases |

## F. Playing strength (priority 5)

| item | status | evidence |
|---|---|---|
| Registered ENGINE-4 campaign/recovery (completion) | IN PROGRESS | rev 71 complete (A/akimbo canonical 240); rev 72/73 superseded-pending runs cancelled fail-closed and re-dispatched byte-identically as rev 74 (A/topple shards 5+9) / rev 75 (B/akimbo 240) per the runbook; heavy queue shared with screens (campaign priority preserved — nothing cancelled by this session) |
| Candidate N stage-1 (registered 2026-12-01) | IN PROGRESS | dispatched: benchmark-request revision 7 (run 46698391111), quick profile, seed 20261202, variants full vs kd; queued behind the campaign |
| Candidate N classification | BLOCKED (pending runs) | PREREGISTRATION.md ledger: exactly-once rule; classify when the registered stages complete (screening safety: quick-profile noise limits it to the gross stage-2 gate) |
| D1 (alternate design) | DONE (RETRACTED) | never run; superseded by Candidate N; seeds 20261205-08 burned with the retraction |
| Candidate M / P ledger upkeep | DONE | unchanged records; no reclassification |

## G. Performance (priority 6)

| item | status | evidence |
|---|---|---|
| Default-path performance non-regression | DONE | default eval byte-identical (bench signature gate); Candidate N module costs are opt-in and bounded (module-off path untouched) |

## H. Definition-of-DoD tracking (11 conditions)

| # | condition | status | evidence |
|---|---|---|---|
| 1 | all P0 findings fixed | DONE | B row above |
| 2 | mandatory local validation green (fmt/clippy/test/build + suites) | PARTIAL — BLOCKED (environment) | 29/29 Python suites green; `cargo test --release --locked` + `cargo build --release --locked` via hosted engine-probe (committed logs); `cargo fmt --check` + `clippy -D warnings` not runnable here (no toolchain; workflow_dispatch token-blocked 403) — run on the PR branch's CI when this content lands |
| 3 | hosted CI green on the final head | BLOCKED (session-branch rule) | CI triggers only on PRs/main/dispatch; this session cannot push to the PR branch (system rule). The PR-branch head's own CI is green (racing sessions) |
| 4 | review findings resolved or dispositioned | DONE | docs/REVIEW_DISPOSITION_2026-12-01.md chain + this session's findings (P1 provenance — fixed; candidate-M `all`-drift — documented recipe; D1 duplicate — retracted) |
| 5 | historical identities intact | DONE | C row above |
| 6 | docs/PR description match reality | DONE | convergence note, AGENTS_LOG entries, PREREGISTRATION retraction, ABLATIONS identity note |
| 7 | coherent pushed diff | DONE | session branch pushed after every commit; merges recorded |
| 8 | PR open + unmerged | DONE | PR #6 OPEN (never merged by this session; no auto-merge; no tags/releases) |
| 9 | registered campaign continued without redispatching completed work | DONE | only the PR-branch recovery machinery re-dispatched (rev 74/75 byte-identical); this session dispatched no campaign work |
| 10 | every new strength experiment preregistered before confirmatory results; candidates classified exactly once | IN PROGRESS | D1 retracted (exactly once, never run); Candidate N registered by the PR branch before screening; its classification lands when its stages complete |
| 11 | final report only after execution work, at/after the goal time | IN PROGRESS | report drafted; issue at/after 2026-12-02 04:00Z |

## I. Dispatch log (one commit per deliberate dispatch)

| dispatch | commit | run | status |
|---|---|---|---|
| engine-probe `d1-candidate-2026-12-01` (pre-convergence tree record) | 8aff8fc | 46695437157 | SUCCESS — cargo build + cargo test exit 0 (lib 96 + integration suites), bench signature `4ba9e3cc338dcba7` (52,972,222 nodes) held on the pre-convergence tree; logs committed at cb5a6ab |
| engine-probe `candidateN-converged-2026-12-01` (converged tree: build + release tests) | b82abf2 | 46698237438 | SUCCESS — cargo build + cargo test exit 0 (lib 95 + cli_eval 45 + uci_smoke 51 + cli_batch/divide/clock 9 + 12 + 11), bench signature `4ba9e3cc338dcba7` (52,972,222 nodes) HELD on the shipped tree (Candidate N default-OFF silent); logs committed at 9795413 |
| benchmark-request revision 7 (Candidate N stage-1, seed 20261202) | ccaf517 | 46698391111 | queued (heavy queue behind the campaign) |
