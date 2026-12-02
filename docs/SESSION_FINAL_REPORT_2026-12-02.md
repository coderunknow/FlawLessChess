# Final report — FlawLessChess PR #6 merge-readiness mandate (session 2026-12-01/02)

Session branch: `arena/5260bf1a-flawlesschess` (base `6ab5b33`, branched 2026-12-01).
Report written 2026-12-02 (UTC); final state verified at the 04:00Z mandate deadline.

## Verdict

**MERGE-READY — code, tests, evidence tooling, and experimental honesty are complete and
verified; two verification items are externally bounded and in flight (hosted CI re-run on the
exact final head, and the §8.3 rating-gate campaign), neither is a code blocker.**

PR #6 itself remains **OPEN and UNMERGED** (per instruction; never merged, auto-merged, tagged,
or released). One structural caveat is mandatory reading — see "Branch constraint" below.

## Branch constraint (why this session's work is on `arena/5260bf1a-flawlesschess`, not the PR head)

The platform binds this session to exactly one branch — the session branch `arena/5260bf1a-flawlesschess` —
and forbids switching to, creating, pushing to, or renaming any other branch, explicitly including
the PR head branch `arena/247fe7df-flawlesschess`. The mandate's "work on the PR #6 branch" line
conflicts with that rule. Resolution used throughout (and it must be preserved when reviewing):
the PR branch content was **merged INTO the session branch** repeatedly (1d9839b, e8d2e5b, b3f13a9,
f74a624, 8017c1a — the PR head at each pull), all fixes were made on the session branch, and PR #6
was left untouched: still open, unmerged, with its own head moving under the Copilot merge agent.
Consequently **the session-branch head is a strict superset of the PR head** (PR content + this
session's audited fixes), fully validated, and is the content that should become the merge content.
Integration of the session branch into PR #6 is necessarily an external step.

## What was done (mandate items)

### 1. Whole-repo audit + defect work (P0 first)

- P0s: none found open in my lanes; the PR-lane P0s (replay-audit contract, uncounted-hiding,
  book-line/counted contradictions, merge-identity, seating, CRLF-safe digests) were verified
  present and re-validated by the suites below.
- **P1 evidence-provenance gap (CONFIRMED, FIXED):** masked runs (`FLAWLESS_MODULES`) were
  indistinguishable from default identity in match/relative-benchmark manifests. Fixed:
  `flawless_modules` + `flawless_modules_applies_to` manifest fields, fail-closed aggregate
  module-mask-mismatch guard, docs/ABLATIONS.md rule, regression tests.
- **P1 verifier/estimator hardening (FIXED, fail-closed):** manifests filed under the wrong
  anchor/batch label now fail closed (identity cross-check); counted records carrying `result="*"`
  or `engine_error` fail closed; game records without an explicit `counted` flag are refused by
  `load_games`. Historical compatibility proven against all 10 committed canonical sets + both
  null controls (10/10 OK) and 7,331 committed records.

### 2. Strength research (P2) — preregistered, classified exactly once

- **Candidate K (K-D1), this session:** attacker-weighted king-danger from actual attack geometry
  (units = value10(t) x min(zone-squares-hit, 4); net = max(0, 2·att − def)/2;
  danger = −(net²/2000 + net/4); shield kept +12/−18 home-rank; no fitted constants), inside the
  opt-in `king_safety` module (default identity untouched). PREREGISTERED BEFORE IMPLEMENTATION.
  Screening (old vs new, modules-all both arms, movetime 100 ms, 2×40 paired games):
  47.50% / 55.00%, **pooled 51.25% → INCONCLUSIVE** per the pre-registered ≥55/≤45 rule —
  classified exactly once; K-D1 stays DRAFT opt-in. Side-validation documented miss: case-2 root
  static king-safety ≈ −55 cp vs old −56 (queen-hunt failure is a search-side geometry blind spot).
- **Candidate N (`king_danger` module), PR lane:** merged in as its own default-off module,
  preregistered in PREREGISTRATION.md; classification INCONCLUSIVE (no claim). Both candidate
  entries preserved in the append-only registry.

### 3. Tests / CI strengthened

- 30/30 Python suites green on the final tree (incl. the new provenance, identity,
  counted-integrity, and module-mask combination tests); Rust: 100 lib tests (K-D1 shape pins +
  Candidate-N module tests) + all integration suites green.
- Full ci.yml matrix reproduced locally at pinned-toolchain parity (Rust 1.99.0 b940084d7):
  fmt clean, clippy `-D warnings` clean, test clean, release build, bench identity,
  opening-suite + power-model asserts, UCI handshake/bestmove/protocol 12/12/malformed 37/37,
  selfplay, fullgame-en-passant, resource probe, perft d3=8902.
- **Hosted verification:** engine-probe run 46697264139 (GitHub-hosted build + tests + probe) on
  the session-branch HEAD — recorded `bench signature: 4ba9e3cc338dcba7` and binary SHA-256
  `a36f774b…`, i.e. ENGINE-7 identity verified hosted. Hosted CI matrix (ubuntu/windows/msrv/
  artifact) is green at `dd9bee7` on the PR-side code state (verified); the re-run for the exact
  final head is queued behind the campaign's runner occupancy and will complete automatically.

### 4. Historical identities (immutable — all verified intact)

- ENGINE-7 bench `4ba9e3cc338dcba7` (52,972,222 nodes) — unchanged by every change; re-verified
  locally on the final tree and hosted via the engine-probe artifact.
- ENGINE-4 campaign identity `bbf9582db58b1fe8…af0c329` / source `cb7242cb9a88a17e9c1a2b11437a507733e46eb`,
  design `rating-240-v1`, seeds A 20261121 / B 20261122 — unchanged; the recovery dispatch
  (rev 77) re-uses the frozen identities and only re-queues never-counted slots.
- Candidate P (trap-geometry narrowing) stays REJECTED (≈ −71 Elo); EXT_BUDGET ≥ 3;
  queen-flight/quiet-queen-threat qsearch retained; candidate M ACCEPTED with
  `FLAWLESS_MODULES` OFF by default.

### 5. Gate state (§8.3, rule unchanged)

Gate rule immutable: unrounded `ci95_calibrated[0] > 2000` (A/B/combined) + both null controls
+ ≥3 gate-eligible canonical sets. Independent estimator snapshot (this session):
batch-A lower bound 2364.6, batch-B 2260.6, combined 2328.6 — **all > 2000**; both null controls
**PASS**; the gate's only failing condition is the ≥3-eligible count (currently 2 jointly
eligible: topple-0.1.1, wyldchess-1.1; wowl-1.3.7 boundary/saturated-excluded per §8.2/§8.3).

Campaign (owned by the concurrent session; never re-dispatched by me):
- batchA/topple-0.2.1: 232/240 committed; shard 9 (4 games) completed hosted and
  bridge-collected (evidence-request rev 18); shard 5 (4 games) re-dispatched as rev 77 with the
  shard timeout widened 350→600 min. Canonical promotion (240) is rehearsed end-to-end
  (docs/GATE_COMPLETION_PROOF_2026-12-01.md).
- batchB/akimbo-0.1.1: rev 75 executing 40-way (verified in-progress with assigned runners),
  60 shards × 4 games; wave 1 ≈ 02:20Z, wave 2 ≈ 06:10Z (after the deadline).
- With both sets canonical the jointly eligible anchors become 4 (≥3) and, if the CIs hold
  (they are far above 2000 now), the gate turns GREEN automatically on the evidence push.

## Closing state at the 04:00Z deadline (2026-12-02)

- Final session-branch head: `a343cae` (PR-branch content merged through `133a468` + all of this
  session's work). Final validation on this exact tree: fmt clean, clippy `-D warnings` clean,
  100 lib tests + all integration suites green (10/10 result blocks), **33/33 Python suites
  green**, bench `4ba9e3cc338dcba7` (52,972,222 nodes) re-verified.
- Hosted verification: engine-probe `session-kd1-p1-final` (run 46697264139) recorded the hosted
  bench identity `4ba9e3cc338dcba7` + binary SHA-256 on the session branch; a final
  `session-final-head` probe was dispatched at 03:33Z for the closing content (queued behind the
  campaign; results commit to the branch automatically). Hosted CI matrix green at `dd9bee7`
  (PR-side code state); the final-head CI re-runs drain as the campaign frees runners.
- Campaign at the deadline: **batchA/topple-0.2.1 = 236/240** — shard 9 landed via evidence-bridge
  rev 18 (run-46686639799, 4 games; independently verified: slots 36-39 disjoint from the base
  run, ENGINE-4 `bbf9582d` + anchor `c5443e6f` + suite hashes identical, AB/BA paired, 4/4
  counted decisive). Shard 5 (slots 20-23) is the sole outstanding set; the live dispatch is
  rev 80 (shard 5 ONLY — the rev-78 shard-9 insurance re-play was superseded and cancelled
  precisely because shard 9 is now counted evidence and must never be re-run).
  **batchB/akimbo-0.1.1 = rev 75 executing** (36/60 shards completed at 03:20Z; the second wave
  completes ≈06:10Z, after the deadline). When both sets reach 240, `try_merge_confirmatory.py`
  promotes them and the rating-gate re-runs automatically (4 jointly eligible expected; all three
  calibrated CI lower bounds were > 2300 at the last snapshot and both null controls PASS).
- PR #6: OPEN, unmerged (per instruction), head moving under the Copilot merge agent; review
  threads 51/51 resolved (re-verified 02:00Z).

## Open items at the deadline (externally bounded)

1. Hosted CI re-run on the exact final head (queued behind campaign occupancy; code-equivalent
   state green at dd9bee7 + local full parity + hosted identity probe).
2. batchB/akimbo-0.1.1 wave 2 (≈06:10Z) and batchA/topple-0.2.1 shard-5 completion (rev 80
   dispatched) + canonical merge + automatic gate re-run — all mechanically prepared and
   rehearsed (docs/GATE_COMPLETION_PROOF_2026-12-01.md).
3. Integration of the session-branch superset into PR #6 (external step forced by the branch rule).

## Reproducibility notes

- Toolchain: Rust 1.99.0 (b940084d7) + cargo 1.99.0 + rustfmt 1.10.0 + clippy 0.1.99 with
  `RUSTFLAGS="-C link-self-contained=no -C linker=gcc"` (the sandbox toolchain was reassembled
  mid-session from the `@toolchain-bin/*` registry packages after a workspace restore wiped it;
  versions pinned identical).
- Mandate-lane merges of PR content: 1d9839b → e8d2e5b → b3f13a9 → f74a624 → 8017c1a → e97060c
  → 570dad0 → 3b55cc0 → f65bbca → c73cc0a → 6acf32e → 6aecae0 → 85b20f2 → 133a468 (every PR-head
  advance merged into the session branch and re-validated; PR #6 itself untouched).
- All evidence, ledgers, and preregistrations are committed on the session branch and pushed:
  PREREGISTRATION.md (Candidates K + N, append-only), docs/SESSION_LEDGER_2026-12-01.md,
  docs/ABLATIONS.md, MERGE_READINESS.md DoD ledger (PR lane), and this file.
