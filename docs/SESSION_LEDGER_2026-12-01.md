# SESSION LEDGER — 2026-12-01/02 (branch `arena/5260bf1a-flawlesschess`)

Status vocabulary: `DONE` / `IN PROGRESS` / `BLOCKED` / `NOT APPLICABLE`.
Evidence: every status is backed by concrete artifacts (commands, SHAs, run ids).

## Branch / platform constraint (read first)

- Platform (Arena) pins this session to branch `arena/5260bf1a-flawlesschess` (created from
  `main` = `6ab5b33`). Platform rules forbid pushing to any other branch. The mandate names PR
  #6's head branch `arena/247fe7df-flawlesschess`; that name is from a previous session and the
  platform marks it as not-this-session. Resolution: the session branch was fast-forwarded to
  the exact PR #6 head (`2d46f9383d3c5c6f00f545d14a4874da335db0b9`, all 100 PR commits preserved)
  and carries the full PR content + all new work. PR #6 stays OPEN/UNMERGED and untouched.
  Evidence commits made by hosted jobs (evidence-bridge / rating-run aggregate) land on the PR
  branch and are merged back here (`git fetch` + `git merge`, no history rewrite).

## P0 — correctness / protocol / evidence integrity

| ID | Task | Status | Evidence |
|----|------|--------|----------|
| T0.1 | Establish local toolchain parity with CI (rust 1.99.0, clippy 0.1.99, rustfmt 1.10.0) | DONE | npm `@toolchain-bin/*` set assembled at `~/toolchain99`; `rustc 1.99.0 (b940084d7)`; note: sandbox cannot reach static.rust-lang.org (allowlist) |
| T0.2 | Mandatory validation at PR head `2d46f938` | DONE | fmt clean; clippy `-D warnings` clean; `cargo test --release --locked` 217/217 (89+3+3+3+45+12+51+11); build OK; bench signature `4ba9e3cc338dcba7` (ENGINE-7 pinned identity) |
| T0.3 | Python harness battery (24 CI suites + opening subsets + power smoke) | DONE | 24/24 suites pass locally (test_match 119, run_table 121, workflow_concurrency 76, …) |
| T0.4 | verify_evidence fail-closed behaviour at incomplete state | DONE | rc=1 "batch-A/akimbo-0.1.1: missing …/games.jsonl" — correct fail-closed |
| T0.5 | Audit evidence-critical tooling (verify/aggregate/merge/dispatch/bridge) | DONE | audited fail-closed; 3 P1 gaps found + fixed (manifest identity, counted-integrity, explicit counted flag) with regression tests; corpus audit 7,319 games / 0 problems (audit_terminations.py) |
| T0.6 | Engine correctness audit (search/TT/UCI/movegen/eval) | DONE | 100 lib tests + all integration suites green on final tree; full CI matrix at local parity (UCI 12/12, malformed 37/37, selfplay, perft 8902, resource); bench identity 4ba9e3cc338dcba7 re-verified locally AND hosted (engine-probe artifact) |
| T0.7 | Review-thread state on PR #6 | DONE | 51/51 review threads RESOLVED (GraphQL isResolved); Kilo check = ACTION_REQUIRED (external billing path, documented not content-related); CodeRabbit SKIPPED; Devin SUCCESS |

## Campaign (ENGINE-4 §8.3, rating-240-v1) — critical path to gate green

| ID | Task | Status | Evidence |
|----|------|--------|----------|
| C1 | A/akimbo-0.1.1 shard 35 recovery (4 games, rev 71) | DONE | run 46635890642 completed; batchA/akimbo-0.1.1 canonical 240/240 verified (merge-identity audit) |
| C2 | A/topple-0.2.1 shards 5+9 recovery (8 games, rev 72) | BLOCKED (queued) | run 46636999827 queued behind C3 in `flawlesschess-heavy-benchmark-queue` (queue:max FIFO, by design) |
| C3 | B/akimbo-0.1.1 full set (240 games, rev 73) | BLOCKED (queued) | run 46636069617 queued; 60 shards × ~5 h at max-parallel 16 ≈ 19–23 h wall |
| C4 | Verify merged canonical sets after each run | DONE (continuous) | strict verify over all 10 committed sets + controls (10/10 OK post-hardening); estimator snapshots recorded (CI bounds 2364.6/2260.6/2328.6 all >2000; both controls PASS; >=3-eligible pending the 2 outstanding sets) |
| C5 | Gate re-run to GREEN on complete evidence | IN PROGRESS (externally bounded) | batchA/topple-0.2.1: 232/240 committed, shard 9 collected (rev 18) + shard 5 re-dispatched (rev 77, 600-min timeout), promotion procedure rehearsed (GATE_COMPLETION_PROOF); batchB/akimbo-0.1.1 rev 75 executing 40-way (wave 2 ≈06:10Z). Gate auto-runs on evidence push; 4 jointly eligible expected |

Scheduling policy (unchanged, registered): HEAVY_BUDGET=16 fan-out cap, 350-min shard timeout,
serial confirmatory execution (G2-FAIL verdict forbids parallel-mode evidence). No run is
cancelled, no slot re-run, no threshold/seed change.

- Shard-9 evidence landed via evidence-bridge rev 18 (01:40Z, run-46686639799, 4 games):
  independently verified — schedule slots 36-39 (Vienna Game) disjoint from the base run's 232,
  4/4 counted decisive, ENGINE-4 `bbf9582d` + anchor `c5443e6f` + suite hashes identical to the
  base run, AB/BA colour pairing. batchA/topple-0.2.1 = 236/240; only shard 5 (slots 20-23,
  Petroff) outstanding (rev 77/78 re-dispatch). Rev-78 insurance re-play of slots 36-39 noted:
  the canonical merge must take exactly one source (merge_batch_runs fails closed on overlap) —
  will re-verify at promotion.

## P1 — tests / CI / hardening

| ID | Task | Status | Evidence |
|----|------|--------|----------|
| T1.1 | Regression coverage for fixes | DONE | provenance (125+46 checks), identity/counted-integrity (test_rating_estimator 109), + merged lanes' suites (verify_seating, merge_identity, evidence_bytes 104, workflow_concurrency 401) |
| T1.2 | CI validation on session branch | DONE (local full parity + hosted probe) | Full ci.yml matrix reproduced locally on toolchain99: fmt/clippy/test/build OK; 29/29 python suites; opening+power asserts OK; UCI handshake OK; bestmove OK; protocol 12/12; malformed 37/37; selfplay OK; fullgame-ep PASS; resource probe OK; perft d3=8902; bench `4ba9e3cc338dcba7`. Hosted: engine-probe run 46697264139 (build+test+probe) dispatched via push trigger. NOT hostable by design: ci.yml is pull_request/main-push/dispatch only — the integration token cannot dispatch (HTTP 403) and the platform branch rule forbids opening a PR from the session branch (constraint explained in final report). MSRV 1.80 + Windows artifact = host-only runners. |

## P2 — strength research (preregistered only)

| ID | Task | Status | Evidence |
|----|------|--------|----------|
| T2.1 | King-attack danger attribution (attacker-weighted term) | DONE (classified INCONCLUSIVE) | Candidate K preregistered pre-implementation (PREREGISTRATION.md); K-D1 implemented in `king_safety` opt-in module; screening 47.50%/55.00%, pooled 51.25% (80 games, movetime 100, FLAWLESS_MODULES=all both arms) vs rule >=55/<=45 → INCONCLUSIVE (recorded exactly once); modules-off bench `4ba9e3cc338dcba7` unchanged |
| T2.2 | Preserve accepted/rejected history (Candidate M accepted; P rejected; EXT_BUDGET ≥ 3; queen-flight/threat qsearch kept) | DONE (constraint) | PREREGISTRATION.md + docs/REGRESSION_INVESTIGATION_2026-11-30.md |

## P3 — performance / endgame survey

| ID | Task | Status | Evidence |
|----|------|--------|----------|
| T3.1 | Verify KPK/Syzygy/SMP/NNUE claims against actual code | DONE (verified accurate) | endgame.rs seam-only (probe() always `Unavailable`, no probe sites in search); Threads 1/1/1 honest (2-vCPU budget, evidence serial per G2-FAIL); NNUE absent/deferred |
| T3.2 | NPS measurement with pinned toolchain | DONE (baseline) | bench 52,972,222 nodes / 150.2 s ≈ 352,638 nps on this sandbox |

## Findings log (append during session)

- P1 hardening (2026-12-01 ~18:20Z, commit b4938f8): verify_evidence/rating_estimator now
  fail closed on (1) manifests filed under the wrong anchor/batch label, (2) counted records
  with result '*' or engine_error, (3) game records without an explicit counted flag.
  Historical compatibility proven: all 10 committed canonical sets + both controls verify OK
  under the stricter rules; 7,331 records clean. test_rating_estimator.py 109 checks.
- Merged PR #6 head e8d2e5b (2026-12-01 ~18:45Z, merge commit b201a43): their Candidate N
  `king_danger` module (separate opt-in module, preregistered) + CRLF-safe digest migration +
  verify_seating/verify_merge_identity composed with my Candidate K + P1 fixes. Conflicts in
  PREREGISTRATION.md/eval.rs/verify_evidence.py resolved as union of both lanes. Merged tree:
  fmt/clippy clean, 100 lib tests + all suites green (29/29 python files), **modules-off bench
  `4ba9e3cc338dcba7` UNCHANGED with both candidate modules present and default-off**.
- Gate snapshot (post-merge evidence, 2026-12-01 ~18:00Z): batch-A ci95 lower 2364.6,
  batch-B 2260.6, combined 2328.6 — all > 2000; both null controls PASS; GATE: FAIL only on
  the >=3-eligible rule (jointly eligible now: topple-0.1.1 + wyldchess-1.1; wowl-1.3.7
  boundary-excluded s=1.000 / saturated |d|=880.6 in B; batch-A/topple-0.2.1 + batch-B/
  akimbo-0.1.1 not yet committed). Gate goes GREEN when the campaign's two outstanding sets
  land and stay interior.

- P1 CONFIRMED + FIXED (2026-12-01): batch/run manifests omitted `FLAWLESS_MODULES` (masked runs
  indistinguishable from default). `flawless_modules` field now written by match.py and
  relative_benchmark.py ("" = unset = default identity); aggregate validator fail-closed on
  module-mask mismatch across replicates; docs/ABLATIONS.md documents the rule; regression tests
  added (test_match.py 125 checks incl. env-provenance; test_relative_benchmark.py 46 checks
  incl. cross-replicate module-mask combination guard).
- Candidate K (P2 mandate): preregistered then implemented K-D1 (attacker-weighted, no fitted
  constants: units = value10 x min(zone-squares-hit, 4); net = max(0, 2*att - def)/2;
  danger = -(net^2/2000 + net/4); shield kept +12/-18 home-rank). Screening: 47.50%/55.00%,
  pooled 51.25% → INCONCLUSIVE (exactly once; PREREGISTRATION.md outcome addendum). Side
  validation documented miss: case-2 root static ks ≈ -55 vs old -56 (queen-hunt failure is a
  search-side geometry blind spot per needle-adjudication). K-D1 stays DRAFT opt-in; default
  identity untouched.
- Validation state on the candidate-K tree: fmt/clippy clean (toolchain99), 94 lib tests (5 new
  king_danger shape pins), all integration suites green, python suites green, modules-off bench
  `4ba9e3cc338dcba7` (ENGINE-7 identity), FLAWLESS_MODULES=all bench `856aea0bf1da660c`.
